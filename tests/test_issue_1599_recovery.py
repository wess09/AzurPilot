import sqlite3
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import numpy as np

from alas import AzurLaneAutoScript
from module.device.platform.platform_base import PlatformBase
from module.exception import GameNotRunningError, ScriptError
from module.handler.login import LoginHandler
from module.scheduler.engine import ProgramError
from module.scheduler.runtime import SchedulerRuntime
from module.scheduler.templates import default_program


class AndroidRestartRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tick = 0
        self.device = Mock()
        self.device.sleep.side_effect = self.advance
        self.config = SimpleNamespace(
            Emulator_Serial='azurpilot_android',
            Emulator_ScreenshotMethod='azurpilot_android',
            Error_HandleError=True,
            Restart_ClearCache=False,
        )
        self.login = object.__new__(LoginHandler)
        self.login.config = self.config
        self.login.device = self.device
        self.login._restart_operation_timeout_enabled = Mock(return_value=False)
        self.login.handle_app_login = Mock()
        self.enterContext(patch('module.handler.login.time', SimpleNamespace(monotonic=lambda: self.tick)))
        self.enterContext(patch('module.handler.login.read_run_param', side_effect=lambda cfg, name, default, *_: default))

    def advance(self, seconds):
        self.tick += seconds

    def test_restart_waits_for_slow_first_frame_without_killing_app_again(self):
        self.device.app_is_running_bounded.side_effect = lambda timeout: self.tick >= 16
        ready_at = 48

        def capture():
            if self.tick < ready_at:
                raise ScriptError('Android virtual display has no frame available')
            return np.ones((2, 2, 3), dtype=np.uint8)

        self.device.screenshot_azurpilot_android.side_effect = capture
        self.login.app_restart()
        self.device.app_stop.assert_called_once()
        self.device.app_start.assert_called_once()
        self.login.handle_app_login.assert_called_once()
        self.assertGreaterEqual(self.tick, ready_at)
        self.assertLess(self.tick, 52)

    def test_missing_first_frame_leaves_retry_to_scheduler(self):
        self.device.app_is_running_bounded.return_value = True
        self.device.screenshot_azurpilot_android.side_effect = ScriptError(
            'AzurPilotAndroid proxy error: no frame available')
        with self.assertRaises(GameNotRunningError):
            self.login.app_restart()
        self.assertEqual(63, self.tick)  # 3 seconds between stop/start, then 60 seconds of polling.
        self.device.app_stop.assert_called_once()
        self.device.app_start.assert_called_once()
        self.login.handle_app_login.assert_not_called()

    def test_real_screenshot_error_is_not_treated_as_startup_delay(self):
        self.device.app_is_running_bounded.return_value = True
        self.device.screenshot_azurpilot_android.side_effect = ScriptError('bad response')
        with self.assertRaisesRegex(ScriptError, 'bad response'):
            self.login.app_restart()
        self.device.screenshot_azurpilot_android.assert_called_once()
        self.assertEqual(3, self.tick)

    def test_android_restart_retains_counts_and_uses_capped_cooldown(self):
        script = AzurLaneAutoScript('isolated')
        script.__dict__['config'] = self.config
        script.__dict__['device'] = self.device
        script.consecutive_adb_offline = 2
        script.consecutive_game_not_running = 3
        self.assertFalse(script._try_restart_emulator())
        self.device.emulator_start.assert_not_called()
        self.device.emulator_stop.assert_not_called()
        self.assertEqual((2, 3), (script.consecutive_adb_offline, script.consecutive_game_not_running))

        clock = [datetime(2026, 12, 17, 8, 0)]
        with patch('alas.current_time', side_effect=lambda: clock[0]):
            for seconds in (30, 60, 120, 240, 300, 300):
                script._record_android_restart_result('Restart', 'recoverable')
                target = clock[0] + timedelta(seconds=seconds)
                self.assertEqual(target, script.android_restart_retry_at)
                script.wait_until = Mock()
                self.assertTrue(script._wait_for_android_restart_retry())
                script.wait_until.assert_called_once_with(target)
                clock[0] = target
                self.assertFalse(script._wait_for_android_restart_retry())
            script._record_android_restart_result('Restart', True)
            self.assertEqual(0, script.android_restart_streak)
            self.assertIsNone(script.android_restart_retry_at)

    def test_default_platform_does_not_report_unsupported_commands_as_success(self):
        device = SimpleNamespace(config=SimpleNamespace(EmulatorInfo_Emulator='auto'))
        self.assertIs(PlatformBase.emulator_start(device), False)
        self.assertIs(PlatformBase.emulator_stop(device), False)


