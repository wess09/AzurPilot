"""装备码输入确认流程的回归测试。"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from module.equipment.assets import EQUIPMENT_CODE_ENTER, EQUIPMENT_CODE_TEXTBOX
from module.equipment.equipment_code import EquipmentCodeHandler
from module.exception import RequestHumanTakeover


class TestEquipmentCodePreviewWait(unittest.TestCase):
    """等待循环应当先判断正向退出状态，再处理点击。"""

    @staticmethod
    def _handler():
        handler = object.__new__(EquipmentCodeHandler)
        handler.config = SimpleNamespace(Emulator_ControlMethod='MaaTouch')
        return handler

    def test_adb_preview_failure_does_not_open_input_method_settings(self):
        handler = self._handler()
        handler.config.Emulator_ControlMethod = 'ADB'
        handler.device = Mock()
        handler.loop = Mock(return_value=range(2))
        handler._code_input_adb = Mock(return_value=True)
        handler._code_wait_preview_loaded = Mock(return_value=False)
        with patch('module.equipment.equipment_code.Timer') as timer:
            timer.return_value.reached_and_reset.return_value = True
            self.assertFalse(handler._code_input('equipment code'))
        self.assertEqual(handler._code_input_adb.call_count, 2)
        handler.device.input_text_fastinput_ime.assert_not_called()

    def test_fastinput_fallback_waits_for_keyboard_and_positive_preview(self):
        handler = self._handler()
        handler.device = Mock()
        handler.device.current_ime_adb.side_effect = [('ime', True), ('ime', False), ('ime', False)]
        handler.loop = Mock(side_effect=[range(2), range(2), range(3)])
        handler._code_input_adb = Mock(return_value=False)
        handler.is_code_preview_loaded = Mock(side_effect=[False, True])
        handler.appear_then_click = Mock(return_value=True)

        with patch('module.equipment.equipment_code.Timer') as timer:
            timer.return_value.reached_and_reset.return_value = True
            self.assertTrue(handler._code_input('equipment code'))
        self.assertEqual(handler._code_input_adb.call_count, 2)
        handler.device.input_text_fastinput_ime.assert_called_once_with('equipment code', EQUIPMENT_CODE_TEXTBOX)
        handler.appear_then_click.assert_called_once_with(EQUIPMENT_CODE_ENTER, offset=(5, 5), interval=3)
        self.assertEqual(handler.is_code_preview_loaded.call_count, 2)

    def test_existing_uiautomator_control_still_tries_legacy_adb_first(self):
        handler = self._handler()
        handler.config = SimpleNamespace(Emulator_ControlMethod='MaaTouch')
        handler.device = Mock()
        handler.loop = Mock(return_value=range(2))
        handler._code_input_adb = Mock(return_value=True)
        handler._code_wait_preview_loaded = Mock(return_value=True)

        with patch('module.equipment.equipment_code.Timer') as timer:
            timer.return_value.reached_and_reset.return_value = True
            self.assertTrue(handler._code_input('equipment code'))

        handler.device.click.assert_called_once_with(EQUIPMENT_CODE_TEXTBOX)
        handler._code_input_adb.assert_called_once_with('equipment code')
        handler.device.input_text_fastinput_ime.assert_not_called()

    def test_fastinput_fallback_preserves_takeover(self):
        handler = self._handler()
        handler.device = Mock()
        handler.loop = Mock(return_value=())
        handler.device.input_text_fastinput_ime.side_effect = RequestHumanTakeover
        handler._code_wait_preview_loaded = Mock()

        with self.assertRaises(RequestHumanTakeover):
            handler._code_input('equipment code')

        handler._code_wait_preview_loaded.assert_not_called()

    def test_equipment_supports_adb_and_existing_uiautomator_controls(self):
        handler = self._handler()
        for method in ('uiautomator2', 'minitouch', 'MaaTouch', 'ADB', 'Hermit', 'nemu_ipc', 'azurpilot_android'):
            with self.subTest(method=method):
                handler.config = SimpleNamespace(Emulator_ControlMethod=method)
                self.assertEqual(handler.equipment_code_supported(), method in ('ADB', 'uiautomator2', 'minitouch', 'MaaTouch'))

    def test_loaded_preview_exits_without_clicking_visible_confirm(self):
        handler = self._handler()
        handler.loop = Mock(return_value=iter([None]))
        handler.appear_then_click = Mock()
        handler.is_code_preview_loaded = Mock(return_value=True)

        self.assertTrue(handler._code_wait_preview_loaded())
        handler.appear_then_click.assert_not_called()
        handler.is_code_preview_loaded.assert_called_once_with()

    def test_confirm_is_clicked_until_preview_loads(self):
        handler = self._handler()
        handler.loop = Mock(return_value=iter([None, None]))
        handler.appear_then_click = Mock(return_value=True)
        handler.is_code_preview_loaded = Mock(side_effect=[False, True])

        self.assertTrue(handler._code_wait_preview_loaded())
        handler.appear_then_click.assert_called_once_with(
            EQUIPMENT_CODE_ENTER, offset=(5, 5), interval=3
        )
        self.assertEqual(handler.is_code_preview_loaded.call_count, 2)

    def test_unknown_preview_times_out(self):
        handler = self._handler()
        handler.loop = Mock(return_value=iter([None, None]))
        handler.appear_then_click = Mock(return_value=False)
        handler.is_code_preview_loaded = Mock(return_value=False)

        self.assertFalse(handler._code_wait_preview_loaded())
        self.assertEqual(handler.is_code_preview_loaded.call_count, 2)
        self.assertEqual(handler.appear_then_click.call_count, 2)

    def test_azurpilot_android_clicks_visible_enter_before_shell_fallback(self):
        handler = self._handler()
        handler.config = SimpleNamespace(Emulator_ControlMethod='azurpilot_android')
        handler.device = Mock(azurpilot_android_display_id=4)
        handler.loop = Mock(return_value=iter([None, None]))
        handler.appear_then_click = Mock(return_value=True)
        handler.is_code_preview_loaded = Mock(side_effect=[False, True])

        self.assertTrue(handler._code_wait_preview_loaded())
        handler.appear_then_click.assert_called_once_with(
            EQUIPMENT_CODE_ENTER, offset=(5, 5), interval=3
        )
        handler.device.azurpilot_android_shell.assert_not_called()

    def test_azurpilot_android_sends_enter_on_virtual_display_when_confirm_not_visible(self):
        handler = self._handler()
        handler.config = SimpleNamespace(Emulator_ControlMethod='azurpilot_android')
        handler.device = Mock(azurpilot_android_display_id=4)
        handler.loop = Mock(return_value=iter([None, None]))
        handler.appear_then_click = Mock(return_value=False)
        handler.is_code_preview_loaded = Mock(side_effect=[False, True])

        self.assertTrue(handler._code_wait_preview_loaded())
        handler.appear_then_click.assert_called_once_with(
            EQUIPMENT_CODE_ENTER, offset=(5, 5), interval=3
        )
        handler.device.azurpilot_android_shell.assert_called_once_with(
            'input -d 4 keyevent KEYCODE_ENTER', timeout=3
        )

    def test_azurpilot_android_clipboard_fallback_recovers_code_from_parcel(self):
        parcel_stdout = (
            "uid=2000(shell) gid=2000(shell)\n"
            "Result: Parcel(\t\n"
            "0x00000050: 00000001 00000001 00000014 7949554d '............MUIy'\n"
            "0x00000060: 7738434e 76417a4c 7738434d 3d414458 'NC8wLzAvMC8wXDA='\n"
            ")\n"
        )
        handler = self._handler()
        handler.config = SimpleNamespace(
            Emulator_ControlMethod='azurpilot_android',
            EquipmentCode_ExportToConfig=True,
            EquipmentCode_Config='',
        )
        handler.device = Mock()
        handler.device.azurpilot_android_shell.return_value = {'ok': True, 'stdout': parcel_stdout}
        handler.equipment_code_supported = Mock(return_value=True)
        handler._code_enter = Mock()
        handler.current_ship = Mock(return_value='DD')
        handler._code_export = Mock(return_value=None)
        handler._code_copy = Mock(return_value=True)
        handler.set_code = Mock(return_value=True)
        handler._code_apply = Mock(return_value=True)

        self.assertTrue(handler.code_clear(name='DD'))
        handler._code_copy.assert_called_once_with()
        handler.device.azurpilot_android_shell.assert_called_once()
        handler.set_code.assert_called_once_with(name='DD', code='MUIyNC8wLzAvMC8wXDA=')
        self.assertEqual(handler.last_code, 'MUIyNC8wLzAvMC8wXDA=')


class TestEquipmentCodePreviewState(unittest.TestCase):
    """装备预览只能通过已知的正向状态确认。"""

    @staticmethod
    def _handler(empty_states, occupied_states, special=False):
        handler = object.__new__(EquipmentCodeHandler)
        handler.appear = Mock(side_effect=empty_states)
        handler._code_preview_slot_occupied = Mock(side_effect=occupied_states)
        handler._code_special_equip_occupied = Mock(return_value=special)
        return handler

    def test_regular_occupied_slot_confirms_loaded_preview(self):
        handler = self._handler(
            empty_states=[False, True, True, True, True],
            occupied_states=[True, False, False, False, False],
        )

        self.assertTrue(handler.is_code_preview_loaded())
        handler._code_special_equip_occupied.assert_not_called()

    def test_unknown_regular_slot_does_not_confirm_preview(self):
        handler = self._handler(empty_states=[False], occupied_states=[False])

        self.assertFalse(handler.is_code_preview_loaded())

    def test_ambiguous_regular_slot_does_not_confirm_preview(self):
        handler = self._handler(empty_states=[True], occupied_states=[True])

        self.assertFalse(handler.is_code_preview_loaded())

    def test_special_slot_is_checked_after_five_empty_slots(self):
        handler = self._handler(
            empty_states=[True, True, True, True, True, False, False],
            occupied_states=[False, False, False, False, False],
            special=True,
        )

        self.assertTrue(handler.is_code_preview_loaded())
        handler._code_special_equip_occupied.assert_called_once_with()

    def test_known_empty_or_locked_special_slot_is_not_loaded(self):
        for sixth_states in ([True], [False, True]):
            with self.subTest(sixth_states=sixth_states):
                handler = self._handler(
                    empty_states=[True, True, True, True, True, *sixth_states],
                    occupied_states=[False, False, False, False, False],
                    special=True,
                )

                self.assertFalse(handler.is_code_preview_loaded())
                handler._code_special_equip_occupied.assert_not_called()

    def test_empty_preview_uses_positive_slot_matches(self):
        for sixth_states in ([True], [False, True]):
            with self.subTest(sixth_states=sixth_states):
                handler = object.__new__(EquipmentCodeHandler)
                handler.appear = Mock(
                    side_effect=[True, True, True, True, True, *sixth_states]
                )

                self.assertTrue(handler.is_code_preview_empty())

    def test_clear_loop_exits_only_on_positive_empty_preview(self):
        handler = object.__new__(EquipmentCodeHandler)
        handler.loop = Mock(return_value=iter([None]))
        handler.is_code_preview_empty = Mock(return_value=True)
        handler.appear_then_click = Mock()

        self.assertTrue(handler._code_preview_clear())
        handler.appear_then_click.assert_not_called()


if __name__ == '__main__':
    unittest.main()
