"""原生暗框/婚舰回归、技能居中排版及固定槽位合并。"""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from module.device.scroll_capture import capture_scroll
from module.exception import MindCalculatorScanError
from module.retire.dock_attributes import (
    check_layout, find_detail_boxes, merge_page, parse_skill, read_attributes, read_skills, skill_crops,
)
from module.retire.dock_card_grid import CardBox, COLUMN_LEFTS, find_card_boxes
from module.retire.dock import DOCK_SCROLL
from module.retire.dock_capture import VIEWPORT, capture
from module.retire.dock_scan import DockScan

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

    def test_single_card_attribute_ocr_failure_marks_only_that_card_for_review(self):
        pixels = np.zeros((220, 1140, 3), np.uint8)
        boxes = [CardBox(0, c, (COLUMN_LEFTS[c], 10, COLUMN_LEFTS[c] + 146, 218)) for c in range(3)]
        ships = [dict(name=f'舰{i}', level=100, review=False, source='自动扫描第 1 页') for i in range(3)]

        state1_ocr = Mock(ocr_for_single_lines=Mock(return_value=[
            '1689', '82', '159', '☑', '67', '50',
            '4000', '100', '0', '200', '90', '100',
            '2000', '50', '120', '0', '80', '80',
        ]))
        state2_ocr = Mock(ocr_for_single_lines=Mock(return_value=[
            '136', '28', '87', '6', '1077',
            '200', '30', '0', '', '3000',
            '150', '40', '50', '8', '2100',
        ]))

        merge_page(ships, boxes, boxes, read_attributes(pixels, boxes, state1_ocr, 1))
        merge_page(ships, boxes, boxes, read_attributes(pixels, boxes, state2_ocr, 2))

        self.assertTrue(ships[0]['review'])
        self.assertIn('属性1OCR未确认(air)', ships[0]['source'])
        self.assertEqual(ships[0]['base_stats'], {
            'durability': 1689, 'cannon': 82, 'torpedo': 159, 'reload': 67,
            'antiaircraft': 136, 'dodge': 28, 'antisub': 87,
        })
        self.assertEqual((ships[0]['affinity'], ships[0]['oil'], ships[0]['power']), (50, 6, 1077))

        self.assertTrue(ships[1]['review'])
        self.assertIn('属性2OCR未确认(oil)', ships[1]['source'])
        self.assertEqual(ships[1]['base_stats']['air'], 200)
        self.assertEqual(ships[1]['power'], 3000)
        self.assertNotIn('oil', ships[1])

        self.assertFalse(ships[2]['review'])
        self.assertEqual(ships[2]['source'], '自动扫描第 1 页')
        self.assertEqual(len(ships[2]['base_stats']), 8)

    def test_single_card_skill_failure_preserves_other_skills(self):
        one = np.array(Image.open(FIXTURES / 'skills-one.png').convert('RGB'))
        two = np.array(Image.open(FIXTURES / 'skills-two.png').convert('RGB'))
        blank = np.zeros_like(one)
        noisy = np.zeros_like(one)
        for y in (62, 82, 102, 122):
            noisy[y:y + 10, 10:45] = 220

        pixels = np.zeros((220, 1140, 3), np.uint8)
        boxes = [CardBox(0, c, (COLUMN_LEFTS[c], 10, COLUMN_LEFTS[c] + 146, 218)) for c in range(4)]
        for box, card_img in zip(boxes, (two, blank, noisy, one), strict=True):
            l, t, r, b = box.area
            pixels[t:b, l:r] = card_img

        ships = [dict(name=f'舰{i}', level=100, review=False, source='自动扫描第 1 页') for i in range(4)]
        ocr = Mock(ocr_for_single_lines=Mock(return_value=['Lv.1', 'v.9', 'Lv.Max']))
        merge_page(ships, boxes, boxes, read_skills(pixels, boxes, ocr))

        self.assertEqual(ships[0]['skills'], [1, None])
        self.assertTrue(ships[0]['review'])
        self.assertIn('技能等级OCR未确认', ships[0]['source'])

        for idx in (1, 2):
            self.assertEqual(ships[idx]['skills'], [])
            self.assertTrue(ships[idx]['review'])
            self.assertIn('技能行位置未确认', ships[idx]['source'])

        self.assertEqual(ships[3]['skills'], [10])
        self.assertFalse(ships[3]['review'])

    def test_layout_mismatch_still_aborts_while_single_card_ocr_failure_completes(self):
        panorama = np.array(Image.open(FIXTURES / 'grid.png').convert('RGB'))
        boxes = find_card_boxes(Image.fromarray(panorama))
        broken = panorama.copy()
        broken[boxes[0].area[1] + 35:boxes[0].area[3], boxes[0].area[0]:boxes[0].area[2]] = 30
        with self.assertRaisesRegex(ValueError, '卡位与默认页不一致'):
            find_detail_boxes(broken, boxes, 3)

        scanner = DockScan.__new__(DockScan)
        scanner.config = SimpleNamespace(config_name='testpilot', stop_event=None,
                                         Dock_ScanAttributes=True, Dock_ScanSkills=True)
        scanner.device = Mock()
        scanner._attribute_set = Mock()

        def fill_slots(*_):
            scanner._scan_slots = [dict(name=f'舰{i}', level=100, review=False, source='自动扫描第 1 页')
                                   for i in range(len(boxes))]

        scanner._scan_panorama = Mock(side_effect=fill_slots)
        scanner._capture_dock = Mock(side_effect=[panorama, panorama, panorama, panorama])
        names = Mock(ocr_for_single_lines=lambda crops: [''] * len(crops))
        levels = Mock()
        with patch('module.retire.dock_scan.find_detail_boxes', return_value=boxes), \
                patch('module.retire.dock_scan.read_stars', return_value=dict(stars=6, max_stars=6, full_star=True)), \
                patch('module.retire.dock_attributes.skill_crops', return_value=[np.zeros((10, 10), np.uint8)]):
            scanner._scan_continuous(names, levels, len(boxes))

        self.assertEqual(len(scanner._scan_slots), len(boxes))
        self.assertTrue(all(ship['review'] for ship in scanner._scan_slots))
        self.assertTrue(all(ship['skills'] == [None] for ship in scanner._scan_slots))

        scanner._capture_dock = Mock(side_effect=[panorama, broken])
        with self.assertRaises(MindCalculatorScanError):
            scanner._scan_continuous(names, levels, len(boxes))
