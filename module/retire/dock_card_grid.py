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
    """用整行边界定位固定七列网格，不按单张卡框亮度决定是否有船。"""
    x1, y1, x2, _ = VIEWPORT
    if image.size == (1280, 720):
        gray = np.asarray(image.crop(VIEWPORT).convert('L'))
    elif image.width == x2 - x1:
        gray = np.asarray(image.convert('L'))
        x1 = y1 = 0
    else:
        raise ValueError('需要 1280×720 船坞原帧或 1140 像素宽的船坞长图')

    lines = np.array([gray[:, x + 15:x + 132].mean(axis=1) for x in COLUMN_LEFTS])
    edges = np.diff(lines, axis=1, prepend=lines[:, :1])
    boxes = []
    row, expected_top = 0, FIRST_TOP
    height = gray.shape[0]
    while expected_top + 208 <= height:
        low, high = max(1, expected_top - 9), min(expected_top + 10, height - 208)
        if high <= low:
            break
        # 一排共享锚点；彩船、婚舰或暗框自身的边缘不必过阈值。
        top = low + int(np.maximum(edges[:, low:high], 0).sum(axis=0).argmax())
        bottom = top + 203 + int(np.maximum(-edges[:, top + 203:top + 212], 0).sum(axis=0).argmax())
        present = []
        for column, left in enumerate(COLUMN_LEFTS):
            body = gray[top + 35:top + 180, left + 8:left + 137]
            # 空位仅有船坞底纹；舰船立绘、名字或属性文字提供正向内容证据。
            if body.std() >= 12:
                present.append(column)
        if not present:
            break
        if present != list(range(len(present))):
            raise ValueError(f'第 {row + 1} 行船坞卡片存在缺格')
        for column in present:
            left = COLUMN_LEFTS[column] + x1
            boxes.append(CardBox(row, column, (left, top + y1, left + CARD_WIDTH, bottom + y1)))
        if len(present) < 7:
            break
        row += 1
        expected_top = top + ROW_PITCH
    return boxes
