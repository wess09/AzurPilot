"""SciPy comparisons for the exact narrow recognition paths used by the UI."""

from types import SimpleNamespace
import unittest

import cv2
import numpy as np
from scipy.signal import find_peaks

from module.base.color_profile import color_profile_peaks
from module.base.utils import color_similarity_2d
from module.handler.info_handler import InfoHandler


INFO_BAR = dict(height=235, prominence=50, distance=50)
AGREEMENT = dict(height=225)


class ColorProfilePeaksTest(unittest.TestCase):
    def check_scipy(self, line, **kwargs):
        original = line.copy()
        peak = color_profile_peaks(line, **kwargs)
        np.testing.assert_array_equal(peak, find_peaks(line, **kwargs)[0])
        np.testing.assert_array_equal(line, original)
        self.assertEqual(peak.dtype, np.intp)

    def test_edges_plateaus_equal_peak_priority_and_prominence_cutoff(self):
        for dtype in (np.uint8, np.int32, np.float32, np.float64):
            cases = (
                ([250, 250, 0, 246, 246, 0, 240, 240], AGREEMENT),
                ([0, 250, 250, 250, 0, 250, 250, 0], dict(height=235, distance=5)),
                ([0, 250, 200, 249, 201, 250, 0], dict(height=235, prominence=50, distance=2)),
                ([0, 255, 205, 255, 206, 255, 0], dict(height=235, prominence=50)),
                ([0, 255, 0, 255, 0], dict(height=235, distance=2)),
                ([0, 255, 0, 255, 0], dict(height=235, distance=2.05)),
                ([250, 250, 0, 0, 0, 250], AGREEMENT),
                ([255], AGREEMENT),
            )
            for values, arguments in cases:
                with self.subTest(dtype=dtype, values=values, arguments=arguments):
                    self.check_scipy(np.array(values, dtype=dtype), **arguments)
        self.check_scipy(np.array([0., 240., np.nan, 0., 240., 0.]), **AGREEMENT)

    def test_randomized_info_bar_and_login_profiles(self):
        rng = np.random.default_rng(42024)
        for i in range(1200):
            if i % 3 == 0:
                line = rng.integers(0, 256, 175, dtype=np.uint8)
            elif i % 3 == 1:
                line = np.repeat(rng.choice([120, 180, 220, 235, 240, 255], 59), 3)[:175]
            else:
                line = rng.uniform(215.5, 250.1, 720)
            self.check_scipy(line, **(AGREEMENT if i % 3 == 2 else INFO_BAR))

    def test_actual_info_bar_handler_on_representative_720p_crops(self):
        for bars in ((), (25,), (25, 81), (25, 81, 137), (25, 53, 81, 138)):
            line = np.full((175, 880, 3), 30, dtype=np.uint8)
            for top in bars:
                line[top:top + 3] = (107, 158, 255)
            expected = cv2.reduce(line, 1, cv2.REDUCE_AVG)
            expected = color_similarity_2d(expected, color=(107, 158, 255))[:, 0]
            count = len(find_peaks(expected, **INFO_BAR)[0])
            handler = SimpleNamespace(image_crop=lambda *args, **kwargs: line)
            self.assertEqual(InfoHandler.info_bar_count(handler), count)
