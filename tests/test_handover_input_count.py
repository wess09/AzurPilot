"""作战委托：设置作战次数时 ADB 输入超时与当日额度耗尽分开处理。

`handover_input_count` 用三条 `adb shell input` 命令清空并填入作战次数。雷电等
模拟器上单条命令就要好几秒，原来的 5/5/1 秒超时会抛 `AdbTimeout`，被当成未处理
异常并重启游戏。放宽超时后仍可能超时，这时抛 `HandoverInputTimeout`：调用方关掉
面板并在 5 分钟后重试，不能像当日额度耗尽那样直接推迟到次日。
"""

import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import requests

# Device 导入先安装项目的 pkg_resources 兼容补丁，之后才能导入 adbutils。
from module.device.device import Device  # noqa: F401
from adbutils.errors import AdbTimeout
from module.config.config import AzurLaneConfig, name_to_function
from module.handover import handover as handover_module
from module.handover.handover import HandoverInputTimeout, OperationHandover
from module.map.assets import HANDOVER_COUNT_INPUT

NOW = datetime(2026, 11, 17, 12)


def memory_config(task='OperationHandover', **tasks):
    config = AzurLaneConfig('template')
    config.data = config.config_update(tasks)
    config.bind(task)
    config.task = name_to_function(task)
    return config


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

    def make_runner(self, device, count_max):
        config = memory_config()
        runner = OperationHandover(config=config, device=device)
        for name in ('handover_enter', 'handover_panel_enter', 'handover_close_panel'):
            setattr(runner, name, Mock())
        runner.appear = Mock(side_effect=lambda button, **kwargs: button is HANDOVER_COUNT_INPUT)
        runner.appear_then_click = Mock(return_value=True)
        runner.handover_reward = Mock(return_value=False)
        runner.get_oil = Mock(return_value=5000)
        runner.handover_check_support = Mock(return_value=True)
        runner.handover_count_max = Mock(return_value=count_max)
        return config, runner

    def test_adb_timeout_raises_dedicated_exception(self):
        # 直连 ADB 抛 AdbTimeout；HTTP 设备走 uiautomator2，超时是 requests 的 Timeout。
        for error in (AdbTimeout('adb read timeout'), requests.exceptions.ReadTimeout('read timeout')):
            for fail_on in (1, 2, 3):
                with self.subTest(error=type(error).__name__, fail_on=fail_on):
                    device = FakeDevice(fail_on=fail_on, error=error)
                    handover = self.make_handover(device)
                    with self.assertRaises(HandoverInputTimeout):
                        handover.handover_input_count(3)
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

    def test_normal_commission_input_timeout_retries_in_five_minutes(self):
        config, runner = self.make_runner(FakeDevice(fail_on=1), count_max=3)
        runner.handover_delay = Mock()
        with patch('module.handover.handover.current_time', return_value=NOW), \
                patch('module.handover.handover.get_server_last_update', return_value=NOW.replace(hour=0)), \
                patch('module.config.config.current_time', return_value=NOW):
            runner.run()
        runner.handover_close_panel.assert_called_once_with()
        runner.handover_delay.assert_not_called()
        assert config.modified['OperationHandover.Scheduler.NextRun'] == NOW + timedelta(minutes=5)

    def test_normal_commission_exhausted_quota_keeps_next_day_schedule(self):
        config, runner = self.make_runner(Mock(), count_max=0)
        tomorrow = NOW + timedelta(days=1)
        with patch('module.handover.handover.current_time', return_value=NOW), \
                patch('module.handover.handover.get_server_last_update', return_value=NOW.replace(hour=0)), \
                patch('module.config.config.current_time', return_value=NOW), \
                patch('module.config.config.get_server_next_update', return_value=tomorrow):
            runner.run()
        runner.handover_close_panel.assert_called_once_with()
        assert config.modified['OperationHandover.Scheduler.NextRun'] == tomorrow


if __name__ == '__main__':
    unittest.main()
