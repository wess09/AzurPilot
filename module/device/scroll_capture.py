"""仓库和船坞共用的连续拖动、取帧与画面拼接位移计算。"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from time import monotonic

import cv2

from module.device.live_drag import LIVE_DRAG_METHODS
from module.exception import ScriptError
from module.logger import logger
from module.runtime.preview import publish


class ScrollCaptureInterrupted(ValueError):
    """连续取帧的位移或重叠中断，可以从确认过的位置恢复。"""


@contextmanager
def scroll_capture_device(device, name):
    """触控与取帧分别使用实例指定的后端。"""
    method = device.config.Emulator_ControlMethod
    logger.attr(f'{name}扫描方式', f'{device.screenshot_backend} 连续取帧，{method} 平滑拖动')
    gesture = f'{name}扫描'

    def scroll(point, speed, stop):
        x, start = point
        end = 96
        duration = (start - end) / speed
        if method in ('ADB', 'azurpilot_android'):
            while not stop.is_set():
                device.swipe(point, (x, end), duration=duration, name=gesture)
                device.click_record_remove(gesture)
            return
        if method not in LIVE_DRAG_METHODS:
            raise ScriptError(f'{method} 未提供列表滑动接口')
        with device.live_drag(gesture) as drag:
            while not stop.is_set():
                drag.down(point)
                began = monotonic()
                while not stop.is_set():
                    elapsed = monotonic() - began
                    t = min(1., elapsed / duration)
                    # 首尾减速，让列表在自然松手时不产生大幅惯性位移。
                    y = round(start + (end - start) * t * t * (3 - 2 * t))
                    if y != drag.point[1]:
                        drag.move((x, y))
                    if t >= 1:
                        break
                    next_tick = (int(elapsed * 60) + 1) / 60
                    stop.wait(max(0., began + next_tick - monotonic()))
                drag.up()
                device.click_record_remove(gesture)

    next_preview_at = None

    def read_frame():
        nonlocal next_preview_at
        frame = device.capture_frame()
        now = monotonic()
        # 连续取帧用于拼接；网页预览不需要复制并编码每一帧。
        if next_preview_at is None or now >= next_preview_at:
            publish(frame)
            next_preview_at = now + 0.2
        return frame

    yield read_frame, scroll


def _movement(previous, current, *, dragging):
    y, height = 120, 155
    anchor = current[y:y + height]
    low, high, _, _ = cv2.minMaxLoc(anchor)
    # 纯色模板的归一化相关性可返回满分，不能作为位移证据。
    if high - low < 8:
        return None
    # 每个区间短于船坞和仓库的行距，即使卡面相同也不会同时命中相邻两行。
    lower, upper = (-24, 130) if dragging else (-78, 78)
    search = previous[y + lower:y + height + upper]
    scores = cv2.matchTemplate(search, anchor, cv2.TM_CCOEFF_NORMED).ravel()
    peak = int(scores.argmax())
    if scores[peak] >= .84:
        return peak + lower
    # 截图间隔偶尔跨度较大时，改用另一段画面在整图中重新定位，避免一直跟丢。
    y = 28 if dragging else 155
    anchor = current[y:y + height]
    low, high, _, _ = cv2.minMaxLoc(anchor)
    if high - low < 8:
        return None
    scores = cv2.matchTemplate(previous, anchor, cv2.TM_CCOEFF_NORMED).ravel()
    peak = int(scores.argmax())
    return peak - y if scores[peak] >= .72 else None


def capture_scroll(first, read_frame, touch, check_stop, *, name, region, touch_point, speed, observe, finish=None,
                   at_bottom=None, overlap_timeout=None):
    """在后台持续向下拖动列表的同时连续截图，直到滑到底部并等待画面稳定。"""
    x1, y1, x2, y2 = region

    def motion_image(image):
        if image.shape != (720, 1280, 3):
            raise ValueError('连续扫描需要 1280×720 横屏截图')
        return cv2.cvtColor(image[y1:y2, x1:x2:4], cv2.COLOR_RGB2GRAY)

    previous = last_seen = motion_image(first)
    offset = furthest = 0
    moved_at = started = monotonic()
    logged_at, logged_offset = started, 0
    settled_at = released_at = None
    overlap_lost_at = None
    frames = 0
    stop = Event()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='scroll-touch') as worker:
        motion = worker.submit(touch, touch_point, speed, stop)
        try:
            while True:
                check_stop()
                if motion.done():
                    motion.result()
                frame = read_frame()
                now = monotonic()
                current = motion_image(frame)
                moved = _movement(previous, current, dragging=released_at is None)
                if overlap_timeout is not None and released_at is None and moved is None:
                    if overlap_lost_at is None:
                        overlap_lost_at = now
                    elif now - overlap_lost_at >= overlap_timeout:
                        raise ScrollCaptureInterrupted(f'{name}连续帧失去重叠')
                else:
                    overlap_lost_at = None
                at_end = False
                if moved is not None:
                    previous = current
                    offset += moved
                    frames += 1
                    if offset > furthest + 5:
                        furthest = offset
                        moved_at = now
                    if released_at is None:
                        offset, at_end = observe(frame, offset)
                if released_at is None and at_bottom is not None and at_bottom(frame):
                    # 滑块到达轨道末端是独立的正向证据；回弹时画面匹配可能暂时失效。
                    at_end = True
                if released_at is None:
                    # 视频流或远程取帧可能有几帧延迟；检测到滑到底部时先松手，等回弹稳定后再取末屏。
                    if at_end or (at_bottom is None and moved is not None and now - moved_at >= 2.):
                        stop.set()
                        motion.result()
                        released_at = monotonic()
                else:
                    steady = moved == 0 or (moved is None and _movement(last_seen, current, dragging=False) == 0)
                    if not steady:
                        settled_at = None
                    elif settled_at is None:
                        settled_at = now
                    elif now - settled_at >= .22:
                        try:
                            if finish is not None:
                                finish(frame, offset)
                        except ValueError:
                            if now - released_at >= 3:
                                raise
                        else:
                            return frame, offset, frames, monotonic() - started
                last_seen = current
                if now - logged_at >= 15:
                    rate = (offset - logged_offset) / (now - logged_at)
                    logger.attr(f'{name}长拖进度', f'已移动 {offset:,} 像素，近 {now - logged_at:.0f} 秒 {rate:.0f} 像素/秒')
                    logged_at, logged_offset = now, offset
                if now - (released_at if released_at is not None else moved_at) > 4:
                    raise ScrollCaptureInterrupted(f'{name}连续拖动后画面卡住不再滚动（已滚动 {offset:,} 像素）')
        finally:
            stop.set()
            motion.result()
