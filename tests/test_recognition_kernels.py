"""颜色相似度与多点模板匹配的离线边界检查。"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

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


    def test_map_load_masks_frame_without_mutating_or_retaining_source(self):
        from module.exception import MapDetectionError
        from module.map_detection.detector import MapDetector
        from module.map_detection.view import View

        rng = np.random.default_rng(12)
        source = rng.integers(0, 256, (20, 60, 3), dtype=np.uint8)
        main_mask = rng.integers(0, 2, (20, 30), dtype=np.uint8)
        masks = SimpleNamespace(ui_mask_in_map=main_mask, ui_mask_os_in_map=1 - main_mask)
        for mode, mask in (('main', masks.ui_mask_in_map), ('os', masks.ui_mask_os_in_map)):
            for image in (source[:, :30].copy(), source[:, ::2], source[:, ::-2]):
                with self.subTest(mode=mode, strides=image.strides):
                    view = View.__new__(View)
                    view.mode = mode
                    view.generate = lambda: iter(())
                    original = image.copy()
                    with patch('module.map_detection.view.ASSETS', masks), patch.object(MapDetector, 'load') as load:
                        with self.assertRaisesRegex(MapDetectionError, 'No map grids found'):
                            view.load(image)
                    self.assertIs(load.call_args.args[0], view.image)
                    self.assertFalse(np.shares_memory(view.image, image))
                    np.testing.assert_array_equal(view.image, np.where(mask[:, :, None], original, 0))
                    view.image.fill(0)
                    np.testing.assert_array_equal(image, original)
