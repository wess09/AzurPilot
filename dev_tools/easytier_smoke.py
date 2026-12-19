"""Opt-in Android integration test. Start the Go registry on loopback:18882 first.

Run from the repository root with uv run python -m dev_tools.easytier_smoke.
Run adb reverse tcp:18882 tcp:18882. ADB only carries the local registry traffic. The AP data path must use EasyTier.
"""

import asyncio
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import uvicorn

from module.api.app import create_app
from module.runtime.remote_cloudflare import CloudflareRemoteAccessProvider, RemoteIdentity
from module.runtime.remote_p2p import PeerServer
from module.runtime.setting import State
from module.persistence.database import close_all

DEVICE = secrets.token_hex(16)
REGISTRY = 'http://127.0.0.1:18882'


async def main():
    os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for path in ('module/config/argument/args.json', 'module/config/argument/menu.json',
                     'module/config/i18n/zh-CN.json', 'config/template.json'):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, root / path)
        identity = RemoteIdentity(root / 'config', DEVICE)
        token = identity.add_client()[1]
        provider = CloudflareRemoteAccessProvider()
        provider.identity = lambda: identity
        provider.registry = lambda: REGISTRY
        await provider.request('POST', '/api/v1/devices/register', {
            'device_id': DEVICE, 'name': 'EasyTier smoke test',
            'direct': {'ipv4': [], 'ipv6': [], 'port': 18885, 'p2p': True,
                       'probe_token': secrets.token_urlsafe(32)}
        })
        app = create_app(root=root, password=secrets.token_urlsafe(32), manage_runtime=False, mount_mcp=False)
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=18885, lifespan='off'))
        job = asyncio.create_task(server.serve())
        try:
            while not server.started:
                if job.done():
                    await job
                    raise RuntimeError('AP failed to start')
                await asyncio.sleep(.1)
            config = SimpleNamespace(WebuiPort=18885, WebuiHost='127.0.0.1', WebuiSSLCert=None)
            with patch.object(State, 'deploy_config', config), patch.object(State, 'webui_host', '127.0.0.1'):
                async with PeerServer(provider).serve():
                    cmd = ['adb', 'shell', 'am', 'instrument', '-w', '-e', 'etToken', token, '-e', 'etDevice', DEVICE,
                           '-e', 'etSeconds', str(int(os.environ.get('ET_TEST_SECONDS', '0'))),
                           '-e', 'class', 'com.azurpilot.ghio.device.EasyTierDeviceTest',
                           'com.azurpilot.ghio.test/androidx.test.runner.AndroidJUnitRunner']
                    result = await asyncio.to_thread(subprocess.run, cmd, capture_output=True)
                    print(result.stdout.decode(errors='replace').replace(token, '<redacted>'))
                    if b'OK (1 test)' not in result.stdout:
                        raise RuntimeError('Android EasyTier test failed')
        finally:
            server.should_exit = True
            await job
            close_all(root / 'config')
            await provider.request('DELETE', f'/api/v1/devices/{DEVICE}')


if __name__ == '__main__':
    asyncio.run(main())
