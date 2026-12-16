"""颜色相似度与多点模板匹配的离线边界检查。"""

import unittest

import numpy as np

from module.base.template import Template
from module.base.utils import color_similarity_2d


class RecognitionKernelsTest(unittest.TestCase):
    def test_white_similarity_is_independent_of_source(self):
        image = np.random.default_rng(42).integers(0, 256, (160, 240, 3), dtype=np.uint8)
        original = image.copy()
        for roi in (image, image[:50, :50], image[::2, ::-2]):
            scores = color_similarity_2d(roi, (255, 255, 255))
            self.assertEqual(scores.dtype, np.uint8)
            np.testing.assert_array_equal(scores, roi.min(axis=2))
            scores.fill(0)
            np.testing.assert_array_equal(image, original)

    def test_match_points_excludes_threshold_and_preserves_scan_order(self):
        scores = np.array([[0.5, 0.6, 0.7], [0.8, 0.4, 0.5]], dtype=np.float32)
        points = Template._match_points(scores, 0.5)
        np.testing.assert_array_equal(points, [[1, 0], [2, 0], [0, 1]])
        self.assertEqual(points.dtype, np.intp)
        self.assertEqual(Template._match_points(scores, 1).shape, (0, 2))
