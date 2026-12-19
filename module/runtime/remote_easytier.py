"""Race isolated EasyTier networks for a paired phone. No TUN or system routes."""

import asyncio
import hashlib
import hmac
import re
import secrets
from ipaddress import ip_address
from urllib.parse import quote, urlsplit

from aiohttp import web

from module.logger import logger
from module.runtime.remote_direct import DirectAccessServer

# Dedicated ALAS rendezvous/relay node. It is intentionally not advertised as
# a community node. Per-session network secrets still authenticate the data path.
SEEDS = ('106.15.105.212',)
PARALLEL_PATHS = 4
# Android waits up to 90 seconds after receiving the answer. Allow time for
# polling, native process startup and the WebSocket handshake as well.
CONNECT_TIMEOUT = 40
DISCOVERY_LOG_DELAY = 5


def peer_summary(peers, network):
    """Report only the paired network's tunnels. Never log endpoint URLs or secrets."""
    paths = []
    for peer in peers:
        for conn in peer['conns']:
            if conn.get('network_name') != network:
                continue
            tunnel = conn.get('tunnel') or {}
            endpoint = tunnel.get('resolved_remote_addr') or tunnel.get('remote_addr') or {}
            try:
                address = ip_address(urlsplit(endpoint.get('url', '')).hostname)
                family = f'IPv{address.version}'
            except ValueError:
                family = 'IP 版本未知'
            protocol = (tunnel.get('tunnel_type') or '?').upper()
            default = '默认 ' if conn.get('conn_id') and conn['conn_id'] == peer.get('default_conn_id') else ''
            stats = conn.get('stats') or {}
            paths.append(f"{default}{family}/{protocol} 收 {stats.get('rx_bytes', 0)} B 发 {stats.get('tx_bytes', 0)} B")
    return '，'.join(paths) or '未发现手机的 P2P 连接'


def sign(key, text):
    return hmac.digest(key, text.encode(), 'sha256').hex()


def authenticate(identity, offer):
    match = re.fullmatch(r'(et[12]):([0-9a-f]{32}):([0-9a-f]{64})', offer)
    if match:
        version, nonce, proof = match.groups()
        for client in identity['clients']:
            key = bytes.fromhex(client['hash'])
            if hmac.compare_digest(sign(key, f'{version}:{nonce}'), proof):
                return key, nonce
    return None


def config(secret, port, lane=1):
    return {
        'hostname': 'AP', 'ipv4': '10.181.0.1',
        'listeners': ['udp://0.0.0.0:0', 'tcp://0.0.0.0:0'],
        'network_identity': {'network_name': hashlib.sha256(secret.encode()).hexdigest()[:32],
                             'network_secret': secret},
        'peer': [{'uri': 'wss://remote.azurpilot.com/mesh'},
                 *({'uri': f'tcp://{ip}:11010'} for ip in SEEDS)],
        'stun_servers': ['stun.cloudflare.com:3478', 'stun.l.google.com:19302'],
        'flags': {'no_tun': True, 'p2p_only': False, 'disable_relay_data': False,
                  'default_protocol': 'tcp' if lane in (3, 4) else 'udp',
                  'need_p2p': True, 'latency_first': True,
                  'enable_ipv6': lane not in (2, 4),
                  'disable_tcp_hole_punching': False, 'disable_udp_hole_punching': False,
                  'disable_sym_hole_punching': False,
                  'bind_device': False, 'relay_network_whitelist': ''},
        'acl': {'acl_v1': {'chains': [
            {'name': 'mobile', 'chain_type': 1, 'enabled': True, 'default_action': 2,
             'rules': [{'name': 'ap', 'enabled': True, 'priority': 100, 'action': 1,
                        'source_ips': ['10.181.0.2/32'], 'protocol': 1, 'ports': [str(port)]}]}
        ]}}
    }


