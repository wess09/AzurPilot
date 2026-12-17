import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

from alas import AzurLaneAutoScript
from module.device.device import Device
from module.exception import GameLoggedInElsewhereError
from module.scheduler.runtime import SchedulerRuntime


class TestLoggedInElsewhereDetection(unittest.TestCase):
    def _make_device(self, enabled=True):
        dev = Device.__new__(Device)
        dev.config = SimpleNamespace(
            EmulatorManagement_LoggedInElsewhereEnable=enabled,
            EmulatorManagement_LoggedInElsewhereWaitMinutes=15,
        )
        dev.image = np.zeros((720, 1280, 3), dtype=np.uint8)
        return dev

    def test_keyword_matching_multilingual_and_negative(self):
        self.assertTrue(Device._is_logged_in_elsewhere_text('您在别处登录'))
        self.assertTrue(Device._is_logged_in_elsewhere_text('您 在 别处 登陆'))
        self.assertTrue(Device._is_logged_in_elsewhere_text('您在別處登錄'))
        self.assertTrue(Device._is_logged_in_elsewhere_text('Logged in elsewhere'))
        self.assertTrue(Device._is_logged_in_elsewhere_text('他の端末でログインされました'))

        self.assertFalse(Device._is_logged_in_elsewhere_text(''))
        self.assertFalse(Device._is_logged_in_elsewhere_text('发现紧急委托'))
        self.assertFalse(Device._is_logged_in_elsewhere_text('舰队无法出击'))

    def test_disabled_skips_detection_and_ocr(self):
        dev = self._make_device(enabled=False)
        dev._ocr_logged_in_elsewhere_text = MagicMock(return_value='您在别处登录')
        with patch('module.handler.assets.GET_MISSION.match', return_value=True) as mock_match:
            self.assertFalse(dev.handle_logged_in_elsewhere())
            mock_match.assert_not_called()
            dev._ocr_logged_in_elsewhere_text.assert_not_called()

    def test_no_get_mission_skips_ocr(self):
        dev = self._make_device(enabled=True)
        dev._ocr_logged_in_elsewhere_text = MagicMock(return_value='您在别处登录')
        with patch('module.handler.assets.GET_MISSION.match', return_value=False):
            self.assertFalse(dev.handle_logged_in_elsewhere())
            dev._ocr_logged_in_elsewhere_text.assert_not_called()

    def test_popup_with_logged_in_elsewhere_raises(self):
        dev = self._make_device(enabled=True)
        dev._ocr_logged_in_elsewhere_text = MagicMock(return_value='您在别处登录')
        with patch('module.handler.assets.GET_MISSION.match', return_value=True):
            with self.assertRaises(GameLoggedInElsewhereError):
                dev.handle_logged_in_elsewhere()

    def test_unrelated_popup_does_not_raise_and_throttles(self):
        dev = self._make_device(enabled=True)
        dev._ocr_logged_in_elsewhere_text = MagicMock(return_value='发现紧急委托')
        with patch('module.handler.assets.GET_MISSION.match', return_value=True):
            self.assertFalse(dev.handle_logged_in_elsewhere())
            # 1 秒内同一非目标弹窗不重复 OCR
            self.assertFalse(dev.handle_logged_in_elsewhere())
            self.assertEqual(dev._ocr_logged_in_elsewhere_text.call_count, 1)

        # 弹窗消失后清空节流计时器，下次出现立即检测
        with patch('module.handler.assets.GET_MISSION.match', return_value=False):
            self.assertFalse(dev.handle_logged_in_elsewhere())

        dev._ocr_logged_in_elsewhere_text.return_value = '您在别处登录'
        with patch('module.handler.assets.GET_MISSION.match', return_value=True):
            with self.assertRaises(GameLoggedInElsewhereError):
                dev.handle_logged_in_elsewhere()
            self.assertEqual(dev._ocr_logged_in_elsewhere_text.call_count, 2)