class SchedulerTransientFaultTests(unittest.TestCase):
    def setUp(self):
        self.when = datetime(2026, 12, 17, 8, 0)
        self.script = SimpleNamespace(config=Mock(), config_name='isolated')
        self.runtime = SchedulerRuntime(self.script)
        self.runtime.mode = 'takeover'
        self.runtime.load_program = Mock(return_value=False)
        self.runtime.engine = Mock()
        self.runtime.engine.advance.return_value = SimpleNamespace(
            kind='execute', payload={'task': 'Main', 'overrides': {}})
        self.runtime.context = Mock(return_value={})
        self.runtime.emit = Mock()
        self.runtime.save = Mock()
        self.runtime.wait = Mock(side_effect=self.wait)
        self.enterContext(patch('module.scheduler.runtime.now', side_effect=lambda: self.when))

    def wait(self, deadline):
        self.when = deadline
        return True

    def test_busy_on_persist_retries_after_10_then_20_and_only_consumes_one_request(self):
        original = self.when
        self.runtime.request('Main')
        request = self.runtime.requests[0]

        def fail_then_save(task):
            self.assertEqual([request], self.runtime.requests)
            self.assertIsNone(self.runtime.invocation)
            if self.runtime.save.call_count <= 2:
                raise sqlite3.OperationalError('database is locked')

        self.runtime.save.side_effect = fail_then_save
        self.assertEqual('Main', self.runtime.next_task())
        self.assertEqual([call(original + timedelta(seconds=10)), call(original + timedelta(seconds=30))],
                         self.runtime.wait.call_args_list)
        self.assertEqual([], self.runtime.requests)
        self.assertEqual(3, self.runtime.save.call_count)
        self.assertEqual('', self.runtime.fault)
        self.assertEqual(0, self.runtime.fault_retries)

    def test_guard_lock_yields_and_system_restart_can_run_during_backoff(self):
        self.runtime.invocation = {'task': 'Main', 'guard': 'g'}
        with patch.object(self.runtime.store, 'get', side_effect=sqlite3.OperationalError('database is locked')):
            self.assertTrue(self.runtime.should_yield(self.script.config))
        self.assertIsNotNone(self.runtime.fault_retry_at)
        self.runtime.request('Restart')
        self.assertEqual('Restart', self.runtime.next_task())
        self.runtime.load_program.assert_not_called()
        self.runtime.wait.assert_not_called()

    def test_permanent_program_and_storage_errors_do_not_retry_dispatch(self):
        class WaitingWithoutDispatch(BaseException):
            pass

        for err in (ProgramError('invalid card'), sqlite3.OperationalError('no such table: scheduler_state')):
            with self.subTest(error=err):
                self.runtime.set_fault(str(err), err)
                self.runtime.wait.side_effect = WaitingWithoutDispatch
                with self.assertRaises(WaitingWithoutDispatch):
                    self.runtime.next_task()
                self.assertIsNone(self.runtime.fault_retry_at)
        self.runtime.engine.advance.assert_not_called()

    def test_blocked_program_load_does_not_confirm_generation_until_persistence_recovers(self):
        runtime = SchedulerRuntime(self.script)
        program = default_program().model_dump()
        with (patch.object(runtime.store, 'exists', return_value=True),
              patch.object(runtime.store, 'get', return_value={'mode': 'takeover', 'generation': 2, 'active': program}),
              patch.object(runtime.store, 'persistent', side_effect=[sqlite3.OperationalError('database is busy'), {}]),
              patch.object(runtime, 'emit'),
              patch('module.scheduler.runtime.snapshot', return_value={'tasks': []}),
              patch('module.scheduler.runtime.validate', return_value={'valid': True})):
            with self.assertRaises(sqlite3.OperationalError):
                runtime.load_program()
            self.assertIsNone(runtime.generation)
            self.assertEqual('native', runtime.mode)
            self.assertTrue(runtime.load_program())
            self.assertEqual(2, runtime.generation)
            self.assertEqual('takeover', runtime.mode)
            self.assertIsNotNone(runtime.engine)
