"""在 1280×720 船坞中连续滚动并拼接卡片区域。"""

from collections import deque
from time import monotonic

import cv2
import numpy as np

from module.base.utils import color_similarity_2d
from module.device.scroll_band import ScrollBand
from module.device.scroll_capture import ScrollCaptureInterrupted, capture_scroll
from module.logger import logger
import module.config.server as server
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
    if not len(thumb) or thumb[-1] < DOCK_SCROLL.total - 3:
        return False
    # 长列表的滑块一个像素对应多张卡。等首列的最后一张卡完整离开视口底部再停拖。
    left, _, _, bottom = VIEWPORT
    footer = image[bottom - 84:bottom - 12:2, left + 18:left + 130:2]
    # 日服技能页卡脚残留对比度约 11，阈值 12 会提前判到底；空底约 6，日服用 8，其他服保持 12。
    threshold = 8 if server.server == 'jp' else 12
    return bool(footer.std(axis=(0, 1)).max() < threshold)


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


def recent_search(strips, height):
    tail = []
    for strip in reversed(strips):
        tail.append(cv2.cvtColor(strip.pixels()[:, 40:-40:6], cv2.COLOR_RGB2GRAY))
        height -= len(strip)
        if height <= 0:
            break
    return np.concatenate(tail[::-1])


def recover_overlap(swipe, read_frame, check_stop, strips, covered):
    """向上回退，只有匹配到之前保存的像素才返回绝对位移。"""
    left, top, right, bottom = VIEWPORT
    search = recent_search(strips, (bottom - top) * 4)
    base = covered + STITCH_BOTTOM - top - len(search)
    inset = 18
    x, end = TOUCH_POINT
    for _ in range(4):
        check_stop()
        swipe((x, 260), (x, end), duration=.45, name='船坞回退重定位')
        until = monotonic() + 1.2
        while monotonic() < until:
            check_stop()
            frame = read_frame()
            roi = frame[top + inset:top + inset + 300, left + 40:right - 40:6]
            anchor = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
            scores = cv2.matchTemplate(search, anchor, cv2.TM_CCOEFF_NORMED).ravel()
            peak = int(scores.argmax())
            best = scores[peak]
            scores[max(0, peak - 5):peak + 6] = -1
            offset = base + peak - inset
            if 0 <= offset <= covered and best >= .90 and best - scores.max() >= .02:
                return frame, offset
    raise ValueError('船坞回退后未能确认与已拼接画面的重叠')


def capture(swipe, *, read_frame, touch, check_stop, speed=350):
    """沿共用长拖流程拼接船坞，松手后补全最后一屏。"""
    check_stop()
    first = dock_top(swipe, read_frame)
    left, top, right, bottom = VIEWPORT
    thumb = scrollbar(first)
    if not len(thumb) or at_bottom(first):
        return first[top:bottom, left:right].copy()

    pitch = int(CARD_GRIDS.delta[1])
    origin = next(iter(grid_rows(first)), None)
    stitch_height = STITCH_BOTTOM - top
    viewport_height = bottom - top
    strips = deque([ScrollBand(first[top:STITCH_BOTTOM, left:right])])
    covered = aligned_at = resume_at = 0

    def observe(image, offset):
        nonlocal covered, aligned_at
        offset += resume_at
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
                raise ScrollCaptureInterrupted('船坞滑动太快，相邻两帧之间缺少重叠画面')
            strips.append(ScrollBand(image[STITCH_BOTTOM - added:STITCH_BOTTOM, left:right]))
            covered = offset
        return offset - resume_at, False

    started = monotonic()
    for recovery in range(3):
        try:
            last, offset, frames, _ = capture_scroll(
                first, read_frame, touch, check_stop, name='船坞', region=VIEWPORT,
                touch_point=TOUCH_POINT, speed=speed, observe=observe,
                at_bottom=at_bottom, overlap_timeout=.75,
            )
            offset += resume_at
            break
        except ScrollCaptureInterrupted as exc:
            if recovery == 2:
                raise
            logger.warning(f'{exc}，回退匹配最近已采集画面')
            first, resume_at = recover_overlap(swipe, read_frame, check_stop, strips, covered)
            logger.attr('船坞续扫位置', f'{resume_at:,} 像素，保留前 {covered:,} 像素的位移进度')
    # 松手后列表会从底部弹性回弹，用回弹稳定后的最后一屏对齐回之前拼接的长图。
    search = recent_search(strips, viewport_height * 4)
    tail_height = len(search)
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
        strip = strips.popleft().pixels()[:offset - written]
        panorama[written:written + len(strip)] = strip
        written += len(strip)
    if written != offset:
        raise ValueError('船坞长图拼接末尾时缺少衔接片段')
    panorama[offset:height] = last[top:bottom, left:right]
    logger.attr('船坞长图用时', f'{monotonic() - started:.2f} 秒，最后一段 {frames} 帧，回退 {recovery} 次')
    return panorama
