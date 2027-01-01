"""三轮智能开荒、黄币补充与月度行动力专购的离线行为验证。"""
import copy
import json
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from module.config.config import AzurLaneConfig, TaskEnd
from module.config.deep import deep_get, deep_set
from module.exception import GameStuckError, GameTooManyClickError
from module.os.map_data import DIC_OS_MAP
from module.os.operation_siren import OperationSiren
from module.os.tasks.smart_explore import SMART_EXPLORE_CONFIG, SMART_EXPLORE_ROUTES, SMART_EXPLORE_ZONES
from module.os.tasks.smart_explore import ACTION_POINT_PURCHASE_CONFIG, smart_explore_enabled
from module.os.tasks.scheduling import OpsiScheduling
from module.os.tasks.task_context import prevent_overflow_context
from module.os.tasks.shop import OpsiShop
from module.os_shop.selector import Selector
from module.os_shop.shop import OSShop
from module.os_handler.action_point import ActionPointLimit
from module.campaign.os_run import OSCampaignRun


RESET = datetime(2026, 11, 1)
RESET_CYCLE = '2026-11-01T00:00:00+08:00'
NEXT_CYCLE = '2026-12-01T00:00:00+08:00'


class Config:
    def __init__(self):
        self.data = {'OpsiScheduling': {
            'Scheduler': {'Enable': True},
            'OpsiScheduling': {'UseSmartSchedulingOperationCoinsPreserve': True,
                               'OperationCoinsPreserve': 40000, 'OperationCoinsReturnThreshold': 20000, 'BuyActionPoint': False},
            'OpsiSmartExplore': {'Enable': True, 'EventCleanup': False},
            'Storage': {'Storage': {'Unrelated': 'keep'}},
        }}
        self.task = SimpleNamespace(command='OpsiScheduling')
        self.modified = {}
        self.OS_ACTION_POINT_PRESERVE = 200
        self.OpsiExploreCleanup_State = None
        self.OpsiExploreCleanup_Progress = ''
        self.multi_set = nullcontext
        self.temporary = lambda **kwargs: nullcontext()
        self.task_call = Mock()
        self.task_delay = Mock()
        self.task_stop = Mock(side_effect=TaskEnd)

    def cross_get(self, keys, default=None):
        return deep_get(self.data, keys, default)

    def cross_set(self, keys, value):
        deep_set(self.data, keys, copy.deepcopy(value))

    def save(self):
        for keys, value in self.modified.items():
            self.cross_set(keys, value)
        self.modified.clear()

    def is_task_enabled(self, task):
        return self.cross_get(f'{task}.Scheduler.Enable', False)