async def answer(server, signal_id, offer):
    identity = server.provider.identity().load()
    verified = authenticate(identity, offer)
    if not verified:
        return
    key, nonce = verified
    version = offer.split(':', 1)[0]
    path = f"/api/v1/devices/{quote(identity['device_id'], safe='')}/signal/{quote(signal_id, safe='')}/answer"
    answer_sent = False
    try:
        from easytier_pyo3 import Node
    except (ImportError, OSError, TypeError, ValueError):
        logger.warning('EasyTier 未能加载 easytier_pyo3')
        await server.provider.request('POST', path, {'answer': f'{version}:unavailable'})
        return

    proxy = DirectAccessServer(server.provider)
    proxy.session, proxy.upstream = server.session, server.upstream
    finished = asyncio.Event()
    selected = asyncio.Event()
    nodes = {}
    sites = {}
    networks = {}
    winner = None
    loop = asyncio.get_running_loop()
    started = loop.time()

    def direct(port):
        # A shared discovery node also appears in peers(), under a foreign network name.
        return port in nodes and any(
            conn.get('network_name') == networks[port] for peer in nodes[port].peers() for conn in peer['conns']
        )

    async def health(request):
        if not direct(request.transport.get_extra_info('sockname')[1]):
            raise web.HTTPServiceUnavailable()
        return await proxy.health(request)

    async def websocket(request):
        nonlocal winner
        port = request.transport.get_extra_info('sockname')[1]
        if winner is not None or not direct(port) or request.headers.get('Upgrade', '').lower() != 'websocket':
            raise web.HTTPServiceUnavailable()
        winner = port
        node, network = nodes[port], networks[port]
        selected.set()
        try:
            lane = list(networks).index(port) + 1
            logger.info(f'EasyTier 第 {lane} 路收到 WebSocket 请求，耗时 {loop.time() - started:.1f} 秒，'
                        f'{peer_summary(node.peers(), network)}')
            return await proxy.proxy(request)
        finally:
            finished.set()
            logger.info(f'EasyTier 会话结束，{peer_summary(node.peers(), network)}')

    def discovery_summary(port):
        node, network = nodes[port], networks[port]
        def nat(info):
            return (info.get('stun_info') or {}).get('udp_nat_type', '未知')

        mobile = next((route for route in node.routes() if route.get('hostname') == 'AOS'), None)
        phone = f'手机 UDP NAT {nat(mobile)}' if mobile else '暂未发现手机路由'
        return f'电脑 UDP NAT {nat(node.node_info())}，{phone}，{peer_summary(node.peers(), network)}'

    app = web.Application()
    app.router.add_get('/healthz', health)
    app.router.add_get('/api/v1/ws', websocket)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)
    await runner.setup()
    async def stop(port):
        await sites[port].stop()
        await asyncio.to_thread(nodes[port].stop)
        del nodes[port]

    try:
        challenge = secrets.token_hex(16)
        count = PARALLEL_PATHS if version == 'et2' else 1
        for lane in range(1, count + 1):
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
            port = next(port for _, port in runner.addresses if port not in sites)
            sites[port] = site
            suffix = f':{port}' if version == 'et2' else ''
            secret = sign(key, f'network:{nonce}:{challenge}{suffix}')
            settings = config(secret, port, lane)
            networks[port] = settings['network_identity']['network_name']
            nodes[port] = Node(settings)
            await asyncio.to_thread(nodes[port].start)
        ports = ','.join(map(str, nodes))
        payload = f'{challenge}:{ports}:{",".join(SEEDS)}'
        proof = sign(key, f'answer:{nonce}:{payload}')
        await server.provider.request('POST', path, {'answer': f'{version}:{payload}:{proof}'})
        answer_sent = True
        logger.info(f'EasyTier 已回复建链请求，等待手机连接（{count} 路）')
        try:
            await asyncio.wait_for(selected.wait(), DISCOVERY_LOG_DELAY)
        except TimeoutError:
            for lane, port in enumerate(nodes, 1):
                logger.info(f'EasyTier 第 {lane} 路建链中，{discovery_summary(port)}')
        try:
            await asyncio.wait_for(selected.wait(), CONNECT_TIMEOUT - DISCOVERY_LOG_DELAY)
        except TimeoutError:
            logger.warning(f'EasyTier 等待 WebSocket 超时（{count} 路）')
            return
        await asyncio.gather(*(stop(port) for port in nodes if port != winner))
        await finished.wait()
    except Exception as exc:
        logger.warning(f'EasyTier 会话失败（{type(exc).__name__}）')
        if not answer_sent:
            try:
                await server.provider.request('POST', path, {'answer': f'{version}:unavailable'})
            except Exception:
                pass
    finally:
        await runner.cleanup()
        await asyncio.gather(*(asyncio.to_thread(node.stop) for node in nodes.values()))
