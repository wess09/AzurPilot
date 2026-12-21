"""Starlette 应用工厂模块。

构建包含静态 React 前端页面托管、同源 WebSocket 接口、MCP 挂载与 Android 控制路由的 Starlette 应用。
"""

import argparse
import asyncio
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Match, Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles

from module.api import launcher_api, notify_api
from module.api.background_service import LIBRARY_DIR, gallery_add_bytes, proxy_fetch
from module.api.config_service import ConfigService, ROOT
from module.api.plugin_service import MAX_PACKAGE_SIZE
from module.api.router import Router
from module.api.runtime_service import RuntimeService
from module.api.socket import Gateway
from module.api.static import FrontendAssetFiles, FrontendFiles, ItemTemplateFiles
from module.logger import logger
from module.runtime import mcp_auth
from module.runtime.password_utils import ensure_password_for_host, is_demo_mode
from module.runtime.setting import State


class _LazyMcpMount:
    """首次访问 /mcp 才装载 SDK，普通 WebUI 保持轻量。"""

    def __init__(self, configs, runtime, password):
        self._configs = configs
        self._runtime = runtime
        self._app = None
        self._closed = False
        self._lock = threading.Lock()
        # 即使 SDK 尚未加载，也要先配置现有鉴权及日志脱敏。
        mcp_auth.install_access_log_filter()
        mcp_auth.configure(password, public_bind=bool(password))

    def _load(self):
        with self._lock:
            if self._closed:
                return None
            if self._app is None:
                from module.mcp.server_sse import create_app as create_mcp_app
                self._app = create_mcp_app(self._configs, self._runtime, manage_runtime=False)
            return self._app

    async def __call__(self, scope, receive, send):
        app = self._app
        if app is None and not self._closed:
            # 首次导入不能阻塞 WebUI 的事件循环。
            app = await asyncio.to_thread(self._load)
        if app is None:
            await PlainTextResponse('MCP service is shutting down', status_code=503)(scope, receive, send)
            return
        await app(scope, receive, send)

    def _take_for_close(self):
        with self._lock:
            self._closed = True
            app, self._app = self._app, None
            return app

    async def close(self):
        app = await asyncio.to_thread(self._take_for_close)
        if app is not None:
            try:
                close_streamable = getattr(app.state, 'close_streamable', None)
                if close_streamable is not None:
                    await close_streamable()
            finally:
                await app.state.tools.close()


class _McpRootMount(Mount):
    """Match the MCP endpoint with or without a trailing slash."""

    def matches(self, scope):
        if scope.get('type') in {'http', 'websocket'} and scope.get('path') == self.path:
            child_scope = dict(scope)
            child_scope['path'] = '/'
            child_scope['root_path'] = scope.get('root_path', '') + self.path
            return Match.FULL, child_scope
        return super().matches(scope)


