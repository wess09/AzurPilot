"""活动关卡退役返回后要持续重试重新定位入口，不能只刷新一次。

回归 #1648：旧退役完成后游戏先经过过渡画面再回到活动关卡选择页。原来的
`enter_map()` 只在 `handle_retirement()` 返回时刷新一次入口按钮，此时活动页还没
出现，`refresh_entrance_after_retirement()` 直接返回旧按钮；页面稳定后旧按钮的
颜色又对不上，循环里没有任何 handler 能继续推进，只能空等到 GameStuckError。
"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from campaign.event_20261216_cn.campaign_base import CampaignBase as EventCampaignBase
from module.map.map_operation import MapOperation


class DropRecorder:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc, tb):
        return False


class RetirementEntranceRefreshTests(unittest.TestCase):
    def make_runner(self, old_matches=False, with_hook=True, old_tolerance=None):
        state = {'page': 'fleet_prep', 'refreshes': 0, 'clicks': [], 'shots': 0}
        old_button = SimpleNamespace(name='a3')
        new_button = SimpleNamespace(name='a3')
        tolerance = old_tolerance if old_tolerance is not None else (10 if old_matches else None)

        def screenshot():
            state['shots'] += 1
            self.assertLessEqual(state['shots'], 12, '退役返回后没有重新定位关卡入口，enter_map 卡死')
            if state['page'] == 'transition':
                state['page'] = 'event'

        def refresh(button):
            state['refreshes'] += 1
            if state['page'] == 'event' and not old_matches:
                return new_button
            return button

        def appear(button, **kwargs):
            threshold = kwargs.get('threshold', 10)
            return (button is old_button and state['page'] == 'event'
                    and tolerance is not None and threshold >= tolerance)

        def appear_then_click(button, **kwargs):
            if state['page'] != 'event':
                return False
            threshold = kwargs.get('threshold', 30)
            matched = button is new_button or (
                button is old_button and tolerance is not None and threshold >= tolerance)
            if matched:
                state['clicks'].append(button)
                state['page'] = 'in_map'
            return matched

        def handle_retirement():
            if state['page'] != 'fleet_prep':
                return False
            state['page'] = 'event' if old_matches else 'transition'
            return True

        runner = SimpleNamespace(
            config=SimpleNamespace(campaign_name='event_20261216_cn', DropRecord_CombatRecord=False),
            device=SimpleNamespace(screenshot=screenshot),
            stat=SimpleNamespace(new=lambda **kwargs: DropRecorder()),
            map_clear_percentage_timer=SimpleNamespace(reset=Mock()),
            is_in_map=Mock(return_value=False),
            map_is_auto_search=False,
            appear=Mock(side_effect=appear),
            appear_then_click=Mock(side_effect=appear_then_click),
            handover_conflict_appear=Mock(return_value=False),
            handle_map_mode_switch=Mock(return_value=False),
            handle_map_preparation=Mock(return_value=None),
            handle_auto_search_continue=Mock(return_value=False),
            handle_retirement=Mock(side_effect=handle_retirement),
            handle_use_data_key=Mock(return_value=False),
            handle_submarine_support_popup=Mock(return_value=False),
            handle_combat_low_emotion=Mock(return_value=False),
            handle_urgent_commission=Mock(return_value=False),
            handle_2x_book_popup=Mock(return_value=False),
            handle_submarine_cost_popup=Mock(return_value=False),
            handle_story_skip=Mock(return_value=False),
            handle_in_map_with_enemy_searching=Mock(side_effect=lambda **kwargs: state['page'] == 'in_map'),
        )
        if with_hook:
            runner.refresh_entrance_after_retirement = refresh
        return runner, state, old_button, new_button

    def test_entrance_refresh_is_retried_after_the_event_page_settles(self):
        runner, state, old_button, new_button = self.make_runner()
        self.assertTrue(MapOperation.enter_map(runner, old_button, mode='normal'))
        self.assertEqual(state['refreshes'], 2)
        self.assertEqual(state['clicks'], [new_button])

    def test_matching_entrance_does_not_trigger_extra_refresh(self):
        runner, state, old_button, _ = self.make_runner(old_matches=True)
        self.assertTrue(MapOperation.enter_map(runner, old_button, mode='normal'))
        self.assertEqual(state['refreshes'], 1)
        self.assertEqual(state['clicks'], [old_button])

    def test_campaign_without_refresh_hook_keeps_clicking_the_old_entrance(self):
        runner, state, old_button, _ = self.make_runner(old_matches=True, with_hook=False)
        self.assertTrue(MapOperation.enter_map(runner, old_button, mode='normal'))
        self.assertEqual(state['clicks'], [old_button])

    def test_entrance_only_clickable_at_click_tolerance_needs_no_second_refresh(self):
        # 模拟 wess09 的场景：退役后先过渡，随后旧入口需要容差 20 才能匹配。
        # 点击默认容差 30，应先正常点击成功，不再触发第二次刷新。
        runner, state, old_button, _ = self.make_runner(old_tolerance=20)
        self.assertTrue(MapOperation.enter_map(runner, old_button, mode='normal'))
        self.assertEqual(state['refreshes'], 1)
        self.assertEqual(state['clicks'], [old_button])


class EventRetirementHookTests(unittest.TestCase):
    def test_usable_entrance_at_click_tolerance_is_not_reidentified(self):
        old_button = SimpleNamespace(name='a3')
        context = SimpleNamespace(
            ui_page_appear=Mock(return_value=True),
            appear=Mock(side_effect=lambda button, **kwargs: (
                button is old_button and kwargs.get('threshold', 10) >= 20)),
            _get_stage_name=Mock(side_effect=AssertionError('不应重新识别入口')),
        )
        refreshed = EventCampaignBase.refresh_entrance_after_retirement(context, old_button)
        self.assertIs(refreshed, old_button)
        context.appear.assert_called_once_with(old_button, threshold=30)

    def test_reidentified_entrance_uses_click_tolerance(self):
        old_button = SimpleNamespace(name='a3')
        refreshed = SimpleNamespace(name='a3')
        context = SimpleNamespace(
            ui_page_appear=Mock(return_value=True),
            appear=Mock(side_effect=lambda button, **kwargs: (
                button is refreshed and kwargs.get('threshold', 10) >= 20)),
            _get_stage_name=Mock(),
            campaign_get_entrance=Mock(return_value=refreshed),
            device=SimpleNamespace(image=None),
        )
        result = EventCampaignBase.refresh_entrance_after_retirement(context, old_button)
        self.assertIs(result, refreshed)
        context.appear.assert_any_call(refreshed, threshold=30)


if __name__ == '__main__':
    unittest.main()
