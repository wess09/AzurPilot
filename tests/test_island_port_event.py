"""Exercise the map destination click with synthetic frames, without an emulator."""
import unittest
from unittest.mock import Mock

import numpy as np

from module.base.utils import load_image
from module.island.island import (
    ISLAND_MAP_PORT, ISLAND_MAP_PORT_ALT, ISLAND_MAP_PORT_EVENT, Island,
)


class IslandPortMarkerTest(unittest.TestCase):
    def click_on_map_frame(self, frame):
        # Supply just the map screen; stop before the separate confirmation screen.
        island = object.__new__(Island)
        island.interval_timer = {}
        island.device = Mock(image=frame)
        island.goto_island_map = lambda: True
        island.loop = lambda **kwargs: [frame]
        island.island_map_goto('port')
        return [call.args[0] for call in island.device.click.call_args_list]

    def test_event_template_finds_shifted_dimmed_marker(self):
        marker = ISLAND_MAP_PORT_EVENT
        self.addCleanup(marker.clear_offset)
        x1, y1, x2, y2 = marker.area
        dx, dy = 3, -2
        source = load_image(marker.file)
        frame = np.zeros_like(source)
        frame[y1+dy:y2+dy, x1+dx:x2+dx] = source[y1:y2, x1:x2] // 2

        self.assertFalse(marker.appear_on(frame, threshold=30))
        self.assertEqual(self.click_on_map_frame(frame), [marker])
        self.assertEqual(tuple(marker.button), (x1+dx, y1+dy, x2+dx, y2+dy))

    def test_event_color_alone_is_not_a_marker(self):
        marker = ISLAND_MAP_PORT_EVENT
        x1, y1, x2, y2 = marker.area
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[y1:y2, x1:x2] = marker.color

        self.assertTrue(marker.appear_on(frame, threshold=30))
        self.assertEqual(self.click_on_map_frame(frame), [])

    def test_legacy_port_markers_still_use_color(self):
        for marker in (ISLAND_MAP_PORT, ISLAND_MAP_PORT_ALT):
            with self.subTest(marker=marker.name):
                x1, y1, x2, y2 = marker.area
                frame = np.zeros((720, 1280, 3), dtype=np.uint8)
                frame[y1:y2, x1:x2] = marker.color
                self.assertEqual(self.click_on_map_frame(frame), [marker])
