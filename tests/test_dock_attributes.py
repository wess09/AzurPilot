"""原生暗框/婚舰回归、技能居中排版及固定槽位合并。"""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from module.device.scroll_capture import capture_scroll
from module.retire.dock_attributes import check_layout, merge_page, parse_skill, read_skills, skill_crops
from module.retire.dock_card_grid import CardBox, COLUMN_LEFTS, find_card_boxes
from module.retire.dock import DOCK_SCROLL
from module.retire.dock_capture import VIEWPORT, capture

FIXTURES = Path(__file__).parent / 'fixtures/dock_attributes'


class DockAttributesTests(unittest.TestCase):
    def test_native_grid_includes_all_dark_and_decorated_cards(self):
        boxes = find_card_boxes(Image.open(FIXTURES / 'grid.png'))
        check_layout(boxes, 28)
        self.assertEqual([len([b for b in boxes if b.row == r]) for r in range(4)], [7] * 4)

    def test_partial_last_row_and_missing_middle_slot(self):
        pixels = np.array(Image.open(FIXTURES / 'grid.png'))
        pixels[690:, COLUMN_LEFTS[5]:] = 30
        boxes = find_card_boxes(Image.fromarray(pixels))
        check_layout(boxes, 26)
        pixels[690:, COLUMN_LEFTS[2]:COLUMN_LEFTS[2] + 146] = 30
        with self.assertRaisesRegex(ValueError, '缺格'):
            find_card_boxes(Image.fromarray(pixels))

    def test_native_centered_skill_rows_and_max_level(self):
        for name, texts, expected in [('one', ['Lv.Max'], [10]),
                                      ('two', ['Lv.I', 'Lv.9'], [1, 9]),
                                      ('three', ['Lv.Max', 'Lv.9', 'Lv.1'], [10, 9, 1])]:
            with self.subTest(name=name):
                pixels = np.array(Image.open(FIXTURES / f'skills-{name}.png').convert('RGB'))
                box = CardBox(0, 0, (0, 0, 146, 208))
                self.assertEqual(len(skill_crops(pixels, box)), len(expected))
                self.assertEqual(read_skills(pixels, [box], Mock(ocr_for_single_lines=Mock(return_value=texts))),
                                 [dict(skills=expected)])
        for value in ('', 'Lv.0', 'Lv.11', '8Lv.9', 'Lv.Max8'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_skill(value)

    def test_fixed_order_merges_duplicate_ships_without_identity_reads(self):
        boxes = [CardBox(0, c, (0, 0, 146, 208)) for c in range(2)]
        ships = [dict(name='贝尔法斯特', level=100), dict(name='贝尔法斯特', level=100)]
        merge_page(ships, boxes, boxes, [dict(skills=[1, 1]), dict(skills=[8, 9])])
        self.assertEqual([s['skills'] for s in ships], [[1, 1], [8, 9]])
        before = [s.copy() for s in ships]
        with self.assertRaises(ValueError):
            merge_page(ships, boxes[:1], boxes, [dict(skills=[10])])
        self.assertEqual(ships, before)

    def test_bottom_thumb_releases_touch_when_motion_match_is_missing(self):
        first = np.zeros((720, 1280, 3), np.uint8)

        def touch(point, speed, stop):
            stop.wait(2)

        with patch('module.device.scroll_capture._movement', side_effect=[None, 0, 0, 0, 0]), \
                patch('module.device.scroll_capture.monotonic', side_effect=[0, .1, .1, .2, .3, .6, .6]):
            frame, _, _, _ = capture_scroll(first, lambda: first, touch, lambda: None,
                                            name='船坞', region=(85, 100, 1225, 620),
                                            touch_point=(1170, 620), speed=350,
                                            observe=Mock(side_effect=AssertionError('未匹配运动不应拼接')),
                                            at_bottom=lambda _: True)
        self.assertIs(frame, first)

    def test_slow_frame_capture_keeps_all_four_rows_on_a_359_pixel_jump(self):
        panorama = np.array(Image.open(FIXTURES / 'grid.png').convert('RGB'))
        left, top, right, bottom = VIEWPORT
        first = np.zeros((720, 1280, 3), np.uint8)
        last = first.copy()
        first[top:bottom, left:right] = panorama[:bottom - top]
        last[top:bottom, left:right] = panorama[359:359 + bottom - top]
        x1, y1, x2, y2 = DOCK_SCROLL.area
        first[y1:y1 + 100, x1:x2] = DOCK_SCROLL.color
        last[y2 - 100:y2, x1:x2] = DOCK_SCROLL.color
        ticks = iter(np.arange(0, 10, .1))
        with patch('module.retire.dock_capture.dock_top', return_value=first), \
                patch('module.device.scroll_capture.monotonic', side_effect=lambda: next(ticks)):
            pixels = capture(Mock(), read_frame=lambda: last,
                             touch=lambda point, speed, stop: stop.wait(2), check_stop=lambda: None)
        check_layout(find_card_boxes(Image.fromarray(pixels)), 28)
        np.testing.assert_array_equal(pixels, panorama)
