"""国服限时换装展示弹窗的底栏实机截图回放。

仅保留底栏 UI，贴回 1280×720 黑底，不含角色卡片或账号信息。
"""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import numpy as np
import module.config.server as server

server.server = 'cn'

from module.base.utils import load_image
from module.handler.assets import LOGIN_CHECK
from module.handler.login import LoginHandler
from module.ui.assets import (SKIN_PROMOTION_DISMISS, SKIN_PROMOTION_NO_REMINDER,
                              SKIN_PROMOTION_REWARD_MARKER)
from module.ui.page import page_main, page_main_white
from module.ui.ui import UI

FIXTURES = Path(__file__).parent / 'fixtures'


def screen(name='footer_a.png'):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[615:688] = load_image(str(FIXTURES / 'skin_promotion' / name))
    return image


def make_ui(image=None, cls=UI, region='cn'):
    ui = object.__new__(cls)
    ui.config = SimpleNamespace(SERVER=region, BUTTON_OFFSET=(30, 30), data={})
    ui.device = Mock(image=screen() if image is None else image.copy())
    ui.interval_timer = {}
    return ui


class SkinPromotionPopupTests(unittest.TestCase):
    def test_actual_footers_close_only_confirm(self):
        for name in ('footer_a.png', 'footer_b.png'):
            with self.subTest(name=name):
                ui = make_ui(screen(name))
                self.assertTrue(ui.ui_page_main_popups())
                ui.device.click.assert_called_once_with(SKIN_PROMOTION_DISMISS)
                left, top, right, bottom = SKIN_PROMOTION_DISMISS.button
                self.assertTrue(977 <= left < right <= 1213)
                self.assertTrue(620 <= top < bottom <= 676)
                ui.device.screenshot.assert_not_called()

    def test_all_three_markers_required(self):
        for marker in (SKIN_PROMOTION_DISMISS, SKIN_PROMOTION_NO_REMINDER,
                       SKIN_PROMOTION_REWARD_MARKER):
            with self.subTest(marker=marker):
                image = screen()
                x1, y1, x2, y2 = marker.area
                image[y1-5:y2+5, x1-5:x2+5] = 0
                ui = make_ui(image)
                self.assertFalse(ui.ui_page_main_popups())
                ui.device.click.assert_not_called()

    def test_confirmation_alone_is_not_clicked(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        x1, y1, x2, y2 = SKIN_PROMOTION_DISMISS.area
        image[y1:y2, x1:x2] = screen()[y1:y2, x1:x2]
        ui = make_ui(image)
        self.assertFalse(ui.ui_page_main_popups())
        ui.device.click.assert_not_called()

    def test_other_region_is_not_clicked(self):
        for region in ('en', 'jp', 'tw'):
            with self.subTest(region=region):
                ui = make_ui(region=region)
                self.assertFalse(ui.ui_page_main_popups())
                ui.device.click.assert_not_called()

    def test_other_pages_are_not_clicked(self):
        pages = [FIXTURES / 'campaign_event_navigation' / name
                 for name in ('crimson.png', 'light.png')]
        pages += [Path(page.check_button.file) for page in (page_main, page_main_white)]
        for p in pages:
            with self.subTest(p=p):
                ui = make_ui(load_image(str(p)))
                self.assertFalse(ui.ui_page_main_popups())
                ui.device.click.assert_not_called()

    def test_dismiss_cooldown(self):
        ui = make_ui()
        self.assertTrue(ui.ui_page_main_popups())
        self.assertFalse(ui.ui_page_main_popups())
        ui.device.click.assert_called_once_with(SKIN_PROMOTION_DISMISS)

    def test_navigation_chain(self):
        ui = make_ui()
        ui.ui_page_os_popups = Mock(return_value=False)
        ui.handle_popup_confirm = Mock(return_value=False)
        ui.handle_urgent_commission = Mock(return_value=False)
        self.assertTrue(ui.ui_additional())
        ui.device.click.assert_called_once_with(SKIN_PROMOTION_DISMISS)

    def test_login_waits_for_stable_main_after_dismissal(self):
        for main_page in (page_main, page_main_white):
            with self.subTest(theme=main_page.name):
                login = make_ui(cls=LoginHandler)
                popup = login.device.image.copy()
                login_image = load_image(LOGIN_CHECK.file)
                main_image = load_image(main_page.check_button.file)
                login.handle_cn_user_agreement = Mock(return_value=False)
                login.handle_popup_confirm = Mock(return_value=False)
                login.handle_urgent_commission = Mock(return_value=False)
                clock = [100.0]
                main_frames = []

                def screenshot():
                    if login.device.screenshot.call_count > 20:
                        self.fail('登录循环没有在主界面确认后退出')
                    clock[0] += 1
                    if login.device.screenshot.call_count == 1:
                        login.device.image = login_image.copy()
                    elif login.device.screenshot.call_count <= 3:
                        login.device.image = popup.copy()
                    else:
                        login.device.image = main_image.copy()
                        main_frames.append(login.device.screenshot.call_count)

                with patch('module.base.timer.time', side_effect=lambda: clock[0]):
                    login.device.screenshot.side_effect = screenshot
                    self.assertTrue(login._handle_app_login())

                self.assertGreaterEqual(len(main_frames), 5)
                self.assertEqual(login.device.click.call_args_list,
                                 [call(LOGIN_CHECK), call(SKIN_PROMOTION_DISMISS)])
                login.device.app_stop.assert_not_called()
                login.device.app_start.assert_not_called()


if __name__ == '__main__':
    unittest.main()