def create_app(*, root: Path = ROOT, password=None, manage_runtime=True, mount_mcp=True):
    """创建并配置完整的 WebUI Starlette 应用。

    测试环境下可以关闭真实进程生命周期并使用临时配置目录。

    Args:
        root (Path, optional): 项目根路径。默认为 ROOT。
        password (str, optional): 访问密码。为 None 时从命令行或部署设置读取。默认为 None。
        manage_runtime (bool, optional): 是否管理调度器和 RPC 生命周期。默认为 True。
        mount_mcp (bool, optional): 是否挂载 /mcp 端点。默认为 True。

    Returns:
        Starlette: 已配置好的 ASGI 应用对象。
    """
    configs = ConfigService(root)
    runtime = RuntimeService(configs)
    mcp_app = None
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('-k', '--key')
    parser.add_argument('--run', nargs='+')
    args, _ = parser.parse_known_args()
    if password is None:
        key = args.key or State.deploy_config.Password
        host = State.webui_host or State.deploy_config.WebuiHost
        password = ensure_password_for_host(key, host, demo=is_demo_mode())
        if password and password != key:
            State.deploy_config.Password = password
    gateway = Gateway(Router(configs, runtime), password)
    plugins = gateway.router.plugins

    @asynccontextmanager
    async def lifespan(application):
        """管理应用的启动与关闭生命周期。"""
        try:
            if manage_runtime:
                from module.persistence.database import initialize
                await asyncio.to_thread(initialize, configs.directory)
            if ((root / 'cache' / 'stock-exchange').exists()
                    or (root / 'config' / 'stock-exchange' / 'stocks-v2.json').is_file()):
                gateway.router.stock_exchange.start()
            if manage_runtime:
                from module.api.lifecycle import startup
                from module.runtime.deploy_settings import parse_run_config
                from module.runtime.startup_memory import consume_update_restart, startup_runs
                runs = args.run or parse_run_config(State.deploy_config.Run)
                if not args.run:
                    # 只在决定启动清单这一支消费更新标记。
                    update_restart = consume_update_restart()
                    runs = startup_runs(runs, update_restart=update_restart)
                await asyncio.to_thread(startup, runs)
                if State.deploy_config.DiscordRichPresence:
                    try:
                        from module.runtime.discord_presence import init_discord_rpc
                        init_discord_rpc()
                    except Exception:
                        logger.exception('Discord RPC 启动失败，继续运行 WebUI')
            yield
        finally:
            try:
                # 先禁止 MCP 新操作并等待在途操作结束，再回收共享运行时。
                if mcp_app is not None:
                    await mcp_app.close()
            finally:
                try:
                    try:
                        await gateway.router.launcher.close()
                    finally:
                        await asyncio.to_thread(gateway.router.close)
                finally:
                    if manage_runtime:
                        try:
                            from module.runtime.discord_presence import async_close_discord_rpc
                            await async_close_discord_rpc()
                        except Exception:
                            logger.exception('Discord RPC 清理失败，继续回收共享运行时')
                        finally:
                            from module.api.lifecycle import clearup
                            await asyncio.to_thread(clearup)

    dist = root / 'frontend/dist'

    async def index(request):
        """返回前端入口 index.html，未构建时提示 503。"""
        if (dist / 'index.html').is_file():
            return FileResponse(dist / 'index.html', headers={'Cache-Control': 'no-cache'})
        return PlainTextResponse('前端尚未构建，请在 frontend 目录运行 npm ci 和 npm run build。', status_code=503)

    async def health(request):
        """健康检查接口，返回协议版本及正常状态。"""
        from module.runtime.remote_cloudflare import cloudflare
        result = {'status': 'ok', 'protocolVersion': 1}
        if cloudflare._direct_server is not None:
            result['device_id'] = cloudflare.identity().load()['device_id']
        return JSONResponse(result)

    async def remote_probe(request):
        """在现有 WebUI 端口验证直连候选归属。"""
        from module.runtime.remote_cloudflare import cloudflare
        direct = cloudflare._direct_server
        if direct is None:
            return JSONResponse({'error': '远程访问未启动'}, status_code=503)
        try:
            result = direct.proof(request.query_params.get('challenge', ''))
        except ValueError:
            return JSONResponse({'error': '无效探测挑战'}, status_code=400)
        return JSONResponse(result, headers={'Cache-Control': 'no-store'})

    ROBOTS_TXT_CONTENT = (
        '# AzurPilot WebUI - Private Control Console\n'
        '# Official Website: https://azurpilot.com/\n\n'
        'User-agent: *\n'
        'Disallow: /\n'
    )

    async def robots_txt(request):
        """返回 robots.txt，禁止搜索引擎爬取私有 WebUI 并引导至官网。"""
        return PlainTextResponse(ROBOTS_TXT_CONTENT, media_type='text/plain')

    async def meowfficer_score_report(request):
        """指挥喵评分报告（自包含 HTML），供浏览器直接打开查看。"""
        path = root / 'log' / 'meowfficer_score.html'
        if not path.is_file():
            return PlainTextResponse('评分报告尚未生成，请先运行「指挥喵评分」任务。', status_code=404)
        return FileResponse(path, media_type='text/html', headers={'Cache-Control': 'no-cache'})

    from module.api.android import routes as android_routes

    def background_authorized(request, *, allow_query=False):
        """背景 HTTP 能力令牌只通过已授权的 WebSocket 下发，不复用访问密码。"""
        supplied = request.headers.get('x-azurpilot-background-token', '')
        if not supplied and allow_query:
            supplied = request.query_params.get('token', '')
        return bool(supplied) and secrets.compare_digest(
            supplied.encode('utf-8'), gateway.router.background_token.encode('ascii'))

    async def background_upload(request):
        """接收浏览器上传的本地背景图，存进 cache/background/library（本地图片的唯一落点）。"""
        if not background_authorized(request):
            return JSONResponse({'error': '请先登录'}, status_code=401)
        async with request.form() as form:
            upload = form.get('file')
            if upload is None or not hasattr(upload, 'read'):
                return JSONResponse({'error': '没有收到文件。'}, status_code=400)
            data = await upload.read()
            try:
                filename = getattr(upload, 'filename', '') or ''
                content_type = getattr(upload, 'content_type', '') or ''
                entry = await asyncio.to_thread(gallery_add_bytes, data, filename, content_type, legacy=form.get('legacy') == '1')
            except Exception as error:
                return JSONResponse({'error': str(error)}, status_code=400)
            return JSONResponse({'entry': entry})

    def plugin_authorized(request):
        supplied = request.headers.get('x-azurpilot-plugin-token', '')
        return secrets.compare_digest(supplied.encode('utf-8'), gateway.router.plugin_token.encode('ascii'))

    async def plugin_collection(request):
        if not plugin_authorized(request):
            return JSONResponse({'error': '请先登录'}, status_code=401)
        if request.method == 'GET':
            return JSONResponse({'plugins': await asyncio.to_thread(plugins.list)})
        if is_demo_mode():
            return JSONResponse({'error': '演示模式下禁止修改插件。'}, status_code=403)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_PACKAGE_SIZE:
                return JSONResponse({'error': '插件包超过大小限制。'}, status_code=413)
            data.extend(chunk)
        try:
            manifest = await asyncio.to_thread(plugins.install, data)
        except ValueError as error:
            return JSONResponse({'error': str(error)}, status_code=400)
        return JSONResponse({'manifest': manifest})

    async def plugin_item(request):
        if not plugin_authorized(request):
            return JSONResponse({'error': '请先登录'}, status_code=401)
        if is_demo_mode():
            return JSONResponse({'error': '演示模式下禁止修改插件。'}, status_code=403)
        identifier = request.path_params['identifier']
        if request.method == 'DELETE':
            changed = await asyncio.to_thread(plugins.remove, identifier)
        else:
            try:
                body = await request.json()
            except ValueError:
                return JSONResponse({'error': '请求格式无效。'}, status_code=400)
            if not isinstance(body, dict) or type(body.get('enabled')) is not bool:
                return JSONResponse({'error': '缺少启用状态。'}, status_code=400)
            changed = await asyncio.to_thread(plugins.set_enabled, identifier, body['enabled'])
        if not changed:
            return JSONResponse({'error': '插件不存在。'}, status_code=404)
        return JSONResponse({'ok': True})

    async def plugin_asset(request):
        identifier = request.path_params['identifier']
        revision = request.path_params['revision']
        asset = await asyncio.to_thread(plugins.asset, identifier, revision, request.path_params['path'],
                                        request.query_params.get('component'))
        if asset is None:
            return Response(status_code=404)
        content, media_type = asset
        headers = {'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                   'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-cache'}
        if media_type == 'text/html':
            # Policy applies when an entry is opened directly as well as inside the WebUI frame.
            package_url = str(request.url_for('plugin_asset', identifier=identifier, revision=revision, path=''))
            headers['Content-Security-Policy'] = (
                f"sandbox allow-scripts; default-src 'none'; script-src {package_url} 'unsafe-inline'; "
                f"style-src {package_url} 'unsafe-inline'; img-src {package_url} data:; font-src {package_url}; "
                f"connect-src {package_url}; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
        elif media_type == 'image/svg+xml':
            headers['Content-Security-Policy'] = "sandbox; default-src 'none'; style-src 'unsafe-inline'"
        return Response(content, media_type=media_type, headers=headers)

    async def background_media(request):
        """同源代理一张网图：解析出的直链由这里回给浏览器，避免防盗链或跨域让显示的图与直链分叉。"""
        if not background_authorized(request, allow_query=True):
            return JSONResponse({'error': '请先登录'}, status_code=401)
        target = request.query_params.get('url', '')
        if not target:
            return JSONResponse({'error': '缺少 url 参数。'}, status_code=400)
        try:
            # 代抓走线程池：同步 requests 会占住事件循环，一次下载最长 20 秒。
            data, content_type = await asyncio.to_thread(proxy_fetch, target)
        except Exception as error:
            return JSONResponse({'error': str(error)}, status_code=400)
        return Response(data, media_type=content_type, headers={'Cache-Control': 'no-cache'})

    routes = [Route('/healthz', health),
              Route('/api/v1/remote/probe', remote_probe),
              Route('/robots.txt', robots_txt),
              Route('/api/v1/background/media', background_media),
              Route('/reports/meowfficer_score', meowfficer_score_report),
              WebSocketRoute('/api/v1/ws', gateway.endpoint)]
    routes.extend(android_routes(configs, runtime))
    routes.extend(launcher_api.routes(gateway.router.launcher))
    routes.extend(notify_api.routes())
    # 背景图库：图片直接由 StaticFiles 提供（与 research-items 等模板图同一套做法），
    # 上传走下面那个 POST；目录不存在时先建出来，免得挂载失败。
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    routes.append(Route('/api/v1/background/gallery', background_upload, methods=['POST']))
    routes.append(Route('/api/v1/plugins', plugin_collection, methods=['GET', 'POST']))
    routes.append(Route('/api/v1/plugins/{identifier}', plugin_item, methods=['PATCH', 'DELETE']))
    routes.append(Route('/api/v1/plugins/{identifier}/{revision}/{path:path}', plugin_asset, methods=['GET']))
    routes.append(Mount('/background-library', StaticFiles(directory=LIBRARY_DIR)))
    if not State.frontend_dev and (dist / 'assets').is_dir():
        routes.append(Mount('/assets', FrontendAssetFiles(directory=dist / 'assets')))
    # 科研掉落的物品图标直接用仓库里的模板图，不走前端构建，
    # 这样补了新模板立刻生效，不用重新 npm build。
    research_items = root / 'assets' / 'stats' / 'research_items'
    research_templates = [research_items, root / 'assets' / 'stats_basic']
    if any(directory.is_dir() for directory in research_templates):
        routes.append(Mount('/research-items', ItemTemplateFiles(research_templates)))
    # 自律结算与领奖弹窗的模板并不互相包含（如通用装备研发图纸只在弹窗库里）。
    # 优先使用结算图标，缺失时按同名模板回退。
    opsi_items = root / 'assets' / 'stats' / 'opsi_reward_items'
    opsi_templates = [opsi_items, root / 'assets' / 'stats' / 'opsi_items']
    if any(directory.is_dir() for directory in opsi_templates):
        routes.append(Mount('/opsi-items', ItemTemplateFiles(opsi_templates)))
    storage_items = root / 'assets' / 'stats'
    storage_templates = root / 'assets' / 'cn' / 'storage_item'
    if storage_templates.is_dir():
        routes.append(Mount('/storage-items/templates', StaticFiles(directory=storage_templates)))
    if storage_items.is_dir():
        routes.append(Mount('/storage-items', StaticFiles(directory=storage_items)))
    if mount_mcp:
        mcp_app = _LazyMcpMount(configs, runtime, password)
        routes.append(_McpRootMount('/mcp', mcp_app))
    if State.frontend_dev:
        from module.api.frontend_dev import FrontendDevProxy
        routes.append(Mount('/', FrontendDevProxy()))
    elif (dist / 'index.html').is_file():
        routes.append(Mount('/', FrontendFiles(directory=dist)))
    else:
        routes.append(Route('/{path:path}', index))
    application = Starlette(routes=routes, lifespan=lifespan)
    application.state.gateway = gateway
    return application
