from module.base.decorator import cached_property
from module.base.timer import Timer
from module.base.utils import rgb2gray
from module.campaign.campaign_ui import CampaignUI
from module.combat.combat import Combat
from module.eventstory.assets import *
from module.handler.login import LoginHandler
from module.logger import logger
from module.ui.page import page_event, page_sp


class EventStoryBase(CampaignUI, Combat, LoginHandler):
    _detected_event_page = None

    @cached_property
    def event_name(self):
        return self.config.cross_get('Event.Campaign.Event', '')

    def _get_event_story_page(self):
        if self._detected_event_page is not None:
            return self._detected_event_page
        if self.event_name in [
            'event_20251023_cn',
            'event_20261022_cn',
        ]:
            # SP event
            return page_sp
        # most events show as page_event
        return page_event

    def ui_goto_event_story(self):
        """
        Returns:
            str: 'finish', 'story', 'unknown'
        """
        self.ui_ensure(self._get_event_story_page())
        self.campaign_ensure_mode_20241219('story')

        for _ in range(3):
            state = self._wait_event_story_state()
            if state != 'unknown':
                return state
            # 剧情页可能已滑离入口，切换模式后恢复初始位置。
            self.campaign_ensure_mode_20241219('combat')
            self.campaign_ensure_mode_20241219('story')

        return 'unknown'

    def _wait_event_story_state(self):
        timeout = Timer(2, count=6).start()
        for _ in self.loop():
            state = self.get_event_story_state()
            logger.attr('EventStoryState', state)
            if state != 'unknown':
                return state
            if timeout.reached():
                logger.warning('Wait EventStoryState timeout')
                return 'unknown'

    @cached_property
    def is_event_20250724(self):
        return self.event_name in ('event_20250724_cn', 'event_20221124_cn')

    def get_event_20250724_button(self):
        """
        Returns:
            Button | None:
        """
        if not self.is_event_20250724:
            return None
        area = (0, 72, 1280, 560)
        image = self.image_crop(area, copy=False)
        image = rgb2gray(image)
        sim, button = TEMPLATE_ALCHEMIST_STORY.match_result(image)
        if sim >= 0.85:
            button = button.move(area[:2])
            # move down to click the text
            button = button.move((0, 44))
            return button
        sim, button = TEMPLATE_ALCHEMIST_BATTLE.match_result(image)
        if sim >= 0.85:
            button = button.move(area[:2])
            # move down to click the text
            button = button.move((0, 44))
            return button
        return None

    def handle_event_20250724(self, interval=2):
        """
        In Alchemist collab 2, story button just appear everywhere

        Returns:
            bool: If clicked
        """
        if not self.is_event_20250724:
            return False
        interval = self.get_interval_timer(TEMPLATE_ALCHEMIST_STORY, interval=interval)
        if not interval.reached():
            return False
        button = self.get_event_20250724_button()
        if button:
            self.device.click(button)
            interval.reset()
            return True
        else:
            return False

    def handle_event_20250814(self):
        """关闭奇渊下的秘密剧情结束后显示的状态弹窗。"""
        return self.appear_then_click(POPUP_RPG_STATUS, offset=(20, 20), interval=3)

    def handle_event_story(self, interval=2):
        return self.handle_event_20250724(interval=interval)

    def is_event_story_finished(self):
        return self.match_template_color(STORY_FINISHED, offset=(20, 20)) or self.appear(
            REWARD_GOT, offset=(50, 30))

    def event_story(self, skip_first_screenshot=True):
        """
        Args:
            skip_first_screenshot:

        Returns:
            str: 'battle' or 'finish'
        """
        logger.hr('Event story', level=1)
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            # End
            if self.is_combat_executing() or self.is_combat_loading():
                logger.info('run_story end at battle')
                return 'battle'
            if self.is_event_story_finished():
                logger.info('run_story end at finished state')
                return 'finish'

            # Story skip
            if self.handle_story_skip():
                self.interval_clear([STORY_MIDDLE, BATTLE_MIDDLE])
                continue
            if self.handle_get_items():
                continue

            # Clicks
            if self.appear_then_click(STORY_FIRST, offset=(20, 20), interval=3):
                self.story_skip_interval_clear()
                self.popup_interval_clear()
                self.device.click_record_clear()
                continue
            if self.match_template_color(STORY_LAST, offset=(20, 20), interval=3):
                self.device.click(STORY_LAST)
                self.story_skip_interval_clear()
                self.popup_interval_clear()
                self.device.click_record_clear()
                continue
            if self.appear_then_click(STORY_MIDDLE, offset=(20, 200), interval=3):
                self.story_skip_interval_clear()
                self.popup_interval_clear()
                self.device.click_record_clear()
                continue
            if self.appear_then_click(BATTLE_MIDDLE, offset=(20, 200), interval=3):
                self.story_skip_interval_clear()
                self.popup_interval_clear()
                self.device.click_record_clear()
                continue
            if self.handle_event_story():
                self.story_skip_interval_clear()
                self.popup_interval_clear()
                self.device.click_record_clear()
                continue
            if self.handle_event_20250814():
                continue

    @cached_property
    def allow_event_battle_kill_game(self):
        # 幽影迷城的剧情战要正常结算才算通关。
        return self.event_name != 'event_20260908_cn'

    def combat_expected_end(self):
        return self.ui_page_appear(page_event) or self.ui_page_appear(page_sp)

    def run_event_story(self):
        """
        Loop until event story finished
        Handle story battles
        """
        while 1:
            state = self.ui_goto_event_story()
            if state == 'finish':
                break
            result = self.event_story()
            if result == 'battle':
                logger.hr('Event Story Battle', level=2)
                if self.allow_event_battle_kill_game:
                    # 旧活动允许通过重启跳过剧情战。
                    self.config.override(Error_HandleError=True)
                    self.app_stop()
                    self.app_start()
                else:
                    self.combat_execute()
                    self.combat_status(expected_end=self.combat_expected_end)
                continue
            if result == 'finish':
                # Run after finished event story, in order to close GET_ITEMS
                logger.hr('Event story finish', level=2)
                self.ui_goto_main()
                self.ui_goto_event_story()

    def get_event_story_state(self):
        """
        Returns:
            str: 'finish', 'story', 'unknown'
        """
        if self.is_event_story_finished():
            return 'finish'

        if self.appear_then_click(STORY_FIRST, offset=(20, 20)):
            return 'story'
        if self.match_template_color(STORY_LAST, offset=(20, 20)):
            return 'story'
        if self.appear_then_click(STORY_MIDDLE, offset=(20, 200)):
            return 'story'
        if self.appear_then_click(BATTLE_MIDDLE, offset=(20, 200)):
            return 'story'
        if self.get_event_20250724_button():
            return 'story_alchemist'

        return 'unknown'

    def run(self):
        event = self.event_name
        if event in [
            # event story is in event minigame
            'event_20260226_cn',
        ]:
            logger.info(f'Current event ({event}) does not have event story, stopped')
            return

        if not self.device.app_is_running():
            logger.warning('Game is not running, start it')
            self.app_start()

        self.run_event_story()

        # Scheduler
        pass
