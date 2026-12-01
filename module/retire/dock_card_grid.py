"""船坞长图的物理卡片及文字裁剪坐标。"""

from dataclasses import dataclass

import numpy as np
from PIL import Image

from module.retire.dock import CARD_GRIDS
from module.retire.dock_capture import VIEWPORT


# 这里按卡片外框定位，而旧版 OCR 的 CARD_GRIDS 是从卡片内框边缘算起的。
COLUMN_LEFTS = (5, 169, 334, 499, 663, 828, 993)
CARD_WIDTH = 146
ROW_PITCH = 227
FIRST_TOP = 10


@dataclass(frozen=True)
class CardBox:
    row: int
    column: int
    area: tuple[int, int, int, int]

    @property
    def name_area(self) -> tuple[int, int, int, int]:
        left, _, right, bottom = self.area
        # 舰名贴在卡片底部，以下边缘为基准裁剪，并多留一点边距防止文字和省略号被截断。
        return left + 5, bottom - 44, right - 4, bottom - 17

    @property
    def level_area(self) -> tuple[int, int, int, int]:
        left, top, _, _ = self.area
        inner_x = round(float(CARD_GRIDS.origin[0] + self.column * CARD_GRIDS.delta[0]))
        inner_x += left - COLUMN_LEFTS[self.column] - VIEWPORT[0]
        # 等级以 Lv 字样定位数字；必须保留前缀和完整的三位数空间。
        return inner_x + 74, top + 2, inner_x + 138, top + 34


def find_card_boxes(image: Image.Image) -> list[CardBox]:
    """按 7 列固定横坐标查找每张卡片的上下边框，并微调每一行的纵向位置。"""
    x1, y1, x2, _ = VIEWPORT
    if image.size == (1280, 720):
        gray = np.asarray(image.crop(VIEWPORT).convert('L'))
    elif image.width == x2 - x1:
        gray = np.asarray(image.convert('L'))
        x1 = y1 = 0
    else:
        raise ValueError('需要 1280×720 船坞原帧或 1140 像素宽的船坞长图')

    # 只取卡片边框中间段算亮度跳变，避开四个圆角和婚舰边框装饰的干扰。
    lines = np.array([gray[:, x + 15:x + 132].mean(axis=1) for x in COLUMN_LEFTS])
    edges = np.diff(lines, axis=1, prepend=lines[:, :1])
    boxes = []
    row, expected_top = 0, FIRST_TOP
    height = gray.shape[0]
    while expected_top - 9 + 203 < height:
        candidates = []
        for column, edge in enumerate(edges):
            matches = []
            for top in range(max(1, expected_top - 9), min(expected_top + 10, height - 203)):
                bottom = top + 203 + int(np.argmin(edge[top + 203:top + 212]))
                upper, lower = edge[top], -edge[bottom]
                if upper >= 30 and lower >= 23:
                    matches.append((upper + lower + min(upper, lower), top, bottom))
            if matches:
                score, top, bottom = max(matches)
                candidates.append((column, top, bottom, score))
        if candidates:
            # 同一排卡片的上下沿应该齐平；用这一排实测的纵坐标推算下一排，避免长图高度误差越积越大。
            _, anchor, _, _ = max(
                candidates,
                key=lambda item: (sum(abs(item[1] - other[1]) <= 2 for other in candidates), item[3]),
            )
            aligned = [item for item in candidates if abs(item[1] - anchor) <= 2]
            expected_top = round(float(np.median([item[1] for item in aligned])))
            for column, top, bottom, _ in aligned:
                left = COLUMN_LEFTS[column] + x1
                boxes.append(CardBox(row, column, (left, top + y1, left + CARD_WIDTH, bottom + y1)))
        row += 1
        expected_top += ROW_PITCH
    return boxes
