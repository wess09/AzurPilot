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



def test_delta_history_is_lossless_after_keyframe_eviction_and_scene_change():
    history = ScreenshotHistory(maxlen=10)
    rng = np.random.default_rng(2)
    source = rng.integers(0, 256, (48, 64, 3), dtype=np.uint8).repeat(4, axis=0)
    expect = {}
    for index in range(25):
        pixels = source.copy() if index < 14 else (source ^ 255)
        pixels[index, :2] = index
        expect[index] = pixels.copy()
        history.append({'time': index, 'image': pixels})
        assert history[-1]['image'] is pixels
        assert [f['time'] for f in history] == list(range(max(0, index - 9), index + 1))
        for frame in history:
            assert np.array_equal(frame['image'], expect[frame['time']])
    assert any(isinstance(frame, tuple) and frame[1].keyframe is not None
               for frame in history._frames)



def test_delta_keyframe_is_not_aliased_to_capture_buffer():
    history = ScreenshotHistory(maxlen=10)
    original = np.full((128, 128, 3), 9, dtype=np.uint8)
    history.append({'time': 0, 'image': original})
    for index in range(1, 4):
        new = np.full_like(original, 9)
        new[5, 6] = index
        history.append({'time': index, 'image': new})
        if index == 2:
            original[:] = 255
    assert np.all(history[0]['image'] == 9)
    assert history[1]['image'][5, 6, 0] == 1
