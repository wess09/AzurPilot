"""连续向下拖动仓库材料列表，沿每行之间的缝隙拼接出完整长图。"""

import cv2
import numpy as np

from module.device.scroll_band import ScrollBand
from module.device.scroll_capture import capture_scroll
from module.logger import logger
from module.storage.statistics_recognition import GRID_AREA, StorageCard, StorageRecognitionError, detect_rows


ROW_PITCH = 1600 / 9
STITCH_MARGIN = 18
STITCH_Y = 340
TOUCH_POINT = (1195, 584)
DRAG_SPEED = 350


def _row_y(row):
    return row[0].area[1] - 1


class MaterialPanorama:
    """按行号依次收集每一行材料图片，确保拼接接缝只落在行与行之间的空隙上。"""

    def __init__(self, image, rows):
        left, top, right, _ = GRID_AREA
        self.origin = _row_y(rows[0])
        self.header = image[top:self.origin - STITCH_MARGIN, left:right].copy()
        self.bands = []
        self.boxes = []
        self.add(image, rows, 0)

    def next_y(self, offset):
        return self.origin + round(len(self.bands) * ROW_PITCH) - offset

    def add(self, image, rows, offset, *, end=False):
        left, _, right, bottom = GRID_AREA
        positions = [(_row_y(row), row) for row in rows]
        indices = [round((y + offset - self.origin) / ROW_PITCH) for y, _ in positions]
        if any(i < 0 or abs(y + offset - self.origin - i * ROW_PITCH) > 18
               for i, (y, _) in zip(indices, positions)):
            raise StorageRecognitionError('仓库滑动距离与检测到的材料行位置对不上')
        if any(b != a + 1 for a, b in zip(indices, indices[1:])):
            raise StorageRecognitionError('仓库滑动时检测到中间有材料行跳行缺失')
        aligned = round(float(np.median([self.origin + i * ROW_PITCH - y
                                        for i, (y, _) in zip(indices, positions)])))
        for i, (y, row) in zip(indices, positions):
            if not end and (i < len(self.bands) or y > STITCH_Y):
                continue
            if i > len(self.bands):
                raise StorageRecognitionError(f'仓库滑动太快，漏掉了第 {len(self.bands) + 1} 行材料')
            last = end and i == indices[-1]
            if not last and not all(card.present for card in row):
                raise StorageRecognitionError('仓库中间行出现空位，只有最后一行允许未填满')
            start = y - STITCH_MARGIN
            height = round((i + 1) * ROW_PITCH) - round(i * ROW_PITCH)
            stop = bottom if last else start + height
            if stop > bottom or start < GRID_AREA[1]:
                if i < len(self.bands) and not last:
                    continue
                raise StorageRecognitionError('材料行太靠近屏幕边缘，无法截取完整图标')
            band = ScrollBand(image[start:stop, left:right])
            boxes = [(card.area[0] - left, card.area[1] - start, card.present) for card in row]
            if i == len(self.bands):
                self.bands.append(band)
                self.boxes.append(boxes)
            else:
                self.bands[i], self.boxes[i] = band, boxes
        if end and indices[-1] != len(self.bands) - 1:
            raise StorageRecognitionError('回弹稳定后的末屏与前面拼接的材料行数对不上')
        return aligned

    def finish(self):
        """Build the final image, releasing each captured band as it is copied."""
        bands, self.bands = self.bands, []
        top = len(self.header)
        image = np.empty((top + sum(map(len, bands)), *self.header.shape[1:]), dtype=self.header.dtype)
        image[:top] = self.header
        rows = []
        bands.reverse()
        for boxes in self.boxes:
            band = bands.pop()
            image[top:top + len(band)] = band.pixels()
            row = []
            for x, y, present in boxes:
                y += top
                row.append(StorageCard((x, y, x + 128, y + 128), image[y:y + 128, x:x + 128],
                                       image[y - 2:y + 132, x - 2:x + 132], present))
            rows.append(row)
            top += len(band)
        return image, rows


def capture_materials(first, rows, read_frame, touch, check_stop, *, speed=DRAG_SPEED):
    """边拖动仓库列表边逐行拼接截图，滑到底后等回弹稳定再补齐末尾几行。"""
    panorama = MaterialPanorama(first, rows)

    def observe(frame, offset):
        next_y = panorama.next_y(offset)
        if panorama.bands and GRID_AREA[1] <= next_y and next_y + 126 < GRID_AREA[3]:
            # 下一行位置已完全进入屏幕，如果这一带几乎没有横边轮廓，说明下面全是空白、已经到底了。
            patch = frame[next_y - 4:next_y + 135, GRID_AREA[0]:GRID_AREA[2]]
            edges = cv2.Canny(cv2.cvtColor(patch, cv2.COLOR_RGB2GRAY), 70, 150)
            if edges.mean(axis=1).max() < 50 and edges.mean() < 5:
                return offset, True
        if next_y > STITCH_Y:
            return offset, False
        try:
            visible = detect_rows(frame, expected_y=next_y)
        except StorageRecognitionError:
            return offset, False
        if any(not card.present for row in visible for card in row):
            return offset, True
        return panorama.add(frame, visible, offset), False

    def finish(frame, offset):
        visible = detect_rows(frame)
        # 松手后列表回弹的幅度可能较大，用最后几行已拼好的图片重新对齐确定位置。
        best = 0.
        for row in visible:
            y = _row_y(row)
            sample = frame[y + 12:y + 108, GRID_AREA[0]:GRID_AREA[2]:6]
            for index in range(max(0, len(panorama.bands) - 4), len(panorama.bands)):
                band = panorama.bands[index].pixels()[STITCH_MARGIN + 8:STITCH_MARGIN + 112, ::6]
                score = cv2.matchTemplate(band, sample, cv2.TM_CCOEFF_NORMED).max()
                if score > max(.85, best):
                    best = score
                    offset = panorama.origin + round(index * ROW_PITCH) - y
        panorama.add(frame, visible, offset, end=True)

    frame, offset, frames, elapsed = capture_scroll(
        first, read_frame, touch, check_stop, name='仓库', region=(144, 121, 1224, 595),
        touch_point=TOUCH_POINT, speed=speed, observe=observe, finish=finish,
    )
    image, rows = panorama.finish()
    logger.attr('仓库长图', f'{image.shape[1]}×{image.shape[0]}，{len(rows)} 行，{frames} 帧，{elapsed:.2f} 秒，'
                f'平均 {offset / elapsed:.0f} 像素/秒')
    return image, rows, frame
