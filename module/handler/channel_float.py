"""渠道服启动悬浮球处理。

4399 等渠道服客户端启动后，屏幕顶部会出现 SDK 悬浮球（半透明圆盘，
直径约 70px，截图里几乎不可见），顶部带绿色「○○○」标志（三个小圆点）。
悬浮球每次启动停靠位置不固定，通过绿标动态定位球中心后拖拽到屏幕
中下触发「隐藏悬浮球」对话框，并点击「隐藏」按钮将其彻底关闭。

华为渠道服（HMS 游戏中心）的悬浮球则是贴边显示的半透明半圆，位置同样
不固定。实测它是游戏进程内的独立窗口 ``com.huawei.hms.game.circle``，
因此直接通过 ``dumpsys window windows`` 读取窗口坐标，拖到屏幕上边沿
中央使其收起；处理成功以窗口中不再有可见悬浮窗为准，不依赖低对比度
画面识别。
"""
import re
import time

import cv2
import numpy as np

from module.base.base import ModuleBase
from module.base.button import Button
from module.base.utils import crop
from module.base.runtime_params import (
    CHANNEL_FLOAT_HOLD_DURATION, CHANNEL_FLOAT_MAX_ATTEMPTS,
)
from module.config.utils import read_run_param
from module.base.timer import Timer
from module.config.deep import deep_get
from module.exception import RequestHumanTakeover
from module.handler.assets import LOGIN_CHECK
from module.logger import logger
from module.ui.page import page_main, page_main_white

# 悬浮球识别区域（1280x720 逻辑坐标，运行时按实际分辨率缩放）。
# SDK 悬浮球停靠在屏幕顶部一带，顶部带绿色「○○○」标志（三个小圆点横排）。
# 悬浮球每次启动停靠位置不固定（实测出现过绿标位于 (299~349,0~9) 与
# (220,45) 附近两种），因此采用动态定位而非硬编码坐标。
CHANNEL_FLOAT_AREA = (0, 0, 640, 100)
# 排除区域（逻辑坐标）：游戏头像框旁的绿色箭头（原生UI，约 (85~120, 60~90)），
# 颜色特征与悬浮球绿标相同，需显式排除避免误定位
CHANNEL_FLOAT_EXCLUDE_AREA = (80, 55, 125, 95)
# 绿色像素计数阈值：实测有球约330、无球0，取 20 作为安全阈值
CHANNEL_FLOAT_GREEN_THRESHOLD = 20
# 绿标中心到球中心的垂直偏移（逻辑坐标）：球直径约70px，绿标位于球顶部
CHANNEL_FLOAT_BALL_CENTER_OFFSET_Y = 30
# 悬浮球拖拽终点（逻辑坐标，屏幕中下偏下）：
# 「隐藏悬浮球」对话框的触发区域位于屏幕下方，实测终点需压到
# y=680 附近才能稳定触发（660 仍偏浅，松手后悬浮球弹回原位）
CHANNEL_FLOAT_SWIPE_END = (640, 680)
# 按住停留时长与最大尝试次数走 WebUI「运行参数」页（RunParams.UiWait），
# 默认值集中在 module/base/runtime_params.py（界面等待域）。
# 对话框白色主体占屏幕面积的最小比例（实测 1280x720 为 18.6%、1600x900 为 11.7%）
CHANNEL_FLOAT_DIALOG_WHITE_RATIO = 0.04
# 「隐藏」绿字连通域的最小像素数（实测两分辨率下每字约 300px）
CHANNEL_FLOAT_HIDE_GREEN_THRESHOLD = 50
# 「隐藏」绿字连通域的最大像素数（720p 归一）：按钮行绿字约 300px，
# 对话框中部的选项绿框/插图绿块实测 2700+，由此分离
CHANNEL_FLOAT_HIDE_AREA_LIMIT = 1500

# ===== 华为渠道服（HMS 游戏中心）悬浮球 =====
M4399_FLOAT_PACKAGE = 'com.bilibili.blhx.m4399'
HUAWEI_FLOAT_PACKAGE = 'com.bilibili.blhx.huawei'
# 实测窗口名与进程：package=com.bilibili.blhx.huawei，ty=APPLICATION，fmt=TRANSLUCENT
HUAWEI_FLOAT_WINDOW = 'com.huawei.hms.game.circle'
# 拖拽终点：屏幕上边沿中央（1280x720 逻辑坐标）。实测拖到 y≈8 后会贴边收起并隐藏。
HUAWEI_FLOAT_SWIPE_END = (640, 8)
# ADB 控制方式下 input swipe 的总时长（秒）。实测 1.2s 可以稳定收起。
HUAWEI_FLOAT_SWIPE_DURATION = 1.2
# 带按住/拖拽 API 的控制方式下使用的滑动时长与松手前按住时长（秒）。
HUAWEI_FLOAT_DRAG_DURATION = 0.6
# 华为悬浮球需要能发送拖拽的控制方式；Hermit 没有拖拽实现，会在 _enabled 阶段跳过。
HUAWEI_FLOAT_CONTROL_METHODS = (
    'ADB', 'azurpilot_android', 'minitouch', 'uiautomator2', 'scrcpy', 'MaaTouch', 'nemu_ipc')
