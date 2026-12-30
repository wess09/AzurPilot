"""华为渠道服悬浮球：通过 dumpsys 窗口坐标定位并拖到上边沿中央收起。"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import numpy as np

from module.handler.channel_float import (
    ChannelFloatHandler,
    huawei_float_grab_point,
    parse_huawei_float_windows,
)
from module.ui.page import page_main, page_main_white

# 实测 dumpsys window windows 片段（已去掉无关字段）
VISIBLE_LEFT = """  Window #2 Window{c42b600 u0 com.huawei.hms.game.circle}:
  mOwnerUid=10124 showForAllUsers=false package=com.bilibili.blhx.huawei appop=NONE
  mAttrs={(0,330)(wrapxwrap) gr=TOP LEFT CENTER sim={adjust=pan} ty=APPLICATION fmt=TRANSLUCENT
  Requested w=72 h=72 mLayoutSeq=4797
  mViewVisibility=0x0 mHaveFrame=true mObscured=false
  mFrame=[0,330][72,402] last=[0,330][72,402]
  Surface: shown=true layer=0 alpha=1.0 rect=(0.0,0.0) 72 x 72 transform=(1.0, 0.0, 1.0, 0.0)
"""

HIDDEN_PANEL = """  Window #3 Window{94b9b3d u0 com.huawei.hms.game.circle}:
  mOwnerUid=10124 showForAllUsers=false package=com.bilibili.blhx.huawei appop=NONE
  mAttrs={(0,0)(fillxwrap) gr=TOP CENTER_VERTICAL sim={adjust=pan} ty=APPLICATION fmt=TRANSLUCENT
  Requested w=1280 h=186 mLayoutSeq=4793
  mViewVisibility=0x8 mHaveFrame=true mObscured=false
  mFrame=[0,0][1280,186] last=[0,0][1280,186]
  Surface: shown=false layer=0 alpha=1.0 rect=(0.0,0.0) 1280 x 186 transform=(1.0, 0.0, 1.0, 0.0)
"""

HIDDEN_TOP = """  Window #2 Window{c42b600 u0 com.huawei.hms.game.circle}:
  mOwnerUid=10124 showForAllUsers=false package=com.bilibili.blhx.huawei appop=NONE
  mAttrs={(588,-9)(wrapxwrap) gr=TOP LEFT CENTER sim={adjust=pan} ty=APPLICATION fmt=TRANSLUCENT
  Requested w=72 h=72 mLayoutSeq=4811
  mViewVisibility=0x4 mHaveFrame=true mObscured=false
  mFrame=[588,0][660,72] last=[588,0][660,72]
Surface: shown=false layer=0 alpha=1.0 rect=(0.0,0.0) 72 x 72 transform=(1.0, 0.0, 1.0, 0.0)
"""

VISIBLE_TOP = """  Window #2 Window{3b1f38d u0 com.huawei.hms.game.circle}:
  mOwnerUid=10124 showForAllUsers=false package=com.bilibili.blhx.huawei appop=NONE
  mAttrs={(469,0)(wrapxwrap) gr=TOP LEFT CENTER sim={adjust=pan} ty=APPLICATION fmt=TRANSLUCENT
  Requested w=72 h=72 mLayoutSeq=4811
  mViewVisibility=0x0 mHaveFrame=true mObscured=false
  mFrame=[469,0][541,72] last=[469,0][541,72]
  Surface: shown=true layer=0 alpha=1.0 rect=(0.0,0.0) 72 x 72 transform=(1.0, 0.0, 1.0, 0.0)
"""

OTHER_WINDOW = """  Window #5 Window{f678058 u0 com.bilibili.blhx.huawei/com.manjuu.azurlane.MainActivity}:
  mAttrs={(0,0)(fillxfill) ty=BASE_APPLICATION fmt=TRANSLUCENT
  mFrame=[0,0][1280,720]
  Surface: shown=true
"""


def make_config(package='com.bilibili.blhx.huawei', server='cn_channel-1', switch=True):
    return SimpleNamespace(
        data={
            'Restart': {'Restart': {'MoveChannelFloat': switch}},
            'Alas': {'Emulator': {'PackageName': package, 'ServerName': server}},
        },
        Emulator_ControlMethod='ADB',
    )


def make_handler():
    handler = object.__new__(ChannelFloatHandler)
    handler.config = make_config()
    handler.device = Mock()
    handler.device.image = np.zeros((720, 1280, 3), dtype=np.uint8)
    handler.device.sleep = Mock()
    handler.device.swipe_adb = Mock()
    handler.device.drag = Mock()
    return handler


class HuaweiFloatWindowTest(unittest.TestCase):
    def test_parse_keeps_only_visible_small_float_window(self):
        output = OTHER_WINDOW + VISIBLE_LEFT + HIDDEN_PANEL
        self.assertEqual(
            parse_huawei_float_windows(output, 1280, 720),
            [(0, 330, 72, 402)],
        )

    def test_hidden_float_after_drag_is_ignored(self):
        output = HIDDEN_TOP + HIDDEN_PANEL
        self.assertEqual(parse_huawei_float_windows(output, 1280, 720), [])

    def test_content_bounds_are_used_when_mframe_is_missing(self):
        output = HIDDEN_TOP + """  Window #9 Window{abc u0 com.huawei.hms.game.circle}:
  mViewVisibility=0x0 mHaveFrame=true
  content=[600,10][672,82] visible=[600,10][672,82]
  Surface: shown=true
"""
        self.assertEqual(parse_huawei_float_windows(output, 1280, 720), [(600, 10, 672, 82)])

    def test_grab_point_follows_docked_edge(self):
        cases = [
            ((0, 330, 72, 402), (18, 366)),
            ((1208, 330, 1280, 402), (1262, 366)),
            ((604, 0, 676, 72), (640, 36)),
            ((604, 648, 676, 720), (640, 684)),
            ((500, 300, 572, 372), (536, 336)),
        ]
        for frame, expected in cases:
            with self.subTest(frame=frame):
                self.assertEqual(huawei_float_grab_point(frame, 1280, 720), expected)

    def test_visible_top_center_window_is_not_considered_hidden(self):
        handler = make_handler()
        handler.device.adb_shell = Mock(return_value=VISIBLE_TOP + HIDDEN_PANEL)
        self.assertFalse(handler._wait_huawei_float_hidden(timeout=0.01))

    def test_enabled_for_4399_and_huawei_channels_only(self):
        for package in ('com.bilibili.blhx.huawei', 'com.bilibili.blhx.m4399'):
            with self.subTest(package=package):
                handler = object.__new__(ChannelFloatHandler)
                handler.config = make_config(package=package)
                self.assertTrue(handler._enabled())
        for package, server, switch in [
            ('com.tencent.tmgp.bilibili.blhx', 'cn_channel-1', True),
            ('com.bilibili.blhx.huawei', 'cn', True),
            ('com.bilibili.blhx.huawei', 'cn_channel-1', False),
        ]:
            with self.subTest(package=package, server=server, switch=switch):
                handler = object.__new__(ChannelFloatHandler)
                handler.config = make_config(package=package, server=server, switch=switch)
                self.assertFalse(handler._enabled())

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_run_huawei_drags_left_float_to_top_center_and_verifies_hidden(self, _read):
        handler = make_handler()
        handler.device.adb_shell = Mock(side_effect=[VISIBLE_LEFT + HIDDEN_PANEL,
                                                     HIDDEN_TOP + HIDDEN_PANEL])
        self.assertTrue(handler._run_huawei())
        handler.device.swipe_adb.assert_called_once_with(
            (18, 366), (640, 8), duration=1.2)
        self.assertEqual(handler.device.adb_shell.call_count, 2)

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_run_huawei_also_hides_float_visible_at_top_center(self, _read):
        handler = make_handler()
        handler.device.adb_shell = Mock(side_effect=[VISIBLE_TOP + HIDDEN_PANEL,
                                                     HIDDEN_TOP + HIDDEN_PANEL])
        self.assertTrue(handler._run_huawei())
        handler.device.swipe_adb.assert_called_once_with(
            (505, 36), (640, 8), duration=1.2)
        self.assertEqual(handler.device.adb_shell.call_count, 2)

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_run_huawei_retries_when_float_stays_visible(self, _read):
        handler = make_handler()
        handler.device.adb_shell = Mock(side_effect=[VISIBLE_LEFT + HIDDEN_PANEL,
                                                     VISIBLE_TOP + HIDDEN_PANEL])
        handler._wait_huawei_float_hidden = Mock(side_effect=[False, True])
        self.assertTrue(handler._run_huawei())
        self.assertEqual(handler.device.swipe_adb.call_args_list, [
            call((18, 366), (640, 8), duration=1.2),
            call((505, 36), (640, 8), duration=1.2),
        ])
        self.assertEqual(handler.device.adb_shell.call_count, 2)

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_run_huawei_does_not_drag_when_no_window(self, _read):
        handler = make_handler()
        handler.device.adb_shell = Mock(return_value=HIDDEN_PANEL)
        self.assertTrue(handler._run_huawei())
        handler.device.swipe_adb.assert_not_called()
        handler.device.drag.assert_not_called()

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_run_dispatches_huawei_after_classic_main_page(self, _read):
        handler = make_handler()
        handler.device.app_is_running = Mock(return_value=True)
        handler.device.screenshot = Mock()
        handler.appear = Mock(
            side_effect=lambda button, **kwargs: button is page_main.check_button)
        handler.device.adb_shell = Mock(side_effect=[VISIBLE_LEFT + HIDDEN_PANEL,
                                                     HIDDEN_TOP + HIDDEN_PANEL])
        self.assertTrue(handler.run())
        handler.appear.assert_any_call(page_main_white.check_button, offset=(30, 30))
        handler.appear.assert_any_call(page_main.check_button, offset=(30, 30))
        handler.device.swipe_adb.assert_called_once_with(
            (18, 366), (640, 8), duration=1.2)

    @patch('module.handler.channel_float.read_run_param',
           side_effect=lambda config, name, default, lo, hi: default)
    def test_non_adb_control_uses_drag_without_endpoint_click(self, _read):
        handler = make_handler()
        handler.config.Emulator_ControlMethod = 'minitouch'
        handler.device.adb_shell = Mock(side_effect=[VISIBLE_LEFT + HIDDEN_PANEL,
                                                     HIDDEN_TOP + HIDDEN_PANEL])
        self.assertTrue(handler._run_huawei())
        handler.device.drag.assert_called_once_with(
            (18, 366), (640, 8), point_random=(0, 0, 0, 0),
            swipe_duration=0.6, hold_duration=0.2, name='HUAWEI_FLOAT_DRAG')
        handler.device.swipe_adb.assert_not_called()


if __name__ == '__main__':
    unittest.main()
