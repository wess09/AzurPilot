"""单连接会话、认证、事件订阅及慢客户端背压。"""
import asyncio
import contextlib
import json
import secrets
import sys
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from urllib.parse import urlsplit

import anyio
from pydantic import ValidationError
from starlette.websockets import WebSocket, WebSocketDisconnect

from module.api.protocol import ApiError, AuthParams, LauncherTicketParams, Request, SubscribeParams, failure, response
from module.api.ws_transport import DATA_TOPICS, FRAME_BYTES, REQUEST_BYTES, RESPONSE_BYTES, frames, receive
from module.logger import logger
from module.runtime.password_utils import REMOTE_ACCESS_HEADER, is_local_client
from module.runtime.launcher import is_local_request

# 重主题仍按各自节奏采样；日志由 worker 队列逐条到达事件直接唤醒。
TOPIC_INTERVAL = {'overview': 1, 'instances': 2, 'launcher': 1, 'plugins': 2}
TICK = min(TOPIC_INTERVAL.values())


class Gateway:
    """WebSocket 接入网关。

    负责全站 WebSocket 连接限流、跨域校验、密码认证速率限制及会话生命周期管理。

    Attributes:
        router: API 路由分发器。
        password: 访问密码字符串。
        connections: 当前活跃连接计数。
        workers: 限制并发执行业务任务的工作协程信号量。
        failures: 记录客户端 IP 失败认证次数及锁定时长的有序字典。
    """

    def __init__(self, router, password):
        """初始化接入网关。

        Args:
            router: API 路由分发器。
            password: 访问密码。
        """
        self.router = router
        self.password = str(password or '')
        if self.router is not None:
            self.router.access_password = self.password
        self.connections = 0
        self.data_connections = 0
        # DNS / Git calls can outlive their client. Keep them out of both the shared
        # semaphore and asyncio's default executor, even after a socket disconnects.
        self.probe_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='update-probe')
        self.probe_future = None
        self.instances_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='instances')
        self.workers = asyncio.Semaphore(8)
        self.data_workers = asyncio.Semaphore(4)
        self.failures = OrderedDict()

    async def endpoint(self, ws: WebSocket):
        """WebSocket 连接端点入口。

        处理跨域预检、并发连接数限制及会话运行。

        Args:
            ws: Starlette WebSocket 连接对象。
        """
        origin = ws.headers.get('origin')
        # WebSocket 不受浏览器 CORS 保护，必须在升级前验证来源。
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme not in ('http', 'https') or parsed.netloc != ws.headers.get('host'):
                await ws.close(code=1008)
                return
        channel = ws.query_params.get('channel')
        if channel not in (None, 'control', 'data'):
            await ws.close(code=1008)
            return
        is_data = channel == 'data'
        if self.connections >= 32 or is_data and self.data_connections >= 16:
            await ws.close(code=1013)
            return
        self.connections += 1
        self.data_connections += is_data
        try:
            await Session(self, ws, self.is_local(ws), channel).run()
        finally:
            self.connections -= 1
            self.data_connections -= is_data

    @staticmethod
    def is_local(ws: WebSocket) -> bool:
        """判定客户端是否为本机直连。

        启动器内嵌窗口与本机浏览器免密访问，其余远程客户端仍需密码。

        Args:
            ws: Starlette WebSocket 连接对象。

        Returns:
            bool: 属于本机直连返回 True，否则返回 False。
        """
        client = ws.client.host if ws.client else ''
        return is_local_client(
            client,
            ws.headers.get('host'),
            ws.headers.get('origin'),
            ws.headers.get(REMOTE_ACCESS_HEADER),
        )

    def authenticate(self, peer: str, password: str):
        """校验客户端密码并执行防爆破速率限制。

        Args:
            peer: 客户端主机或 IP 地址。
            password: 提交的访问密码。

        Raises:
            ApiError: 尝试过于频繁被限流 (RATE_LIMITED) 或密码不正确 (UNAUTHORIZED)。
        """
        now = time.monotonic()
        count, until = self.failures.get(peer, (0, 0))
        if until > now:
            raise ApiError('RATE_LIMITED', '登录尝试过于频繁，请稍后重试')
        from module.runtime.remote_cloudflare import RemoteIdentity
        directory = getattr(getattr(self.router, 'configs', None), 'directory', None)
        paired = RemoteIdentity(directory).accepts(password) if isinstance(directory, Path) else False
        if not paired and not secrets.compare_digest(password.encode(), self.password.encode()):
            count += 1
            self.failures[peer] = (count, now + min(60, count * 2))
            if len(self.failures) > 1024:
                self.failures.popitem(last=False)
            raise ApiError('UNAUTHORIZED', '访问密码不正确')
        self.failures.pop(peer, None)
        return paired

    def paired_authorized(self, token: str) -> bool:
        """在后续请求与心跳时重新检查配对，阻止已撤销会话继续操作。"""
        from module.runtime.remote_cloudflare import RemoteIdentity
        directory = getattr(getattr(self.router, 'configs', None), 'directory', None)
        return RemoteIdentity(directory).accepts(token) if isinstance(directory, Path) else False


