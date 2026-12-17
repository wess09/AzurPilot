"""Bound error-report memory without changing the captured images or history size."""

from collections import deque

import numpy as np
from lz4.block import compress, decompress


class ScreenshotHistory:
    """Keep the two latest frames live; pack older pixels until an error export."""

    __slots__ = ('_frames',)

    def __init__(self, maxlen):
        self._frames = deque(maxlen=maxlen)

    @property
    def maxlen(self):
        return self._frames.maxlen

    def __len__(self):
        return len(self._frames)

    def append(self, frame):
        self._frames.append(frame)
        if len(self._frames) <= 2:
            return
        old = self._frames[-3]
        image = old['image']
        if not image.flags.c_contiguous or not image.nbytes:
            return
        packed = compress(image)
        if len(packed) < image.nbytes:
            self._frames[-3] = (old['time'], image.shape, image.dtype, packed)

    @staticmethod
    def _as_frame(frame):
        if isinstance(frame, dict):
            return frame
        time, shape, dtype, packed = frame
        image = np.frombuffer(decompress(packed), dtype=dtype).reshape(shape)
        return {'time': time, 'image': image}

    def __getitem__(self, index):
        return self._as_frame(self._frames[index])

    def __iter__(self):
        for frame in self._frames:
            yield self._as_frame(frame)
