"""Regression checks for retirement navigation without a device."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from module.retire import retirement as r


class RetirementPopupTests(TestCase):
    def make_retirement(self, server='cn'):
        flow = r.Retirement.__new__(r.Retirement)
        flow.config = SimpleNamespace(
            SERVER=server, OldRetire_SR=False, OldRetire_SSR=False,
            Retirement_RetireMode='one_click_retire',
        )
        flow.device = Mock()
        return flow

    def test_confirmation_does_not_exit_with_second_equipment_popup(self):
        flow = self.make_retirement()
        frames = iter([
            {r.GET_ITEMS_1},
            {r.IN_RETIREMENT_CHECK, r.EQUIP_CONFIRM_2},
            {r.IN_RETIREMENT_CHECK},
        ])
        frame = {r.EQUIP_CONFIRM_2}
        clicks = []

        def screenshot():
            nonlocal frame
            frame = next(frames)

        def appear_then_click(button, **_):
            if button in frame:
                clicks.append(button)
                return True
            return False

        flow.device.screenshot = screenshot
        flow.device.click.side_effect = clicks.append
        flow.appear = lambda button, **_: button in frame
        flow.appear_then_click = appear_then_click
        flow.match_template_color = Mock(return_value=False)
        flow.handle_popup_confirm = Mock(return_value=False)
        flow.interval_clear = Mock()
        flow.interval_reset = Mock()
        flow.popup_interval_clear = Mock()
        flow._unable_to_enhance = False

        flow._retirement_confirm()

        self.assertEqual(clicks, [r.EQUIP_CONFIRM_2, r.GET_ITEMS_1_RETIREMENT_SAVE, r.EQUIP_CONFIRM_2])
        self.assertEqual(frame, {r.IN_RETIREMENT_CHECK})

    def test_dismantle_dialog_can_arrive_after_back_click(self):
        flow = self.make_retirement()
        flow.device.image = object()
        frame = set()
        cancel = Mock()
        cancel.match_luma.return_value = True
        flow.appear = lambda button, **_: button in frame

        def ui_back(check_button, appear_button, additional, **_):
            nonlocal frame
            frame = {r.IN_RETIREMENT_CHECK, r.BACK_ARROW}
            self.assertFalse(check_button())
            self.assertTrue(appear_button())
            flow.device.click(r.BACK_ARROW)
            # The incident screenshot does not show either dock marker.
            frame = {r.EQUIP_CONFIRM, r.BACK_ARROW}
            self.assertFalse(check_button())
            self.assertFalse(appear_button())
            self.assertTrue(additional())
            frame = set()
            self.assertTrue(check_button())
            self.assertFalse(appear_button())
            self.assertFalse(additional())

        flow.ui_back = ui_back
        with patch.object(r, 'copy', return_value=cancel):
            flow._retirement_quit()

        self.assertEqual([c.args[0] for c in flow.device.click.call_args_list], [r.BACK_ARROW, cancel])

    def test_cancel_requires_both_dialog_markers_and_verified_server(self):
        for server, confirm, cancel_found in [('cn', False, True), ('cn', True, False), ('en', True, True)]:
            with self.subTest(server=server, confirm=confirm, cancel_found=cancel_found):
                flow = self.make_retirement(server=server)
                flow.device.image = object()
                cancel = Mock()
                cancel.match_luma.return_value = cancel_found
                flow.appear = lambda button, **_: button is r.EQUIP_CONFIRM and confirm

                def ui_back(check_button, appear_button, additional, **_):
                    self.assertTrue(check_button())
                    self.assertFalse(appear_button())
                    self.assertFalse(additional())

                flow.ui_back = ui_back
                with patch.object(r, 'copy', return_value=cancel):
                    flow._retirement_quit()

                flow.device.click.assert_not_called()
