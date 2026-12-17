"""Check the lazy ATX boundary with synthetic transports, never a real device."""
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch


class UiautomatorLazyTests(unittest.TestCase):
    def test_native_device_import_does_not_load_atx(self):
        result = subprocess.run(
            [sys.executable, '-B', '-c', """
import sys
sys.argv = ['gui.py']
from module.device.device import Device
assert 'uiautomator2' not in sys.modules
assert 'uiautomator2cache' not in sys.modules
assert 'module.device.method.uiautomator_patches' not in sys.modules
"""],
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_http_minitouch_keeps_agent_http_and_websocket_handshake(self):
        from module.device.device import Device
        from module.device.method.uiautomator_patches import u2

        device = Device.__new__(Device)
        device.config = SimpleNamespace(DEVICE_OVER_HTTP=True)
        device.serial = 'http://atx.invalid:7912'
        device.get_orientation = Mock(return_value=0)
        device.sleep = Mock()
        client = Mock()
        route = f'{device.serial}/services/minitouch'
        client.path2url.return_value = route
        client.http.post.return_value = client.http.delete.return_value = Mock(status_code=200)
        client.http.get.side_effect = [
            Mock(status_code=200, json=lambda: {'running': False}),
            Mock(status_code=200, json=lambda: {'running': True}),
        ]
        ws = AsyncMock()
        ws.recv.side_effect = ['service-started', 'socket-connected']
        with patch.object(u2, 'connect', return_value=client), \
                patch('module.device.method.minitouch.websockets.connect', new=AsyncMock(return_value=ws)) as connect:
            try:
                device.minitouch_init()
            finally:
                if '_minitouch_loop' in vars(device):
                    device._minitouch_loop.close()
        client.path2url.assert_called_once_with('/services/minitouch')
        client.http.delete.assert_called_once_with(route)
        client.http.post.assert_called_once_with(route)
        self.assertEqual(2, client.http.get.call_count)
        connect.assert_awaited_once_with('ws://atx.invalid:7912/minitouch')
        self.assertEqual(ws.recv.await_count, 2)
        self.assertIs(device._minitouch_ws, ws)
