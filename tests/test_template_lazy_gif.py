"""Static screenshot templates must not initialize the GIF decoder."""
import builtins
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image


class TemplateLazyGifTests(unittest.TestCase):
    def test_only_the_first_gif_decode_imports_imageio(self):
        path = Path(__file__).resolve().parents[1] / "module/base/template.py"
        spec = importlib.util.spec_from_file_location("_ap_test_template", path)
        module = importlib.util.module_from_spec(spec)
        original_import = builtins.__import__
        decoder_imports = []

        def observe_import(name, *args, **kwargs):
            if name == "imageio":
                decoder_imports.append(name)
            return original_import(name, *args, **kwargs)

        with TemporaryDirectory() as directory:
            root = Path(directory)
            png, gif = root / "static.png", root / "animated.gif"
            red = Image.new("RGB", (7, 5), (255, 0, 0))
            green = Image.new("RGB", (7, 5), (0, 255, 0))
            red.save(png)
            red.save(gif, save_all=True, append_images=[green], duration=100)
            with patch("builtins.__import__", side_effect=observe_import):
                spec.loader.exec_module(module)
                static = module.Template(str(png))
                np.testing.assert_array_equal(static.image, np.asarray(red))
                animated = module.Template(str(gif))
                self.assertEqual(decoder_imports, [])
                frames = animated.image
                self.assertIs(animated.image, frames)
                self.assertEqual(decoder_imports, ["imageio"])
            self.assertEqual(len(frames), 2)
            np.testing.assert_array_equal(frames[0], np.asarray(red))
            np.testing.assert_array_equal(frames[1], np.asarray(green))
