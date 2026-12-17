"""Lossless storage for screenshot strips kept during a long scroll."""

import numpy as np
from lz4.block import compress, decompress


class ScrollBand:
    __slots__ = ('shape', 'dtype', 'data')

    def __init__(self, image):
        contiguous = np.ascontiguousarray(image)
        self.shape = contiguous.shape
        self.dtype = contiguous.dtype
        packed = compress(contiguous) if contiguous.nbytes else b''
        if packed and len(packed) < contiguous.nbytes:
            self.data = packed
        else:
            # Keep our own pixels even if the capture backend reuses its input.
            self.data = contiguous.copy() if contiguous is image else contiguous

    def __len__(self):
        return self.shape[0]

    def pixels(self):
        if isinstance(self.data, bytes):
            return np.frombuffer(decompress(self.data), dtype=self.dtype).reshape(self.shape)
        return self.data
