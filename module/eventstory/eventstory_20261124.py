import cv2

from module.base.utils import color_similar, get_color
from module.coalition.ui import CoalitionUI
from module.eventstory.assets import (
    REWARD_GOT,
    TEMPLATE_VERITAS_BATTLE,
    TEMPLATE_VERITAS_FINAL,
    TEMPLATE_VERITAS_STORY_MIDDLE,
    VERITAS_FINISHED,
)
from module.eventstory.eventstory_base import EventStoryBase
from module.ui.page import page_coalition_veritas


class EventStory20261124(EventStoryBase, CoalitionUI):
    event_name = 'coalition_20261124'
    allow_event_battle_kill_game = False

    def ui_goto_event_story(self):
        if not self.ui_goto_veritas():
            return 'unknown'
        self.coalition_ensure_mode(event=self.event_name, mode='story')

        for _ in range(3):
            state = self._wait_event_story_state()
            if state != 'unknown':
                return state
            self.coalition_ensure_mode(event=self.event_name, mode='battle')
            self.coalition_ensure_mode(event=self.event_name, mode='story')

        return 'unknown'

    def get_event_story_button(self):
        area = (0, 160, 880, 530)
        image = self.image_crop(area, copy=False)
        for template in (TEMPLATE_VERITAS_STORY_MIDDLE, TEMPLATE_VERITAS_BATTLE, TEMPLATE_VERITAS_FINAL):
            buttons = template.match_multi(image)
            color = cv2.mean(template.image)[:3]
            if template is TEMPLATE_VERITAS_STORY_MIDDLE:
                buttons = sorted(buttons, key=lambda button: button.area[0])
            for button in buttons:
                button = button.move(area[:2])
                if color_similar(get_color(self.device.image, button.area), color, threshold=20):
                    return button
        return None

    def is_event_story_finished(self):
        return self.appear(VERITAS_FINISHED, offset=(20, 20)) or self.appear(REWARD_GOT, offset=(50, 30))

    def get_event_story_state(self):
        if self.is_event_story_finished():
            return 'finish'
        if self.get_event_story_button() is not None:
            return 'story'
        return 'unknown'

    def handle_event_story(self, interval=2):
        timer = self.get_interval_timer(TEMPLATE_VERITAS_STORY_MIDDLE, interval=interval)
        if not timer.reached():
            return False
        button = self.get_event_story_button()
        if button is None:
            return False
        self.device.click(button)
        timer.reset()
        return True

    def combat_expected_end(self):
        return self.ui_page_appear(page_coalition_veritas)
