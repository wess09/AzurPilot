"""Tests for InfoHandler._continuous_story_skip.

The method only inspects device.click_record, so the handler is built with
object.__new__ to avoid creating a real config and device.

A real Device stores str(button) in click_record, which is the format the
method compares against str(STORY_SKIP). Both the deque used by Device and a
plain list are covered here.
"""
from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from module.base.timer import Timer
from module.handler.assets import STORY_SKIP, STORY_SKIP_3, STORY_SKIP_CENTER
from module.handler.info_handler import InfoHandler, OS_CLICK_SAFE_AREA

STORY_SKIP_NAME = str(STORY_SKIP)
STORY_SKIP_3_NAME = str(STORY_SKIP_3)


def make_handler(history):
    """Build an InfoHandler backed by the given click history."""
    handler = object.__new__(InfoHandler)
    handler.device = SimpleNamespace(click_record=deque(history, maxlen=15))
    return handler


class TestContinuousStorySkip:
    def test_empty_history(self):
        assert make_handler([])._continuous_story_skip() is False

    def test_single_story_skip(self):
        assert make_handler([STORY_SKIP_NAME])._continuous_story_skip() is False

    def test_two_story_skip(self):
        assert make_handler([STORY_SKIP_NAME, STORY_SKIP_NAME])._continuous_story_skip() is True

    def test_two_story_skip_at_end_of_longer_history(self):
        history = ['STORY_SKIP_3', 'POPUP_CONFIRM_STORY_SKIP', STORY_SKIP_NAME, STORY_SKIP_NAME]
        assert make_handler(history)._continuous_story_skip() is True

    def test_story_skip_separated_by_other_click(self):
        history = [STORY_SKIP_NAME, 'POPUP_CONFIRM_STORY_SKIP', STORY_SKIP_NAME]
        assert make_handler(history)._continuous_story_skip() is False

    def test_only_last_click_is_story_skip(self):
        assert make_handler([STORY_SKIP_3_NAME, STORY_SKIP_NAME])._continuous_story_skip() is False

    def test_only_previous_click_is_story_skip(self):
        assert make_handler([STORY_SKIP_NAME, STORY_SKIP_3_NAME])._continuous_story_skip() is False

    def test_story_skip_3_is_not_story_skip(self):
        assert make_handler([STORY_SKIP_3_NAME, STORY_SKIP_3_NAME])._continuous_story_skip() is False

    def test_renamed_popup_confirm_is_not_story_skip(self):
        history = ['POPUP_CONFIRM_STORY_SKIP', 'POPUP_CONFIRM_STORY_SKIP']
        assert make_handler(history)._continuous_story_skip() is False

    def test_plain_list_click_record(self):
        handler = object.__new__(InfoHandler)
        handler.device = SimpleNamespace(click_record=[STORY_SKIP_NAME, STORY_SKIP_NAME])
        assert handler._continuous_story_skip() is True

    def test_deque_drops_older_clicks(self):
        """Only the two newest clicks matter, even after the deque overflows."""
        history = ['OLDER_CLICK'] * 20 + [STORY_SKIP_NAME, STORY_SKIP_NAME]
        assert make_handler(history)._continuous_story_skip() is True


@pytest.mark.parametrize('task,allow_skip,confirmed,history,expected', [
    ('EventStory', True, True, [STORY_SKIP_NAME] * 2, STORY_SKIP_CENTER),
    ('EventStory', True, True, [STORY_SKIP_NAME], STORY_SKIP),
    ('EventStory', False, True, [], OS_CLICK_SAFE_AREA),
    ('EventStory', True, False, [STORY_SKIP_NAME] * 2, None),
    ('IslandDailyInteract', True, True, [STORY_SKIP_NAME] * 2, STORY_SKIP),
    ('IslandDailyInteract', False, True, [STORY_SKIP_NAME] * 2, OS_CLICK_SAFE_AREA),
])
def test_story_skip_uses_center_only_for_confirmed_non_island_story(task, allow_skip, confirmed, history, expected):
    handler = make_handler(history)
    handler.config = SimpleNamespace(task=SimpleNamespace(command=task), STORY_ALLOW_SKIP=allow_skip)
    handler.device.click = Mock()
    handler.story_popup_timeout = Timer(10)
    handler._is_story_black = Mock(return_value=False)
    handler._story_option_timer = Mock(reached=Mock(return_value=False))
    handler._story_confirm = Mock(reached=Mock(return_value=confirmed))
    handler.appear = Mock(side_effect=lambda button, **kwargs: button is STORY_SKIP_3)
    handler.appear_then_click = Mock(return_value=False)
    handler.interval_reset = Mock()
    handler.interval_clear = Mock()

    assert handler.story_skip() is (expected is not None)
    if expected is None:
        handler.device.click.assert_not_called()
    else:
        handler.device.click.assert_called_once_with(expected)
