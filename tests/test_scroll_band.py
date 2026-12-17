import unittest

import numpy as np

from module.device.scroll_band import ScrollBand


class ScrollBandTests(unittest.TestCase):
    def test_compresses_strided_rgb_without_borrowing_input(self):
        source = np.zeros((45, 180, 3), dtype=np.uint8)
        source[7:23, 9:55:2] = (51, 231, 3)
        view = source[3:39, 2:62:2]
        expected = view.copy()
        band = ScrollBand(view)
        self.assertLess(len(band.data), view.nbytes)
        self.assertEqual(len(band), len(view))
        source.fill(255)
        np.testing.assert_array_equal(band.pixels(), expected)

    def test_incompressible_source_stays_exact_after_reuse(self):
        source = np.random.default_rng(8).integers(0, 256, size=(40, 170, 3), dtype=np.uint8)
        expected = source.copy()
        band = ScrollBand(source)
        self.assertIsInstance(band.data, np.ndarray)
        source.fill(0)
        np.testing.assert_array_equal(band.pixels(), expected)


    def test_inventory_panorama_copies_original_bands_and_keeps_card_views(self):
        from PIL import Image

        from module.storage.statistics_capture import (
            GRID_AREA, ROW_PITCH, STITCH_MARGIN, MaterialPanorama, _row_y, detect_rows,
        )

        with Image.open('tests/fixtures/storage_statistics/page_1.png') as fixture:
            source = np.array(fixture.convert('RGB'))
        row = detect_rows(source)[0]
        panorama = MaterialPanorama(source, [row])
        panorama.add(source, [row], round(ROW_PITCH), end=True)
        image, cards = panorama.finish()

        left, top, right, bottom = GRID_AREA
        y = _row_y(row) - STITCH_MARGIN
        expected = np.concatenate((
            source[top:y, left:right],
            source[y:y + round(ROW_PITCH), left:right],
            source[y:bottom, left:right],
        ))
        np.testing.assert_array_equal(image, expected)
        self.assertEqual(len(cards), 2)
        for line in cards:
            for card in line:
                self.assertTrue(np.shares_memory(card.image, image))


    def test_resize_reuses_only_the_owned_result_and_preserves_pixels(self):
        import cv2

        from module.device.screenshot import Screenshot

        source = np.random.default_rng(27).integers(0, 256, size=(900, 1600, 3), dtype=np.uint8)
        original = source.copy()
        resized = cv2.resize(source, (1280, 720), interpolation=cv2.INTER_CUBIC)
        blur = cv2.GaussianBlur(resized, (0, 0), sigmaX=1.0, sigmaY=1.0)
        expected = cv2.addWeighted(resized, 0.90, blur, 0.10, 0)
        actual = Screenshot.resize_screenshot_to_720p(source)
        np.testing.assert_array_equal(actual, expected)
        np.testing.assert_array_equal(source, original)
