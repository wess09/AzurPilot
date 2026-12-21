"""Paired AP emulator sessions. Media never traverses the registry or Quick Tunnel."""
import hmac
import ipaddress
import secrets
import select
import socket
import struct
import threading
import time
from contextlib import ExitStack

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from module.api.protocol import ApiError
from module.logger import logger
from module.runtime import emulator_stream as stream
from module.runtime.remote_cloudflare import RemoteIdentity
from module.runtime.remote_direct import public_addresses
from module.runtime.remote_easytier import config, sign

_lock = threading.Lock()
_active = {}


def media_config(secret, port):
    cfg = config(secret, port)
    cfg['peer'] = [p for p in cfg['peer'] if p['uri'].startswith('tcp://')]
    cfg['flags']['latency_first'] = False
    cfg['acl']['acl_v1']['chains'][0]['rules'][0]['protocol'] = 2
    return cfg


def open_session(runtime, params):
    name = params.instance
    offer = f'play:{params.nonce}:{name}'
    identity = RemoteIdentity(runtime.configs.directory)
    if not identity.path.is_file():
        raise ApiError('AUTH_REQUIRED', '请先配对远程设备')
    key = next((bytes.fromhex(c['hash']) for c in identity.load()['clients']
                if hmac.compare_digest(sign(bytes.fromhex(c['hash']), offer), params.proof)), None)
    if key is None:
        raise ApiError('AUTH_REQUIRED', '请重新配对远程设备')
    runtime.configs.path(name)
    try:
        prefix, serial, native = stream.target(runtime.configs.read(name)[0])
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError('DEVICE_OFFLINE', '无法定位模拟器，请检查实例的 ADB 地址') from exc
    challenge = secrets.token_hex(16)
    root = bytes.fromhex(sign(key, f'{offer}:{challenge}'))
    session = Session(name, prefix, serial, root, native)
    session.authorized = lambda: any(c['hash'] == key.hex() for c in identity.load()['clients'])
    with _lock:
        if name in _active or any(s.serial == serial for s in _active.values()):
            raise ApiError('BUSY', '模拟器已被接管，请稍后重试')
        _active[name] = session
    try:
        addresses = session.bind()
        payload = f'{challenge}:{session.port}:{",".join(addresses)}'
        threading.Thread(target=session.run, daemon=True, name='AP remote play').start()
        return {'payload': payload, 'proof': sign(root, payload)}
    except Exception as exc:
        session.close()
        raise ApiError('STREAM_FAILED', '无法启动远控通道，请检查 EasyTier 依赖') from exc


