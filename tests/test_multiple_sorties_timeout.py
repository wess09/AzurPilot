"""连续作战设置面板：读不到有效次数/油耗时的超时兜底。

`MULTIPLE_SORTIES_OIL_OCR` 恒读 0 时，`handle_multiple_sorties_preparation` 永远
return False，`enter_map` 的截图循环就会在面板上原地忙等（#1627）。
面板阶段现在有无进展超时：超过 MULTIPLE_SORTIES_PREPARE_TIMEOUT 秒没有确认到进展就
抛出 ScriptEnd 结束本次任务，不再等面板关闭；读到的次数真正变化才算进展。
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
            device=SimpleNamespace(image=None),
            appear_then_click=Mock(return_value=True),
        )

    def test_panel_timeout_raises_script_end(self):
        context = self.make_context(FakeTimer(reached=True))
        with self.assertRaises(ScriptEnd):
            MultipleSorties.handle_multiple_sorties_preparation(context)
        self.assertIsInstance(context._multiple_sorties_abort, ScriptEnd)
        context.appear_then_click.assert_called_once_with(
            MULTIPLE_SORTIES_CLOSE, offset=(20, 20), interval=2)

    def test_after_abort_keeps_closing_panel(self):
        context = self.make_context(FakeTimer())
        context._multiple_sorties_abort = ScriptEnd('aborted')
        self.assertTrue(MultipleSorties.handle_multiple_sorties_preparation(context))
        context.appear_then_click.assert_called_once_with(
            MULTIPLE_SORTIES_CLOSE, offset=(20, 20), interval=2)

    def test_click_without_visible_progress_does_not_reset_wait(self):
        timer = FakeTimer()
        context = self.make_context(timer)
        context._multiple_sorties_phase = 'max'
        self.assertTrue(MultipleSorties.handle_multiple_sorties_preparation(context))
        self.assertEqual(timer.reset_count, 0)

    def test_count_change_resets_wait_timer(self):
        timer = FakeTimer()
        context = self.make_context(timer)
        context._multiple_sorties_phase = 'limit'
        context._multiple_sorties_last_count = None
        context._multiple_sorties_stable = Mock()
        with patch('module.campaign.multiple_sorties.OCR_MULTIPLE_COUNT') as ocr:
            ocr.ocr.return_value = 7
            ocr.last_valid = True
            self.assertFalse(MultipleSorties.handle_multiple_sorties_preparation(context))
        self.assertEqual(timer.reset_count, 1)
        self.assertEqual(context._multiple_sorties_last_count, 7)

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