# 单次 dumpsys 查询超时与整个华为处理流程的总时限（秒）。实测一次处理约 4.5 秒。
HUAWEI_FLOAT_QUERY_TIMEOUT = 5
HUAWEI_FLOAT_TOTAL_TIMEOUT = 20
# 窗口框筛选：悬浮球窗口近似正方形（72x72）；同名窗口里还有一个 1280x186
# 的整宽窗口（收起/展开状态，通常 shown=false），用宽高比和尺寸排除。
HUAWEI_FLOAT_ASPECT_MIN = 0.35
HUAWEI_FLOAT_ASPECT_MAX = 2.5
HUAWEI_FLOAT_MAX_WIDTH_RATIO = 0.5
HUAWEI_FLOAT_MAX_HEIGHT_RATIO = 0.5

_FLOAT_WINDOW_SPLIT = re.compile(r'(?=^\s*Window #\d+ Window\{)', re.MULTILINE)
_FLOAT_WINDOW_FRAME = re.compile(
    r'\bmFrame=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]')
_FLOAT_WINDOW_FRAME_ALT = re.compile(
    r'\bframe=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]')
_FLOAT_WINDOW_CONTENT = re.compile(
    r'\bcontent=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]')
_FLOAT_WINDOW_VISIBILITY = re.compile(r'\bmViewVisibility=0x([0-9a-fA-F]+)')
_FLOAT_WINDOW_SHOWN = re.compile(r'\bSurface:\s*shown=(true|false)')
_HUAWEI_DISPLAY_CURRENT = re.compile(r'\bcur=(\d+)x(\d+)')
_HUAWEI_DISPLAY_INIT = re.compile(r'\binit=(\d+)x(\d+)')


def _scale_area(area, width, height):
    """将 1280x720 逻辑坐标区域缩放到实际分辨率。

    Args:
        area (tuple): 逻辑坐标区域 (x0, y0, x1, y1)。
        width (int): 实际图像宽度。
        height (int): 实际图像高度。

    Returns:
        tuple: 实际分辨率下的区域 (x0, y0, x1, y1)。
    """
    return (int(area[0] * width / 1280), int(area[1] * height / 720),
            int(area[2] * width / 1280), int(area[3] * height / 720))


def channel_float_position(image):
    """定位悬浮球中心坐标。

    悬浮球半透明难以直接识别，但其顶部带有绿色「○○○」标志
    （三个小圆点横排）。在左上识别区内统计绿色像素并排除头像框旁
    绿色箭头（原生UI），绿标中心向下偏移约 30px 为球中心。

    为避免识别区内其他绿色元素（UI图标、活动角标等）拉偏质心，
    先做连通域分析，将同一水平线（y 中心差<=15px）且彼此邻近
    （x 中心距<=60px）的小块聚为一组，多点横排的组优先（三点
    标志特征），其次取最靠上的一组，组内按像素加权求质心。

    Args:
        image (np.ndarray): 当前截图。

    Returns:
        tuple | None: 球中心坐标 (x, y)；未识别到时返回 None。
    """
    height, width = image.shape[:2]
    area = _scale_area(CHANNEL_FLOAT_AREA, width, height)
    area_img = crop(image, area, copy=False)
    r = area_img[:, :, 0].astype(np.int16)
    g = area_img[:, :, 1].astype(np.int16)
    b = area_img[:, :, 2].astype(np.int16)
    green = (g > r + 15) & (g > b + 15) & (g > 100)
    ex = _scale_area(CHANNEL_FLOAT_EXCLUDE_AREA, width, height)
    x0 = max(ex[0] - area[0], 0)
    y0 = max(ex[1] - area[1], 0)
    x1 = min(ex[2] - area[0], green.shape[1])
    y1 = min(ex[3] - area[1], green.shape[0])
    green[y0:y1, x0:x1] = False
    count = int(green.sum())
    if count < CHANNEL_FLOAT_GREEN_THRESHOLD:
        logger.info(f'[渠道悬浮球] 绿色标志像素 {count}，未识别到悬浮球')
        return None
    n, _, stats, centroids = cv2.connectedComponentsWithStats(green.astype(np.uint8), 8)
    y_tol = int(15 * height / 720)
    x_tol = int(60 * width / 1280)
    comps = []
    for i in range(1, n):
        a = stats[i, cv2.CC_STAT_AREA]
        if a >= 8:
            comps.append((centroids[i][0], centroids[i][1], a))
    groups = []
    for cx, cy, _ in sorted(comps, key=lambda c: (c[1], c[0])):
        for group in groups:
            if any(abs(cy - cy2) <= y_tol and abs(cx - cx2) <= x_tol
                   for cx2, cy2, _ in group):
                group.append((cx, cy, _))
                break
        else:
            groups.append([(cx, cy, _)])
    # 多点横排（三点标志）优先，其次最靠上，再次面积最大
    best = max(
        groups,
        key=lambda group: (
            len(group) >= 2,
            -sum(c[1] for c in group) / len(group),
            sum(c[2] for c in group)))
    total = sum(c[2] for c in best)
    cx = sum(c[0] * c[2] for c in best) / total + area[0]
    cy = sum(c[1] * c[2] for c in best) / total + area[1]
    offset_y = int(CHANNEL_FLOAT_BALL_CENTER_OFFSET_Y * height / 720)
    ball = (int(cx), int(cy) + offset_y)
    logger.info(f'[渠道悬浮球] 绿色标志像素 {count}，绿标组 {len(best)}/{len(groups)}，'
                f'定位球中心 {ball}')
    return ball