class Session:
    def __init__(self, name, prefix, serial, root, native=None):
        self.authorized = None
        self.native = native
        self.name, self.prefix, self.serial = name, prefix, serial
        self.resources = ExitStack()
        self.secret = sign(root, 'overlay')
        self.rx = AESGCM(bytes.fromhex(sign(root, 'input')))
        self.tx = AESGCM(bytes.fromhex(sign(root, 'video')))
        self.counter = self.ack = self.latest = 0
        self.send_lock = threading.Lock()
        self.route = None
        self.v6_until = 0
        self.level = 1
        self.direct = False
        self.refresh = threading.Event()
        self.stop = threading.Event()
        self.changed = time.monotonic()
        self.last_refresh = 0

    def bind(self):
        from easytier_pyo3 import Node
        local = self.resources.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        local.bind(('127.0.0.1', 0))
        self.port = local.getsockname()[1]
        self.sockets = [local]
        addresses = public_addresses()['ipv6']
        if addresses:
            try:
                v6 = self.resources.enter_context(socket.socket(socket.AF_INET6, socket.SOCK_DGRAM))
                v6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                v6.bind(('::', self.port))
                self.sockets.append(v6)
            except OSError:
                addresses = []
        cfg = media_config(self.secret, self.port)
        self.network = cfg['network_identity']['network_name']
        self.node = Node(cfg)
        self.resources.callback(self.node.stop)
        self.node.start()
        return addresses

    def close(self):
        self.stop.set()
        try:
            self.resources.close()
        finally:
            with _lock:
                if _active.get(self.name) is self:
                    del _active[self.name]

    def send(self, data, route=None):
        sock, addr = route or self.route
        with self.send_lock:
            self.counter += 1
            nonce = self.counter.to_bytes(12, 'big')
            sock.sendto(nonce + self.tx.encrypt(nonce, data, None), addr)

    def input(self, packet, route, now):
        nonce = packet[:12]
        if not 29 <= len(packet) <= 128:
            return False
        try:
            data = self.rx.decrypt(nonce, packet[12:], None)
        except InvalidTag:
            return False
        seq = int.from_bytes(nonce, 'big')
        if seq <= self.latest or len(data) < 8:
            return False
        event, key, loss, count, flags = struct.unpack_from('>IBBBB', data)
        if count > 10 or len(data) != 8 + count * 5:
            return False
        self.latest = seq
        if flags & 2:
            self.stop.set()
            return True
        if route[0].family == socket.AF_INET6:
            if not ipaddress.ip_address(route[1][0]).is_global:
                return False
            self.v6_until = now + 1
        elif now < self.v6_until:
            return False
        if self.route != route:
            self.route = route
            self.refresh.set()
        if event == self.ack + 1:
            points = {p: (x, y) for p, x, y in struct.iter_unpack('>BHH', data[8:])}
            self.control.apply(points, key)
            self.ack = event
        if flags & 1 and now - self.last_refresh >= .3:
            self.refresh.set()
            self.last_refresh = now
        if loss >= 5 and now - self.changed >= .5:
            self.level = max(0, self.level - 1)
            self.changed = now
        elif loss < 2 and now - self.changed > 4:
            self.level = min(3 if self.direct else 2, self.level + 1)
            self.changed = now
        self.send(struct.pack('>cIB', b'A', self.ack, 6 if now < self.v6_until else 4 if self.direct else 0))
        return True

    def publish(self, frames):
        encoder = stream.Encoder()
        frame_id = 0
        next_send = 0
        try:
            for frame in frames:
                if self.stop.is_set():
                    break
                if not self.route:
                    continue
                self.control.size = frame.width, frame.height
                refresh = self.refresh.is_set()
                self.refresh.clear()
                for w, h, key, data in encoder.encode(frame, self.level, refresh):
                    frame_id += 1
                    chunks = (len(data) + 1099) // 1100
                    for i in range(chunks):
                        if self.stop.is_set():
                            return
                        fragment = struct.pack('>cIHHHH?', b'V', frame_id, i, chunks, w, h, key)
                        fragment += data[1100*i:1100*(i+1)]
                        if not self.direct:
                            now = time.monotonic()
                            if next_send > now + .012:
                                time.sleep(next_send - now)
                            next_send = max(now, next_send) + (len(fragment) + 120) / 625000
                        self.send(fragment)
        except Exception as exc:
            if not self.stop.is_set():
                logger.warning(f'远控视频中断 ({type(exc).__name__})')
        finally:
            self.stop.set()

    def run(self):
        try:
            with ExitStack() as stack:
                video = None
                self.control = None
                if self.native:
                    try:
                        self.control = stream.NativeControls(self.native)
                    except (AttributeError, OSError, RuntimeError, ImportError) as exc:
                        logger.info(f'ModAVD 原生接口不可用，使用 scrcpy ({type(exc).__name__})')
                if self.control:
                    stack.callback(self.control.source.close)
                    frames = self.control.frames(self)
                    logger.info('远控已启用 ModAVD 共享内存和原生触控')
                else:
                    video, ctrl, size = stack.enter_context(stream.capture(self.prefix, self.serial))
                    self.control = stream.Controls(ctrl, size)
                    frames = stream.frames(video)
                    logger.info('远控已启用 scrcpy')
                worker = threading.Thread(target=self.publish, args=(frames,), daemon=True)
                worker.start()
                last = check = verify = time.monotonic()
                try:
                    while not self.stop.is_set():
                        now = time.monotonic()
                        if now - last > (3 if self.route else 20):
                            break
                        if now - last > .6 and self.control.points:
                            self.control.apply({})
                        if now >= verify and self.authorized:
                            verify = now + 5
                            if not self.authorized():
                                break
                        if now >= check:
                            check = now + .5
                            direct = now < self.v6_until or any(
                                c.get('network_name') == self.network for p in self.node.peers() for c in p['conns'])
                            if direct != self.direct:
                                logger.info('远控切换至 P2P' if direct else '远控切换至中转')
                                self.direct = direct
                                self.level = min(self.level, 3 if direct else 2)
                        for sock in select.select(self.sockets, [], [], .05)[0]:
                            try:
                                packet, addr = sock.recvfrom(2048)
                                if self.input(packet, (sock, addr), time.monotonic()):
                                    last = time.monotonic()
                            except ConnectionResetError:
                                continue
                finally:
                    self.stop.set()
                    try:
                        self.control.apply({})
                    finally:
                        if video:
                            try:
                                video.shutdown(socket.SHUT_RDWR)
                            except OSError:
                                pass
                        worker.join()
        except Exception as exc:
            logger.warning(f'模拟器远控结束 ({type(exc).__name__})')
        finally:
            self.close()
