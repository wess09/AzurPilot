"""Peak selection for the short color profiles used by the game's UI."""

from math import ceil

import numpy as np


def color_profile_peaks(values, *, height, distance=1, prominence=0):
    """Return matching peak positions for scalar minimum height/prominence/distance.

    This is the finite, one-dimensional subset used by InfoBar and the login
    agreement. Width and prominence bases remain handled by SciPy at their
    call sites. Keep plateau, distance-priority, then prominence ordering
    aligned with scipy.signal.find_peaks.
    """
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError("expected a one-dimensional color profile")
    if distance < 1:
        raise ValueError("expected a peak distance of at least 1")
    distance = ceil(distance)
    if not np.isfinite(values).all():
        from scipy.signal import find_peaks

        return find_peaks(values, height=height, distance=distance, prominence=prominence)[0]
    if values.size < 3 or not np.any(values[1:-1] >= height):
        return np.empty(0, dtype=np.intp)

    # Ignore boundary plateaus; round the centers of flat maxima toward the left.
    changes = np.flatnonzero(values[1:] != values[:-1]) + 1
    if len(changes) < 2:
        return np.empty(0, dtype=np.intp)
    start, end = changes[:-1], changes[1:] - 1
    levels = values[start]
    valid = (levels >= height) & (values[start - 1] < levels) & (values[end + 1] < levels)
    peaks = (start[valid] + end[valid]) // 2
    if len(peaks) > 1 and distance > 1 and np.any(np.diff(peaks) < distance):
        keep = np.ones(peaks.size, dtype=bool)
        # Match SciPy's reverse argsort on float64 priorities, including ties.
        for i in np.argsort(values[peaks])[::-1]:
            if keep[i]:
                left = peaks.searchsorted(peaks[i] - distance, side="right")
                right = peaks.searchsorted(peaks[i] + distance)
                keep[left:right] = False
                keep[i] = True
        peaks = peaks[keep]
    if prominence:
        keep = []
        for peak in peaks:
            level = values[peak]
            # Equal peaks don't terminate either search; strictly higher ones do.
            left = np.flatnonzero(values[:peak] > level)
            right = np.flatnonzero(values[peak + 1:] > level)
            low = left[-1] + 1 if left.size else 0
            high = peak + 1 + right[0] if right.size else len(values)
            base = max(values[low:peak + 1].min(), values[peak:high].min())
            keep.append(level - base >= prominence)
        peaks = peaks[np.asarray(keep, dtype=bool)]
    return peaks
