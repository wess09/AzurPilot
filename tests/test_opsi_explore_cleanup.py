"""独立普通海域补扫、日志中的全球地图卡死及断点恢复回归。"""
import json
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from module.config.config import AzurLaneConfig, TaskEnd
from module.config.redirect_utils.utils import opsi_explore_cleanup_state_redirect
from module.exception import GameStuckError, GameTooManyClickError, MapDetectionError
from module.os.globe_operation import GlobeOperation
from module.os.map import OSMap
from module.os.map_base import OSCampaignMap
from module.os.tasks.explore import OpsiExplore
from module.os.tasks.explore_cleanup import OpsiExploreCleanup
from module.campaign.os_run import OSCampaignRun

RESET = datetime(2026, 11, 1)
RESET_CYCLE = '2026-11-01T00:00:00+08:00'
LEGACY_RESET = '2026-10-31T08:00:00'


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('module.os.tasks.explore_cleanup.get_os_next_reset', return_value=RESET))
        self.enterContext(patch('module.os.tasks.explore_cleanup.get_os_reset_cycle', return_value=RESET_CYCLE))

    def state(self):
        return dict(reset=RESET_CYCLE, phase='cleanup', order=[44, 24, 22], next=0, attempts=0)

    def runner(self, state=None, progress='已完成百分之100.00', month=None):
        runner = OpsiExploreCleanup.__new__(OpsiExploreCleanup)
        values = {'OpsiExplore.OpsiExplore.ExploreProgress': progress,
                  'OpsiExplore.OpsiExplore.MeowfficerCleanupState': month}
        runner.config = SimpleNamespace(
            OpsiExploreCleanup_State=state, OpsiExploreCleanup_Progress='',
            OpsiFleet_Fleet=1, OS_EXPLORE_FILTER='44 > 24 > 22',
            cross_get=lambda keys, default=None: values.get(keys, default),
            multi_set=nullcontext, check_task_switch=Mock(),
            task_delay=Mock(), task_call=Mock(), task_stop=Mock(side_effect=TaskEnd),
        )
        runner.calls = []
        def enter(zone, **kwargs):
            self.assertEqual(kwargs, {'types': 'DANGEROUS', 'force_enter': True})
            runner.calls.append(('enter', zone))
            runner.zone = SimpleNamespace(zone_id=zone)
        runner.globe_goto = enter
        runner.fleet_set = Mock()
        runner.fleet_selector = SimpleNamespace(get=lambda: 1)
        runner.map = SimpleNamespace(camera_data=[1, 2])
        runner.map_init = lambda **kw: runner.calls.append(('init', runner.zone.zone_id))
        runner.full_scan = Mock(side_effect=AssertionError('大世界补扫不能调用普通战役扫描'))
        runner.map_rescan = lambda **kw: runner.calls.append(('rescan', runner.zone.zone_id)) or True
        runner.clear_question_any_fleet = lambda: runner.calls.append(('radar', runner.zone.zone_id))
        runner.os_map_goto_globe = Mock()
        return runner

    def test_full_pipeline_uses_ordinary_zones_and_own_progress(self):
        runner = self.runner()
        with self.assertRaises(TaskEnd):
            runner.os_explore_cleanup()
        self.assertEqual(runner.calls, [(stage, zone) for zone in [44, 24, 22]
                                      for stage in ['enter', 'rescan', 'radar']])
        self.assertEqual(runner.config.OpsiExploreCleanup_State['phase'], 'done')
        self.assertEqual(runner.config.OpsiExploreCleanup_Progress, '已补扫 3/3')
        self.assertEqual(runner.config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress'), '已完成百分之100.00')
        self.assertFalse(runner._opsi_meowfficer_cleanup)
        runner.config.task_delay.assert_called_once_with(target=RESET)

    def test_world_rescan_visits_all_camera_positions_without_spawn_data(self):
        map_ = OSCampaignMap()
        map_.shape = 'H8'
        self.assertEqual(map_.spawn_data_stack, [])
        runner = SimpleNamespace(
            map=map_, camera=(0, 0), zone=SimpleNamespace(is_port=False),
            config=SimpleNamespace(OpsiFleet_Fleet=1), _opsi_meowfficer_cleanup=True,
            _solved_fleet_mechanism=False, _solved_map_event=set(), is_in_task_explore=True,
            fleet_set=Mock(), map_data_init=Mock(), map_init=Mock(), handle_info_bar=Mock(),
            update=Mock(), focus_to=Mock(), focus_to_grid_center=Mock(),
            map_rescan_current=Mock(return_value=False),
        )
        runner.map_rescan_once = lambda **kw: OSMap.map_rescan_once(runner, **kw)
        self.assertTrue(OSMap.map_rescan(runner, rescan_mode='full'))
        expected = map_.camera_data.sort_by_camera_distance(runner.camera)
        self.assertEqual(runner.focus_to.call_args_list,
                         [call(grid, swipe_limit=(6, 5)) for grid in expected])
        self.assertEqual(runner.map_rescan_current.call_count, len(expected) + 1)

    def test_failed_world_scan_preserves_checkpoint_and_skips_radar(self):
        for failure in (False, MapDetectionError('扫描失败')):
            runner = self.runner(self.state())
            runner.map_rescan = Mock(return_value=failure if failure is False else None,
                                     side_effect=failure if isinstance(failure, Exception) else None)
            runner.clear_question_any_fleet = Mock()
            with self.assertRaises((GameStuckError, MapDetectionError)):
                runner.os_explore_cleanup()
            self.assertEqual(runner.config.OpsiExploreCleanup_State['next'], 0)
            self.assertEqual(runner.config.OpsiExploreCleanup_State['attempts'], 1)
            runner.clear_question_any_fleet.assert_not_called()
            runner.os_map_goto_globe.assert_not_called()

    def test_incomplete_exploration_never_enters_any_zone(self):
        for progress in ('已完成百分之99.00', '', None):
            runner = self.runner(progress=progress)
            with self.assertRaises(TaskEnd):
                runner.os_explore_cleanup()
            self.assertEqual(runner.calls, [])
            runner.config.task_delay.assert_called_once_with(server_update=True)

    def test_gate_runs_before_initializing_game(self):
        wrapper = OSCampaignRun.__new__(OSCampaignRun)
        wrapper.config = self.runner(progress='').config
        wrapper._run_opsi_task_with_ap_overflow_guard = Mock()
        with self.assertRaises(TaskEnd):
            wrapper.opsi_explore_cleanup()
        wrapper._run_opsi_task_with_ap_overflow_guard.assert_not_called()

    def test_done_month_does_not_initialize_or_repeat(self):
        state = self.state()
        state['phase'] = 'done'
        wrapper = OSCampaignRun.__new__(OSCampaignRun)
        wrapper.config = self.runner(state).config
        wrapper._run_opsi_task_with_ap_overflow_guard = Mock()
        with self.assertRaises(TaskEnd):
            wrapper.opsi_explore_cleanup()
        wrapper._run_opsi_task_with_ap_overflow_guard.assert_not_called()

    def test_restart_resumes_unfinished_zone(self):
        runner = self.runner(self.state())
        normal_enter = runner.globe_goto
        def fail_second(zone, **kwargs):
            if zone == 24:
                raise MapDetectionError('识别失败')
            normal_enter(zone, **kwargs)
        runner.globe_goto = fail_second
        with self.assertRaises(MapDetectionError):
            runner.os_explore_cleanup()
        stored = json.loads(json.dumps(runner.config.OpsiExploreCleanup_State))
        self.assertEqual((stored['next'], stored['attempts']), (1, 1))
        restarted = self.runner(stored)
        with self.assertRaises(TaskEnd):
            restarted.os_explore_cleanup()
        self.assertEqual([zone for stage, zone in restarted.calls if stage == 'enter'], [24, 22])

    def test_repeated_restarts_retry_unfinished_zone_and_can_finish(self):
        stored = dict(self.state(), next=1)
        for attempt in range(1, 4):
            runner = self.runner(stored)
            runner.map_rescan = Mock(side_effect=GameTooManyClickError('自律寻敌启动失败'))
            with self.assertRaises(GameTooManyClickError):
                runner.os_explore_cleanup()
            stored = json.loads(json.dumps(runner.config.OpsiExploreCleanup_State))
            self.assertEqual((stored['next'], stored['attempts']), (1, attempt))
            self.assertEqual(runner.calls, [('enter', 24)])
            self.assertFalse(runner._opsi_meowfficer_cleanup)
            runner.os_map_goto_globe.assert_not_called()
        restarted = self.runner(stored)
        with self.assertRaises(TaskEnd):
            restarted.os_explore_cleanup()
        self.assertEqual([zone for stage, zone in restarted.calls if stage == 'enter'], [24, 22])
        self.assertEqual(restarted.config.OpsiExploreCleanup_State,
                         dict(self.state(), next=3, phase='done'))

    def test_existing_exhausted_checkpoint_resumes_without_manual_reset(self):
        for attempts in (3, 8):
            with self.subTest(attempts=attempts):
                runner = self.runner(dict(self.state(), reset=LEGACY_RESET, next=1, attempts=attempts))
                with self.assertRaises(TaskEnd):
                    runner.os_explore_cleanup()
                self.assertEqual([zone for stage, zone in runner.calls if stage == 'enter'], [24, 22])
                self.assertEqual(runner.config.OpsiExploreCleanup_State,
                                 dict(self.state(), reset=LEGACY_RESET, next=3, phase='done'))

    def test_new_month_resets_own_progress_and_rejects_stale_100_percent(self):
        state = self.state()
        state.update(reset='2026-10-01T00:00:00', phase='done')
        runner = self.runner(state, month={'reset': '2026-10-01T00:00:00'})
        runner.config.OpsiExploreCleanup_Progress = '已补扫 3/3'
        with self.assertRaises(TaskEnd):
            runner.os_explore_cleanup()
        self.assertIsNone(runner.config.OpsiExploreCleanup_State)
        self.assertEqual(runner.config.OpsiExploreCleanup_Progress, '')
        self.assertEqual(runner.calls, [])

    def test_exit_failure_does_not_advance_checkpoint(self):
        runner = self.runner(self.state())
        runner.os_map_goto_globe.side_effect = GameStuckError('退出失败')
        with self.assertRaises(GameStuckError):
            runner.os_explore_cleanup()
        self.assertEqual(runner.config.OpsiExploreCleanup_State['next'], 0)

    def test_real_configuration_retains_checkpoint_and_migrates_old_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cleanup-test.json'
            data = json.loads(Path('config/template.json').read_text(encoding='utf-8'))
            del data['OpsiExploreCleanup']
            data['OpsiExplore']['OpsiExplore'].update(MeowfficerCleanup=True, MeowfficerCleanupState=self.state())
            data['OpsiExplore']['OpsiFleet']['Fleet'] = 3
            path.write_text(json.dumps(data), encoding='utf-8')
            with patch('module.config.config.filepath_config', return_value=str(path)), \
                    patch('module.config.config_updater.filepath_config', return_value=str(path)):
                config = AzurLaneConfig('cleanup-test', task='OpsiExploreCleanup')
                self.assertTrue(config.Scheduler_Enable)
                self.assertEqual(config.OpsiFleet_Fleet, 3)
                self.assertEqual(config.OpsiExploreCleanup_State, self.state())
                state = self.state()
                state.update(next=2, attempts=1)
                config.OpsiExploreCleanup_State = state
                restarted = AzurLaneConfig('cleanup-test', task='OpsiExploreCleanup')
                self.assertEqual(restarted.OpsiExploreCleanup_State, state)

    def test_exploration_month_marker_is_not_migrated_as_cleanup_state(self):
        self.assertIsNone(opsi_explore_cleanup_state_redirect({'reset': RESET.isoformat(), 'phase': 'explore'}))
        self.assertIsNone(opsi_explore_cleanup_state_redirect({'reset': RESET.isoformat(), 'phase': 'done'}))
        self.assertIsNone(opsi_explore_cleanup_state_redirect({
            'reset': RESET.isoformat(), 'phase': 'explore', 'deferred': [102, 106],
            'retry': {'stage': 'final', 'queue': [102], 'locked': [106], 'failed': [], 'progressed': False},
        }))
        self.assertIsNone(opsi_explore_cleanup_state_redirect({
            'reset': RESET.isoformat(), 'phase': 'done', 'skipped': [143],
        }))

    def test_cleanup_skips_unfinished_zones_from_monthly_or_smart_explore(self):
        # 传统每月开荒最终跳过的海域在独立事件补扫中被排除
        runner = self.runner(month={'reset': RESET_CYCLE, 'phase': 'done', 'skipped': [24]})
        with self.assertRaises(TaskEnd):
            runner.os_explore_cleanup()
        self.assertEqual([zone for stage, zone in runner.calls if stage == 'enter'], [44, 22])
        self.assertEqual(runner.config.OpsiExploreCleanup_Progress, '已补扫 2/2')

        # 智能开荒最终跳过的海域同样在独立事件补扫中被排除，而旧月份的 skipped 不影响新月份
        smart_runner = self.runner(month={'reset': RESET_CYCLE, 'phase': 'done'})
        values = {
            'OpsiExplore.OpsiExplore.ExploreProgress': '已完成百分之100.00',
            'OpsiExplore.OpsiExplore.MeowfficerCleanupState': {'reset': RESET_CYCLE, 'phase': 'done'},
            'OpsiScheduling.Storage.Storage.SmartExplore': {'reset': RESET_CYCLE, 'phase': 'done', 'skipped': [44]},
        }
        smart_runner.config.cross_get = lambda keys, default=None: values.get(keys, default)
        with self.assertRaises(TaskEnd):
            smart_runner.os_explore_cleanup()
        self.assertEqual([zone for stage, zone in smart_runner.calls if stage == 'enter'], [24, 22])

    @patch('module.os.tasks.explore.get_os_reset_cycle', return_value=RESET_CYCLE)
    @patch('module.os.tasks.explore.get_os_next_reset', return_value=RESET)
    def test_exploration_with_legacy_marker_only_schedules_independent_cleanup(self, reset, cycle):
        runner = OpsiExplore.__new__(OpsiExplore)
        runner.config = SimpleNamespace(
            OpsiExplore_MeowfficerCleanupState=dict(reset=LEGACY_RESET, phase='explore'), multi_set=nullcontext,
            task_delay=Mock(), task_call=Mock(), task_stop=Mock(side_effect=TaskEnd))
        with self.assertRaises(TaskEnd):
            runner._os_explore_end()
        self.assertEqual(runner.config.OpsiExplore_ExploreProgress, '已完成百分之100.00')
        self.assertEqual(runner.config.OpsiExplore_MeowfficerCleanupState, dict(reset=RESET_CYCLE, phase='done'))
        runner.config.task_call.assert_any_call('OpsiExploreCleanup', force_call=False)

    def test_initialization_skips_unnecessary_battles(self):
        runner = self.runner()
        runner.config.task = SimpleNamespace(command='OpsiExploreCleanup')
        runner.config.override = Mock()
        runner.config.cross_get = Mock(return_value=22)
        runner.is_in_map = lambda: True
        runner.is_in_special_zone = lambda: False
        runner.zone = SimpleNamespace(zone_id=44)
        for name in ('zone_init', 'hp_reset', 'handle_after_auto_search', 'handle_current_fleet_resolve', 'run_first_auto_search'):
            setattr(runner, name, Mock())
        runner.os_init()
        runner.run_first_auto_search.assert_not_called()

    def test_already_unpinned_globe_returns_without_stalling(self):
        def loop():
            yield None
            raise GameStuckError('循环未退出')
        runner = SimpleNamespace(loop=loop, is_in_globe=lambda: True, handle_zone_pinned=Mock(return_value=False),
                                 record_globe_suppressed_zones=Mock())
        with patch('module.os.globe_operation.Timer', return_value=SimpleNamespace(start=lambda: SimpleNamespace(reached=lambda: True))):
            GlobeOperation.os_map_goto_globe(runner)
        runner.handle_zone_pinned.assert_called_once()

    def navigation_runner(self, pinned):
        runner = SimpleNamespace(
            zone=44, name_to_zone=lambda zone: zone, is_in_special_zone=lambda: False,
            is_in_map=lambda: False, globe_update=Mock(), globe_focus_to=Mock(),
            zone_type_select=Mock(), get_zone_pinned_name=lambda: pinned, globe_enter=Mock())
        runner.zone_init = lambda: setattr(runner, 'zone', 44)
        return runner

    def test_force_entry_enters_ordinary_zone_even_when_current_zone_matches(self):
        runner = self.navigation_runner('DANGEROUS')
        self.assertTrue(OSMap.globe_goto(runner, 44, types='DANGEROUS', force_enter=True))
        runner.globe_enter.assert_called_once_with(44)
        runner.zone_type_select.assert_called_once_with(types='DANGEROUS')

    def test_ordinary_zone_entry_never_falls_back_to_safe(self):
        runner = self.navigation_runner('SAFE')
        with self.assertRaises(GameStuckError):
            OSMap.globe_goto(runner, 44, types='DANGEROUS', force_enter=True)
        runner.globe_enter.assert_not_called()

    def test_cleanup_scans_all_existing_event_types(self):
        runner = SimpleNamespace(_opsi_meowfficer_cleanup=True, _solved_map_event=set(), is_in_task_explore=True)
        runner.view = SimpleNamespace(select=Mock(return_value=[]))
        self.assertFalse(OSMap.map_rescan_current(runner))
        self.assertEqual(runner.view.select.call_args_list, [call(**{key: True}) for key in (
            'is_exploration_container', 'is_exploration_reward', 'is_akashi',
            'is_scanning_device', 'is_logging_tower', 'is_fleet_mechanism')])

    def test_cleanup_scans_all_fleets_after_first_event(self):
        runner = SimpleNamespace(
            _opsi_meowfficer_cleanup=True, _solved_map_event=set(), config=SimpleNamespace(OpsiFleet_Fleet=1),
            zone=SimpleNamespace(is_port=False), device=SimpleNamespace(image=None, screenshot=Mock()),
            radar=SimpleNamespace(predict_question=Mock(return_value=(0, -1))))
        current = [1]
        runner.fleet_set = Mock(side_effect=lambda fleet: current.__setitem__(0, fleet))
        runner.fleet_selector = SimpleNamespace(get=lambda: current[0])
        runner.clear_question = Mock(side_effect=lambda **kw: runner._solved_map_event.add('is_logging_tower'))
        runner.map_rescan = Mock(return_value=True)
        self.assertTrue(OSMap.clear_question_any_fleet(runner))
        self.assertEqual(runner.fleet_set.call_args_list, [call(fleet) for fleet in (1, 2, 3, 4)])

    def test_cleanup_does_not_use_hazard_one_fixed_patrol_coordinates(self):
        OSMap._execute_fixed_patrol_scan(SimpleNamespace(_opsi_meowfficer_cleanup=True), ExecuteFixedPatrolScan=True)


class MonthlyExploreTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('module.os.tasks.explore.get_os_next_reset', return_value=RESET))
        self.enterContext(patch('module.os.tasks.explore.get_os_reset_cycle', return_value=RESET_CYCLE))
        self.enterContext(patch('module.os.tasks.smart_explore.get_os_reset_cycle', return_value=RESET_CYCLE))

    def make_runner(self, filter_str='44 > 106 > 102 > 143', last_zone=0, state=None):
        runner = OpsiExplore.__new__(OpsiExplore)
        runner._solved_map_event = set()
        runner.config = SimpleNamespace(
            OS_EXPLORE_FILTER=filter_str,
            OpsiExplore_LastZone=last_zone,
            OpsiExplore_ExploreProgress='',
            OpsiExplore_MeowfficerCleanupState=state,
            OpsiExplore_SpecialRadar=False,
            OpsiExplore_AllowHazard1Leveling=False,
            OpsiFleet_Fleet=1,
            OpsiFleet_Submarine=False,
            Scheduler_NextRun=RESET,
            multi_set=nullcontext,
            cross_get=Mock(return_value=RESET),
            cross_set=Mock(),
            check_task_switch=Mock(),
            task_delay=Mock(),
            task_call=Mock(),
            task_stop=Mock(side_effect=TaskEnd),
        )
        runner.name_to_zone = lambda zone: SimpleNamespace(zone_id=int(zone), region=1)
        runner.zone_nearest_azur_port = Mock(return_value=1)
        for name in ('tuning_sample_use', 'fleet_set', 'os_order_execute', 'handle_after_auto_search',
                     'os_map_goto_globe', 'globe_update', 'globe_focus_to', 'ensure_no_zone_pinned'):
            setattr(runner, name, Mock())
        runner.run_auto_search = Mock(return_value=1)
        return runner

    def test_monthly_explore_port_retry_multipass_unlock_and_final_skip(self):
        from module.os.globe_operation import OSExploreError

        # 顺序：44(已安全) -> 106(首次未解锁跳过，待 102 打通后第 2 轮重打过) ->
        #       102(主遍历延迟，末尾重打第 1 轮经港口重进过并触发复查 106) ->
        #       143(始终无法打通，最终记入 skipped)
        runner = self.make_runner('44 > 106 > 102 > 143')
        unlocked_106 = [False]
        attempts_102 = [0]
        goto_history = []

        def goto_side_effect(zone, **kwargs):
            goto_history.append((zone, kwargs))
            runner.zone = runner.name_to_zone(zone)
            if zone == 1:
                return True
            if zone == 44:
                return False
            if zone == 106 and not unlocked_106[0]:
                raise OSExploreError('海域 106 未解锁')
            return True

        safe_checks = []

        def safe_side_effect():
            current = safe_checks[-1]
            if current == 102:
                attempts_102[0] += 1
                # 主遍历两次均失败（第 1、2 次检查），重打阶段经港口重进后通过（第 3 次失败、第 4 次成功）
                if attempts_102[0] == 4:
                    unlocked_106[0] = True
                    return True
                return False
            if current == 106:
                return unlocked_106[0]
            if current == 143:
                return False
            return True

        runner.globe_goto = Mock(side_effect=goto_side_effect)
        runner.globe_focus_to = Mock(side_effect=lambda z: safe_checks.append(z.zone_id))
        runner.zone_has_safe = Mock(side_effect=safe_side_effect)

        with self.assertRaises(TaskEnd):
            runner.os_explore()

        # 确认过程中从未因 OSExploreError 把 LastZone 清零重跑 44，且最终正常写入 100% 与 skipped=[143]
        self.assertEqual([z for z, _ in goto_history if z == 44], [44])
        self.assertIn((1, {'types': ('SAFE', 'DANGEROUS'), 'refresh': False}), goto_history)
        self.assertEqual(runner.config.OpsiExplore_ExploreProgress, '已完成百分之100.00')
        self.assertEqual(runner.config.OpsiExplore_LastZone, 0)
        self.assertEqual(
            runner.config.OpsiExplore_MeowfficerCleanupState,
            {'reset': RESET_CYCLE, 'phase': 'done', 'skipped': [143]},
        )
        runner.config.task_call.assert_any_call('OpsiExploreCleanup', force_call=False)

    def test_monthly_explore_resumes_deferred_and_retry_across_task_switches(self):
        runner = self.make_runner('44 > 24 > 22')
        outcomes = iter([
            (44, 'uncleared'),
            (24, 'locked'),
            (22, 'cleared'),
            (44, 'cleared'),
            (24, 'cleared'),
        ])

        def fake_explore(r, zone, cb):
            expected_zone, outcome = next(outcomes)
            self.assertEqual(zone, expected_zone)
            if outcome != 'locked':
                cb()
            return outcome

        # 第 1 次切换发生在主遍历 44 延迟之后，第 2 次切换发生在末尾重打完 44、尚余 24 待复查时
        switches = iter([TaskEnd(), None, TaskEnd(), None])
        runner.config.check_task_switch = Mock(side_effect=lambda: (_ for _ in ()).throw(e)
                                                if (e := next(switches)) is not None else None)

        with patch('module.os.tasks.explore.explore_normal_zone_with_port_retry', side_effect=fake_explore):
            with self.assertRaises(TaskEnd):
                runner.os_explore()
            self.assertEqual(runner.config.OpsiExplore_LastZone, 44)
            self.assertEqual(runner.config.OpsiExplore_MeowfficerCleanupState['deferred'], [44])

            with self.assertRaises(TaskEnd):
                runner.os_explore()
            self.assertEqual(runner.config.OpsiExplore_LastZone, 22)
            self.assertEqual(runner.config.OpsiExplore_MeowfficerCleanupState['retry']['queue'], [24])

            with self.assertRaises(TaskEnd):
                runner.os_explore()

        self.assertEqual(runner.config.OpsiExplore_ExploreProgress, '已完成百分之100.00')
        self.assertEqual(runner.config.OpsiExplore_MeowfficerCleanupState, {'reset': RESET_CYCLE, 'phase': 'done'})


if __name__ == '__main__':
    unittest.main()
