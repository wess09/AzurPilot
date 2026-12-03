"""Mine/Forest: a slot recorded as idle that actually has a finished batch (or is busy) must not stall dispatch.

Live EN runs on 30/11 and 01/12/2026: after collecting one Forest slot, its detail window reappeared late, the
next slot's check read that old window (without tapping the next slot) and recorded a slot with a finished
batch as idle. Dispatch then waited for the character screen until GameStuckError restarted the game.

Fixtures are the slot detail window (500, 140, 780, 600) from live EN screens, pasted onto a black frame:
- work_complete.png: "Work Complete" with "Collect x4" (the screenshot the stuck error saved);
- working.png: a Forest slot producing.
"""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import module.config.server as server
from module.base.utils import load_image

FIXTURES = Path(__file__).parent / 'fixtures' / 'island_post_state_en'
AREA = (500, 140, 780, 600)


def frame(name):
    x1, y1, x2, y2 = AREA
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[y1:y2, x1:x2] = load_image(str(FIXTURES / f'{name}.png'))
    return image


class PostStateTest(unittest.TestCase):
    def setUp(self):
        self._server = server.server
        server.set_server('en')
        from module.island.island import Island
        from module.island.island_mine_forest import IslandMineForest
        config = SimpleNamespace(SERVER='en', BUTTON_OFFSET=30, IslandMine_WorkerFilter='WorkerJuu',
                                 IslandForest_WorkerFilter='WorkerJuu')
        with patch.object(Island, '__init__', lambda self, *a, **k: setattr(self, 'config', config)):
            self.task = IslandMineForest()
        self.task.interval_timer = {}
        self.task.POST_STATE_SETTLE_SECONDS = 0.3
        self.task.device = SimpleNamespace(image=None, screenshot=lambda: None, click=lambda *a, **k: None,
                                           stuck_record_add=lambda b: None, sleep=lambda s: None,
                                           click_record_clear=lambda: None)

    def tearDown(self):
        server.set_server(self._server)

    def show(self, name):
        self.task.device.image = frame(name)

    def test_settle_recognises_working_and_gives_up_on_unknown(self):
        self.show('working')
        self.assertTrue(self.task._settle_post_state_after_collect())
        self.task.device.image = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.assertFalse(self.task._settle_post_state_after_collect())

    def run_post_plant(self, collected_state):
        task = self.task
        calls = []

        def post_get_stay():
            calls.append('collect')
            self.show(collected_state)
            return True

        with patch.object(task, 'post_close', side_effect=lambda: calls.append('close') or True), \
                patch.object(task, 'post_open', side_effect=lambda post: self.show('work_complete') or True), \
                patch.object(task, 'post_get_stay', side_effect=post_get_stay), \
                patch.object(task, 'select_character', side_effect=AssertionError('must not wait for characters')):
            result = task.post_plant(SimpleNamespace(name='ISLAND_FOREST_POST2'), 'Elegant', 'forest',
                                     'time_forest2', need_count=None)
        return result, calls

    def test_finished_batch_is_collected_then_busy_slot_skipped(self):
        # after collecting, the slot keeps producing its remaining runs: skip it instead of waiting
        result, calls = self.run_post_plant('working')
        self.assertFalse(result)
        self.assertEqual(calls.count('collect'), 1)
        self.assertIn('close', calls)

    def test_finished_batch_that_will_not_collect_is_skipped(self):
        result, calls = self.run_post_plant('work_complete')
        self.assertFalse(result)
        self.assertEqual(calls.count('collect'), 2)

    def test_markers_match_only_their_window(self):
        from module.island.island_mine_forest import (ISLAND_POST_CHECK, ISLAND_POST_VACANT_CHECK, ISLAND_WORKING,
                                                       ISLAND_WORK_COMPLETE, POST_GET)
        self.show('work_complete')
        self.assertTrue(self.task.appear(ISLAND_WORK_COMPLETE, offset=1))
        self.assertTrue(self.task.appear(POST_GET, offset=(50, 0)))
        self.assertTrue(self.task.appear(ISLAND_POST_VACANT_CHECK, offset=1))
        self.assertFalse(self.task.appear(ISLAND_WORKING))
        self.show('working')
        self.assertTrue(self.task.appear(ISLAND_WORKING))
        self.assertTrue(self.task.appear(ISLAND_POST_CHECK, offset=1))
        self.assertFalse(self.task.appear(ISLAND_WORK_COMPLETE, offset=1))


if __name__ == '__main__':
    unittest.main()