class Session:
    """单个 WebSocket 连接会话。

    管理连接的双向数据收发、请求处理、事件发布订阅与背压控制。

    Attributes:
        gateway: 所属的网关实例。
        ws: 底层 WebSocket 连接对象。
        authorized: 当前连接是否已通过认证或处于免密模式。
        queue: 发送消息缓冲队列。
        subscription: 当前客户端的事件订阅参数。
        sequence: 推送事件单调自增序号。
        cache: 各主题最后一次推送数据的指纹缓存。
        responses: 已处理请求 ID 缓存（防止重复执行）。
        log_cursor: 日志游标序号。
        logs_initialized: 日志订阅是否已完成初次加载。
        window: 速率统计时间窗口起点。
        requests: 窗口内请求计数。
        topic_seen: 各主题最后采样时间戳。
        logs_changed: 日志更新通知事件。
        preview_changed: 预览帧更新通知事件。
        preview_pending: 待发送的最新的预览帧数据。
    """

    def __init__(self, gateway: Gateway, ws: WebSocket, local: bool = False, channel=None):
        """初始化 WebSocket 会话。

        Args:
            gateway: 网关实例。
            ws: Starlette WebSocket 连接对象。
            local: 是否为本机免密直连。
        """
        self.gateway, self.ws = gateway, ws
        self.channel = channel
        self.authorized = local or not bool(gateway.password)
        self.paired_token = ''
        self.queue = asyncio.Queue(maxsize=32)
        self.subscription = SubscribeParams(topics=[])
        self.sequence = 0
        self.cache = {}
        self.responses = OrderedDict()
        self.background_reads = {}
        self.log_cursor = 0
        self.logs_initialized = False
        self.window = time.monotonic()
        self.requests = 0
        self.topic_seen = {}
        self.logs_changed = asyncio.Event()
        self.preview_changed = asyncio.Event()
        self.preview_pending = None
        self.stock_changed = asyncio.Event()
        self.stock_update = {}
        self.notification_changed = asyncio.Event()
        self.notification_pending: list[dict] = []

    @property
    def workers(self):
        return self.gateway.data_workers if self.channel == 'data' else self.gateway.workers

    async def enqueue(self, message: dict):
        """将消息放入发送队列，遇到慢客户端时主动断开连接以实现背压保护。

        Args:
            message: 待发送的消息字典。

        Raises:
            WebSocketDisconnect: 发送队列已满触发慢客户端断开。
        """
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            await self.ws.close(code=1013, reason='客户端读取过慢，请重新连接')
            raise WebSocketDisconnect(1013)

    async def event(self, topic: str, data: dict):
        """构造并入队事件通知消息。

        Args:
            topic: 消息主题。
            data: 事件载荷数据。
        """
        message = {'v': 1, 'type': 'event', 'topic': topic, 'data': data}
        if topic == 'preview':
            if self.preview_pending is None:
                await self.enqueue({'previewSlot': True})
            self.preview_pending = message
        else:
            await self.enqueue(message)

    async def writer(self):
        """消息发送循环任务，持续从队列读取并向客户端发送 JSON 数据。"""
        while True:
            # 空闲连接不应一直持有上一份报表、编码后的完整字节和最后一个分片。
            message = payload = part = None
            message = await self.queue.get()
            if message.get('previewSlot'):
                message, self.preview_pending = self.preview_pending, None
                if (not message or 'preview' not in self.subscription.topics
                        or message['data']['instance'] != self.subscription.instance):
                    continue
            if message.get('type') == 'event':
                self.sequence += 1
                message['seq'] = self.sequence
            if self.channel is None:
                await asyncio.wait_for(self.ws.send_json(message), timeout=10)
                continue
            payload = await asyncio.to_thread(self.encode, message)
            if len(payload) > RESPONSE_BYTES:
                if message['type'] != 'response':
                    await self.ws.close(code=1009)
                    raise WebSocketDisconnect(1009)
                payload = self.encode(failure(message['id'], ApiError(
                    'MESSAGE_TOO_LARGE', '响应超过 64 MiB 限制，请缩小查询范围')))
            async with asyncio.timeout(10):
                if len(payload) <= FRAME_BYTES:
                    await self.ws.send_text(payload.decode())
                else:
                    for part in frames(payload):
                        await self.ws.send_bytes(part)
                        await asyncio.sleep(0)

    @staticmethod
    def encode(message):
        return json.dumps(message, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()

    async def run(self):
        """启动会话主生命周期，协调读写协程与数据生产者的并发运行。"""
        await self.ws.accept()
        writer = asyncio.create_task(self.writer())
        reader = asyncio.create_task(self.reader())
        tasks = [writer, reader]
        if self.channel != 'data':
            tasks.extend(asyncio.create_task(producer()) for producer in (
                self.producer, self.stock_producer, self.notification_producer))
        if self.channel != 'control':
            tasks.extend(asyncio.create_task(producer()) for producer in (self.log_producer, self.preview_producer))
        session = {'authRequired': not self.authorized, 'protocolVersion': 1}
        if self.channel is not None:
            session['channel'] = self.channel
        await self.event('session', session)
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (WebSocketDisconnect, TimeoutError, RuntimeError, asyncio.CancelledError):
            pass
        finally:
            # ASGI 服务器可能在客户端退出时取消整个会话作用域。
            # 屏蔽外层取消，确保收发任务实际结束后再归还连接槽位。
            with anyio.CancelScope(shield=True):
                tasks.extend(task for _, task in self.background_reads.values())
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                with contextlib.suppress(RuntimeError):
                    await self.ws.close()

    async def dispatch_worker(self, request):
        method = request.method
        local = is_local_request(self.ws)
        worker = None

        def dispatch():
            nonlocal worker
            worker = threading.get_ident()
            try:
                return self.gateway.router.dispatch(method, request.params, local=local)
            finally:
                worker = None

        def report_wait():
            # Log code locations only. Never log arguments, URLs, tokens or frame locals.
            frame = sys._current_frames().get(worker) if worker is not None else None
            locations = []
            while frame and len(locations) < 12:
                locations.append(f'{Path(frame.f_code.co_filename).name}:{frame.f_lineno}:{frame.f_code.co_name}')
                frame = frame.f_back
            logger.warning(f'API {method} 等待超过 10 秒: {" <- ".join(locations) or "等待执行槽位"}')

        timer = None
        if method in ('announcement.get', 'updater.status', 'updater.apply', 'instances.list', 'overview.get',
                      'logs.get', 'scheduler.start', 'scheduler.stop'):
            timer = asyncio.get_running_loop().call_later(10, report_wait)
        try:
            if method == 'updater.status':
                previous = self.gateway.probe_future
                if previous is not None and not previous.done():
                    raise ApiError('UPDATE_BUSY', '正在查询更新状态')
                job = self.gateway.probe_executor.submit(copy_context().run, dispatch)
                self.gateway.probe_future = job
                return await asyncio.wrap_future(job)
            if method == 'instances.list':
                return await asyncio.get_running_loop().run_in_executor(
                    self.gateway.instances_executor, copy_context().run, dispatch)
            if method == 'announcement.get':
                return await asyncio.to_thread(dispatch)
            async with self.workers:
                return await asyncio.to_thread(dispatch)
        finally:
            if timer:
                timer.cancel()

    async def background_reply(self, request):
        """Keep the reader available while optional WAN requests run."""
        try:
            result = await self.dispatch_worker(request)
            reply = response(request.id, result)
        except ValidationError:
            reply = failure(request.id, ApiError('INVALID_PARAMS', '请求格式或参数不正确'))
        except ApiError as exc:
            reply = failure(request.id, exc)
        except Exception:
            logger.exception(f'{request.method} 查询失败')
            reply = failure(request.id, ApiError('INTERNAL_ERROR', '查询失败'))
        self.background_reads.pop(request.method, None)
        self.remember_request(request.id)
        await self.enqueue(reply)

    def remember_request(self, request_id):
        self.responses[request_id] = True
        if len(self.responses) > 128:
            self.responses.popitem(last=False)

    async def reader(self):
        """消息读取与分发协程，持续解析客户端请求并入队响应。"""
        while True:
            # 等下一条消息前释放上传内容和响应；排队中的消息由发送队列持有。
            raw = decoded = request = params = result = reply = None
            raw = await asyncio.wait_for(receive(self.ws, self.channel is not None),
                                         timeout=60 if self.authorized else 30)
            request_id = None
            try:
                size = len(raw)
                if size > REQUEST_BYTES:
                    raise ApiError('INVALID_REQUEST', '请求超过 8 MiB 限制')
                now = time.monotonic()
                if now - self.window > 1:
                    self.window, self.requests = now, 0
                self.requests += 1
                if size > FRAME_BYTES:
                    decoded = await asyncio.to_thread(json.loads, raw)
                else:
                    decoded = json.loads(raw)
                if isinstance(decoded, dict) and isinstance(decoded.get('id'), str):
                    request_id = decoded['id'][:100]
                request = Request.model_validate(decoded)
                if size > 1024 * 1024 and request.method not in ('mind.import', 'mind.recognize'):
                    raise ApiError('INVALID_REQUEST', '请求超过 1 MiB 限制')
                if request.method in ('stock.register', 'stock.status'):
                    self.requests -= 1
                if self.requests > 30 and request.method not in ('stock.register', 'stock.status'):
                    raise ApiError('RATE_LIMITED', '请求过于频繁')
                request_id = request.id
                if request.method == 'accounts.manage' and not self.gateway.is_local(self.ws) and self.ws.url.scheme != 'wss':
                    raise ApiError('TLS_REQUIRED', '远程账号操作必须通过 HTTPS/WSS 连接')
                if request_id in self.responses or any(request_id == rid for rid, _ in self.background_reads.values()):
                    raise ApiError('DUPLICATE_REQUEST', '请求 ID 已使用，请检查状态后使用新 ID')
                if request.method == 'auth.launcher':
                    if self.channel == 'data':
                        raise ApiError('WRONG_CHANNEL', '启动器票据请在操作通道使用')
                    params = LauncherTicketParams.model_validate(request.params)
                    if not is_local_request(self.ws) or not self.gateway.router.launcher.trust.consume(params.ticket):
                        raise ApiError('UNAUTHORIZED', '启动器登录票据无效或已使用')
                    self.authorized = True
                    result = {'authenticated': True}
                elif request.method == 'auth.login':
                    params = AuthParams.model_validate(request.params)
                    peer = self.ws.client.host if self.ws.client else 'unknown'
                    paired = self.gateway.authenticate(peer, params.password)
                    self.paired_token = params.password if paired else ''
                    self.authorized = True
                    result = {'authenticated': True}
                elif self.paired_token and not self.gateway.paired_authorized(self.paired_token):
                    self.authorized = False
                    self.paired_token = ''
                    raise ApiError('UNAUTHORIZED', '配对已撤销，请重新配对')
                elif not self.authorized:
                    raise ApiError('UNAUTHORIZED', '请先登录')
                elif request.method == 'events.subscribe':
                    subscription = SubscribeParams.model_validate(request.params)
                    if self.channel is not None and any(
                        (topic in DATA_TOPICS) != (self.channel == 'data') for topic in subscription.topics
                    ):
                        raise ApiError('WRONG_CHANNEL', '请在对应的 WebSocket 通道订阅')
                    if 'launcher' in subscription.topics and not is_local_request(self.ws):
                        raise ApiError('LOCAL_ONLY', '启动器状态只允许本机读取')
                    if any(topic not in ('instances', 'notifications', 'launcher', 'plugins') for topic in subscription.topics):
                        self.gateway.router.configs.path(subscription.instance)
                    self.subscription = subscription
                    self.cache.clear()
                    self.log_cursor = 0
                    self.logs_initialized = False
                    self.topic_seen.clear()
                    self.logs_changed.set()
                    self.preview_changed.set()
                    self.stock_changed.set()
                    result = {'topics': subscription.topics, 'instance': subscription.instance}
                else:
                    if request.method == 'system.ping':
                        result = self.gateway.router.dispatch(
                            request.method, request.params, local=is_local_request(self.ws)
                        )
                    else:
                        if self.channel is not None:
                            method = self.gateway.router.methods.get(request.method)
                            if self.channel == 'data':
                                wrong_channel = method is None or method.mutates or not method.data_channel
                            else:
                                wrong_channel = method is not None and method.data_channel
                            if wrong_channel:
                                raise ApiError('WRONG_CHANNEL', '请在对应的 WebSocket 通道调用此方法')
                        if request.method in ('updater.status', 'announcement.get'):
                            if request.method in self.background_reads:
                                if request.method == 'updater.status':
                                    raise ApiError('UPDATE_BUSY', '正在查询更新状态')
                                raise ApiError('ANNOUNCEMENT_BUSY', '正在查询公告')
                            self.background_reads[request.method] = (
                                request_id, asyncio.create_task(self.background_reply(request)))
                            continue
                        result = await self.dispatch_worker(request)
                reply = response(request_id, result)
            except ValidationError as exc:
                # 错误详情不包含输入，避免密码或私有配置被回显。
                reply = failure(request_id, ApiError('INVALID_PARAMS', '请求格式或参数不正确',
                                [{'path': list(e['loc']), 'type': e['type']} for e in exc.errors()]))
            except ApiError as exc:
                reply = failure(request_id, exc)
            except (ValueError, PermissionError) as exc:
                reply = failure(request_id, ApiError('INVALID_PARAMS', str(exc)))
            except Exception:
                if isinstance(decoded, dict) and decoded.get('method') == 'accounts.manage':
                    logger.error('账号 API 执行失败，敏感上下文已隐藏')
                else:
                    logger.exception('WebSocket API 执行失败')
                reply = failure(request_id, ApiError('INTERNAL_ERROR', '服务暂时无法完成请求，请检查服务日志'))
            if request_id:
                self.remember_request(request_id)
            await self.enqueue(reply)

    async def producer(self):
        """定期采样订阅的主题（实例列表、总览与统计）并推送差异。"""
        while True:
            await asyncio.sleep(TICK)
            if not self.authorized:
                continue
            subscription = self.subscription
            runtime = self.gateway.router.runtime
            for topic in subscription.topics:
                try:
                    if topic in ('logs', 'preview', 'stock', 'notifications'):
                        continue
                    if (now := time.monotonic()) - self.topic_seen.get(topic, 0) < TOPIC_INTERVAL.get(topic, 2):
                        continue
                    self.topic_seen[topic] = now
                    if topic == 'instances':
                        action = runtime.instances
                    elif topic == 'launcher':
                        action = self.gateway.router.launcher.status
                    elif topic == 'plugins':
                        action = self.gateway.router.plugins.list
                    elif topic == 'overview':
                        action = lambda: runtime.overview(subscription.instance)
                    async with self.workers:
                        data = await asyncio.to_thread(action)
                    # 用户切换实例期间完成的旧结果不允许覆盖新工作区。
                    if subscription is not self.subscription:
                        break
                    fingerprint = json.dumps(data, sort_keys=True, default=str)
                    if self.cache.get(topic) != fingerprint:
                        self.cache[topic] = fingerprint
                        await self.event(topic, data)
                except ApiError as exc:
                    fingerprint = f'{exc.code}:{exc.message}'
                    if subscription is self.subscription and self.cache.get(topic) != fingerprint:
                        self.cache[topic] = fingerprint
                        await self.event('subscription.error', {'topic': topic, 'instance': subscription.instance,
                                                               'code': exc.code, 'message': exc.message})
                except (WebSocketDisconnect, asyncio.CancelledError):
                    raise
                except Exception:
                    logger.exception('订阅数据读取失败')
                    if self.cache.get(topic) != 'INTERNAL_ERROR':
                        self.cache[topic] = 'INTERNAL_ERROR'
                        await self.event('subscription.error', {'topic': topic, 'instance': subscription.instance,
                                                               'code': 'INTERNAL_ERROR', 'message': '订阅暂时不可用，请检查服务日志'})
            if subscription.instance and (time.monotonic() - self.topic_seen.get('statistics', 0)) >= 1:
                self.topic_seen['statistics'] = time.monotonic()
                try:
                    from module.api.statistics_service import get_statistics_fingerprint
                    stats_fp = await asyncio.to_thread(get_statistics_fingerprint, subscription.instance, self.gateway.router.configs.directory)
                    if subscription is self.subscription:
                        old_fp = self.cache.get('statistics')
                        if old_fp is not None and old_fp != stats_fp:
                            self.cache['statistics'] = stats_fp
                            await self.event('statistics', {'instance': subscription.instance, 'updatedAt': time.time()})
                        elif old_fp is None:
                            self.cache['statistics'] = stats_fp
                except (WebSocketDisconnect, asyncio.CancelledError):
                    raise
                except Exception:
                    pass

    async def stock_producer(self):
        """交易所提交事件直接唤醒 WebSocket，不占用请求处理线程。"""
        loop = asyncio.get_running_loop()
        unsubscribe = None

        def changed(data):
            if data.get('instance') not in (None, self.subscription.instance):
                return
            if not loop.is_closed():
                def wake():
                    self.stock_update.update(data)
                    self.stock_changed.set()
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(wake)

        try:
            while True:
                await self.stock_changed.wait()
                self.stock_changed.clear()
                subscription = self.subscription
                if not self.authorized or 'stock' not in subscription.topics:
                    if unsubscribe:
                        unsubscribe()
                        unsubscribe = None
                    self.stock_update = {}
                    continue
                if unsubscribe is None:
                    service = await asyncio.to_thread(lambda: self.gateway.router.stock_exchange)
                    unsubscribe = service.subscribe(changed)
                update, self.stock_update = self.stock_update, {}
                if subscription is self.subscription:
                    await self.event('stock', {**update, 'instance': subscription.instance})
        finally:
            if unsubscribe:
                unsubscribe()

    async def log_producer(self):
        """日志生产者协程。

        日志到达后立即读取增量；初始化或重置成批发送，实时新增逐条发送。
        """
        from module.runtime.log_hub import hub
        loop = asyncio.get_running_loop()

        def changed(instance):
            if instance == self.subscription.instance and not loop.is_closed():
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(self.logs_changed.set)

        hub.subscribe(changed)
        try:
            while True:
                await self.logs_changed.wait()
                self.logs_changed.clear()
                subscription = self.subscription
                if not self.authorized or 'logs' not in subscription.topics:
                    continue
                initial = not self.logs_initialized
                try:
                    async with self.workers:
                        data = await asyncio.to_thread(
                            self.gateway.router.runtime.logs, subscription.instance, self.log_cursor
                        )
                    if subscription is not self.subscription:
                        continue
                    entries = data['entries']
                    if not entries and not data['reset']:
                        self.log_cursor = data['cursor']
                        self.logs_initialized = True
                        continue
                    if initial or data['reset']:
                        self.log_cursor = data['cursor']
                        self.logs_initialized = True
                        await self.event('logs', data)
                        continue
                    for entry in entries:
                        self.log_cursor = entry['id']
                        await self.event('logs', {
                            'instance': data['instance'], 'cursor': entry['id'],
                            'reset': False, 'entries': [entry],
                        })
                    self.log_cursor = data['cursor']
                    self.logs_initialized = True
                except ApiError as exc:
                    if subscription is self.subscription:
                        await self.event('subscription.error', {
                            'topic': 'logs', 'instance': subscription.instance,
                            'code': exc.code, 'message': exc.message,
                        })
                except (WebSocketDisconnect, asyncio.CancelledError):
                    raise
                except Exception:
                    logger.exception('日志订阅读取失败')
                    if subscription is self.subscription:
                        await self.event('subscription.error', {
                            'topic': 'logs', 'instance': subscription.instance,
                            'code': 'INTERNAL_ERROR', 'message': '日志订阅暂时不可用，请检查服务日志',
                        })
        finally:
            hub.unsubscribe(changed)

    async def preview_producer(self):
        """预览帧生产者协程。

        收到新帧即推送；慢浏览器合并为最新帧，不产生多余的截图请求。
        """
        from module.runtime.preview import hub
        loop = asyncio.get_running_loop()

        def changed(instance):
            subscription = self.subscription
            if (self.authorized and 'preview' in subscription.topics
                    and instance == subscription.instance and not loop.is_closed()):
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(self.preview_changed.set)

        hub.subscribe(changed)
        try:
            while True:
                await self.preview_changed.wait()
                self.preview_changed.clear()
                subscription = self.subscription
                if not self.authorized or 'preview' not in subscription.topics:
                    continue
                await self.event('preview', hub.get(subscription.instance))
        finally:
            hub.unsubscribe(changed)

    async def notification_producer(self):
        """任务通知生产者协程。

        通知是一次性消息，跨实例推送、不按当前工作区过滤；未订阅时不缓存，
        错过即错过，符合「送达正在看 WebUI 的用户」的定位。
        """
        from module.runtime.notify_hub import hub
        loop = asyncio.get_running_loop()

        def changed(notification):
            if not loop.is_closed():
                def wake():
                    self.notification_pending.append(notification)
                    self.notification_changed.set()
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(wake)

        hub.subscribe(changed)
        try:
            while True:
                await self.notification_changed.wait()
                self.notification_changed.clear()
                pending, self.notification_pending = self.notification_pending, []
                if not self.authorized or 'notifications' not in self.subscription.topics:
                    continue
                for notification in pending:
                    await self.event('notifications', notification)
        finally:
            hub.unsubscribe(changed)
