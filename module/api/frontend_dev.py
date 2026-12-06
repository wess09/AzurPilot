"""开发模式下同源代理 Vite 页面、资源与 HMR WebSocket。"""
import asyncio

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.websockets import WebSocket, WebSocketDisconnect, WebSocketState


class FrontendDevProxy:
    """仅挂载在开发模式的前端兜底路由，业务接口仍由后端处理。"""

    HOP_HEADERS = {'connection', 'keep-alive', 'proxy-authenticate',
                   'proxy-authorization', 'te', 'trailer', 'transfer-encoding', 'upgrade'}

    async def __call__(self, scope, receive, send):
        path = scope.get('raw_path', scope['path'].encode()).decode('ascii')
        query = scope.get('query_string', b'').decode('ascii')
        target = f'http://127.0.0.1:5173{path}' + (f'?{query}' if query else '')
        if scope['type'] == 'websocket':
            await self.websocket(WebSocket(scope, receive, send), target)
            return
        request = Request(scope, receive)
        headers = {key: value for key, value in request.headers.items()
                   if key.lower() not in self.HOP_HEADERS | {'host'}}
        try:
            async with ClientSession(auto_decompress=False, timeout=ClientTimeout(total=60)) as client:
                async with client.request(request.method, target, headers=headers,
                                          data=await request.body(), allow_redirects=False) as upstream:
                    response = Response(await upstream.read(), status_code=upstream.status,
                                        headers={key: value for key, value in upstream.headers.items()
                                                 if key.lower() not in self.HOP_HEADERS})
        except (ClientError, TimeoutError):
            response = PlainTextResponse('Vite 开发服务不可用，请检查启动器中的 npm 输出。', status_code=502)
        await response(scope, receive, send)

    async def websocket(self, downstream, target):
        """双向转发 HMR 消息，任一端断开时关闭另一端并回收转发任务。"""
        try:
            async with ClientSession() as client:
                async with client.ws_connect(target, protocols=downstream.scope.get('subprotocols', []),
                                             origin=downstream.headers.get('origin')) as upstream:
                    await downstream.accept(subprotocol=upstream.protocol)

                    async def to_vite():
                        while True:
                            message = await downstream.receive()
                            if message['type'] == 'websocket.disconnect':
                                return
                            if 'text' in message:
                                await upstream.send_str(message['text'])
                            else:
                                await upstream.send_bytes(message['bytes'])

                    async def to_browser():
                        async for message in upstream:
                            if message.type == WSMsgType.TEXT:
                                await downstream.send_text(message.data)
                            elif message.type == WSMsgType.BINARY:
                                await downstream.send_bytes(message.data)

                    tasks = [asyncio.create_task(to_vite()), asyncio.create_task(to_browser())]
                    try:
                        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                        for task in done:
                            task.result()
                    finally:
                        for task in tasks:
                            task.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)
        except (ClientError, WebSocketDisconnect):
            pass
        finally:
            if downstream.client_state != WebSocketState.DISCONNECTED:
                await downstream.close()