def _find_dialog_white(image):
    """定位「隐藏悬浮球」对话框的白色主体。

    对话框为屏幕居中的白色大块，但主界面同样存在大面积白色 UI
    （右侧舰队卡片栏、底部面板等），拖拽刚结束、对话框尚未弹出时
    （实测松手后约 1~1.5 秒才弹出）画面仍是主界面，仅凭「白色
    大块」会把主界面误判为对话框。因此附加居中约束：白区中心 x
    距屏幕中心 <15%，且不紧贴屏幕四边（>=30px）。

    Args:
        image (np.ndarray): 当前截图。

    Returns:
        tuple | None: 白色区域边界 (x, y, w, h)；未找到时返回 None。
    """
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    white = gray > 220
    n, _, stats, _ = cv2.connectedComponentsWithStats(white.astype(np.uint8), 8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < CHANNEL_FLOAT_DIALOG_WHITE_RATIO * width * height:
        return None
    wx, wy, ww, wh = stats[best, :4]
    if abs(wx + ww / 2 - width / 2) > 0.15 * width:
        return None
    if wx < 30 or wy < 30 or wx + ww > width - 30 or wy + wh > height - 30:
        return None
    return (wx, wy, ww, wh)


def hide_button(image):
    """定位「隐藏悬浮球」对话框中的「隐藏」按钮。

    对话框白色主体位置随分辨率/排版变化（1280x720 标定的固定按钮区
    在 1600x900 下完全落空，且对话框非等比缩放），因此改为动态定位：
    1. 居中白色大块即对话框（见 _find_dialog_white）；
    2. 质心落在白区范围内的绿色文字块为对话框内元素；
    3. 「隐藏」按钮位于对话框底部按钮行：仅取白区高度底部 25% 区域
       内、且面积不超过约 1500px（按 720p 归一缩放）的绿块——新版
       对话框中部的选项绿框/插图绿块（实测相对 y≈0.5~0.71、面积
       2700+）与按钮行绿字（相对 y≈0.92、面积 ~300）由此分离；
    4. 最靠下的绿块为主块，与其 y 范围重叠>=50% 的相邻块合并
       （「隐藏」两字）取质心。

    Args:
        image (np.ndarray): 当前截图。

    Returns:
        Button | None: 「隐藏」按钮（点击热区为绿字质心附近）；未找到时返回 None。
    """
    box = _find_dialog_white(image)
    if box is None:
        return None
    wx, wy, ww, wh = box
    height, width = image.shape[:2]
    area_limit = int(CHANNEL_FLOAT_HIDE_AREA_LIMIT * width * height / (1280 * 720))

    r = image[:, :, 0].astype(np.int16)
    g = image[:, :, 1].astype(np.int16)
    b = image[:, :, 2].astype(np.int16)
    green = (g > r + 15) & (g > b + 15) & (g > 100)
    n2, labels2, stats2, centroids2 = cv2.connectedComponentsWithStats(
        green.astype(np.uint8), 8)
    blocks = []
    for i in range(1, n2):
        x, y, w2, h2, a = stats2[i]
        if a < CHANNEL_FLOAT_HIDE_GREEN_THRESHOLD:
            continue
        cx0, cy0 = centroids2[i]
        if not (wx <= cx0 <= wx + ww and wy <= cy0 <= wy + wh):
            continue
        if (cy0 - wy) / wh < 0.75:
            continue
        if a > area_limit:
            continue
        blocks.append((y + h2 / 2, x, y, w2, h2, centroids2[i]))
    if not blocks:
        return None
    # 最靠下的绿字块为主块，合并与其 y 范围重叠>=50% 的相邻块（「隐藏」两字）
    blocks.sort(key=lambda t: t[0], reverse=True)
    main_y0, main_y1 = blocks[0][2], blocks[0][2] + blocks[0][4]
    xs, ys = [], []
    for _, x, y, w2, h2, c in blocks:
        overlap = min(main_y1, y + h2) - max(main_y0, y)
        if overlap >= 0.5 * h2:
            xs.append(c[0])
            ys.append(c[1])
    cx, cy = int(np.mean(xs)), int(np.mean(ys))
    pad = int(12 * height / 720)
    button = Button(
        area=(cx - pad, cy - pad, cx + pad, cy + pad),
        color=(),
        button=(cx - pad, cy - pad, cx + pad, cy + pad),
        name=f'CHANNEL_FLOAT_HIDE_DYNAMIC ({cx}, {cy})',
    )
    logger.info(f'[渠道悬浮球] 定位「隐藏」按钮 ({cx}, {cy})，绿字块 {len(xs)} 个')
    return button


def _huawei_window_visible(block):
    """判断单个 dumpsys 窗口块是否处于可见状态。"""
    visibility = _FLOAT_WINDOW_VISIBILITY.search(block)
    shown = _FLOAT_WINDOW_SHOWN.search(block)
    if visibility is None and shown is None:
        return False
    if visibility is not None and int(visibility.group(1), 16) != 0:
        return False
    if shown is not None and shown.group(1) != 'true':
        return False
    return True


def parse_huawei_float_windows(output, width, height):
    """从 ``dumpsys window windows`` 输出中解析可见的华为悬浮球窗口。

    实测悬浮球窗口名为 ``com.huawei.hms.game.circle``；同一进程还会有一个
    1280x186 的整宽窗口（收起/展开状态，通常 ``shown=false``），因此只保留
    近似正方形、尺寸合理的可见窗口。部分 Android 版本使用 ``frame=`` 而非
    ``mFrame=``，解析时两种字段都兼容。

    Args:
        output (str): ``dumpsys window windows`` 的原始输出。
        width (int): 屏幕宽度（像素）。
        height (int): 屏幕高度（像素）。

    Returns:
        list[tuple[int, int, int, int]]: 可见窗口的 (x0, y0, x1, y1) 列表，按面积从小到大。
    """
    if not output or width <= 0 or height <= 0:
        return []
    frames = []
    for block in _FLOAT_WINDOW_SPLIT.split(output):
        lines = block.splitlines()
        if not lines or HUAWEI_FLOAT_WINDOW not in lines[0]:
            continue
        if not _huawei_window_visible(block):
            continue
        match = (_FLOAT_WINDOW_FRAME.search(block)
                 or _FLOAT_WINDOW_FRAME_ALT.search(block)
                 or _FLOAT_WINDOW_CONTENT.search(block))
        if match is None:
            continue
        x0, y0, x1, y1 = (int(value) for value in match.groups())
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            continue
        if w > width * HUAWEI_FLOAT_MAX_WIDTH_RATIO or h > height * HUAWEI_FLOAT_MAX_HEIGHT_RATIO:
            continue
        aspect = w / h
        if aspect < HUAWEI_FLOAT_ASPECT_MIN or aspect > HUAWEI_FLOAT_ASPECT_MAX:
            continue
        frames.append((x0, y0, x1, y1))
    frames.sort(key=lambda frame: (frame[2] - frame[0]) * (frame[3] - frame[1]))
    return frames


def huawei_float_grab_point(frame, width, height):
    """按悬浮球停靠的屏幕边，计算一个位于可见半圆内的拖拽起点。

    悬浮球窗口的 frame 是 72x72 的整窗，实际半圆画在靠屏幕边的一侧：
    左/右停靠时从贴边一侧向内缩约 1/4 窗口宽度；上/下停靠时窗口中心
    位于可见半圆内，直接取中心（实测顶部可见时也能拖动收起）。

    Args:
        frame (tuple[int, int, int, int]): 窗口的 (x0, y0, x1, y1)。
        width (int): 屏幕宽度（像素）。
        height (int): 屏幕高度（像素）。

    Returns:
        tuple[int, int]: 拖拽起点。
    """
    x0, y0, x1, y1 = frame
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    edges = {'left': x0, 'right': width - x1, 'top': y0, 'bottom': height - y1}
    side = min(edges, key=edges.get)
    if edges[side] > max(w, h):
        # 窗口不在屏幕边缘（例如动画过程中），直接抓窗口中心
        return (min(max(cx, 0), width - 1), min(max(cy, 0), height - 1))
    inset_x = max(4, w // 4)
    if side == 'left':
        point = (max(0, x0) + inset_x, cy)
    elif side == 'right':
        point = (min(width, x1) - inset_x, cy)
    else:  # top / bottom
        point = (cx, cy)
    return (min(max(point[0], 0), width - 1), min(max(point[1], 0), height - 1))


class ChannelFloatHandler(ModuleBase):
    """检测并处理渠道服启动悬浮球（4399 画面识别 / 华为窗口定位）。"""

    def _enabled(self) -> bool:
        """检查渠道服悬浮球处理是否启用。

        仅当游戏为 4399 / 华为渠道服（包名 com.bilibili.blhx.m4399 或
        com.bilibili.blhx.huawei，且服务器为 cn_channel-*）时，
        开关 Restart.MoveChannelFloat 才生效；
        其他服务器即使开启开关也不会生效。

        Returns:
            bool: 是否启用悬浮球处理。
        """
        if not bool(deep_get(self.config.data, 'Restart.Restart.MoveChannelFloat', default=False)):
            logger.info('[渠道悬浮球] 未启用：开关 Restart.MoveChannelFloat 未开启')
            return False
        package = str(deep_get(self.config.data, 'Alas.Emulator.PackageName', default=''))
        server_name = str(deep_get(self.config.data, 'Alas.Emulator.ServerName', default=''))
        if package in (M4399_FLOAT_PACKAGE, HUAWEI_FLOAT_PACKAGE) \
                and server_name.startswith('cn_channel-'):
            if package == HUAWEI_FLOAT_PACKAGE:
                method = getattr(self.config, 'Emulator_ControlMethod', '')
                if method not in HUAWEI_FLOAT_CONTROL_METHODS:
                    logger.info(f'[渠道悬浮球] 未启用：控制方式 {method} 不支持华为悬浮球拖拽')
                    return False
            return True
        logger.info(f'[渠道悬浮球] 未启用：不支持的渠道服（server={server_name}, package={package}）')
        return False

    def _is_huawei(self) -> bool:
        """当前是否为华为渠道服（HMS 游戏中心悬浮球）。"""
        package = str(deep_get(self.config.data, 'Alas.Emulator.PackageName', default=''))
        return package == HUAWEI_FLOAT_PACKAGE

    def _huawei_display_size(self):
        """读取当前显示尺寸（物理/覆盖分辨率），用于解析窗口坐标和发送 ADB 输入。

        截图会被 AzurPilot 归一化为 1280x720，而 ``dumpsys`` 窗口坐标是显示像素；
        因此不能直接拿截图尺寸去换算窗口。优先使用 ``dumpsys window displays``
        的 ``cur=``，其不可用时退回 ``init=``，仍无法解析则退回截图尺寸并告警。

        Returns:
            tuple[int, int]: 当前显示宽度与高度（像素）。
        """
        height, width = self.device.image.shape[:2]
        output = self.device.adb_shell(
            ['dumpsys', 'window', 'displays'], timeout=HUAWEI_FLOAT_QUERY_TIMEOUT)
        if isinstance(output, bytes):
            output = output.decode('utf-8', errors='ignore')
        for pattern in (_HUAWEI_DISPLAY_CURRENT, _HUAWEI_DISPLAY_INIT):
            match = pattern.search(output or '')
            if match:
                display_width, display_height = int(match.group(1)), int(match.group(2))
                if display_width > 0 and display_height > 0:
                    return display_width, display_height
        logger.warning(
            f'[渠道悬浮球] 无法解析显示尺寸，回退到截图尺寸 {width}x{height}')
        return width, height

    def _huawei_float_windows(self, width, height, timeout=HUAWEI_FLOAT_QUERY_TIMEOUT):
        """读取当前可见的华为悬浮球窗口框。

        Args:
            width (int): 当前显示宽度（像素）。
            height (int): 当前显示高度（像素）。
            timeout (int | float): ADB 查询超时（秒）。

        Returns:
            list[tuple[int, int, int, int]]: 可见悬浮窗 (x0, y0, x1, y1) 列表。

        Raises:
            RuntimeError: ``dumpsys`` 输出为空或不含窗口段，不能当作“没有悬浮窗”。
        """
        output = self.device.adb_shell(
            ['dumpsys', 'window', 'windows'], timeout=timeout)
        if isinstance(output, bytes):
            output = output.decode('utf-8', errors='ignore')
        if not output or 'Window #' not in output:
            raise RuntimeError('dumpsys window windows 输出不完整')
        return parse_huawei_float_windows(output, width, height)

    def _drag_huawei_float(self, start, end, hold_seconds):
        """把华为悬浮球从当前停靠位置拖到屏幕上边沿中央。"""
        method = getattr(self.config, 'Emulator_ControlMethod', '')
        if method == 'ADB':
            # ADB 的 Device.drag 回退会在终点额外点击一次；顶部中央是游戏资源栏，
            # 这里直接发单次 input swipe，既避免多余点击，也绕开 swipe_adb 的 @retry：
            # 传输中断时盲目重发可能在球已收起后对原位置再滑一次，影响底层游戏画面。
            self.device.adb_shell([
                'input', 'swipe', start[0], start[1], end[0], end[1],
                int(HUAWEI_FLOAT_SWIPE_DURATION * 1000),
            ])
        elif method in HUAWEI_FLOAT_CONTROL_METHODS:
            # 终点贴近屏幕上边沿，关闭 Device.drag 的松手后抖动，避免 uiautomator2
            # 等后端在 (640, 8) 生成负坐标。
            self.device.drag(
                start, end, shake=(0, 0), shake_random=(0, 0, 0, 0),
                point_random=(0, 0, 0, 0),
                swipe_duration=HUAWEI_FLOAT_DRAG_DURATION,
                hold_duration=hold_seconds, name='HUAWEI_FLOAT_DRAG')
        else:
            # Device.drag 没有 Hermit 等控制方式的实现；不要静默吞掉或误用其他后端。
            raise RequestHumanTakeover(f'华为悬浮球处理不支持控制方式 {method} 的拖拽')

    def _wait_huawei_float_hidden(self, width, height, timeout=4, deadline=None):
        """拖拽后等待华为悬浮球完全收起（不再有可见悬浮窗）。

        Args:
            width (int): 当前显示宽度（像素）。
            height (int): 当前显示高度（像素）。
            timeout (int | float): 等待超时（秒）。
            deadline (float | None): 整体流程的 monotonic 截止时间。

        Returns:
            bool: 已收起返回 True；超时或达到总时限返回 False。
        """
        timer = Timer(timeout).start()
        while 1:
            if deadline is not None and time.monotonic() >= deadline:
                return False
            self.device.sleep(0.5)
            query_timeout = HUAWEI_FLOAT_QUERY_TIMEOUT
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                query_timeout = max(1, min(HUAWEI_FLOAT_QUERY_TIMEOUT, int(remaining)))
            frames = self._huawei_float_windows(width, height, timeout=query_timeout)
            if not frames:
                return True
            if timer.reached():
                return False

    def _run_huawei(self) -> bool:
        """华为渠道服：在进入主界面后，读取悬浮球窗口坐标并拖到上边沿中央。

        只要还能查到可见的悬浮球窗口（含停在顶部但仍可见的情况）就继续
        拖拽，直到窗口中不再有可见悬浮窗、达到重试上限或总时限。
        ADB 输入使用物理显示坐标；其他支持拖拽的控制方式会先把窗口坐标换算到
        归一化后的 1280x720 图像坐标再调用 ``Device.drag``。设备读取/输入异常
        照常上抛，交由调度器的恢复流程处理，不再吞掉。

        Returns:
            bool: 固定返回 True，表示本回合检查已消费。
        """
        image_height, image_width = self.device.image.shape[:2]
        display_width, display_height = self._huawei_display_size()
        method = getattr(self.config, 'Emulator_ControlMethod', '')
        max_attempts = int(read_run_param(
            self.config, 'UiWait_ChannelFloatMaxAttempts',
            CHANNEL_FLOAT_MAX_ATTEMPTS, 1, 20))
        hold_seconds = read_run_param(
            self.config, 'UiWait_ChannelFloatHoldDuration',
            CHANNEL_FLOAT_HOLD_DURATION, 0.05, 5)
        deadline = time.monotonic() + HUAWEI_FLOAT_TOTAL_TIMEOUT
        for attempt in range(max_attempts):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                logger.info('[渠道悬浮球] 华为悬浮球处理超过总时限，跳过本回合')
                return True
            query_timeout = max(1, min(HUAWEI_FLOAT_QUERY_TIMEOUT, int(remaining)))
            frames = self._huawei_float_windows(
                display_width, display_height, timeout=query_timeout)
            if not frames:
                logger.info('[渠道悬浮球] 未发现华为悬浮球窗口')
                return True
            frame = frames[0]
            if method == 'ADB':
                start = huawei_float_grab_point(frame, display_width, display_height)
                end = (int(HUAWEI_FLOAT_SWIPE_END[0] * display_width / 1280),
                       int(HUAWEI_FLOAT_SWIPE_END[1] * display_height / 720))
            else:
                frame_image = (
                    int(round(frame[0] * image_width / display_width)),
                    int(round(frame[1] * image_height / display_height)),
                    int(round(frame[2] * image_width / display_width)),
                    int(round(frame[3] * image_height / display_height)),
                )
                start = huawei_float_grab_point(frame_image, image_width, image_height)
                end = (int(HUAWEI_FLOAT_SWIPE_END[0] * image_width / 1280),
                       int(HUAWEI_FLOAT_SWIPE_END[1] * image_height / 720))
            logger.info(f'[渠道悬浮球] 第 {attempt + 1}/{max_attempts} 次：'
                        f'华为悬浮球窗口 {frame}（显示 {display_width}x{display_height}），'
                        f'拖拽 {start} -> {end}')
            self._drag_huawei_float(start, end, hold_seconds)
            remaining = deadline - time.monotonic()
            wait_timeout = max(0.5, min(4.0, remaining))
            if self._wait_huawei_float_hidden(
                    display_width, display_height,
                    timeout=wait_timeout, deadline=deadline):
                logger.info('[渠道悬浮球] 华为悬浮球已拖到上边沿中央并完全收起')
                return True
        logger.info('[渠道悬浮球] 多次处理仍未收起，跳过本回合')
        return True

    def handle_channel_float(self, ball_pos) -> bool:
        """拖拽悬浮球到屏幕中下，等待「隐藏」对话框弹出后点击「隐藏」并验证关闭。

        对话框在松手后约 1~1.5 秒才弹出，期间画面仍是主界面——不能
        拖完立即找按钮，否则主界面白色 UI 与中下部绿色元素会被误判
        为对话框按钮，点击落在主界面上，随后弹出的对话框无人处理，
        模态阻塞后续所有点击。因此按钮定位要求连续两帧位置一致
        （±15px），点击后验证对话框已关闭；未关闭时重试一次，仍
        失败则点击「取消」强制关闭兜底，保证任务不会被模态框卡死。

        Args:
            ball_pos (tuple): 悬浮球中心坐标 (x, y)，由 channel_float_position 动态定位。

        Returns:
            bool: 固定返回 True，表示已执行处理。
        """
        height, width = self.device.image.shape[:2]
        swipe_end = (int(CHANNEL_FLOAT_SWIPE_END[0] * width / 1280),
                     int(CHANNEL_FLOAT_SWIPE_END[1] * height / 720))
        hold_seconds = read_run_param(
            self.config, 'UiWait_ChannelFloatHoldDuration',
            CHANNEL_FLOAT_HOLD_DURATION, 0.05, 5)
        logger.info(
            f'[渠道悬浮球] 拖拽 {ball_pos} -> {swipe_end}, '
            f'终点停留 {hold_seconds}s')
        start = time.monotonic()
        self.device.drag(
            ball_pos, swipe_end,
            point_random=(0, 0, 0, 0), hold_duration=hold_seconds,
            name='CHANNEL_FLOAT_DRAG')
        logger.info(f'[渠道悬浮球] 拖拽完成，耗时 {time.monotonic() - start:.2f}s')
        # 等待对话框弹出且按钮位置稳定（连续两帧一致）
        button = self._wait_hide_button(timeout=4)
        if button is None:
            logger.info('[渠道悬浮球] 未见「隐藏」按钮，跳过点击')
            return True
        logger.info('[渠道悬浮球] 检测到「隐藏」按钮（位置稳定），点击')
        self.device.click(button)
        if self._wait_dialog_close(timeout=2):
            logger.info('[渠道悬浮球] 对话框已关闭，悬浮球隐藏完成')
            return True
        logger.warning('[渠道悬浮球] 点击「隐藏」后对话框未关闭，重试一次')
        self.device.screenshot()
        retry = hide_button(self.device.image)
        if retry is not None:
            self.device.click(retry)
            if self._wait_dialog_close(timeout=2):
                logger.info('[渠道悬浮球] 对话框已关闭，悬浮球隐藏完成')
                return True
        self._click_cancel()
        return True

    def _wait_hide_button(self, timeout):
        """等待「隐藏」按钮出现且位置稳定（连续两帧一致）。

        Args:
            timeout (int | float): 等待超时时间（秒）。

        Returns:
            Button | None: 「隐藏」按钮；超时未稳定出现时返回 None。
        """
        timer = Timer(timeout).start()
        stable = None
        while 1:
            self.device.screenshot()
            button = hide_button(self.device.image)
            if button is not None:
                pos = ((button.area[0] + button.area[2]) // 2,
                       (button.area[1] + button.area[3]) // 2)
                if (stable is not None
                        and abs(pos[0] - stable[0]) <= 15
                        and abs(pos[1] - stable[1]) <= 15):
                    return button
                stable = pos
            else:
                stable = None
            if timer.reached():
                return None

    def _wait_dialog_close(self, timeout):
        """等待「隐藏悬浮球」对话框关闭。

        Args:
            timeout (int | float): 等待超时时间（秒）。

        Returns:
            bool: True 表示对话框已消失；False 表示超时仍在。
        """
        timer = Timer(timeout).start()
        while 1:
            self.device.screenshot()
            if _find_dialog_white(self.device.image) is None:
                return True
            if timer.reached():
                return False

    def _click_cancel(self):
        """点击「取消」关闭对话框（「隐藏」重试失败时的兜底）。

        「取消」与「隐藏」同在对话框底部按钮行、左右对称，按白区
        中心镜像「隐藏」按钮位置得到；无法定位「隐藏」时退回白区
        左下区域（宽 30%、高 92% 处）。
        """
        self.device.screenshot()
        box = _find_dialog_white(self.device.image)
        if box is None:
            logger.info('[渠道悬浮球] 对话框已不在，无需兜底')
            return
        wx, wy, ww, wh = box
        button = hide_button(self.device.image)
        if button is not None:
            bx = (button.area[0] + button.area[2]) // 2
            by = (button.area[1] + button.area[3]) // 2
            pos = (int(2 * (wx + ww / 2) - bx), by)
        else:
            pos = (int(wx + ww * 0.3), int(wy + wh * 0.92))
        pad = int(12 * self.device.image.shape[0] / 720)
        cancel = Button(
            area=(pos[0] - pad, pos[1] - pad, pos[0] + pad, pos[1] + pad),
            color=(),
            button=(pos[0] - pad, pos[1] - pad, pos[0] + pad, pos[1] + pad),
            name='CHANNEL_FLOAT_CANCEL_DYNAMIC',
        )
        logger.warning(f'[渠道悬浮球] 点击「取消」({pos[0]}, {pos[1]}) 关闭对话框兜底')
        self.device.click(cancel)

    def run(self) -> bool:
        """任务前的悬浮球检查入口（每个会话仅调用一次）。

        4399：通过绿色标志检测悬浮球；识别到时自动拖拽并点击「隐藏」确认。
        华为：读取 ``com.huawei.hms.game.circle`` 窗口坐标，拖到上边沿中央。
        未识别到悬浮球时不产生任何输入操作。

        Returns:
            bool: True 表示本回合检查已消费（无悬浮球或已处理）。
        """
        if not self._enabled():
            return True
        # 游戏进程未运行时直接跳过，避免阻塞调度器的 GameNotRunning -> Restart 流程
        if not self.device.app_is_running():
            logger.info('[渠道悬浮球] 游戏进程未运行，跳过检查')
            return True
        logger.hr('渠道悬浮球检查', level=2)
        # 等待进入主界面：游戏重启后可能停在服务器选择页，需要点击确认，
        # 未到主界面时自动点击 LOGIN_CHECK 进入（上限 60 秒，避免阻塞任务）
        wait_timer = Timer(60).start()
        while 1:
            self.device.screenshot()
            if self.appear(page_main_white.check_button, offset=(30, 30)) \
                    or self.appear(page_main.check_button, offset=(30, 30)):
                break
            if self.appear(LOGIN_CHECK, offset=(30, 30), interval=2):
                logger.info('[渠道悬浮球] 点击进入主界面（LOGIN_CHECK）')
                self.device.click(LOGIN_CHECK)
                continue
            if wait_timer.reached():
                logger.info('[渠道悬浮球] 等待主界面超时，跳过本会话')
                return True
        if self._is_huawei():
            return self._run_huawei()
        logger.attr('检测区域', CHANNEL_FLOAT_AREA)
        max_attempts = int(read_run_param(
            self.config, 'UiWait_ChannelFloatMaxAttempts',
            CHANNEL_FLOAT_MAX_ATTEMPTS, 1, 20))
        for attempt in range(max_attempts):
            self.device.screenshot()
            ball_pos = channel_float_position(self.device.image)
            if ball_pos is None:
                logger.info(
                    f'[渠道悬浮球] 第 {attempt + 1}/{max_attempts} 次：'
                    '未识别到悬浮球，跳过')
                return True
            logger.info(
                f'[渠道悬浮球] 第 {attempt + 1}/{max_attempts} 次：'
                '识别到悬浮球，开始处理')
            self.handle_channel_float(ball_pos)
        logger.info('[渠道悬浮球] 多次处理仍未消失，跳过本回合')
        return True