class TestLoggedInElsewhereRuntime(unittest.TestCase):
    def _make_script(self, wait_minutes=20, handle_error=False):
        script = AzurLaneAutoScript.__new__(AzurLaneAutoScript)
        script.config_name = 'test_logged_in_elsewhere'
        script.failure_record = {}
        script.is_first_task = True
        script.consecutive_adb_offline = 2
        script.consecutive_game_not_running = 1
        script.consecutive_game_stuck = 0
        script.consecutive_unexpected_error = 0
        script.script_error_count = 0
        script.last_emulator_restart_time = 0.0
        script._channel_float_done = True
        script._logged_in_elsewhere_until = None
        script._storage_statistics_failed = False
        script._campaign_recovery = None
        script._daily_summary_enabled = False
        script.stop_event = None
        script.config = SimpleNamespace(
            Error_HandleError=handle_error,
            Error_TaskRestartLimit=3,
            Error_OnePushConfig='provider: null',
            Scheduler_PushNotification=False,
            EmulatorManagement_LoggedInElsewhereEnable=True,
            EmulatorManagement_LoggedInElsewhereWaitMinutes=wait_minutes,
            EmulatorManagement_ScheduledEmulatorRestart=False,
            task_call=MagicMock(),
            task_delay=MagicMock(),
        )
        device = MagicMock()
        device.emulator_stop = MagicMock()
        device.emulator_start = MagicMock()
        device.release_resource = MagicMock()
        script.__dict__['device'] = device
        script.save_error_log = MagicMock()
        return script, device

    def test_run_catches_logged_in_elsewhere_stops_emulator_and_sets_cooldown(self):
        script, device = self._make_script(wait_minutes=25, handle_error=False)
        script.commission = MagicMock(side_effect=GameLoggedInElsewhereError('您在别处登录'))
        fixed_now = datetime(2026, 12, 3, 15, 0, 0, tzinfo=timezone.utc)

        with patch('alas.current_time', return_value=fixed_now):
            result = script._run('commission', skip_first_screenshot=True)

        self.assertEqual(result, 'logged_in_elsewhere')
        device.emulator_stop.assert_called_once()
        device.release_resource.assert_called_once()
        self.assertNotIn('device', script.__dict__)
        script.save_error_log.assert_not_called()
        script.config.task_call.assert_not_called()
        self.assertEqual(
            script._logged_in_elsewhere_until,
            fixed_now + timedelta(minutes=25),
        )

    def test_wait_cooldown_waits_then_starts_emulator_and_calls_restart(self):
        script, _ = self._make_script(wait_minutes=15)
        del script.__dict__['device']
        start_time = datetime(2026, 12, 3, 15, 0, 0, tzinfo=timezone.utc)
        target_time = start_time + timedelta(minutes=15)
        script._logged_in_elsewhere_until = target_time

        fake_now = [start_time]

        def fake_wait_until(future):
            # 第一次模拟无关配置变更导致 wait_until 提前返回 False，应继续等待
            if fake_now[0] == start_time:
                fake_now[0] = start_time + timedelta(minutes=5)
                return False
            fake_now[0] = target_time + timedelta(seconds=1)
            return True

        script.wait_until = MagicMock(side_effect=fake_wait_until)
        platform_mock = MagicMock()
        config_obj = script.config

        with patch('alas.current_time', side_effect=lambda: fake_now[0]), \
             patch('module.device.platform.Platform', return_value=platform_mock), \
             patch('alas.del_cached_property'):
            # 保持 script.config 在 del_cached_property 被 mock 时仍指向测试配置
            script.config = config_obj
            handled = script._wait_logged_in_elsewhere_cooldown()

        self.assertTrue(handled)
        self.assertEqual(script.wait_until.call_count, 2)
        self.assertIsNone(script._logged_in_elsewhere_until)
        platform_mock.emulator_start.assert_called_once_with(deep=False, failures=0)
        self.assertFalse(script.is_first_task)
        self.assertEqual(script.consecutive_adb_offline, 0)
        self.assertEqual(script.consecutive_game_not_running, 0)
        config_obj.task_call.assert_called_once_with('Restart')

    def test_wait_cooldown_exits_early_when_feature_disabled_during_wait(self):
        script, _ = self._make_script(wait_minutes=30)
        del script.__dict__['device']
        start_time = datetime(2026, 12, 3, 15, 0, 0, tzinfo=timezone.utc)
        script._logged_in_elsewhere_until = start_time + timedelta(minutes=30)

        def disable_on_reload(future):
            script.config.EmulatorManagement_LoggedInElsewhereEnable = False
            return False

        script.wait_until = MagicMock(side_effect=disable_on_reload)
        platform_mock = MagicMock()

        with patch('alas.current_time', return_value=start_time), \
             patch('module.device.platform.Platform', return_value=platform_mock), \
             patch('alas.del_cached_property'):
            handled = script._wait_logged_in_elsewhere_cooldown()

        self.assertTrue(handled)
        self.assertEqual(script.wait_until.call_count, 1)
        platform_mock.emulator_start.assert_called_once_with(deep=False, failures=0)
        script.config.task_call.assert_called_once_with('Restart')

    def test_program_runtime_yields_on_logged_in_elsewhere(self):
        runtime = SchedulerRuntime.__new__(SchedulerRuntime)
        runtime.mode = 'program'
        runtime.invocation = {'task': 'Main'}
        runtime.yield_reason = ''
        runtime.engine = MagicMock()
        runtime.attach = MagicMock()
        runtime.save = MagicMock()
        runtime.script = SimpleNamespace(config=SimpleNamespace(task='Main', bind=MagicMock()))

        runtime.task_finished('Main', 'logged_in_elsewhere')

        runtime.engine.resume.assert_called_once()
        payload = runtime.engine.resume.call_args[0][0]
        self.assertEqual(payload['status'], 'yielded')
        self.assertIn('别处登录', payload['reason'])


if __name__ == '__main__':
    unittest.main()
