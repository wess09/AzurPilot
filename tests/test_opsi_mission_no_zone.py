"""Operation Siren: a daily mission whose "View" never leaves the mission list (no sea zone) is skipped.

Live EN, 05/12/2026: Operation Info -> Missions showed a finished "Siren Research II" (Collect) on row 1 and
"Naval Exercise III" ("engage in a mock battle", no sea zone) on row 2. With SkipSirenResearchMission the bot
took row 2, tapped View, stayed on the list and waited until GameStuckError restarted the game (4 times).

Fixtures are crops of that screenshot pasted back at their positions: the Collect button of row 1, the View
button of row 2, and the "Operation Info" header.
"""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

import module.config.server as server
from module.base.utils import load_image
from module.os.operation_siren import OperationSiren
from module.os_handler.assets import MISSION_CHECK, MISSION_CHECKOUT, MISSION_FINISH

FIXTURES = Path(__file__).parent / 'fixtures' / 'opsi_mission_no_zone'
ROW = 110


def live_list():
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    for name, (x, y) in (('row1_collect', (990, 175)), ('row2_view', (990, 495)),
                         ('operation_info_header', (100, 110))):
        crop = load_image(str(FIXTURES / f'{name}.png'))
        image[y:y + crop.shape[0], x:x + crop.shape[1]] = crop
    return image


class NoZoneMissionTest(unittest.TestCase):
    def runner(self, command='OpsiDaily', pinned_after=None):
        runner = OperationSiren.__new__(OperationSiren)
        runner.config = SimpleNamespace(task=SimpleNamespace(command=command), SERVER='en')
        runner.device = SimpleNamespace(image=None, click=Mock())
        runner.loop = lambda: iter(range(40))
        runner.os_mission_enter = Mock(return_value=(-20, -20, 20, 20))
        runner._os_find_checkout_offset_skip_monthly_boss = Mock(return_value=(-20, 290, 20, 330))
        runner.is_in_opsi_explore = Mock(return_value=False)
        runner.is_in_map = Mock(return_value=False)
        clicks = []

        def appear_then_click(button, **kwargs):
            if button is MISSION_CHECKOUT:
                clicks.append(kwargs.get('offset'))
                return True
            return False

        runner.appear_then_click = Mock(side_effect=appear_then_click)
        # a normal mission pins its zone after a few taps; a no-zone mission never does
        runner.is_zone_pinned = Mock(side_effect=lambda: pinned_after is not None and len(clicks) >= pinned_after)
        runner.get_zone_pinned_name = Mock(return_value='DANGEROUS')
        runner.globe_enter = Mock()
        runner.name_to_zone = Mock(return_value='zone 72')
        runner.handle_popup_confirm = Mock(return_value=False)
        runner.is_in_os_mission = Mock(return_value=True)
        runner.match_template_color = Mock(return_value=True)
        runner.os_mission_quit = Mock()
        return runner, clicks

    def test_daily_skips_a_mission_that_never_leaves_the_list(self):
        runner, clicks = self.runner()
        self.assertEqual(runner.os_get_next_mission(skip_unavailable=True), 'mission_zone_unavailable')
        self.assertEqual(len(clicks), runner.MISSION_CHECKOUT_MAX_CLICKS)
        runner.os_mission_quit.assert_not_called()

    def test_other_tasks_move_to_the_next_row_or_quit(self):
        runner, clicks = self.runner(command='OpsiObscure')
        runner._os_find_checkout_offset_skip_monthly_boss.side_effect = [(-20, 290, 20, 330), None]
        self.assertIs(runner.os_get_next_mission(), False)
        # second lookup starts one row (110 px) below the mission that never left the list
        self.assertEqual(runner._os_find_checkout_offset_skip_monthly_boss.call_args_list[1].args[0],
                         (-20, 290 + ROW, 20, 330 + ROW))
        runner.os_mission_quit.assert_called_once_with()

    def test_normal_mission_that_pins_its_zone_is_unchanged(self):
        runner, clicks = self.runner(pinned_after=2)
        self.assertEqual(runner.os_get_next_mission(), 'pinned_at_mission_zone')
        self.assertEqual(len(clicks), 2)

    def test_live_en_list_has_collect_on_row_one_and_view_on_row_two(self):
        previous = server.server
        server.set_server('en')
        try:
            from module.base.base import ModuleBase
            from module.base.button import Button
            base = object.__new__(ModuleBase)
            base.device = SimpleNamespace(image=live_list(), stuck_record_add=lambda button: None)
            base.interval_timer = {}
            base.config = SimpleNamespace(SERVER='en', BUTTON_OFFSET=30)

            def fresh(button):
                return Button(area=button.raw_area, color=button.raw_color, button=button.raw_button,
                              file=button.raw_file, name=button.raw_name)

            self.assertTrue(base.appear(fresh(MISSION_CHECK), offset=(20, 20)))
            self.assertTrue(base.appear(fresh(MISSION_FINISH), offset=(-20, -20, 20, 20)))
            self.assertFalse(base.appear(fresh(MISSION_FINISH), offset=(-20, 290, 20, 330)))
            self.assertTrue(base.appear(fresh(MISSION_CHECKOUT), offset=(-20, 290, 20, 330)))
        finally:
            server.set_server(previous)


if __name__ == '__main__':
    unittest.main()
