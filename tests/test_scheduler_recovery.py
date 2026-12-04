"""使用真实调度循环验证恢复边界，所有设备、通知和后台服务均隔离。"""

import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from alas import AzurLaneAutoScript
from module.config.config import TaskEnd
from module.exception import (
    AutoSearchSetError,
    EmulatorNotRunningError,
    EmulatorOpBusy,
    FleetManagementError,
    GameBugError,
    GameNotRunningError,
    GamePageUnknownError,
    GameStuckError,
    GameTooManyClickError,
    HardNotSatisfied,
    MindCalculatorScanError,
    RequestHumanTakeover,
    ScriptError,
    StorageStatisticsError,
)


class TestSchedulerRecovery(unittest.TestCase):
    def setUp(self):
        self.logger = self.enterContext(patch('alas.logger'))
        self.enterContext(patch.object(AzurLaneAutoScript, '_log_source_watermark'))
        self.notify = self.enterContext(patch('alas.handle_notify'))
        self.webui = self.enterContext(patch('alas.notify_webui'))
        self.sleep = self.enterContext(patch('alas.time.sleep'))
        self.enterContext(patch('alas.del_cached_property'))
        self.enterContext(patch('module.config.utils.is_oobe_needed', return_value=False))
        self.enterContext(patch('module.base.backup.backup'))
        self.enterContext(patch('module.runtime.preview.set_task'))
        self.enterContext(patch.dict('os.environ', {'ALAS_DEBUG_SERVER': '0'}))

    def make_script(self, *, strict=False, sensitive=False):
        script = AzurLaneAutoScript('test')
        script.is_first_task = False
        script._channel_float_done = True
        script.__dict__['config'] = Mock(
            DailySummary_Enable=False,
            EmulatorManagement_ScheduledEmulatorRestart=False,
            Scheduler_PushNotification=False,
            Error_StrictRestart=strict,
            Error_TaskRestartLimit=0,
            Error_GameStuckRestart=True,
            Error_GameStuckThreshold=3,
            Error_HandleError=True,
            Error_LlmAnalysis=False,
        )
        script.config.cross_get.return_value = sensitive
        script.__dict__['device'] = Mock()
        script.__dict__['checker'] = Mock()
        script.checker.is_recovered.return_value = False
        script.checker.is_available.return_value = True
        script.save_error_log = Mock()
        script._start_watchdog = Mock()
        script._stop_daily_summary_scheduler = Mock()
        script._record_daily_summary_task_finish = Mock()
        script._try_restart_emulator = Mock(return_value=True)
        script.handle_channel_float = Mock()
        script.restart = Mock()
        script.commission = Mock()
        return script

    def run_tasks(self, script, tasks):
        """每次循环消耗一个任务或异常，最后由停止事件结束，避免无限重试。"""
        script.get_next_task = Mock(side_effect=tasks)
        script.stop_event = Mock()
        script.stop_event.is_set.side_effect = [False] * len(tasks) + [True]
        return script.loop()

    def test_unhandled_task_failure_returns_false_when_recovery_is_disabled(self):
        script = self.make_script()
        script.config.Error_HandleError = False
        script.run = Mock(return_value=False)

        self.assertIs(self.run_tasks(script, ['Commission']), False)

        script._stop_daily_summary_scheduler.assert_called_once_with()
        script._try_restart_emulator.assert_not_called()
        script.config.task_call.assert_not_called()

    def test_task_errors_stop_before_recovery_when_disabled(self):
        errors = (
            GameNotRunningError, GameStuckError, GameTooManyClickError,
            GameBugError, GamePageUnknownError, ScriptError,
            EmulatorNotRunningError, RequestHumanTakeover, AutoSearchSetError,
            RuntimeError,
        )
        for error_type in errors:
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script.config.Error_HandleError = False
                script.config.Error_GameStuckThreshold = 1
                script.commission.side_effect = error_type('测试异常')

                with self.assertRaises(SystemExit) as caught:
                    self.run_tasks(script, ['Commission'])

                self.assertEqual(caught.exception.code, 1)
                script.save_error_log.assert_called_once_with()
                script._try_restart_emulator.assert_not_called()
                script.config.task_call.assert_not_called()
                script.config.task_delay.assert_not_called()
                script.device.sleep.assert_not_called()
                script.checker.check_now.assert_not_called()
                self.assertEqual(script.task_restart_record, {})

    def test_global_errors_stop_without_recovery_when_disabled(self):
        for stage in ('selection', 'initialization', 'finalization'):
            with self.subTest(stage=stage):
                script = self.make_script()
                script.config.Error_HandleError = False
                tasks = ['Commission']
                error = RuntimeError('调度器异常')
                if stage == 'selection':
                    tasks = [error]
                elif stage == 'initialization':
                    script.device.stuck_record_clear.side_effect = error
                else:
                    script._record_daily_summary_task_finish.side_effect = error

                with self.assertRaises(SystemExit) as caught:
                    self.run_tasks(script, tasks)

                self.assertEqual(caught.exception.code, 1)
                script.save_error_log.assert_called_once_with()
                script._try_restart_emulator.assert_not_called()
                script.config.task_call.assert_not_called()
                script.config.task_delay.assert_not_called()
                self.sleep.assert_not_called()

    def test_disabled_recovery_still_stops_if_error_log_cannot_be_saved(self):
        script = self.make_script()
        script.config.Error_HandleError = False
        script.commission.side_effect = EmulatorNotRunningError('设备离线')
        script.save_error_log.side_effect = OSError('无法保存错误现场')

        with self.assertRaises(SystemExit) as caught:
            self.run_tasks(script, ['Commission'])

        self.assertEqual(caught.exception.code, 1)
        script._try_restart_emulator.assert_not_called()
        script.config.task_call.assert_not_called()

    def test_disabled_recovery_prevents_failed_result_escalation(self):
        for result in (False, 'recoverable'):
            with self.subTest(result=result):
                script = self.make_script()
                script.config.Error_HandleError = False
                script.failure_record['Commission'] = 2
                script.run = Mock(return_value=result)

                self.assertIs(self.run_tasks(script, ['Commission']), False)

                script._try_restart_emulator.assert_not_called()
                script.config.task_call.assert_not_called()
                script._stop_daily_summary_scheduler.assert_called_once_with()

    def test_watchdog_timeout_respects_recovery_switch(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                script = self.make_script()
                script.config.Error_HandleError = enabled
                script._emulator_op_with_timeout = Mock()
                with (
                    patch('alas.os._exit') as stop_worker,
                    patch('module.device.platform.Platform') as platform,
                ):
                    script._watchdog_recover(120, task_name='Commission')

                if enabled:
                    stop_worker.assert_not_called()
                    platform.assert_called_once_with(script.config, connect=False)
                    script._emulator_op_with_timeout.assert_called_once()
                else:
                    stop_worker.assert_called_once_with(1)
                    platform.assert_not_called()
                    script._emulator_op_with_timeout.assert_not_called()

    def test_scheduled_restart_is_independent_of_error_recovery_switch(self):
        script = self.make_script()
        script.config.Error_HandleError = False
        script.config.EmulatorManagement_ScheduledEmulatorRestart = True
        script.config.EmulatorManagement_RestartIntervalHours = 1
        script.last_emulator_restart_time = 0
        with patch('alas.time.monotonic', return_value=7200):
            self.run_tasks(script, ['Commission'])

        script._try_restart_emulator.assert_called_once_with(planned=True)
        script.config.task_call.assert_called_once_with('Restart')
        script.get_next_task.assert_not_called()

    def test_sensitive_failure_notifications_are_preserved_when_recovery_is_disabled(self):
        script = self.make_script(strict=True, sensitive=True)
        script.config.Error_HandleError = False
        script.commission.side_effect = EmulatorNotRunningError('设备离线')

        with self.assertRaises(SystemExit) as caught:
            self.run_tasks(script, ['Commission'])

        self.assertEqual(caught.exception.code, 1)
        script.save_error_log.assert_called_once_with()
        self.notify.assert_called_once()
        self.webui.assert_called_once()
        script._try_restart_emulator.assert_not_called()
        script.config.task_call.assert_not_called()

    def test_normal_completion_is_preserved_when_recovery_is_disabled(self):
        for outcome in (None, TaskEnd()):
            with self.subTest(outcome=outcome):
                script = self.make_script()
                script.config.Error_HandleError = False
                script.commission.side_effect = [outcome]

                self.assertTrue(script.run('Commission'))

                script.save_error_log.assert_not_called()
                script._try_restart_emulator.assert_not_called()
                script.config.task_call.assert_not_called()

    def test_scan_failure_results_are_preserved_when_recovery_is_disabled(self):
        for error_type in (MindCalculatorScanError, FleetManagementError):
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script.config.Error_HandleError = False
                script.commission.side_effect = error_type('无法确认识别结果')

                self.assertFalse(script.run('Commission'))

                script.save_error_log.assert_called_once_with()
                script._try_restart_emulator.assert_not_called()
                script.config.task_call.assert_not_called()

    def test_repeated_storage_recognition_failures_do_not_restart_or_stop_scheduler(self):
        script = self.make_script()
        script.config.Error_HandleError = False
        script.storage_statistics = Mock(side_effect=StorageStatisticsError('数量无法确认，已延后'))
        self.run_tasks(script, ['StorageStatistics'] * 3)
        self.assertEqual(script.storage_statistics.call_count, 3)
        script._try_restart_emulator.assert_not_called()
        script.config.task_call.assert_not_called()
        self.assertNotIn('StorageStatistics', script.failure_record)

    def test_initial_device_offline_is_recovered_by_scheduler(self):
        script = self.make_script()
        del script.__dict__['device']
        del script.__dict__['_try_restart_emulator']
        script.config.task.command = 'Commission'
        script.config.Error_AdbOfflineThreshold = 3
        script.config.Error_LowPushMode = False
        connected_device = Mock()
        with (
            patch(
                'module.device.device.Device',
                side_effect=[EmulatorNotRunningError('设备离线'), connected_device],
            ) as device_class,
            patch('module.device.platform.Platform') as platform_class,
        ):
            platform_class.return_value.emulator_start.return_value = True
            self.run_tasks(script, ['Commission', 'Restart'])

        self.assertEqual(device_class.call_args_list, [
            call(config=script.config, auto_start_emulator=False),
            call(config=script.config, auto_start_emulator=False),
        ])
        platform_class.assert_called_once_with(script.config, connect=False)
        platform_class.return_value.emulator_stop.assert_called_once_with()
        platform_class.return_value.emulator_start.assert_called_once_with(deep=False, failures=0)
        script.config.task_call.assert_called_once_with('Restart')
        script.restart.assert_called_once_with()
        script.commission.assert_not_called()
        self.assertEqual(self.sleep.call_args_list, [call(5), call(20)])
        self.assertEqual(self.notify.call_count, 2)
        self.assertIn('正在尝试重启模拟器', self.notify.call_args_list[0].kwargs['content'])
        self.assertIn('模拟器重启成功', self.notify.call_args_list[1].kwargs['content'])

    def test_offline_restart_reports_attempt_and_result_in_order(self):
        for started, low_push, expected in (
            (True, False, '模拟器重启成功'),
            (False, False, '本次模拟器重启失败'),
            (None, False, '未能确认模拟器上线'),
            (True, True, None),
        ):
            with self.subTest(started=started, low_push=low_push):
                script = self.make_script()
                del script.__dict__['_try_restart_emulator']
                script.config.Error_AdbOfflineThreshold = 3
                script.config.Error_LowPushMode = low_push
                script.commission.side_effect = EmulatorNotRunningError('设备离线')
                script.device.emulator_start.return_value = started
                self.notify.reset_mock()
                self.webui.reset_mock()
                recovery = Mock()
                recovery.attach_mock(self.notify, 'push')
                recovery.attach_mock(self.webui, 'webui')
                recovery.attach_mock(script.device.emulator_stop, 'stop')
                recovery.attach_mock(script.device.emulator_start, 'start')
                recovery.attach_mock(script.config.task_call, 'schedule')

                self.assertEqual(script.run('commission', skip_first_screenshot=True), 'recoverable')
                script.config.task_call.assert_called_once_with('Restart')
                steps = [entry[0] for entry in recovery.mock_calls]
                if low_push:
                    self.assertEqual(steps, ['stop', 'start', 'schedule'])
                else:
                    self.assertEqual(steps, ['push', 'webui', 'stop', 'start', 'push', 'webui', 'schedule'])
                    self.assertIn('正在尝试重启模拟器', self.notify.call_args_list[0].kwargs['content'])
                    self.assertIn(expected, self.notify.call_args.kwargs['content'])
                    self.assertIn(expected, self.webui.call_args.kwargs['content'])

    def test_mind_scan_recognition_failure_reports_cause_without_restart(self):
        script = self.make_script()
        error = MindCalculatorScanError('相邻船坞截图没有明确的重叠位移')
        script.dock_scan = Mock(side_effect=error)
        self.assertFalse(script.run('DockScan'))
        script.save_error_log.assert_called_once_with()
        script._try_restart_emulator.assert_not_called()
        script.config.task_call.assert_not_called()
        self.assertEqual(self.logger.error_context.call_args.kwargs['reason'], str(error))
        self.assertIs(self.logger.error_context.call_args.kwargs['exc'], error)

    def test_strict_restart_policy_for_task_exceptions(self):
        errors = (
            GameNotRunningError, GameStuckError, GameTooManyClickError,
            GameBugError, GamePageUnknownError, ScriptError,
            EmulatorNotRunningError, RequestHumanTakeover, AutoSearchSetError,
            RuntimeError,
        )
        for error_type in errors:
            for strict, sensitive in ((False, False), (False, True), (True, False), (True, True)):
                with self.subTest(error=error_type.__name__, strict=strict, sensitive=sensitive):
                    script = self.make_script(strict=strict, sensitive=sensitive)
                    script.opsi_cross_month = Mock(side_effect=error_type('测试异常'))
                    if strict and sensitive:
                        with self.assertRaises(SystemExit) as caught:
                            script.run('opsi_cross_month')
                        self.assertEqual(caught.exception.code, 1)
                        script.config.task_call.assert_not_called()
                        script._try_restart_emulator.assert_not_called()
                    else:
                        self.assertEqual(script.run('opsi_cross_month'), 'recoverable')
                        script.config.task_call.assert_called_once_with('Restart')
                    if strict:
                        script.config.cross_get.assert_called_with(
                            keys='OpsiCrossMonth.Scheduler.Sensitive', default=False,
                        )

    def test_strict_restart_policy_for_failed_scheduler_result(self):
        for strict, sensitive in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(strict=strict, sensitive=sensitive):
                script = self.make_script(strict=strict, sensitive=sensitive)
                script.run = Mock(return_value=False)
                if strict and sensitive:
                    with self.assertRaises(SystemExit):
                        self.run_tasks(script, ['OpsiCrossMonth'])
                else:
                    self.run_tasks(script, ['OpsiCrossMonth'])
                self.assertEqual(script.failure_record['OpsiCrossMonth'], 1)
                script._try_restart_emulator.assert_not_called()

    def test_game_faults_escalate_across_successful_restarts(self):
        for error_type in (GameStuckError, GameTooManyClickError, RuntimeError):
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script.commission.side_effect = error_type('重复故障')
                self.run_tasks(script, ['Commission', 'Restart', 'Commission', 'Restart', 'Commission'])

                script._try_restart_emulator.assert_called_once_with()
                self.assertEqual(script.commission.call_count, 3)
                self.assertEqual(script.restart.call_count, 2)
                self.assertEqual(script.failure_record['Commission'], 0)

    def test_repeated_game_exits_escalate_without_deferring_business_task(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.commission.side_effect = GameNotRunningError('登录后再次退出')
        self.run_tasks(script, ['Commission', 'Restart'] * 5)

        script._try_restart_emulator.assert_called_once_with()
        self.assertEqual(script.consecutive_game_not_running, 2)
        self.assertEqual(script.task_restart_record, {})
        script.config.task_delay.assert_not_called()

    def test_game_exit_recovery_respects_emulator_restart_switch(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.config.Error_GameStuckRestart = False
        script.commission.side_effect = GameNotRunningError('游戏未运行')
        self.run_tasks(script, ['Commission', 'Restart'] * 5)

        script._try_restart_emulator.assert_not_called()
        script.config.task_delay.assert_not_called()
        self.assertEqual(script.config.task_call.call_count, 5)

    def test_game_exit_retries_emulator_if_previous_restart_failed(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script._try_restart_emulator.return_value = False
        script.commission.side_effect = GameNotRunningError('游戏未运行')
        self.run_tasks(script, ['Commission', 'Restart'] * 4)

        self.assertEqual(script._try_restart_emulator.call_count, 2)
        self.assertEqual(script.consecutive_game_not_running, 4)
        self.assertEqual(script.task_restart_record, {})
        script.config.task_delay.assert_not_called()

    def test_environment_failure_does_not_spend_or_enforce_business_task_limit(self):
        for error_type in (GameNotRunningError, EmulatorNotRunningError):
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script.config.Error_TaskRestartLimit = 1
                script.config.Error_GameStuckThreshold = 1
                script.task_restart_record['Commission'] = 1
                script.commission.side_effect = error_type('运行环境未恢复')
                self.run_tasks(script, ['Commission'])

                if error_type is EmulatorNotRunningError:
                    script._try_restart_emulator.assert_called_once_with(notify_offline=True)
                else:
                    script._try_restart_emulator.assert_called_once_with()
                script.config.task_delay.assert_not_called()
                self.assertEqual(script.task_restart_record, {'Commission': 1})

    def test_game_only_recovery_does_not_spend_emulator_restart_limit(self):
        for error_type in (GameBugError, GamePageUnknownError, AutoSearchSetError):
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script.config.Error_TaskRestartLimit = 1
                script.commission.side_effect = error_type('重启游戏恢复')
                self.run_tasks(script, ['Commission', 'Restart'] * 5)

                script._try_restart_emulator.assert_not_called()
                script.config.task_delay.assert_not_called()
                self.assertEqual(script.task_restart_record, {})

    def test_last_allowed_emulator_restart_can_recover_task(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.config.Error_GameStuckThreshold = 1
        script.commission.side_effect = [GameStuckError('卡死'), None]
        self.run_tasks(script, ['Commission', 'Restart', 'Commission'])

        script._try_restart_emulator.assert_called_once_with()
        script.config.task_delay.assert_not_called()
        self.assertEqual(script.task_restart_record, {})

    def test_unsuccessful_emulator_restart_does_not_spend_limit(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.config.Error_GameStuckThreshold = 1
        script._try_restart_emulator.return_value = False
        script.commission.side_effect = GameStuckError('模拟器仍未恢复')
        self.run_tasks(script, ['Commission', 'Restart'] * 5)

        self.assertEqual(script._try_restart_emulator.call_count, 5)
        script.config.task_delay.assert_not_called()
        self.assertEqual(script.task_restart_record, {})

    def test_internal_navigation_and_resource_checks_do_not_create_task_cooldowns(self):
        for command in ('goto_main', 'scheduler_refresh', 'oil_control'):
            with self.subTest(command=command):
                script = self.make_script()
                script.config.Error_TaskRestartLimit = 1
                script.config.Error_GameStuckThreshold = 1
                script.__dict__[command] = Mock(side_effect=GameStuckError('恢复运行环境'))
                for _ in range(3):
                    self.assertEqual(script.run(command), 'recoverable')

                self.assertEqual(script._try_restart_emulator.call_count, 3)
                self.assertEqual(script.task_restart_record, {})
                script.config.task_delay.assert_not_called()

    def test_script_errors_still_stop_after_three_failures_with_restarts(self):
        script = self.make_script()
        script.commission.side_effect = ScriptError('重复脚本错误')
        with self.assertRaises(SystemExit) as caught:
            self.run_tasks(script, ['Commission', 'Restart', 'Commission', 'Restart', 'Commission'])

        self.assertEqual(caught.exception.code, 1)
        self.assertEqual(script.script_error_count, 3)
        script._try_restart_emulator.assert_not_called()
        self.assertEqual(script.config.task_call.call_count, 2)

    def test_success_breaks_script_error_streak(self):
        script = self.make_script()
        script.commission.side_effect = [ScriptError('故障一'), None, ScriptError('故障二'), ScriptError('故障三')]
        self.run_tasks(script, ['Commission', 'Restart', 'Commission', 'Commission', 'Restart', 'Commission'])

        self.assertEqual(script.script_error_count, 2)
        self.assertEqual(script.commission.call_count, 4)

    def test_success_and_task_end_reset_all_task_error_counters(self):
        for outcome in (None, TaskEnd()):
            with self.subTest(outcome=outcome):
                script = self.make_script()
                script.consecutive_game_stuck = 2
                script.consecutive_game_not_running = 2
                script.consecutive_adb_offline = 2
                script.consecutive_unexpected_error = 2
                script.script_error_count = 2
                script.commission.side_effect = [outcome]
                self.run_tasks(script, ['Commission'])

                self.assertEqual(script.consecutive_game_stuck, 0)
                self.assertEqual(script.consecutive_game_not_running, 0)
                self.assertEqual(script.consecutive_adb_offline, 0)
                self.assertEqual(script.consecutive_unexpected_error, 0)
                self.assertEqual(script.script_error_count, 0)

    def test_restart_success_preserves_all_task_error_counters(self):
        script = self.make_script()
        script.consecutive_game_stuck = 2
        script.consecutive_game_not_running = 2
        script.consecutive_adb_offline = 2
        script.consecutive_unexpected_error = 2
        script.script_error_count = 2
        self.run_tasks(script, ['Restart'])

        self.assertEqual(script.consecutive_game_stuck, 2)
        self.assertEqual(script.consecutive_game_not_running, 2)
        self.assertEqual(script.consecutive_adb_offline, 2)
        self.assertEqual(script.consecutive_unexpected_error, 2)
        self.assertEqual(script.script_error_count, 2)

    def test_global_backoff_increases_across_successful_restarts(self):
        script = self.make_script()
        self.run_tasks(script, [RuntimeError('故障一'), 'Restart', RuntimeError('故障二'), 'Restart', RuntimeError('故障三')])

        self.assertEqual(self.sleep.call_args_list, [call(20), call(40), call(80)])
        script.save_error_log.assert_called_once()

    def test_ordinary_task_success_resets_global_backoff(self):
        script = self.make_script()
        self.run_tasks(script, [RuntimeError('故障一'), 'Commission', RuntimeError('故障二')])

        self.assertEqual(self.sleep.call_args_list, [call(20), call(20)])

    def test_restart_defers_channel_float_handling_until_next_task(self):
        for command in ('restart', 'Restart'):
            with self.subTest(command=command):
                script = self.make_script()
                self.assertTrue(script.run(command))
                script.restart.assert_called_once_with()
                self.assertFalse(script._channel_float_done)
                script.handle_channel_float.assert_not_called()

                self.assertTrue(script.run('commission'))
                script.handle_channel_float.assert_called_once_with()
                script.commission.assert_called_once_with()

    def test_repeated_recovery_defers_only_failing_task_and_pushes_in_low_mode(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 3
        script.config.Error_GameStuckThreshold = 1
        script.config.Error_LowPushMode = True
        script.config.Error_OnePushConfig = 'provider: null'
        script.commission.side_effect = GameStuckError('重复故障')
        script.research = Mock()
        tomorrow = datetime.now().replace(microsecond=0) + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.run_tasks(script, ['Commission', 'Restart', 'Research',
                                    'Commission', 'Restart', 'Commission', 'Restart', 'Commission'])

        script.config.task_delay.assert_called_once_with(target=tomorrow, task='Commission')
        self.assertEqual(script.task_restart_delays, {'Commission': tomorrow})
        self.assertNotIn('Commission', script.task_restart_record)
        self.assertEqual(script.restart.call_count, 3)
        self.assertEqual(script._try_restart_emulator.call_count, 3)
        script.research.assert_called_once_with()
        alerts = [c for c in self.notify.call_args_list if '已达上限' in c.kwargs['title']]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].args, ('provider: null',))
        self.assertIn('重启模拟器 3 次后仍未成功', alerts[0].kwargs['content'])

    def test_success_resets_only_its_own_restart_streak(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 3
        script.task_restart_record = {'Commission': 2, 'Research': 2}
        self.run_tasks(script, ['Restart', 'Commission'])
        self.assertEqual(script.task_restart_record, {'Research': 2})
        script.config.task_delay.assert_not_called()

    def test_disabled_limit_keeps_existing_recovery(self):
        script = self.make_script()
        script.commission.side_effect = GameNotRunningError('未运行')
        self.run_tasks(script, ['Commission'] * 5)
        script.config.task_delay.assert_not_called()
        self.assertEqual(script.config.task_call.call_count, 5)

    def test_disabling_limit_releases_matching_cooldown(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 0
        tomorrow = datetime.now().replace(microsecond=0) + timedelta(days=1)
        script.task_restart_delays = {'Commission': tomorrow}
        script.config.cross_get.return_value = tomorrow

        self.run_tasks(script, ['Commission'])

        self.assertEqual(script.task_restart_delays, {})
        script.config.cross_set.assert_called_once_with(
            'Commission.Scheduler.NextRun',
            script.config.cross_set.call_args.args[1],
        )
        self.assertLess(script.config.cross_set.call_args.args[1], tomorrow)
        script.config.task_call.assert_not_called()
        script.commission.assert_called_once_with()

    def test_disabling_limit_keeps_user_rescheduled_task(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 0
        tomorrow = datetime.now().replace(microsecond=0) + timedelta(days=1)
        script.task_restart_delays = {'Commission': tomorrow}
        script.config.cross_get.return_value = tomorrow + timedelta(hours=3)

        self.run_tasks(script, ['Commission'])

        self.assertEqual(script.task_restart_delays, {})
        script.config.task_call.assert_not_called()

    def test_disabling_limit_does_not_touch_task_switch(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 0
        tomorrow = datetime.now().replace(microsecond=0) + timedelta(days=1)
        script.task_restart_delays = {'Commission': tomorrow}
        script.config.cross_get.return_value = tomorrow

        self.run_tasks(script, ['Commission'])

        # 直接改排期，不经过 task_call()，避免接管模式把任务塞进队列。
        script.config.task_call.assert_not_called()
        script.config.cross_set.assert_called_once()
        self.assertNotIn('Commission', script.task_restart_delays)

    def test_disabling_limit_releases_unselected_cooldowns(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 0
        tomorrow = datetime.now().replace(microsecond=0) + timedelta(days=1)
        script.task_restart_delays = {'Commission': tomorrow, 'Research': tomorrow}
        script.config.cross_get.return_value = tomorrow

        self.run_tasks(script, ['Commission'])

        self.assertEqual(script.task_restart_delays, {})
        keys = sorted(
            call_args.args[0]
            for call_args in script.config.cross_set.call_args_list
            if call_args.args and str(call_args.args[0]).endswith('Scheduler.NextRun')
        )
        self.assertEqual(keys, ['Commission.Scheduler.NextRun', 'Research.Scheduler.NextRun'])

    def test_disabling_limit_clears_cooldown_before_counting_failure(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 0
        script.task_restart_record = {'Commission': 2}
        script.task_restart_delays = {'Commission': datetime.now() + timedelta(hours=1)}

        self.assertFalse(script._record_task_restart('Commission', 'recoverable'))

        self.assertEqual(script.task_restart_record, {})
        self.assertEqual(script.task_restart_delays, {})

    def test_failed_restart_task_is_never_deferred(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 2
        script.restart.side_effect = GameNotRunningError('无法启动')
        self.run_tasks(script, ['Restart'] * 5)
        self.assertEqual(script.restart.call_count, 5)
        self.assertEqual(script.config.task_call.call_args_list, [call('Restart')] * 5)
        script.config.task_delay.assert_not_called()
        self.assertNotIn('Restart', script.task_restart_record)
        self.assertNotIn('Restart', script.task_restart_delays)

    def test_restart_bypasses_stale_cooldown_in_all_scheduler_modes(self):
        for mode in ('native', 'enhance', 'takeover'):
            with self.subTest(mode=mode):
                script = self.make_script()
                script.config.Error_TaskRestartLimit = 1
                script.task_restart_record = {'Restart': 3, 'Commission': 2}
                deadline = datetime.now() + timedelta(days=1)
                script.task_restart_delays = {'Restart': deadline, 'Commission': deadline}
                script.__dict__['_program_runtime'] = Mock(mode=mode)
                script.wait_until = Mock()
                self.run_tasks(script, ['Restart'])
                script.restart.assert_called_once_with()
                script.config.task_delay.assert_not_called()
                script.wait_until.assert_not_called()
                self.assertEqual(script.task_restart_record, {'Commission': 2})
                self.assertEqual(script.task_restart_delays, {'Commission': deadline})

    def test_restart_global_failures_keep_recovering_emulator_and_game(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 2
        script.device.stuck_record_clear.side_effect = EmulatorNotRunningError('设备离线')
        self.run_tasks(script, ['Restart'] * 4)
        self.assertEqual(script._try_restart_emulator.call_count, 4)
        self.assertEqual(script.config.task_call.call_args_list, [call('Restart')] * 4)
        script.config.task_delay.assert_not_called()
        self.assertEqual(script.task_restart_record, {})
        self.assertEqual(script.task_restart_delays, {})

    def test_restart_failed_results_still_escalate_to_emulator_recovery(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.run = Mock(return_value=False)
        self.run_tasks(script, ['Restart'] * 3)
        script._try_restart_emulator.assert_called_once_with()
        script.config.task_call.assert_called_once_with('Restart')
        script.config.task_delay.assert_not_called()

    def test_custom_dispatch_cannot_bypass_cooldown_and_resumes_after_deadline(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 3
        now = datetime(2026, 10, 1, 12)
        deadline = datetime(2026, 10, 2)
        script.task_restart_delays['Commission'] = deadline
        runtime = script.__dict__['_program_runtime'] = Mock(mode='takeover')
        script.wait_until = Mock()
        with patch('alas.current_time', return_value=now):
            self.run_tasks(script, ['Commission'])
        script.commission.assert_not_called()
        runtime.task_finished.assert_called_once_with('Commission', False)
        script.wait_until.assert_called_once_with(now + timedelta(seconds=4))
        with patch('alas.current_time', return_value=deadline):
            self.run_tasks(script, ['Commission'])
        script.commission.assert_called_once_with()
        self.assertEqual(script.task_restart_delays, {})

    def test_global_failure_after_task_selection_counts_toward_limit(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 2
        script.device.stuck_record_clear.side_effect = RuntimeError('设备故障')
        tomorrow = datetime.now() + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.run_tasks(script, ['Commission', 'Commission', 'Commission'])
        script.config.task_delay.assert_called_once_with(target=tomorrow, task='Commission')
        self.assertEqual(script._try_restart_emulator.call_count, 2)
        self.assertEqual(script.config.task_call.call_args_list, [call('Restart')] * 3)

    def test_global_device_failure_recovers_without_deferring_business_task(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.device.stuck_record_clear.side_effect = EmulatorNotRunningError('设备离线')
        recovery = Mock()
        recovery.attach_mock(script._try_restart_emulator, 'emulator')
        recovery.attach_mock(script.config.task_call, 'game')
        recovery.attach_mock(script.config.task_delay, 'defer')
        tomorrow = datetime.now() + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.run_tasks(script, ['Commission'])
        self.assertEqual(recovery.mock_calls, [
            call.emulator(notify_offline=True), call.game('Restart'),
        ])
        self.assertEqual(script.task_restart_record, {})

    def test_main_continues_when_resource_observation_cannot_get_write_lock(self):
        from module.log_res import LogRes
        from module.scheduler.store import ProgramStore
        from module.persistence.write_queue import write_queue

        directory = Path(self.enterContext(TemporaryDirectory())) / 'config'
        store = ProgramStore(directory)
        store.database.ensure_ready()
        profile = directory / 'testpilot.json'
        profile.write_text('{}', encoding='utf-8')
        script = self.make_script()
        script.config.config_name = 'testpilot'
        script.config.task.command = 'Main'
        script.config.data = {'Dashboard': {'Oil': {'Value': 123, 'Record': None}}}
        script.config.modified = {}
        recorder = LogRes(script.config)
        script.main = lambda: setattr(recorder, 'Oil', 456)

        with patch('module.config.utils.filepath_config', return_value=profile), \
                patch('module.statistics.resource_flow.observe_async') as ledger, \
                patch.object(LogRes, '_record_all_resource_snapshot') as snapshot, \
                patch.object(write_queue, '_schedule'), store.database.transaction():
            self.assertIs(script.run('main'), True)
            self.assertEqual({}, store.observations('testpilot'))
            self.assertGreater(write_queue.pending(), 0)

        self.assertEqual(456, script.config.modified['Dashboard.Oil.Value'])
        self.assertTrue(write_queue.flush())
        self.assertEqual(456, store.observations('testpilot')['Oil']['Value'])
        ledger.assert_called_once()
        snapshot.assert_called_once_with({'Oil': 456})
        script.config.task_call.assert_not_called()
        script._try_restart_emulator.assert_not_called()
        self.assertEqual({}, script.task_restart_record)

    def test_global_failure_preserves_sensitive_task_protection(self):
        for strict, sensitive in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(strict=strict, sensitive=sensitive):
                script = self.make_script(strict=strict, sensitive=sensitive)
                script.config.Error_TaskRestartLimit = 1
                script.device.stuck_record_clear.side_effect = RuntimeError('任务初始化失败')
                tomorrow = datetime.now() + timedelta(days=1)
                with patch('alas.get_server_next_update', return_value=tomorrow):
                    if strict and sensitive:
                        with self.assertRaises(SystemExit) as caught:
                            self.run_tasks(script, ['OpsiCrossMonth'])
                        self.assertEqual(caught.exception.code, 1)
                        script._try_restart_emulator.assert_not_called()
                        script.config.task_call.assert_not_called()
                        script.config.task_delay.assert_not_called()
                    else:
                        self.run_tasks(script, ['OpsiCrossMonth'])
                        script._try_restart_emulator.assert_called_once_with()
                        script.config.task_call.assert_called_once_with('Restart')
                        script.config.task_delay.assert_not_called()
                        self.assertEqual(script.task_restart_record, {'OpsiCrossMonth': 1})

    def test_notification_failure_does_not_undo_deferral(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.task_restart_record['Commission'] = 1
        self.notify.side_effect = RuntimeError('推送失败')
        tomorrow = datetime.now() + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.assertTrue(script._record_task_restart('Commission', 'recoverable'))
        self.assertEqual(script.task_restart_delays['Commission'], tomorrow)
        self.webui.assert_called_once()
        self.assertEqual(self.webui.call_args.args, ('test',))
        self.assertEqual(self.webui.call_args.kwargs['title'], '任务已延后至次日')

    def test_webui_notification_failure_does_not_undo_deferral_or_push(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.task_restart_record['Commission'] = 1
        self.webui.side_effect = RuntimeError('WebUI 通知失败')
        tomorrow = datetime.now() + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.assertTrue(script._record_task_restart('Commission', 'recoverable'))
        self.assertEqual(script.task_restart_delays['Commission'], tomorrow)
        self.notify.assert_called_once()
        self.webui.assert_called_once()

    def test_failed_results_allow_full_emulator_restart_budget_and_retries(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 2
        script.run = Mock(return_value=False)
        tomorrow = datetime.now() + timedelta(days=1)
        with patch('alas.get_server_next_update', return_value=tomorrow):
            self.run_tasks(script, ['Commission'] * 9)
        self.assertEqual(script._try_restart_emulator.call_count, 2)
        script.config.task_delay.assert_called_once_with(target=tomorrow, task='Commission')

    def test_midnight_deferral_is_always_in_the_future(self):
        script = self.make_script()
        script.config.Error_TaskRestartLimit = 1
        script.task_restart_record['Commission'] = 1
        now = datetime(2026, 10, 1)
        with (patch('alas.current_time', return_value=now),
              patch('alas.get_server_next_update', return_value=now) as next_update):
            script._record_task_restart('Commission', False)
        next_update.assert_called_once_with('00:00')
        script.config.task_delay.assert_called_once_with(
            target=now + timedelta(days=1), task='Commission')

    def test_force_scheduled_restart_skips_error_log_notifications_and_failure_counts(self):
        """运行监护触发的强制定时重启不保存错误日志、不计入报错、不发错误推送。"""
        for error_type in (EmulatorNotRunningError, GameNotRunningError, RequestHumanTakeover):
            for handle_error in (True, False):
                with self.subTest(error=error_type.__name__, handle_error=handle_error):
                    self.logger.reset_mock()
                    self.notify.reset_mock()
                    self.webui.reset_mock()
                    script = self.make_script()
                    script.config.Error_HandleError = handle_error
                    script.config.Scheduler_PushNotification = True
                    script.config.Error_TaskRestartLimit = 2
                    script.failure_record['Commission'] = 1
                    script._emulator_op_with_timeout = Mock()

                    def interrupt_task():
                        with patch('module.device.platform.Platform'):
                            script._watchdog_recover(
                                14400, reason='force_scheduled_restart', task_name='Commission',
                            )
                        raise error_type('模拟强制定时重启导致的连接断开')

                    script.commission.side_effect = interrupt_task

                    result = self.run_tasks(script, ['Commission'])

                    self.assertIsNone(result)
                    script.save_error_log.assert_not_called()
                    self.logger.error_context.assert_not_called()
                    self.logger.exception_context.assert_not_called()
                    self.logger.critical.assert_not_called()
                    self.notify.assert_not_called()
                    self.webui.assert_not_called()
                    script._try_restart_emulator.assert_called_once_with(planned=True)
                    script.config.task_call.assert_called_once_with('Restart')
                    self.assertEqual(script.failure_record['Commission'], 1)
                    self.assertEqual(script.task_restart_record, {})
                    self.assertEqual(script.consecutive_adb_offline, 0)
                    script._record_daily_summary_task_finish.assert_called_once()
                    self.assertEqual(
                        script._record_daily_summary_task_finish.call_args.args[1],
                        'scheduled_restart',
                    )

    def test_force_scheduled_restart_does_not_mask_script_or_unknown_errors(self):
        """计划中断标记不得吞掉 ScriptError、业务识别异常或未知脚本错误。"""
        for error_type in (ScriptError, RuntimeError, GameStuckError, HardNotSatisfied):
            with self.subTest(error=error_type.__name__):
                script = self.make_script()
                script._emulator_op_with_timeout = Mock()
                with patch('module.device.platform.Platform'):
                    script._watchdog_recover(
                        14400, reason='force_scheduled_restart', task_name='Commission',
                    )
                script.commission.side_effect = error_type('真实异常')

                outcome = script.run('Commission')

                self.assertEqual(outcome, 'recoverable')
                script.save_error_log.assert_called_once_with()

    def test_force_scheduled_restart_completes_at_next_loop_if_task_finishes_first(self):
        """任务在断连前自然结束时，下一轮主循环直接消费计划重启标记，避免下一任务报错。"""
        script = self.make_script()
        script._emulator_op_with_timeout = Mock()

        def finish_right_after_stop():
            with patch('module.device.platform.Platform'):
                script._watchdog_recover(
                    14400, reason='force_scheduled_restart', task_name='Commission',
                )

        script.commission.side_effect = finish_right_after_stop
        script.get_next_task = Mock(side_effect=['Commission'])
        script.stop_event = Mock()
        script.stop_event.is_set.side_effect = [False, False, True]

        script.loop()

        script.save_error_log.assert_not_called()
        self.notify.assert_not_called()
        self.webui.assert_not_called()
        script._try_restart_emulator.assert_called_once_with(planned=True)
        script.config.task_call.assert_called_once_with('Restart')

    def test_force_scheduled_restart_global_disconnect_skips_error_log_and_backoff(self):
        """强制定时重启在 run() 外层触发设备离线时，同样不记为全局失败也不退避。"""
        script = self.make_script()
        script.config.Error_HandleError = False
        script._emulator_op_with_timeout = Mock()
        with patch('module.device.platform.Platform'):
            script._watchdog_recover(
                14400, reason='force_scheduled_restart', task_name='Commission',
            )
        script.device.stuck_record_clear.side_effect = EmulatorNotRunningError('设备离线')

        # 跳过顶部主动消费，专门验证 loop() 外层异常分支的兜底保护。
        orig_consume = script._consume_scheduled_restart
        calls = [0]

        def consume_on_exc(exc=None):
            calls[0] += 1
            if exc is None and calls[0] == 1:
                return None
            return orig_consume(exc)

        script._consume_scheduled_restart = consume_on_exc
        self.run_tasks(script, ['Commission'])

        script.save_error_log.assert_not_called()
        self.logger.exception_context.assert_not_called()
        self.sleep.assert_not_called()
        script._try_restart_emulator.assert_called_once_with(planned=True)
        script.config.task_call.assert_called_once_with('Restart')

    def test_force_scheduled_restart_busy_cancels_pending_marker(self):
        """监护停止模拟器因启停互斥被跳过时，撤销计划中断标记，不影响后续真实报错。"""
        script = self.make_script()
        script._emulator_op_with_timeout = Mock(side_effect=EmulatorOpBusy('busy'))
        with patch('module.device.platform.Platform'):
            script._watchdog_recover(
                14400, reason='force_scheduled_restart', task_name='Commission',
            )
        script.commission.side_effect = EmulatorNotRunningError('后续真实掉线')

        self.assertEqual(script.run('Commission'), 'recoverable')
        script.save_error_log.assert_called_once_with()

    def test_planned_restart_emulator_does_not_increment_offline_counter_or_warn(self):
        """计划重启模拟器不累计离线次数、不触发深度重启，也不输出 EmulatorNotRunningError 告警。"""
        script = self.make_script()
        del script.__dict__['_try_restart_emulator']
        script.config.Error_AdbOfflineThreshold = 1
        script.config.EmulatorManagement_DeepRestartAfterFailures = 1
        script.consecutive_adb_offline = 0
        script._emulator_op_with_timeout = Mock(return_value=True)

        self.assertTrue(script._try_restart_emulator(planned=True))
        self.assertEqual(script.consecutive_adb_offline, 0)
        self.logger.warning.assert_not_called()
        self.sleep.assert_called_once_with(5)
        start_partial = script._emulator_op_with_timeout.call_args_list[1].args[0]
        self.assertEqual(start_partial.keywords, {'deep': False, 'failures': 0})


if __name__ == '__main__':
    unittest.main()
