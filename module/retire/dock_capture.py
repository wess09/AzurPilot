"""在 1280×720 船坞中连续滚动并拼接卡片区域。"""

from collections import deque
from time import monotonic

import cv2
import numpy as np

from module.base.utils import color_similarity_2d
from module.device.scroll_capture import capture_scroll
from module.logger import logger
from module.retire.assets import DOCK_CHECK
from module.retire.dock import CARD_GRIDS, DOCK_SCROLL
from module.runtime.mind_recognition import grid_rows


VIEWPORT = (85, 65, 1225, 714)
# 等卡片滑到画面中间再截取拼接，避开刚进入屏幕底边时可能还没加载完的渐变画面。
STITCH_BOTTOM = 520
TOUCH_POINT = (1170, 620)


def scrollbar(image):
    x1, y1, x2, y2 = DOCK_SCROLL.area
    similarity = color_similarity_2d(image[y1:y2, x1:x2], DOCK_SCROLL.color)
    return np.flatnonzero(similarity.max(axis=1) > DOCK_SCROLL.color_threshold)


def at_bottom(image):
    thumb = scrollbar(image)
    return bool(len(thumb) and thumb[-1] >= DOCK_SCROLL.total - 3)


def dock_top(swipe, read_frame):
    image = read_frame()
    if not DOCK_CHECK.match(image, offset=(20, 20)):
        raise ValueError('请先打开游戏的普通船坞页面')
    thumb = scrollbar(image)
    if not len(thumb):
        return image
    if thumb[0] > 3:
        x1, y1, x2, _ = DOCK_SCROLL.area
        x = (x1 + x2) // 2
        y = y1 + int(np.median(thumb))
        swipe((x, y), (x, 1), duration=.4, name='船坞回顶')
    left, top, right, bottom = VIEWPORT
    previous = image[top:bottom:3, left:right:8] if thumb[0] <= 3 else None
    deadline = monotonic() + 8
    while monotonic() < deadline:
        image = read_frame()
        thumb = scrollbar(image)
        if len(thumb) and thumb[0] <= 3:
            current = image[top:bottom:3, left:right:8]
            if previous is not None and np.mean(np.abs(current.astype(np.int16) - previous)) < 1:
                return image
            previous = current
        else:
            previous = None
    raise ValueError('船坞回顶后列表仍在移动')


def capture(swipe, *, read_frame, touch, check_stop, speed=350):
    """沿共用长拖流程拼接船坞，松手后补全最后一屏。"""
    check_stop()
    first = dock_top(swipe, read_frame)
    left, top, right, bottom = VIEWPORT
    thumb = scrollbar(first)
    if not len(thumb) or thumb[-1] >= DOCK_SCROLL.total - 3:
        return first[top:bottom, left:right].copy()

    pitch = int(CARD_GRIDS.delta[1])
    origin = next(iter(grid_rows(first)), None)
    stitch_height = STITCH_BOTTOM - top
    viewport_height = bottom - top
    strips = deque([first[top:STITCH_BOTTOM, left:right].copy()])
    covered = aligned_at = 0

    def observe(image, offset):
        nonlocal covered, aligned_at
        if origin is not None and offset - aligned_at >= pitch // 2:
            aligned_at = offset
            visible = grid_rows(image)
            if visible:
                phase = origin - visible[0]
                aligned = phase + round((offset - phase) / pitch) * pitch
                if abs(aligned - offset) <= 10:
                    offset = aligned
        if offset > covered:
            added = offset - covered
            if added > stitch_height:
                raise ValueError('船坞滑动太快，相邻两帧之间缺少重叠画面')
            strips.append(image[STITCH_BOTTOM - added:STITCH_BOTTOM, left:right].copy())
            covered = offset
        return offset, False

    last, offset, frames, elapsed = capture_scroll(
        first, read_frame, touch, check_stop, name='船坞', region=VIEWPORT,
        touch_point=TOUCH_POINT, speed=speed, observe=observe,
        at_bottom=at_bottom,
    )
    # 松手后列表会从底部弹性回弹，用回弹稳定后的最后一屏对齐回之前拼接的长图。
    tail = []
    tail_height = 0
    for strip in reversed(strips):
        tail.append(strip)
        tail_height += len(strip)
        if tail_height >= viewport_height * 4:
            break
    search = cv2.cvtColor(np.concatenate(tail[::-1])[:, 40:-40:6], cv2.COLOR_RGB2GRAY)
    anchor = cv2.cvtColor(last[top + 60:top + 260, left + 40:right - 40:6], cv2.COLOR_RGB2GRAY)
    scores = cv2.matchTemplate(search, anchor, cv2.TM_CCOEFF_NORMED)
    _, score, _, (_, y) = cv2.minMaxLoc(scores)
    if score >= .84:
        offset = covered + stitch_height - tail_height + y - 60
    offset = max(0, offset)
    height = viewport_height + offset
    panorama = np.empty((height, right - left, 3), dtype=first.dtype)
    written = 0
    while written < offset and strips:
        strip = strips.popleft()[:offset - written]
        panorama[written:written + len(strip)] = strip
        written += len(strip)
    if written != offset:
        raise ValueError('船坞长图拼接末尾时缺少衔接片段')
    panorama[offset:height] = last[top:bottom, left:right]
    logger.attr('船坞长图用时', f'{elapsed:.2f} 秒，{frames} 帧')
    return panorama
