"""用现有按钮资源和内存设备回放活动页到剧情入口的导航。"""

import unittest
from unittest.mock import Mock, call, patch

import numpy as np

from module.base.utils import load_image
from module.campaign.assets import (
    CHAPTER_20241219_PART1,
    CHAPTER_20241219_PART2,
    SWITCH_20241219_COMBAT,
    SWITCH_20241219_STORY,
)
from module.config.config import AzurLaneConfig
from module.eventstory.assets import (
    STORY_FINISHED, STORY_FIRST, TEMPLATE_VERITAS_BATTLE, TEMPLATE_VERITAS_FINAL,
    TEMPLATE_VERITAS_STORY_MIDDLE, VERITAS_FINISHED,
)
from module.eventstory.eventstory import EventStory
from module.eventstory.eventstory_20261124 import EventStory20261124
from module.eventstory.eventstory_base import EventStoryBase
from module.ui.page import (
    Page,
    page_campaign,
    page_campaign_menu,
    page_coalition,
    page_coalition_veritas,
    page_event,
    page_raid,
    page_sp,
)


class NavigationConfig(AzurLaneConfig):
    # 跨服只验证活动路由；资源统一使用国服原始像素。
    SERVER = 'cn'


def make_runner(event, page=page_sp, part=CHAPTER_20241219_PART1, mode='combat',
                finished=False, server='cn'):
    """合成 1280×720 控件画面，点击后到下一次截图才切换画面。"""
    def frame(*buttons):
        return np.maximum.reduce([load_image(button.file) for button in buttons])

    combat_image = frame(page.check_button, SWITCH_20241219_COMBAT, part)
    story_image = frame(page.check_button, SWITCH_20241219_STORY,
                        STORY_FINISHED if finished else STORY_FIRST)
    image = {
        'combat': combat_image,
        'story': story_image,
        'campaign': frame(page_campaign.check_button),
    }[mode]
    device = Mock(image=image, has_cached_image=True)
    pending = None

    def screenshot():
        nonlocal pending
        if device.screenshot.call_count > 10:
            raise AssertionError('导航未在限定截图次数内到达剧情入口')
        if pending is not None:
            device.image = pending
            pending = None

    def click(button):
        nonlocal pending
        if button.name == 'CAMPAIGN_GOTO_EVENT':
            pending = combat_image
        elif button.name == 'SWITCH_20241219_STORY':
            pending = story_image
        elif button.name != 'STORY_FIRST':
            raise AssertionError(f'出现非预期导航点击：{button.name}')

    device.screenshot.side_effect = screenshot
    device.click.side_effect = click
    config = NavigationConfig('template')
    config.override(SERVER=server)
    config.data['Event'] = {'Campaign': {'Event': event}}
    return EventStory(config=config, device=device)


class EventStoryNavigationTests(unittest.TestCase):
    def tearDown(self):
        # 导航断言失败时也清理共享路径，避免影响后续测试。
        Page.clear_connection()

    def assert_story_navigation(self, runner, expected_clicks):
        self.assertEqual(runner.ui_goto_event_story(), 'story')
        self.assertEqual([call.args[0].name for call in runner.device.click.call_args_list],
                         expected_clicks)
        self.assertEqual(runner.config.modified, {})

    def test_current_event_switches_from_both_parts_on_all_supported_servers(self):
        for server in ('cn', 'en', 'jp', 'tw'):
            for part in (CHAPTER_20241219_PART1, CHAPTER_20241219_PART2):
                with self.subTest(server=server, part=part.name):
                    runner = make_runner('event_20261022_cn', part=part, server=server)
                    self.assert_story_navigation(runner, ['SWITCH_20241219_STORY', 'STORY_FIRST'])
                    runner.device.screenshot.assert_called_once_with()

    def test_current_event_reuses_existing_story_page(self):
        runner = make_runner('event_20261022_cn', mode='story')
        self.assert_story_navigation(runner, ['STORY_FIRST'])
        runner.device.screenshot.assert_not_called()

    def test_current_event_enters_from_main_campaign(self):
        runner = make_runner('event_20261022_cn', mode='campaign')
        self.assert_story_navigation(runner,
                                     ['CAMPAIGN_GOTO_EVENT', 'SWITCH_20241219_STORY', 'STORY_FIRST'])
        self.assertEqual(runner.device.screenshot.call_count, 2)

    def test_previous_sp_event_keeps_its_navigation(self):
        runner = make_runner('event_20251023_cn')
        self.assert_story_navigation(runner, ['SWITCH_20241219_STORY', 'STORY_FIRST'])

    def test_regular_event_keeps_its_navigation(self):
        runner = make_runner('event_20250227_cn', page=page_event)
        self.assert_story_navigation(runner, ['SWITCH_20241219_STORY', 'STORY_FIRST'])

    def test_completed_story_returns_finish_without_clicking(self):
        for event, page in (('event_20261022_cn', page_sp),
                            ('event_20251023_cn', page_sp),
                            ('event_20250227_cn', page_event)):
            with self.subTest(event=event):
                runner = make_runner(event, page=page, mode='story', finished=True)
                self.assertEqual(runner.ui_goto_event_story(), 'finish')
                runner.device.click.assert_not_called()


