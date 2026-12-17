from datetime import datetime, timedelta
from weakref import ref

import numpy as np

from module.device.screenshot_history import ScreenshotHistory


def test_history_packs_only_older_frames_and_recovers_exact_pixels():
    history = ScreenshotHistory(maxlen=4)
    now = datetime(2026, 1, 1)
    old = np.full((180, 320, 3), 41, dtype=np.uint8)
    old_ref = ref(old)
    history.append({'time': now, 'image': old})
    previous = np.zeros_like(old)
    newest = np.ones_like(old)
    history.append({'time': now + timedelta(seconds=1), 'image': previous})
    history.append({'time': now + timedelta(seconds=2), 'image': newest})
    del old
    assert old_ref() is None
    assert history[-1]['image'] is newest
    assert history[-2]['image'] is previous
    assert history[0]['time'] == now
    assert history[0]['image'].shape == newest.shape
    assert history[0]['image'].dtype == np.uint8
    assert np.all(history[0]['image'] == 41)
    assert [int(frame['image'][0, 0, 0]) for frame in history] == [41, 0, 1]


def test_history_preserves_limit_order_and_incompressible_frames():
    history = ScreenshotHistory(maxlen=3)
    pixels = np.random.default_rng(1).integers(0, 256, (50, 100, 3), dtype=np.uint8)
    history.append({'time': -1, 'image': np.zeros_like(pixels)})
    history.append({'time': 0, 'image': pixels})
    for time in range(1, 3):
        history.append({'time': time, 'image': np.zeros_like(pixels)})
    assert history.maxlen == 3
    assert [frame['time'] for frame in history] == [0, 1, 2]
    assert history[0]['image'] is pixels