class SmartExploreTests(unittest.TestCase):
    def setUp(self):
        for module in ('smart_explore', 'explore_cleanup', 'scheduling'):
            self.enterContext(patch(f'module.os.tasks.{module}.get_os_next_reset', return_value=RESET))
            self.enterContext(patch(f'module.os.tasks.{module}.get_os_reset_cycle', return_value=RESET_CYCLE))
        self.runner = OperationSiren.__new__(OperationSiren)
        self.runner.config = Config()
        self.runner._execute_hazard1_leveling = Mock()
        self.runner._get_effective_cl1_ap_preserve = Mock(return_value=200)
        self.runner.handle_first_auto_search = Mock()
        self.runner.perform_port_shop_purchase = Mock(return_value=True)
        self.runner._run_with_opsi_task_context = Mock(side_effect=lambda task, func, *a, **kw: func(*a, **kw))
        self.runner._get_scheduling_action_point = Mock(return_value=(2000, 150))
        self.runner.get_yellow_coins = Mock(return_value=70000)
        self.runner.get_routine_yellow_coins = Mock(return_value=70000)
        self.runner._delay_smart_scheduling_for_ap_limit = Mock()
        self.runner._run_smart_explore_node = Mock()
        self.runner.globe_goto = Mock()

    def state(self, first=True, second=False, third=False, immediate=False, decided=True):
        state = dict(reset=RESET_CYCLE, phase='explore', attempts=0,
                     next=[len(route) if done else 0 for route, done in
                           zip(SMART_EXPLORE_ROUTES, (first, second, third))],
                     second_started=immediate, second_decided=decided)
        self.runner._save_smart_explore_state(state)
        return state

    def decide(self, coins=70000, ap=2000):
        return self.runner._run_smart_explore_once(coins, ap, 150)

    def mark_monthly_complete(self):
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.ExploreProgress', '已完成百分之100.00')
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.MeowfficerCleanupState',
                                     {'reset': RESET_CYCLE, 'phase': 'done'})

    def test_current_month_completed_exploration_skips_smart_routes(self):
        self.mark_monthly_complete()
        self.assertFalse(self.decide())
        self.runner._run_smart_explore_node.assert_not_called()
        self.assertIsNone(self.runner._get_smart_scheduling_state_value('SmartExplore'))

    def test_last_month_completed_exploration_does_not_skip_new_month_routes(self):
        self.mark_monthly_complete()
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.MeowfficerCleanupState',
                                     {'reset': datetime(2026, 10, 1).isoformat(), 'phase': 'done'})
        self.assertTrue(self.decide())
        self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], 0)

    def test_monthly_explore_and_smart_explore_are_mutually_exclusive(self):
        self.runner.config.cross_set('OpsiExplore.Scheduler.Enable', True)
        self.assertFalse(smart_explore_enabled(self.runner.config))
        self.assertFalse(self.decide())
        self.assertTrue(self.runner.is_in_opsi_explore())

    def test_purchase_still_works_after_smart_first_round_is_disabled(self):
        self.state()
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'Enable', False)
        self.runner.config.cross_set('OpsiScheduling.OpsiScheduling.UseSmartSchedulingOperationCoinsPreserve', False)
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.assertTrue(self.runner._try_scheduling_action_point_purchase())

    def test_missing_month_marker_cannot_authorize_purchase(self):
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.ExploreProgress', '已完成百分之100.00')
        self.assertFalse(self.runner._try_scheduling_action_point_purchase())

    def test_purchase_setting_migrates_without_overwriting_explicit_new_value(self):
        from module.config.config_updater import ConfigUpdater

        for old_value in (False, True):
            old = {'OpsiScheduling': {'OpsiSmartExplore': {'BuyActionPoint': old_value}}}
            new = ConfigUpdater().config_update(old)
            self.assertEqual(deep_get(new, ACTION_POINT_PURCHASE_CONFIG), old_value)
            self.assertNotIn('BuyActionPoint', new['OpsiScheduling']['OpsiSmartExplore'])
        old['OpsiScheduling']['OpsiScheduling'] = {'BuyActionPoint': False}
        self.assertFalse(deep_get(ConfigUpdater().config_update(old), ACTION_POINT_PURCHASE_CONFIG))

    def test_routes_cover_all_72_normal_zones_once_and_keep_ports(self):
        self.assertEqual(len(SMART_EXPLORE_ZONES), 72)
        self.assertEqual(set(SMART_EXPLORE_ZONES), set(DIC_OS_MAP) - set(range(8)) - {154})
        self.assertEqual(SMART_EXPLORE_ROUTES[0][:5], (0, 44, 24, 42, 22))
        self.assertEqual(SMART_EXPLORE_ROUTES[1], (155, 156, 2, 71, 73, 3, 121))

    def test_only_coin_target_mode_and_enabled_scheduler_can_explore(self):
        for keys in (SMART_EXPLORE_CONFIG + 'Enable', 'OpsiScheduling.Scheduler.Enable',
                     'OpsiScheduling.OpsiScheduling.UseSmartSchedulingOperationCoinsPreserve'):
            with self.subTest(keys=keys):
                self.runner.config.cross_set(keys, False)
                self.assertFalse(self.decide())
                self.runner.config.cross_set(keys, True)
        self.assertTrue(smart_explore_enabled(self.runner.config))

    def test_prevent_overflow_does_not_explore_or_purchase(self):
        self.runner.config.task.command = 'OpsiPreventActionPointOverflow'
        with prevent_overflow_context(self.runner.config):
            self.assertFalse(self.decide())
            self.assertFalse(self.runner._try_scheduling_action_point_purchase())

    def test_first_round_runs_even_with_enough_coins(self):
        self.state(first=False)
        self.assertTrue(self.decide())
        self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], 0)

    def test_leveling_returns_to_map_before_ship_check_even_when_check_skips(self):
        for in_globe in (False, True):
            with self.subTest(in_globe=in_globe):
                calls = []
                self.runner.is_in_globe = Mock(return_value=in_globe)
                self.runner.os_globe_goto_map = Mock(side_effect=lambda: calls.append('map'))
                self.runner.zone_init = Mock(side_effect=lambda: calls.append('zone'))
                self.runner.os_check_leveling = Mock(side_effect=lambda: calls.append('check'))
                self.runner.run_hazard1_leveling_once = Mock(side_effect=lambda **kw: calls.append('leveling'))
                self.runner._run_scheduled_hazard1_leveling(200, fresh_ap=(2000, 150))
                self.assertEqual(calls, (['map', 'zone'] if in_globe else []) + ['check', 'leveling'])
                self.runner.run_hazard1_leveling_once.assert_called_once_with(ap_preserve=200, fresh_ap=(2000, 150))

    def test_smart_force_run_controls_interval_independently_from_monthly_setting(self):
        config = self.runner.config
        config.OpsiExplore_ForceRun = True
        config.OpsiFleet_Fleet = 1
        config.OpsiFleet_Submarine = False
        for method in ('tuning_sample_use', 'fleet_set', 'os_order_execute', 'run_auto_search', 'handle_after_auto_search',
                       'os_map_goto_globe', 'globe_update', 'globe_focus_to', 'ensure_no_zone_pinned'):
            setattr(self.runner, method, Mock())
        self.runner.zone_has_safe = Mock(return_value=True)
        for force, radar in ((False, False), (True, False), (False, True)):
            with self.subTest(force=force, radar=radar):
                state = self.state(first=False)
                state['next'][0] = 1
                config.OpsiExplore_SpecialRadar = radar
                config.cross_set(SMART_EXPLORE_CONFIG + 'ForceRun', force)
                config.task_delay.reset_mock()
                if force or radar:
                    OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
                    config.task_delay.assert_not_called()
                else:
                    with self.assertRaises(TaskEnd):
                        OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
                    config.task_delay.assert_called_once_with(minute=27, task='OpsiScheduling')
                self.assertEqual(self.runner._get_smart_explore_state()['next'][0], 2)
                self.runner.run_auto_search.assert_called_with(question=False, rescan='full')

    def test_1360_boundary_and_purchase_switch(self):
        for ap, buy, expected in ((1361, False, 1), (1360, False, None),
                                  (1359, False, None), (1360, True, 1), (1359, True, 1)):
            with self.subTest(ap=ap, buy=buy):
                self.state(decided=False)
                self.runner._run_smart_explore_node.reset_mock()
                self.runner._execute_hazard1_leveling.reset_mock()
                self.runner.globe_goto.reset_mock()
                self.runner.perform_port_shop_purchase.reset_mock()
                self.runner._clear_smart_scheduling_state_value('ActionPointPurchase')
                self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, buy)
                self.decide(ap=ap)
                if expected is None:
                    self.runner.globe_goto.assert_called_once_with(0)
                    self.runner._execute_hazard1_leveling.assert_not_called()
                    self.decide(ap=ap)
                    self.runner._execute_hazard1_leveling.assert_called_once()
                    self.runner._run_smart_explore_node.assert_not_called()
                else:
                    self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], expected)
                self.assertEqual(self.runner.perform_port_shop_purchase.call_count, int(buy and ap <= 1360))

    def test_second_round_once_started_runs_to_completion_with_enough_coins(self):
        state = self.state(immediate=True)
        state['next'][1] = 3
        self.runner._save_smart_explore_state(state)
        self.decide(coins=100000)
        self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], 1)

    def test_replenishment_uses_second_then_third_before_normal_coin_tasks(self):
        for second, expected in ((False, 1), (True, 2)):
            with self.subTest(second=second):
                self.state(second=second)
                self.decide(coins=39999)
                self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], expected)

    def test_return_threshold_stays_fixed_and_resumes_third_round_after_leveling(self):
        self.state(second=True)
        self.decide(coins=39999)
        self.runner._run_smart_explore_node.reset_mock()
        self.decide(coins=59999)
        self.runner._run_smart_explore_node.assert_called_once()
        self.runner._run_smart_explore_node.reset_mock()
        self.decide(coins=60000)
        self.runner.globe_goto.assert_called_once_with(0)
        self.runner._execute_hazard1_leveling.assert_not_called()
        self.runner._run_smart_explore_node.assert_not_called()
        self.assertFalse(self.runner._is_coin_replenish_active())
        self.decide(coins=60000)
        self.runner._execute_hazard1_leveling.assert_called_once()
        self.decide(coins=39999)
        self.assertEqual(self.runner._run_smart_explore_node.call_args.args[1], 2)

    def test_replenishment_closes_panel_and_returns_to_ny_before_other_tasks(self):
        state = self.state(second=True)
        self.runner._get_coin_replenish_target(39999, 40000)
        self.runner._scheduling_ap_panel_open = True
        actions = []
        self.runner.action_point_quit = Mock(side_effect=lambda: actions.append('close-panel'))

        def return_to_port(zone):
            self.assertEqual(zone, 0)
            self.assertFalse(self.runner._scheduling_ap_panel_open)
            self.assertTrue(self.runner._is_coin_replenish_active())
            self.runner._execute_hazard1_leveling.assert_not_called()
            actions.append('ny')

        self.runner.globe_goto.side_effect = return_to_port
        self.assertTrue(self.decide(coins=60000))
        self.assertEqual(actions, ['close-panel', 'ny'])
        self.runner._execute_hazard1_leveling.assert_not_called()
        self.assertFalse(self.runner._is_coin_replenish_active())
        self.assertEqual(self.runner._get_smart_explore_state()['next'], state['next'])
        # 回港后先让主循环检查其他任务；没有任务切换时下一轮才开始练级。
        self.assertTrue(self.decide(coins=60000))
        self.runner._execute_hazard1_leveling.assert_called_once_with(60000, 2000, 150)
        self.runner.globe_goto.assert_called_once_with(0)

    def test_interrupted_return_keeps_replenishment_for_retry(self):
        state = self.state(second=True)
        self.runner._get_coin_replenish_target(39999, 40000)
        self.runner.globe_goto.side_effect = GameStuckError('回港中断')
        with self.assertRaisesRegex(GameStuckError, '回港中断'):
            self.decide(coins=60000)
        self.assertTrue(self.runner._is_coin_replenish_active())
        self.assertEqual(self.runner._get_smart_explore_state(), state)
        self.runner._execute_hazard1_leveling.assert_not_called()
        self.runner.globe_goto.side_effect = None
        self.assertTrue(self.decide(coins=60000))
        self.assertFalse(self.runner._is_coin_replenish_active())
        self.runner._execute_hazard1_leveling.assert_not_called()

    def test_main_loop_checks_pending_tasks_after_replenishment_return(self):
        self.state(second=True)
        self.runner._get_coin_replenish_target(39999, 40000)
        self.runner.get_routine_yellow_coins.return_value = 60000

        def switch_task():
            self.runner.globe_goto.assert_called_once_with(0)
            self.assertFalse(self.runner._is_coin_replenish_active())
            raise TaskEnd

        self.runner.config.check_task_switch = Mock(side_effect=switch_task)
        with self.assertRaises(TaskEnd):
            self.runner.run_smart_scheduling()
        self.runner.config.check_task_switch.assert_called_once_with()
        self.runner._execute_hazard1_leveling.assert_not_called()

    def test_replenishment_returns_to_port_before_action_point_delay(self):
        self.state(second=True)
        self.runner._get_coin_replenish_target(39999, 40000)
        self.assertTrue(self.decide(coins=60000, ap=200))
        self.runner.globe_goto.assert_called_once_with(0)
        self.runner._delay_smart_scheduling_for_ap_limit.assert_not_called()
        self.assertTrue(self.decide(coins=60000, ap=200))
        self.runner._delay_smart_scheduling_for_ap_limit.assert_called_once_with(200, 200)
        self.runner.globe_goto.assert_called_once_with(0)
        self.runner._execute_hazard1_leveling.assert_not_called()

    def test_all_routes_return_to_ny_before_marking_exploration_done(self):
        self.state(second=True, third=True)
        self.runner._scheduling_ap_panel_open = True
        self.runner.action_point_quit = Mock()

        def return_to_port(zone):
            self.assertEqual(zone, 0)
            self.assertFalse(self.runner._scheduling_ap_panel_open)
            self.assertEqual(self.runner._get_smart_explore_state()['phase'], 'cleanup')

        self.runner.globe_goto.side_effect = return_to_port
        self.assertTrue(self.decide())
        self.runner.action_point_quit.assert_called_once_with()
        self.runner.globe_goto.assert_called_once_with(0)
        self.assertEqual(self.runner._get_smart_explore_state()['phase'], 'done')
        self.runner._execute_hazard1_leveling.assert_not_called()

    def test_all_routes_retry_interrupted_return_before_marking_done(self):
        state = self.state(second=True, third=True)
        self.runner.globe_goto.side_effect = GameTooManyClickError('回港中断')
        with self.assertRaises(GameTooManyClickError):
            self.decide()
        saved = self.runner._get_smart_explore_state()
        self.assertEqual(saved['next'], state['next'])
        self.assertEqual(saved['phase'], 'cleanup')
        self.runner.globe_goto.side_effect = None
        self.assertTrue(self.decide())
        self.assertEqual(self.runner._get_smart_explore_state()['phase'], 'done')

    def test_complete_runs_optional_cleanup_then_returns_to_normal_scheduler(self):
        for enable in (False, True):
            with self.subTest(enable=enable):
                self.runner.config.cross_set('OpsiExplore.OpsiExplore.ExploreProgress', '')
                self.runner.config.cross_set('OpsiExplore.OpsiExplore.MeowfficerCleanupState', None)
                self.state(second=True, third=True)
                self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'EventCleanup', enable)
                self.runner._run_smart_explore_cleanup = Mock()
                self.assertTrue(self.decide())
                self.assertEqual(self.runner._run_smart_explore_cleanup.call_count, int(enable))
                self.assertEqual(self.runner.config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress'),
                                 '已完成百分之100.00')
                self.assertFalse(self.runner.config.cross_get('OpsiExplore.OpsiExplore.SpecialRadar'))
                self.runner.config.task_delay.assert_called_with(target=RESET, task='OpsiExplore')
                self.assertFalse(self.decide())

    def test_current_month_100_percent_does_not_skip_pending_smart_cleanup(self):
        state = self.state(second=True, third=True)
        self.runner._save_smart_explore_state(dict(state, phase='cleanup'))
        self.mark_monthly_complete()
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'EventCleanup', True)
        self.runner._run_smart_explore_cleanup = Mock(return_value=False)
        self.assertTrue(self.decide())
        self.runner._run_smart_explore_cleanup.assert_called_once()
        self.assertEqual(self.runner._get_smart_explore_state()['phase'], 'cleanup')

    def test_cleanup_resume_repairs_interrupted_monthly_completion_write(self):
        state = self.state(second=True, third=True)
        self.runner._save_smart_explore_state(dict(state, phase='cleanup'))
        self.assertTrue(self.decide())
        self.assertEqual(self.runner.config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress'),
                         '已完成百分之100.00')
        self.assertEqual(self.runner.config.cross_get('OpsiExplore.OpsiExplore.MeowfficerCleanupState')['reset'],
                         RESET_CYCLE)

    def test_partial_exploration_never_marks_monthly_exploration_100_percent(self):
        self.state(second=True)
        self.decide()
        self.assertIsNone(self.runner.config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress'))

    def test_cleanup_failure_keeps_phase_for_resume(self):
        self.state(second=True, third=True)
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'EventCleanup', True)
        self.runner._run_smart_explore_cleanup = Mock(side_effect=GameStuckError)
        with self.assertRaises(GameStuckError):
            self.decide()
        self.assertEqual(self.runner._get_smart_explore_state()['phase'], 'cleanup')

    def test_month_reset_clears_routes_but_keeps_other_scheduler_state(self):
        self.state(second=True)
        with patch('module.os.tasks.smart_explore.get_os_reset_cycle', return_value=NEXT_CYCLE):
            self.assertEqual(self.runner._get_smart_explore_state()['next'], [0, 0, 0])
        self.assertEqual(self.runner._get_smart_scheduling_state_value('Unrelated'), 'keep')

    def test_cross_month_does_not_save_old_progress(self):
        state = self.state()
        with patch('module.os.tasks.smart_explore.get_os_reset_cycle', return_value=NEXT_CYCLE):
            with self.assertRaises(GameStuckError):
                self.runner._save_smart_explore_state(state)

    def test_purchase_requires_completed_first_round_or_full_monthly_exploration(self):
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.state(first=False)
        self.assertFalse(self.runner._try_scheduling_action_point_purchase())
        self.mark_monthly_complete()
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'Enable', False)
        self.assertTrue(self.runner._try_scheduling_action_point_purchase())

    def test_stale_monthly_100_percent_cannot_purchase(self):
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.ExploreProgress', '已完成百分之100.00')
        self.runner.config.cross_set('OpsiExplore.OpsiExplore.MeowfficerCleanupState',
                                     {'reset': datetime(2026, 10, 1).isoformat()})
        self.assertFalse(self.runner._try_scheduling_action_point_purchase())

    def test_purchase_once_per_month_and_restarts_do_not_repeat(self):
        self.state()
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.assertTrue(self.runner._try_scheduling_action_point_purchase())
        self.assertFalse(self.runner._try_scheduling_action_point_purchase())
        self.runner.perform_port_shop_purchase.assert_called_once_with(action_point_only=True)
        self.runner._set_smart_scheduling_state_value(
            'ActionPointPurchase', dict(reset='2026-10-31T08:00:00', phase='done'))
        restarted = OperationSiren.__new__(OperationSiren)
        restarted.config = self.runner.config
        self.assertFalse(restarted._try_scheduling_action_point_purchase())

    def test_interrupted_purchase_resumes_and_normal_return_marks_done(self):
        self.state()
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.runner.perform_port_shop_purchase.side_effect = [GameStuckError('购买中断'), True]
        with self.assertRaises(GameStuckError):
            self.runner._try_scheduling_action_point_purchase()
        self.assertEqual(self.runner._get_smart_scheduling_state_value('ActionPointPurchase')['phase'], 'buying')
        self.assertTrue(self.runner._try_scheduling_action_point_purchase())
        self.assertEqual(self.runner._get_smart_scheduling_state_value('ActionPointPurchase')['phase'], 'done')

    def test_legacy_false_stock_check_retry_counter_does_not_block_resume(self):
        self.state()
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.runner._set_smart_scheduling_state_value('ActionPointPurchase',
                                                     dict(reset=RESET_CYCLE, phase='buying', attempts=3))
        self.assertTrue(self.runner._try_scheduling_action_point_purchase())
        self.assertFalse(self.runner._try_scheduling_action_point_purchase())
        self.assertEqual(self.runner.perform_port_shop_purchase.call_count, 1)
        self.assertEqual(self.runner._get_smart_scheduling_state_value('ActionPointPurchase')['phase'], 'done')

    def test_purchase_crossing_month_does_not_mark_old_month_done(self):
        self.state()
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        with patch('module.os.tasks.smart_explore.get_os_reset_cycle',
                   side_effect=[RESET_CYCLE, RESET_CYCLE, NEXT_CYCLE]):
            with self.assertRaises(GameStuckError):
                self.runner._try_scheduling_action_point_purchase()
        self.assertEqual(self.runner._get_smart_scheduling_state_value('ActionPointPurchase'),
                         dict(reset=RESET_CYCLE, phase='buying'))

    def test_legacy_timezone_checkpoint_resumes_without_clearing_scheduler_storage(self):
        legacy_reset = '2026-12-01T01:00:00'
        reported = {
            'SchedulingMode': 'coin_target',
            'MonthEndCleanupCycle': legacy_reset,
            'SmartExplore': dict(reset=legacy_reset, next=[30, 7, 6], second_started=True,
                                 second_decided=True, phase='explore', attempts=3),
            'SuppressedZones': dict(reset=legacy_reset, count=72),
            'ActionPointPurchase': dict(reset=legacy_reset, phase='done'),
            'StrongholdNextCheck': '2026-11-01T02:00:00',
            'ObscureClearedAt': '2026-10-31T12:30:09.497998',
            'AbyssalClearedAt': '2026-10-31T12:30:12.611592',
            'MonthEndCleanupFirstRun': False,
        }
        self.runner.config.cross_set('OpsiScheduling.Storage.Storage', reported)
        self.runner._run_smart_explore_node = OpsiScheduling._run_smart_explore_node.__get__(self.runner)
        self.runner.get_routine_yellow_coins.return_value = 99450
        actions = []

        def read_ap(**kwargs):
            self.runner._scheduling_ap_panel_open = True
            actions.append('open_ap')
            return 3386, 116

        def enter_zone(zone, **kwargs):
            self.assertFalse(self.runner._scheduling_ap_panel_open)
            actions.append(('zone', zone))
            return False  # 游戏已确认安全海域时，沿用原来的跳过行为。

        self.runner._get_scheduling_action_point.side_effect = read_ap
        self.runner.action_point_quit = Mock(side_effect=lambda: actions.append('close_ap'))
        self.runner.globe_goto.side_effect = enter_zone
        self.runner._clear_smart_explore_zone = Mock()
        with (
            patch('module.os.tasks.smart_explore.get_os_reset_cycle', return_value=NEXT_CYCLE),
            patch('module.os.tasks.scheduling.get_os_reset_cycle', return_value=NEXT_CYCLE),
        ):
            self.runner.run_smart_scheduling_once()

        self.assertEqual(actions, ['open_ap', 'close_ap', ('zone', 53)])
        stored = self.runner._get_smart_scheduling_state()
        self.assertEqual(stored, dict(
            reported, MonthEndCleanupCycle=NEXT_CYCLE,
            SmartExplore=dict(reported['SmartExplore'], reset=NEXT_CYCLE, next=[31, 7, 6],
                              attempts=0, return_to_port=True),
        ))
        self.runner._clear_smart_explore_zone.assert_not_called()
        self.runner.perform_port_shop_purchase.assert_not_called()
        self.runner._execute_hazard1_leveling.assert_not_called()

    def test_repeated_interruptions_remain_resumable_with_fresh_runners(self):
        for method in ('handle_first_auto_search', 'globe_goto'):
            for error_type in (GameStuckError, GameTooManyClickError):
                with self.subTest(method=method, error=error_type):
                    state = self.state(first=False)
                    state['next'][0] = 1
                    error = error_type('临时中断')
                    for _ in range(4):
                        restarted = OperationSiren.__new__(OperationSiren)
                        restarted.config = self.runner.config
                        restarted.handle_first_auto_search = Mock()
                        restarted.globe_goto = Mock(return_value=False)
                        getattr(restarted, method).side_effect = error
                        with self.assertRaises(error_type) as raised:
                            restarted._run_smart_explore_node(state, 0)
                        self.assertIs(raised.exception, error)
                        state = restarted._get_smart_explore_state()
                        self.assertEqual(state['next'], [1, 0, 0])
                        self.assertEqual(state['attempts'], 0)
                    getattr(restarted, method).side_effect = None
                    restarted._run_smart_explore_node(state, 0)
                    self.assertEqual(restarted._get_smart_explore_state()['next'], [2, 0, 0])

    def test_locked_normal_zone_defers_while_locked_port_keeps_recovery_error(self):
        from module.os.globe_operation import OSExploreError

        # 普通海域未解锁时先取消固定面板、记入本轮延迟队列并继续下一个节点
        state = self.state(first=False)
        state['next'][0] = 1
        self.runner.globe_goto.side_effect = OSExploreError('海域未解锁')
        self.runner.ensure_no_zone_pinned = Mock()
        OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
        self.runner.ensure_no_zone_pinned.assert_called_once_with()
        saved = self.runner._get_smart_explore_state()
        self.assertEqual(saved['next'], [2, 0, 0])
        self.assertEqual(saved['deferred'], [[44], [], []])
        self.assertEqual(
            self.runner.config.cross_get(SMART_EXPLORE_CONFIG + 'Progress'),
            f'已开荒 0/{len(SMART_EXPLORE_ZONES)}，阶段：开荒',
        )

        # 港口节点异常未解锁时仍保留原断点与 GameStuckError 恢复
        port_state = self.state(first=False)
        error = OSExploreError('港口异常锁定')
        self.runner.globe_goto.side_effect = error
        with self.assertRaisesRegex(GameStuckError, '港口 0 未解锁，保留路线断点') as raised:
            OpsiScheduling._run_smart_explore_node(self.runner, port_state, 0)
        self.assertIs(raised.exception.__cause__, error)
        self.assertEqual(self.runner._get_smart_explore_state()['next'], [0, 0, 0])

    def test_unfinished_zone_retries_via_nearest_port_and_succeeds_or_defers(self):
        self.runner.name_to_zone = lambda zone: zone
        self.runner.zone_nearest_azur_port = Mock(return_value=3)
        self.runner._clear_smart_explore_zone = Mock(return_value=False)
        for method in ('os_map_goto_globe', 'globe_update', 'globe_focus_to', 'ensure_no_zone_pinned'):
            setattr(self.runner, method, Mock())

        # 情况 1：首次自律后未安全，前往最近港口重进再自律后成功解锁安全海域
        state = self.state(first=False)
        state['next'][0] = 19  # 海域 143
        goto_calls = []

        def goto_side_effect(zone, **kwargs):
            goto_calls.append((zone, kwargs))
            self.runner.zone = zone
            return True

        self.runner.globe_goto = Mock(side_effect=goto_side_effect)
        self.runner.zone_has_safe = Mock(side_effect=[False, True])
        OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
        self.assertEqual(goto_calls, [
            (143, {'stop_if_safe': True, 'force_enter': True}),
            (3, {'types': ('SAFE', 'DANGEROUS'), 'refresh': False}),
            (143, {'stop_if_safe': True, 'force_enter': True}),
        ])
        self.assertEqual(self.runner._clear_smart_explore_zone.call_count, 2)
        saved = self.runner._get_smart_explore_state()
        self.assertEqual(saved['next'][0], 20)
        self.assertNotIn('deferred', saved)
        self.assertTrue(saved['return_to_port'])

        # 情况 2：经最近港口重进自律后仍未安全，延迟该海域并推进主路线游标
        goto_calls.clear()
        self.runner._clear_smart_explore_zone.reset_mock()
        self.runner.zone_has_safe = Mock(side_effect=[False, False])
        OpsiScheduling._run_smart_explore_node(self.runner, saved, 0)  # 海域 144
        self.assertEqual(self.runner._clear_smart_explore_zone.call_count, 2)
        saved2 = self.runner._get_smart_explore_state()
        self.assertEqual(saved2['next'][0], 21)
        self.assertEqual(saved2['deferred'], [[144], [], []])

        # 情况 3：战后维修已切换至其他海域（如港口）时，直接重新进入目标海域重试
        goto_calls.clear()
        self.runner._clear_smart_explore_zone.side_effect = lambda: setattr(self.runner, 'zone', 1)
        self.runner.zone_nearest_azur_port.reset_mock()
        self.runner.zone_has_safe = Mock(side_effect=[False, True])
        OpsiScheduling._run_smart_explore_node(self.runner, saved2, 0)  # 海域 122
        self.runner.zone_nearest_azur_port.assert_not_called()
        self.assertEqual(goto_calls, [
            (122, {'stop_if_safe': True, 'force_enter': True}),
            (122, {'stop_if_safe': True, 'force_enter': True}),
        ])
        self.runner._clear_smart_explore_zone.side_effect = None

    def test_round_end_retries_deferred_zones_and_tops_up_to_30_before_yielding(self):
        # 复现新文件1.txt：第 1 轮 143 延迟、144 锁定跳过，轮末重打解锁 144、保留 143，
        # 因总行动力 <= 1360 且不买箱，从第 2 轮仅补打 1 张图凑满 30 个压制海域后回 NY 港交接
        self.runner._run_smart_explore_node = OpsiScheduling._run_smart_explore_node.__get__(self.runner)
        state = dict(
            reset=RESET_CYCLE, next=[len(SMART_EXPLORE_ROUTES[0]), 0, 0],
            second_started=False, second_decided=False, phase='explore', attempts=0,
            deferred=[[143, 144], [], []],
        )
        self.runner._save_smart_explore_state(state)
        self.assertIsNone(self.runner.config.cross_get('OpsiScheduling.Storage.Storage.SuppressedZones'))

        outcomes = {143: 'uncleared', 144: 'cleared', 155: 'cleared'}
        visited = []
        with patch(
            'module.os.tasks.smart_explore.explore_normal_zone_with_port_retry',
            side_effect=lambda runner, zone, cb: visited.append(zone) or outcomes[zone],
        ):
            # 第 1 步：启动第 1 轮重打并处理 143（仍未过）
            self.assertTrue(self.decide(coins=48584, ap=1053))
            self.assertEqual(visited, [143])
            self.assertEqual(self.runner._get_smart_explore_state()['retry']['queue'], [144])

            # 第 2 步：重打 144 成功，143 转入 final_deferred，此时已确认压制 29 图（未满 30）
            self.assertTrue(self.decide(coins=48584, ap=1053))
            self.assertEqual(visited, [143, 144])
            mid = self.runner._get_smart_explore_state()
            self.assertNotIn('retry', mid)
            self.assertEqual(mid['final_deferred'], [143])
            self.assertIsNone(self.runner.config.cross_get('OpsiScheduling.Storage.Storage.SuppressedZones'))

            # 第 3 步：1360 判定不整轮启动第 2 轮，但自动从第 2 轮借 1 张 155 凑够 30 压制海域
            self.assertTrue(self.decide(coins=48584, ap=1053))
            self.assertEqual(visited, [143, 144, 155])
            after_topup = self.runner._get_smart_explore_state()
            self.assertFalse(after_topup['second_started'])
            self.assertTrue(after_topup['second_decided'])
            self.assertEqual(after_topup['next'], [len(SMART_EXPLORE_ROUTES[0]), 1, 0])
            self.assertEqual(
                self.runner.config.cross_get('OpsiScheduling.Storage.Storage.SuppressedZones'),
                {'reset': RESET_CYCLE, 'count': 30},
            )

            # 第 4 步：满 30 图后不再继续消耗第 2 轮剩余海域，先回 NY 港让位给其他大世界任务
            self.assertTrue(self.decide(coins=48584, ap=1053))
            self.runner.globe_goto.assert_called_once_with(0)
            self.runner._execute_hazard1_leveling.assert_not_called()

            # 第 5 步：无其他任务切换时正常进入侵蚀 1 练级
            self.assertTrue(self.decide(coins=48584, ap=1053))
            self.runner._execute_hazard1_leveling.assert_called_once()
            self.assertEqual(visited, [143, 144, 155])

    def test_final_retry_multipass_unlocks_neighbors_and_skips_persistent_failures(self):
        # 复现新建 Text Document.txt：三轮结束后合并重打，106 首轮仍锁、102 打通后第 2 轮自动解锁并打通 106，
        # 持续失败的 143 记入 skipped，正常写入本月 100% 且事件补扫自动跳过 143
        state = dict(
            reset=RESET_CYCLE,
            next=[len(r) for r in SMART_EXPLORE_ROUTES],
            second_started=True, second_decided=True, phase='explore', attempts=0,
            final_deferred=[143], deferred=[[], [], [106, 102]],
        )
        self.runner._save_smart_explore_state(state)
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'EventCleanup', True)
        self.runner._run_explore_cleanup = Mock(
            side_effect=lambda max_zones=None: self.runner.config.__setattr__(
                'OpsiExploreCleanup_State',
                dict(self.runner.config.OpsiExploreCleanup_State, phase='done'),
            )
        )

        seq = iter([
            (143, 'uncleared'),
            (106, 'locked'),
            (102, 'cleared'),
            (106, 'cleared'),
        ])

        def fake_explore(runner, zone, cb):
            expected_zone, result = next(seq)
            self.assertEqual(zone, expected_zone)
            return result

        with patch('module.os.tasks.smart_explore.explore_normal_zone_with_port_retry', side_effect=fake_explore):
            for _ in range(4):
                self.assertTrue(self.decide())
            mid = self.runner._get_smart_explore_state()
            self.assertNotIn('retry', mid)
            self.assertEqual(mid['skipped'], [143])

            # 全部重打结束后进入补扫收尾，写入本月 100% 与 skipped，补扫队列排除 143 后回 NY 港完成
            self.assertTrue(self.decide())

        self.assertEqual(self.runner.config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress'), '已完成百分之100.00')
        self.assertEqual(
            self.runner.config.cross_get('OpsiExplore.OpsiExplore.MeowfficerCleanupState'),
            {'reset': RESET_CYCLE, 'phase': 'done', 'skipped': [143]},
        )
        cleanup_order = self.runner.config.OpsiExploreCleanup_State['order']
        self.assertNotIn(143, cleanup_order)
        self.assertIn(102, cleanup_order)
        self.assertIn(106, cleanup_order)
        self.assertEqual(len(cleanup_order), len(SMART_EXPLORE_ZONES) - 1)
        done_state = self.runner._get_smart_explore_state()
        self.assertEqual(done_state['phase'], 'done')
        self.assertEqual(done_state['skipped'], [143])
        self.assertEqual(
            self.runner.config.cross_get(SMART_EXPLORE_CONFIG + 'Progress'),
            f'已开荒 {len(SMART_EXPLORE_ZONES) - 1}/{len(SMART_EXPLORE_ZONES)}（跳过 1），阶段：已完成',
        )

    def test_retry_queue_interruption_preserves_head_zone_for_resume(self):
        state = dict(
            reset=RESET_CYCLE, next=[len(SMART_EXPLORE_ROUTES[0]), 0, 0],
            second_started=False, second_decided=False, phase='explore', attempts=0,
            deferred=[[143, 144], [], []],
        )
        self.runner._save_smart_explore_state(state)
        with patch(
            'module.os.tasks.smart_explore.explore_normal_zone_with_port_retry',
            side_effect=ActionPointLimit(total=0),
        ):
            with self.assertRaises(ActionPointLimit):
                self.decide()
        interrupted = self.runner._get_smart_explore_state()
        self.assertNotIn('deferred', interrupted)
        self.assertEqual(interrupted['retry']['queue'], [143, 144])
        self.assertEqual(interrupted['retry']['stage'], 0)

    def test_ap_exhaustion_keeps_zone_checkpoint_for_resume(self):
        state = self.state(first=False)
        state['next'][0] = 1
        state['attempts'] = 3
        self.runner.globe_goto = Mock(side_effect=ActionPointLimit(total=0))
        with self.assertRaises(ActionPointLimit):
            OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
        self.assertEqual(self.runner._get_smart_explore_state()['next'], [1, 0, 0])
        self.assertEqual(self.runner._get_smart_explore_state()['attempts'], 0)

    def test_port_nodes_enter_and_leave_port_before_saving(self):
        state = self.state(first=False)
        self.runner.globe_goto = Mock()
        self.runner.port_enter = Mock()
        self.runner.port_quit = Mock()
        OpsiScheduling._run_smart_explore_node(self.runner, state, 0)
        self.runner.globe_goto.assert_called_once_with(0)
        self.runner.port_enter.assert_called_once()
        self.runner.port_quit.assert_called_once()
        self.assertEqual(self.runner._get_smart_explore_state()['next'][0], 1)

    def test_scheduling_catches_ap_exhaustion_and_buys_after_first_round(self):
        self.state(second=True)
        self.decide()
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.runner._execute_hazard1_leveling.side_effect = ActionPointLimit(total=20, preserve=200)
        self.runner.run_smart_scheduling_once()
        self.runner.perform_port_shop_purchase.assert_called_once_with(action_point_only=True)
        self.runner._delay_smart_scheduling_for_ap_limit.assert_not_called()

    def test_normal_monthly_mode_buys_when_ap_reaches_leveling_reserve(self):
        self.runner.config.cross_set(SMART_EXPLORE_CONFIG + 'Enable', False)
        self.runner.config.cross_set(ACTION_POINT_PURCHASE_CONFIG, True)
        self.mark_monthly_complete()
        self.runner._get_scheduling_action_point.return_value = (200, 100)
        self.runner.run_smart_scheduling_once()
        self.runner.perform_port_shop_purchase.assert_called_once_with(action_point_only=True)

    def test_smart_cleanup_processes_one_zone_and_keeps_checkpoint_until_done(self):
        self.runner.config.OpsiExploreCleanup_State = dict(
            reset=RESET.isoformat(), phase='cleanup', order=[44, 22], next=0, attempts=0,
        )
        self.runner.config.OpsiFleet_Fleet = 1
        self.runner.config.check_task_switch = Mock()
        def enter(zone, **kwargs):
            self.runner.zone = SimpleNamespace(zone_id=zone)
        self.runner.globe_goto = Mock(side_effect=enter)
        self.runner.fleet_set = Mock()
        self.runner.fleet_selector = SimpleNamespace(get=lambda: 1)
        self.runner.map_rescan = Mock(return_value=True)
        self.runner.clear_question_any_fleet = Mock()
        self.runner.os_map_goto_globe = Mock()
        self.assertFalse(self.runner._run_smart_explore_cleanup())
        self.assertEqual(self.runner.config.OpsiExploreCleanup_State['next'], 1)
        self.assertEqual(self.runner.config.OpsiExploreCleanup_State['phase'], 'cleanup')
        self.assertTrue(self.runner._run_smart_explore_cleanup())
        self.assertEqual(self.runner.config.OpsiExploreCleanup_State['phase'], 'done')
        self.assertEqual(self.runner.globe_goto.call_count, 2)

    def test_cleanup_failure_reload_and_completion_restore_normal_scheduling(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'smart-cleanup-restart-test.json'
            data = json.loads(Path('config/template.json').read_text(encoding='utf-8'))
            data['OpsiScheduling']['Scheduler']['Enable'] = True
            data['OpsiScheduling']['OpsiSmartExplore'].update(Enable=True, EventCleanup=True)
            data['OpsiScheduling']['OpsiScheduling'].update(
                UseSmartSchedulingOperationCoinsPreserve=True, OperationCoinsPreserve=40000,
            )
            data['OpsiScheduling']['Storage']['Storage'] = {'Unrelated': 'keep'}
            data['OpsiExploreCleanup']['OpsiExploreCleanup'].update(
                State=dict(reset=RESET.isoformat(), phase='cleanup', order=[44, 22, 24], next=1, attempts=2),
                Progress='已补扫 1/3',
            )
            path.write_text(json.dumps(data), encoding='utf-8')
            with patch('module.config.config.filepath_config', return_value=str(path)), \
                    patch('module.config.config_updater.filepath_config', return_value=str(path)):
                self.runner.config = AzurLaneConfig('smart-cleanup-restart-test', task='OpsiScheduling')
                state = self.state(second=True, third=True)
                self.runner._save_smart_explore_state(dict(state, phase='cleanup'))
                self.mark_monthly_complete()
                del self.runner._run_with_opsi_task_context
                def enter(zone, **kwargs):
                    if zone == 0:
                        self.assertEqual(self.runner.config.task.command, 'OpsiScheduling')
                        self.assertEqual(kwargs, {})
                    else:
                        self.assertEqual(self.runner.config.task.command, 'OpsiExploreCleanup')
                        self.assertEqual(kwargs, {'types': 'DANGEROUS', 'force_enter': True})
                    self.runner.zone = SimpleNamespace(zone_id=zone)
                self.runner.globe_goto = Mock(side_effect=enter)
                self.runner.fleet_set = Mock()
                self.runner.fleet_selector = SimpleNamespace(get=lambda: self.runner.config.OpsiFleet_Fleet)
                self.runner.map_rescan = Mock(side_effect=[GameTooManyClickError('自律寻敌启动失败'), True, True])
                self.runner.clear_question_any_fleet = Mock()
                self.runner.os_map_goto_globe = Mock()
                with self.assertRaises(GameTooManyClickError):
                    self.runner.run_smart_scheduling_once()
                self.assertEqual(self.runner.config.task.command, 'OpsiScheduling')
                self.assertFalse(self.runner._opsi_meowfficer_cleanup)
                self.runner.os_map_goto_globe.assert_not_called()
                self.runner.config = AzurLaneConfig('smart-cleanup-restart-test', task='OpsiScheduling')
                saved = self.runner.config.cross_get('OpsiExploreCleanup.OpsiExploreCleanup.State')
                self.assertEqual((saved['next'], saved['attempts']), (1, 3))
                for next_zone in (2, 3):
                    self.runner.run_smart_scheduling_once()
                    saved = self.runner.config.cross_get('OpsiExploreCleanup.OpsiExploreCleanup.State')
                    self.assertEqual((saved['next'], saved['attempts']), (next_zone, 0))
                    self.assertEqual(self.runner.config.task.command, 'OpsiScheduling')
                    self.runner._execute_hazard1_leveling.assert_not_called()
                self.assertEqual([entry.args[0] for entry in self.runner.globe_goto.call_args_list], [22, 22, 24, 0])
                self.assertEqual(saved['phase'], 'done')
                storage = self.runner.config.cross_get('OpsiScheduling.Storage.Storage')
                self.assertEqual(storage['SmartExplore']['phase'], 'done')
                self.assertEqual(storage['Unrelated'], 'keep')
                self.runner.run_smart_scheduling_once()
                self.runner._execute_hazard1_leveling.assert_called_once()

    def test_real_config_and_task_context_restore_owner_and_persist_purchase(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'smart-explore-test.json'
            data = json.loads(Path('config/template.json').read_text(encoding='utf-8'))
            data['OpsiScheduling']['Scheduler']['Enable'] = True
            data['OpsiScheduling']['OpsiSmartExplore']['Enable'] = True
            data['OpsiScheduling']['OpsiScheduling']['BuyActionPoint'] = True
            path.write_text(json.dumps(data), encoding='utf-8')
            with patch('module.config.config.filepath_config', return_value=str(path)), \
                    patch('module.config.config_updater.filepath_config', return_value=str(path)):
                self.runner.config = AzurLaneConfig('smart-explore-test', task='OpsiScheduling')
                self.state()
                del self.runner._run_with_opsi_task_context
                owner = self.runner.config.task
                def purchase(**kwargs):
                    self.assertEqual(kwargs, {'action_point_only': True})
                    self.assertEqual(self.runner.config.task.command, 'OpsiShop')
                    self.assertTrue(self.runner.is_running_smart_scheduling_task())
                    return True
                self.runner.perform_port_shop_purchase.side_effect = purchase
                self.assertTrue(self.runner._try_scheduling_action_point_purchase())
                self.assertIs(self.runner.config.task, owner)
                self.assertFalse(self.runner.is_running_smart_scheduling_task())
                self.assertEqual(self.runner.config.OpsiSmartExplore_Enable, True)
                restarted = AzurLaneConfig('smart-explore-test', task='OpsiScheduling')
                self.assertEqual(restarted.cross_get('OpsiScheduling.Storage.Storage')['ActionPointPurchase']['phase'], 'done')
                self.assertEqual(restarted.cross_get('OpsiScheduling.Storage.Storage')['SmartExplore']['next'][0], 31)

    def test_monthly_explore_entry_delegates_before_game_initialization(self):
        runner = OSCampaignRun.__new__(OSCampaignRun)
        runner.config = self.runner.config
        runner.load_campaign = Mock(side_effect=AssertionError('不应初始化游戏'))
        with self.assertRaises(TaskEnd):
            runner.opsi_explore()
        runner.config.task_call.assert_called_once_with('OpsiScheduling', force_call=False)
        self.assertFalse(self.runner.is_in_opsi_explore())

    def test_generated_group_is_last_visible_group_and_translations_are_complete(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / 'module/config/argument/args.json').read_text(encoding='utf-8'))
        groups = list(schema['OpsiScheduling'])
        self.assertLess(groups.index('OpsiScheduling'), groups.index('OpsiSmartExplore'))
        self.assertEqual(next(iter(schema['OpsiScheduling']['OpsiScheduling'])), 'BuyActionPoint')
        template = json.loads((root / 'config/template.json').read_text(encoding='utf-8'))['OpsiScheduling']
        self.assertIs(template['OpsiScheduling']['BuyActionPoint'], False)
        self.assertIs(template['OpsiSmartExplore']['Enable'], False)
        self.assertIs(template['OpsiSmartExplore']['EventCleanup'], False)
        self.assertIs(template['OpsiSmartExplore']['ForceRun'], False)
        monthly = json.loads((root / 'config/template.json').read_text(encoding='utf-8'))['OpsiExplore']
        self.assertIs(monthly['OpsiExplore']['ForceRun'], False)
        for lang in ('zh-CN', 'zh-TW', 'en-US', 'ja-JP'):
            texts = json.loads((root / f'module/config/i18n/{lang}.json').read_text(encoding='utf-8'))
            for value in texts['OpsiSmartExplore'].values():
                for text in value.values():
                    self.assertFalse(text.startswith('OpsiSmartExplore.'))


class PortActionPointTests(unittest.TestCase):
    def item(self, name='ActionPoint', count=5):
        return SimpleNamespace(name=name, count=count, total_count=5, price=100,
                               cost='YellowCoins', is_known_item=lambda: name != 'DefaultItem')

    def test_selector_buys_only_action_point(self):
        runner = Selector()
        runner.config = SimpleNamespace()
        runner._opsi_action_point_purchase = True
        ap, material, sold = self.item(), self.item('DevelopmentMaterialT1'), self.item(count=0)
        self.assertEqual(runner.items_filter_in_os_shop([ap, material, sold]), [ap])

    def test_action_point_purchase_can_use_reserved_coins(self):
        runner = OSShop.__new__(OSShop)
        runner._opsi_action_point_purchase = True
        runner._shop_yellow_coins = 12345
        self.assertEqual(runner.get_currency_coins(self.item()), 12345)

    def test_action_point_purchase_sets_entire_stock_instead_of_legacy_batch_size(self):
        runner = OSShop.__new__(OSShop)
        runner.config = SimpleNamespace()
        runner.device = SimpleNamespace(image=None)
        runner._opsi_action_point_purchase = True
        runner._shop_yellow_coins = 100000
        runner.ui_ensure_index = Mock()
        item = self.item(count=25)
        item.total_count = 25
        with patch('module.os_shop.shop.OCR_SHOP_AMOUNT.ocr', return_value=1):
            self.assertTrue(runner.shop_buy_amount_handler(item))
        self.assertEqual(runner.ui_ensure_index.call_args.args[0], 25)

    def test_purchase_does_not_rescan_locked_or_unrecognized_goods(self):
        runner = OperationSiren.__new__(OperationSiren)
        runner.zone = SimpleNamespace(is_azur_port=True)
        runner.appear = Mock(return_value=True)
        for name in ('port_enter', 'port_shop_enter', 'port_shop_quit', 'port_quit'):
            setattr(runner, name, Mock())
        runner.handle_port_supply_buy = Mock(return_value=True)
        runner.scan_all = Mock(return_value=[self.item('DefaultItem')])
        self.assertTrue(runner.perform_port_shop_purchase(action_point_only=True))
        runner.scan_all.assert_not_called()
        self.assertFalse(runner._opsi_action_point_purchase)

    def test_resumed_purchase_with_no_available_action_points_completes(self):
        runner = OperationSiren.__new__(OperationSiren)
        runner.zone = SimpleNamespace(is_azur_port=True)
        runner.appear = Mock(return_value=True)
        runner.port_enter = Mock()
        runner.port_shop_enter = Mock()
        runner.port_shop_quit = Mock()
        runner.port_quit = Mock()
        runner.handle_port_supply_buy = Mock(return_value=False)
        runner.scan_all = Mock(return_value=[])
        self.assertTrue(runner.perform_port_shop_purchase(action_point_only=True))
        runner.scan_all.assert_not_called()
        self.assertFalse(runner._opsi_action_point_purchase)

    def test_normal_shop_result_is_preserved_and_filter_scope_restored(self):
        for action_only, empty in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(action_only=action_only, empty=empty):
                runner = OperationSiren.__new__(OperationSiren)
                runner.zone = SimpleNamespace(is_azur_port=True)
                runner.appear = Mock(return_value=True)
                for name in ('port_enter', 'port_shop_enter', 'port_shop_quit', 'port_quit'):
                    setattr(runner, name, Mock())
                runner.handle_port_supply_buy = Mock(return_value=not empty)
                runner.scan_all = Mock(side_effect=AssertionError('购买后不应全商店复扫'))
                self.assertEqual(OpsiShop.perform_port_shop_purchase(runner, action_point_only=action_only),
                                 action_only or not empty)
                self.assertFalse(runner._opsi_action_point_purchase)

    def test_missing_shop_still_raises_and_restores_filter_scope(self):
        runner = OperationSiren.__new__(OperationSiren)
        runner.zone = SimpleNamespace(is_azur_port=True)
        runner.appear = Mock(return_value=False)
        runner.port_enter = Mock()
        runner.port_shop_enter = Mock()
        with self.assertRaises(GameStuckError):
            runner.perform_port_shop_purchase(action_point_only=True)
        self.assertFalse(runner._opsi_action_point_purchase)


if __name__ == '__main__':
    unittest.main()
