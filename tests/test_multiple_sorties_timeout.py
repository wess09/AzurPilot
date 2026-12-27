"""连续作战设置面板：读不到有效次数/油耗时的超时兜底。

`MULTIPLE_SORTIES_OIL_OCR` 恒读 0 时，`handle_multiple_sorties_preparation` 永远
return False，`enter_map` 的截图循环就会在面板上原地忙等（#1627）。
面板阶段现在有无进展超时：超过 MULTIPLE_SORTIES_PREPARE_TIMEOUT 秒没有任何点击就
设置 `_multiple_sorties_abort` 并点关闭，由 `enter_map` 抛出 ScriptEnd。
"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import module.config.server as server

server.server = 'cn'

from module.campaign.multiple_sorties import (
    MULTIPLE_SORTIES_PREPARE_TIMEOUT, MultipleSorties, multiple_sorties_count,
)
from module.exception import ScriptEnd
from module.map.assets import MULTIPLE_SORTIES_CLOSE


class FakeTimer:
    def __init__(self, reached=False):
        self._started = False
        self._reached = reached
        self.reset_count = 0

    def started(self):
        return self._started

    def start(self):
        self._started = True
        return self

    def reached(self):
        return self._reached

    def reset(self):
        self.reset_count += 1
        return self


class MultipleSortiesTimeoutTest(unittest.TestCase):
    def make_context(self, timer):
        return SimpleNamespace(
            _multiple_sorties_abort=None,
            _multiple_sorties_wait=timer,
            appear_then_click=Mock(return_value=True),
        )

    def test_panel_timeout_aborts_and_closes(self):
        context = self.make_context(FakeTimer(reached=True))
        self.assertTrue(MultipleSorties.handle_multiple_sorties_preparation(context))
        self.assertIsInstance(context._multiple_sorties_abort, ScriptEnd)
        context.appear_then_click.assert_called_once_with(
            MULTIPLE_SORTIES_CLOSE, offset=(20, 20), interval=2)

    def test_after_abort_only_keeps_closing_panel(self):
        context = self.make_context(FakeTimer(reached=True))
        MultipleSorties.handle_multiple_sorties_preparation(context)
        context.appear_then_click.reset_mock()
        self.assertTrue(MultipleSorties.handle_multiple_sorties_preparation(context))
        context.appear_then_click.assert_called_once_with(
            MULTIPLE_SORTIES_CLOSE, offset=(20, 20), interval=2)

    def test_progress_click_resets_wait_timer(self):
        timer = FakeTimer(reached=False)
        context = self.make_context(timer)
        context._multiple_sorties_phase = 'max'
        self.assertTrue(MultipleSorties.handle_multiple_sorties_preparation(context))
        self.assertEqual(timer.reset_count, 1)
        self.assertIsNone(context._multiple_sorties_abort)

    def test_timeout_is_positive(self):
        self.assertGreater(MULTIPLE_SORTIES_PREPARE_TIMEOUT, 0)

    def test_clamped_count_is_logged(self):
        config = SimpleNamespace(Campaign_MultipleSortiesCount=50,
                                 StopCondition_MapAchievement='map_3_stars')
        with patch('module.campaign.multiple_sorties.logger') as logger:
            self.assertEqual(multiple_sorties_count(config), 1)
        self.assertTrue(any('50 -> 1' in str(call.args) for call in logger.info.call_args_list))


if __name__ == '__main__':
    unittest.main()
