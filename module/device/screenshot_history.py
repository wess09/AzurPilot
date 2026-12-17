"""Bound error-report memory without changing the captured images or history size."""

from collections import deque
from dataclasses import dataclass

import numpy as np
from lz4.block import compress, decompress


@dataclass(slots=True)
class _PackedPixels:
    shape: tuple
    dtype: np.dtype
    data: bytes
    keyframe: "_PackedPixels | None" = None

    def pixels(self):
        raw = np.frombuffer(decompress(self.data), dtype=self.dtype).reshape(self.shape)
        if self.keyframe is not None:
            return np.bitwise_xor(raw, self.keyframe.pixels())
        return raw


class ScreenshotHistory:
    """Keep the two newest frames live and pack older pixels for error export."""

    __slots__ = ('_frames', '_keyframe', '_keyframe_image', '_deltas')

    def __init__(self, maxlen):
        self._frames = deque(maxlen=maxlen)
        self._keyframe = None
        self._keyframe_image = None
        self._deltas = 0

    @property
    def maxlen(self):
        return self._frames.maxlen

    def __len__(self):
        return len(self._frames)

    def _pack(self, image):
        if not image.flags.c_contiguous or not image.nbytes or image.dtype.hasobject:
            return None
        # For a long enough history, allow up to seven near-identical frames
        # to reference one independently decodable image. No delta chains.
        use_delta = self.maxlen >= 8 and image.dtype == np.uint8
        keyframe_image = self._keyframe_image
        key = self._keyframe
        if (use_delta and key is not None and self._deltas < 7
                and image.shape == keyframe_image.shape):
            sample = image[::16, ::16]
            # Avoid computing and compressing two full frames at a scene cut.
            if np.count_nonzero(sample != keyframe_image[::16, ::16]) * 2 < sample.size:
                delta = compress(np.bitwise_xor(image, keyframe_image))
                if len(delta) * 4 < len(key.data) * 3:
                    self._deltas += 1
                    return _PackedPixels(image.shape, image.dtype, delta, key)

        data = compress(image)
        packed = _PackedPixels(image.shape, image.dtype, data) if len(data) < image.nbytes else None
        # A scene change or incompressible frame should not retain a stale
        # full-size reference in addition to the frames already in the queue.
        self._keyframe = packed if use_delta else None
        self._keyframe_image = image.copy() if self._keyframe is not None else None
        self._deltas = 0
        return packed

    def append(self, frame):
        self._frames.append(frame)
        if len(self._frames) <= 2:
            return
        old = self._frames[-3]
        packed = self._pack(old['image'])
        if packed is not None:
            self._frames[-3] = (old['time'], packed)

    @staticmethod
    def _as_frame(frame):
        if isinstance(frame, dict):
            return frame
        time, packed = frame
        return {'time': time, 'image': packed.pixels()}

    def __getitem__(self, index):
        return self._as_frame(self._frames[index])

    def __iter__(self):
        for frame in self._frames:
            yield self._as_frame(frame)
