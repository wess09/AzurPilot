"""作战委托：设置作战次数时 ADB 输入超时改为按「本次设置失败」处理。

`handover_input_count` 用三条 `adb shell input` 命令清空并填入作战次数。雷电等
模拟器上单条命令就要好几秒，原来的 5/5/1 秒超时会抛 `AdbTimeout`，被当成未处理
异常并重启游戏。放宽超时后仍可能超时，这时应返回 False，让调用方关面板并延迟重试。
"""

import unittest
from unittest.mock import Mock, patch

import requests

# Device 导入先安装项目的 pkg_resources 兼容补丁，之后才能导入 adbutils。
from module.device.device import Device  # noqa: F401
from adbutils.errors import AdbTimeout
from module.handover import handover as handover_module
from module.handover.handover import OperationHandover


class FakeDevice:
    """只实现 handover_input_count 用到的 device 接口。"""

    def __init__(self, fail_on=None, error=None):
        self.image = None
        self.fail_on = fail_on
        self.error = error or AdbTimeout('adb read timeout')
        self.calls = []
        self.screenshot = Mock()
        self.sleep = Mock()
        self.adb_shell = Mock(side_effect=self._adb_shell)

    def _adb_shell(self, cmd, timeout=10):
        self.calls.append((cmd, timeout))
        if self.fail_on == len(self.calls):
            raise self.error
        return ''


class HandoverInputCountTest(unittest.TestCase):
    def make_handover(self, device):
        handover = object.__new__(OperationHandover)
        handover.device = device
        handover.appear = Mock(return_value=True)
        handover.appear_then_click = Mock(return_value=True)
        return handover

    def test_adb_timeout_returns_false_instead_of_raising(self):
        # 直连 ADB 抛 AdbTimeout；HTTP 设备走 uiautomator2，超时是 requests 的 Timeout。
        for error in (AdbTimeout('adb read timeout'), requests.exceptions.ReadTimeout('read timeout')):
            for fail_on in (1, 2, 3):
                with self.subTest(error=type(error).__name__, fail_on=fail_on):
                    device = FakeDevice(fail_on=fail_on, error=error)
                    handover = self.make_handover(device)
                    self.assertFalse(handover.handover_input_count(3))
                    self.assertEqual(len(device.calls), fail_on)

    def test_adb_timeouts_are_long_enough_for_emulators(self):
        device = FakeDevice()
        handover = self.make_handover(device)
        with patch.object(handover_module.OCR_HANDOVER_COUNT, 'ocr', return_value=3):
            self.assertTrue(handover.handover_input_count(3))
        self.assertEqual([timeout for _, timeout in device.calls], [20, 20, 10])
        self.assertIn('KEYCODE_MOVE_END', device.calls[0][0])
        self.assertEqual(device.calls[1][0], 'input text 3')
        self.assertEqual(device.calls[2][0], 'input keyevent KEYCODE_ENTER')


if __name__ == '__main__':
    unittest.main()