class VeritasStoryTests(unittest.TestCase):
    event = 'coalition_20261124'

    def make_story(self):
        return EventStory20261124(config=NavigationConfig('template'), device=Mock())

    def test_tool_dispatches_by_detected_event_page(self):
        cases = [
            ('cn', page_coalition_veritas, 'veritas'),
            ('en', page_coalition_veritas, 'veritas'),
            ('jp', page_coalition_veritas, 'veritas'),
            ('cn', page_event, 'regular'),
            ('cn', page_sp, 'regular'),
            ('cn', page_coalition, 'stop'),
            ('cn', page_raid, 'stop'),
        ]
        for server, landed_page, expected in cases:
            with self.subTest(server=server, landed_page=landed_page.name):
                config = NavigationConfig('template')
                config.override(SERVER=server)
                # 即使联盟活动配置仍停留在真理学院，也要按实际进入的页面分流。
                config.data['Coalition'] = {'Campaign': {'Event': self.event}}

                menu_image = load_image(page_campaign_menu.check_button.file)
                landed_image = load_image(landed_page.check_button.file)
                device = Mock(image=menu_image, has_cached_image=True)
                device.app_is_running.return_value = True
                pending = None

                def screenshot():
                    nonlocal pending
                    if device.screenshot.call_count > 5:
                        raise AssertionError('探测活动页超出预期截图次数')
                    if pending is not None:
                        device.image = pending
                        pending = None

                def click(button):
                    nonlocal pending
                    if button.name == 'CAMPAIGN_MENU_GOTO_EVENT':
                        pending = landed_image
                    else:
                        raise AssertionError(f'出现非预期点击：{button.name}')

                device.screenshot.side_effect = screenshot
                device.click.side_effect = click
                runner = EventStory(config=config, device=device)

                with patch.object(EventStory20261124, 'run') as run_veritas, \
                        patch.object(EventStoryBase, 'run') as run_regular:
                    runner.run()

                self.assertEqual([c.args[0].name for c in device.click.call_args_list],
                                 ['CAMPAIGN_MENU_GOTO_EVENT'])
                if expected == 'veritas':
                    run_veritas.assert_called_once_with()
                    run_regular.assert_not_called()
                elif expected == 'regular':
                    run_regular.assert_called_once_with()
                    run_veritas.assert_not_called()
                    self.assertEqual(runner._detected_event_page, landed_page)
                else:
                    run_veritas.assert_not_called()
                    run_regular.assert_not_called()

    def test_tw_server_keeps_direct_regular_dispatch(self):
        config = NavigationConfig('template')
        config.override(SERVER='tw')
        config.data['Coalition'] = {'Campaign': {'Event': self.event}}
        runner = EventStory(config=config, device=Mock())
        with patch.object(EventStory, '_detect_event_story_page') as detect_page, \
                patch.object(EventStory20261124, 'run') as run_veritas, \
                patch.object(EventStoryBase, 'run') as run_regular:
            runner.run()
        detect_page.assert_not_called()
        run_veritas.assert_not_called()
        run_regular.assert_called_once_with()

    def test_already_in_event_page_dispatches_without_extra_navigation(self):
        for landed_page, expect_veritas in ((page_coalition_veritas, True),
                                            (page_event, False),
                                            (page_sp, False)):
            with self.subTest(landed_page=landed_page.name):
                config = NavigationConfig('template')
                config.override(SERVER='cn')
                config.data['Coalition'] = {'Campaign': {'Event': self.event}}
                device = Mock(image=load_image(landed_page.check_button.file), has_cached_image=True)
                device.app_is_running.return_value = True
                runner = EventStory(config=config, device=device)
                with patch.object(EventStory20261124, 'run') as run_veritas, \
                        patch.object(EventStoryBase, 'run') as run_regular:
                    runner.run()
                device.click.assert_not_called()
                if expect_veritas:
                    run_veritas.assert_called_once_with()
                    run_regular.assert_not_called()
                else:
                    run_regular.assert_called_once_with()
                    run_veritas.assert_not_called()
                    self.assertEqual(runner._detected_event_page, landed_page)

    def test_detected_event_page_overrides_stale_sp_config(self):
        runner = make_runner('event_20261022_cn', page=page_event, mode='combat')
        runner._detected_event_page = page_event
        self.assertEqual(runner.ui_goto_event_story(), 'story')
        self.assertEqual([c.args[0].name for c in runner.device.click.call_args_list],
                         ['SWITCH_20241219_STORY', 'STORY_FIRST'])

    def test_navigation_resets_scrolled_story_page(self):
        runner = self.make_story()
        runner.ui_ensure = Mock()
        runner.coalition_ensure_mode = Mock()
        runner._wait_event_story_state = Mock(side_effect=['unknown', 'story'])
        self.assertEqual(runner.ui_goto_event_story(), 'story')
        runner.ui_ensure.assert_called_once_with(page_coalition_veritas)
        self.assertEqual(runner.coalition_ensure_mode.call_args_list, [
            call(event=self.event, mode='story'),
            call(event=self.event, mode='battle'),
            call(event=self.event, mode='story'),
        ])

    def test_story_targets_and_completion_use_new_assets(self):
        runner = self.make_story()
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        runner.device.image = image
        self.assertEqual(runner.get_event_story_state(), 'unknown')
        targets = [
            (TEMPLATE_VERITAS_FINAL, 600, 310),
            (TEMPLATE_VERITAS_BATTLE, 420, 290),
            (TEMPLATE_VERITAS_STORY_MIDDLE, 380, 265),
            (TEMPLATE_VERITAS_STORY_MIDDLE, 305, 240),
        ]
        for template, x, y in targets:
            height, width = template.image.shape[:2]
            image[y:y + height, x:x + width] = template.image
            self.assertEqual(runner.get_event_story_state(), 'story')
            self.assertEqual(runner.get_event_story_button().area[:2], (x, y))

        runner.device.image = load_image(VERITAS_FINISHED.file)
        self.assertEqual(runner.get_event_story_state(), 'finish')
        self.assertEqual(runner.event_story(), 'finish')
        runner.device.click.assert_not_called()

    def test_veritas_story_battle_executes_and_settles_without_restarting(self):
        runner = self.make_story()
        runner.ui_goto_event_story = Mock(side_effect=['story', 'finish'])
        runner.event_story = Mock(return_value='battle')
        steps = Mock()
        runner.combat_execute = steps.execute
        runner.combat_status = steps.status
        runner.app_stop = steps.app_stop
        runner.app_start = steps.app_start
        runner.run_event_story()
        self.assertEqual(steps.mock_calls, [call.execute(), call.status(expected_end=runner.combat_expected_end)])


if __name__ == '__main__':
    unittest.main()
