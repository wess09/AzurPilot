"""船坞属性页的固定槽位数据提取；舰船身份仅由默认页读取。"""
import re

import cv2
import numpy as np

from module.base.utils import crop_to_text
from module.retire.assets import (
    DOCK_ATTRIBUTE_OFF, TEMPLATE_DOCK_ATTRIBUTE_MAIN,
    TEMPLATE_DOCK_ATTRIBUTE_SECONDARY, TEMPLATE_DOCK_ATTRIBUTE_SKILLS,
)


def attribute_state(image):
    """按 OFF 按钮和卡片内的文字模板辨认四态，不用 ON 推测技能页。"""
    if DOCK_ATTRIBUTE_OFF.match(image, offset=(2, 2)):
        return 0
    labels = image[100:225, 94:150]
    for state, template in enumerate((TEMPLATE_DOCK_ATTRIBUTE_MAIN,
                                       TEMPLATE_DOCK_ATTRIBUTE_SECONDARY,
                                       TEMPLATE_DOCK_ATTRIBUTE_SKILLS), 1):
        if template.match_luma(labels, similarity=.75):
            return state
    return None


def layout_signature(boxes):
    return [(box.row, box.column) for box in boxes]


def check_layout(boxes, expected_count, reference=None):
    """只校验卡位数量和行列，后三页按正常页的固定顺序合并。"""
    layout = layout_signature(boxes)
    expected = [(index // 7, index % 7) for index in range(expected_count)]
    if layout != expected or reference is not None and layout != layout_signature(reference):
        raise ValueError(f'船坞卡位不完整：预期 {expected_count} 张，实际 {len(boxes)} 张')


def skill_crops(pixels, box):
    """按左侧彩色文字带定位 1～3 个居中技能，右侧窄框只保留等级。"""
    left, top, right, _ = box.area
    band = pixels[top + 58:top + 145, left + 5:left + 55]
    bright = band.max(axis=2) > 150
    rows = bright.mean(axis=1) > .12
    edges = np.diff(np.pad(rows.astype(np.int8), (1, 1)))
    spans = []
    for start, end in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True):
        if spans and start - spans[-1][1] <= 4:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    crops = []
    for start, end in spans:
        if end - start < 8:
            continue
        region = pixels[top + 58 + max(0, start - 3):top + 58 + min(87, end + 3), right - 58:right - 6]
        maximum, minimum = region.max(axis=2), region.min(axis=2)
        # 技能字为红/蓝/黄，遮罩后的立绘灰色轮廓不参与 OCR。
        letters = np.clip((maximum.astype(np.int16) - minimum) * 2, 0, 255).astype(np.uint8)
        letters[letters < 80] = 0
        crops.append(cv2.resize(crop_to_text(255 - letters, padding=3), None, fx=2, fy=2))
    if not 1 <= len(crops) <= 3:
        raise ValueError(f'第 {box.row + 1} 行第 {box.column + 1} 列技能行无法确认')
    return crops


def parse_skill(text):
    text = re.sub(r'\s+', '', text)
    match = re.fullmatch(r'[Ll][Vv][.·:]?(Max|[1-9]|10|I|l)', text, re.IGNORECASE)
    if not match:
        raise ValueError(f'技能等级无法确认：{text!r}')
    value = match[1].lower()
    return 10 if value == 'max' else 1 if value in ('i', 'l') else int(value)


def read_skills(pixels, boxes, ocr):
    groups = [skill_crops(pixels, box) for box in boxes]
    texts = iter(ocr.ocr_for_single_lines([crop for group in groups for crop in group]))
    return [dict(skills=[parse_skill(next(texts)) for _ in group]) for group in groups]


def merge_page(ships, boxes, reference, values):
    """所有卡位和读数通过检查后才修改结果，不将缺页或漏格静默拼入。"""
    check_layout(boxes, len(reference), reference)
    if len(ships) != len(reference) or len(values) != len(reference):
        raise ValueError('船坞属性页字段数量与默认页不一致')
    for ship, fields in zip(ships, values, strict=True):
        ship.update(fields)
