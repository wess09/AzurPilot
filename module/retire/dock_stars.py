"""Read the lit and unlit star slots on a default dock card."""

from functools import cache

import cv2
import numpy as np

from module.retire.assets import TEMPLATE_DOCK_STAR_BRIGHT, TEMPLATE_DOCK_STAR_DIM, TEMPLATE_DOCK_STAR_DIM_META

# At 1280×720 the star strip is centered around x=72 on a 146px card.
# Search each whole layout at several offsets so seams and borders cannot split it.
_LAYOUTS = tuple(
    np.rint(46 + (np.arange(count) - (count - 1) / 2) * 13.3).astype(int)
    + np.arange(-4, 5)[:, None] - 7
    for count in range(6, 0, -1)
)


def _warm_gold(image):
    red, green, blue = image.transpose(2, 0, 1)
    return (red >= 235) & (green >= 210) & (blue <= 170) & (red.astype(np.int16) - blue >= 65)


@cache
def _bright_core():
    return _warm_gold(TEMPLATE_DOCK_STAR_BRIGHT.image).astype(np.uint8)


def _star_match(strip, template):
    score = cv2.matchTemplate(strip, template, cv2.TM_CCOEFF_NORMED)
    # The upper contour stays visible where stars overlap the frame or an animation.
    upper = cv2.matchTemplate(strip[:-5], template[:10], cv2.TM_CCOEFF_NORMED)
    return np.maximum(score, upper - .12)


def read_stars(pixels, box):
    left, top, _, _ = box.area
    strip = pixels[top + 184:top + 212, left + 26:left + 120]
    gray = cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY)
    bright = _star_match(gray, TEMPLATE_DOCK_STAR_BRIGHT.image_luma)
    dim = np.maximum(_star_match(gray, TEMPLATE_DOCK_STAR_DIM.image_luma),
                     _star_match(gray, TEMPLATE_DOCK_STAR_DIM_META.image_luma))
    warm = _warm_gold(strip).astype(np.uint8)
    gold_shape = _star_match(warm, _bright_core())
    gold = cv2.boxFilter(warm, -1, (7, 7), normalize=False)[7:7 + bright.shape[0], 7:7 + bright.shape[1]]
    # Card borders and subpixel scaling can shift the center of an individual star.
    tolerance = np.ones((5, 3), dtype=np.uint8)
    bright = cv2.dilate(np.where(gold >= 10, np.maximum(bright, gold_shape), -1), tolerance)
    dim = cv2.dilate(np.where(gold < 2, dim, -1), tolerance)
    lit = bright >= .50
    scores = np.where(lit, bright, dim)
    strong = bright >= .70
    strongest_count = max(1, max(strong[:, slots].sum(axis=-1).max() for slots in _LAYOUTS))
    strong_prefix = np.pad(strong.cumsum(axis=1), ((0, 0), (1, 0)))
    best_quality = -1
    result = dict(review=True, source='卡底星级未确认')
    for slots in _LAYOUTS:
        slot_lit = lit[:, slots]
        stars = slot_lit.sum(axis=-1)
        count = slots.shape[1]
        in_order = (slot_lit == (np.arange(count) < stars[..., None])).all(axis=-1)
        # A clear lit prefix anchors the layout even if the dark slots have very low contrast.
        clear_prefix = np.where(slot_lit, bright[:, slots], 1).min(axis=-1) >= .80
        dark_threshold = np.where(clear_prefix, .15, .30)[..., None]
        matched = (slot_lit | (dim[:, slots] >= dark_threshold)).all(axis=-1)
        lo = np.maximum(slots[:, 0] - 5, 0)
        hi = np.minimum(slots[:, -1] + 6, bright.shape[1])
        covers_bright = strong_prefix[:, hi] - strong_prefix[:, lo] == strong_prefix[:, -1:]
        # A shifted subset of a damaged row cannot explain more confirmed bright stars.
        valid = matched & in_order & covers_bright & (stars >= strongest_count)
        if valid.any():
            quality = np.where(valid, stars + scores[:, slots].mean(axis=-1), -1)
            index = quality.argmax()
            if quality.flat[index] > best_quality:
                best_quality = quality.flat[index]
                stars = int(stars.flat[index])
                result = dict(stars=stars, max_stars=count, full_star=stars == count)
    return result
