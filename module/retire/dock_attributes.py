"""船坞属性页的固定槽位数据提取；舰船身份仅由默认页读取。"""
import re

import cv2
import numpy as np

from module.retire.assets import (
    DOCK_ATTRIBUTE_OFF, TEMPLATE_DOCK_ATTRIBUTE_MAIN,
    TEMPLATE_DOCK_ATTRIBUTE_SECONDARY, TEMPLATE_DOCK_ATTRIBUTE_SKILLS,
)
from module.retire.dock_card_grid import CARD_WIDTH, COLUMN_LEFTS, CardBox

NUMERIC_OCR_TRANSLATION = str.maketrans('IlO', '110')


def attribute_state(image):
    """按 OFF 按钮和卡片内的文字模板辨认四态，不用 ON 推测技能页。"""
    if DOCK_ATTRIBUTE_OFF.match(image, offset=(2, 2)):
        return 0
    for state, template in enumerate((TEMPLATE_DOCK_ATTRIBUTE_MAIN,
                                       TEMPLATE_DOCK_ATTRIBUTE_SECONDARY,
                                       TEMPLATE_DOCK_ATTRIBUTE_SKILLS), 1):
        for column in COLUMN_LEFTS:
            left = 89 + column
            if template.match_luma(image[100:225, left:left + 56], similarity=.75):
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


def find_detail_boxes(pixels, reference, state):
    """按默认页锁住每一行的位置，只在附近定位卡边和属性标签。"""
    boxes = []
    if state in (1, 2):
        template = TEMPLATE_DOCK_ATTRIBUTE_MAIN if state == 1 else TEMPLATE_DOCK_ATTRIBUTE_SECONDARY
        pattern = cv2.cvtColor(template.image, cv2.COLOR_RGB2GRAY)
        label_offset = 31 if state == 1 else 56

    for start in range(0, len(reference), len(COLUMN_LEFTS)):
        row = reference[start:start + len(COLUMN_LEFTS)]
        left, ref_top, _, _ = row[0].area
        begin, end = max(0, ref_top - 27), ref_top + 28
        strip = cv2.cvtColor(pixels[begin:end, 20:1120], cv2.COLOR_RGB2GRAY)
        edges = np.diff(strip.astype(np.float32), axis=0).mean(axis=1)
        top = begin + int(edges.argmax()) + 1
        if state in (1, 2):
            begin = max(0, ref_top + label_offset - 48)
            end = ref_top + label_offset + 48 + len(pattern)
            label = cv2.cvtColor(pixels[begin:end, left:left + 60], cv2.COLOR_RGB2GRAY)
            scores = cv2.matchTemplate(label, pattern, cv2.TM_CCOEFF_NORMED)
            _, score, _, (_, y) = cv2.minMaxLoc(scores)
            if score >= .75:
                top = begin + y - label_offset
        present = []
        for column, left in enumerate(COLUMN_LEFTS):
            body = pixels[top + 35:top + 180:2, left + 8:left + 137:2]
            footer = pixels[top + 183:top + 208, left + 32:left + 110]
            if (body.size and body.std() >= 12) or (footer.size and footer.std() >= 12):
                present.append(column)
        if present != [box.column for box in row]:
            raise ValueError(f'第 {row[0].row + 1} 行属性页卡位与默认页不一致')
        for box in row:
            left = COLUMN_LEFTS[box.column]
            boxes.append(CardBox(box.row, box.column, (left, top, left + CARD_WIDTH, top + 208)))
    return boxes


def gray_ocr_line(crop, *, skill=False):
    """将单行亮字转成白底深色字，保留笔画边缘的灰度。"""
    rgb = crop.astype(np.float32)
    minimum = rgb.min(axis=2)
    if skill:
        # 技能等级使用红、蓝、黄文字。
        strength = (rgb.max(axis=2) - minimum - 30) / 145
    else:
        red, green, blue = rgb.transpose(2, 0, 1)
        green_signal = green - np.maximum(red, blue)
        if np.count_nonzero((green >= 135) & (green_signal >= 24)) >= 18:
            strength = (green_signal - 9) / 92
        else:
            strength = (minimum - 103) / 136
    gray = np.rint(255 * (1 - np.clip(strength, 0, 1))).astype(np.uint8)
    padded = cv2.copyMakeBorder(gray, 2, 2, 5, 6, cv2.BORDER_CONSTANT, value=255)
    return cv2.resize(padded, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)


def skill_crops(pixels, box):
    """按左侧彩色文字带定位技能行，右侧窄框只保留等级。"""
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
        region = pixels[top + 58 + max(0, start - 3):top + 58 + min(87, end + 3), right - 58:right - 8]
        crops.append(gray_ocr_line(region, skill=True))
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
    """逐卡提取技能等级；单卡裁剪或解析失败仅标记待核对，不中断整坞扫描。"""
    values = []
    for start in range(0, len(boxes), 21):
        groups, failed_crops = [], set()
        for offset, box in enumerate(boxes[start:start + 21]):
            try:
                groups.append(skill_crops(pixels, box))
            except ValueError:
                groups.append([])
                failed_crops.add(offset)
        crops = [crop for group in groups for crop in group]
        readings = ocr.ocr_for_single_lines(crops) if crops else []
        if len(readings) != len(crops):
            raise ValueError('船坞技能 OCR 返回数量与裁剪数量不一致')
        texts = iter(readings)
        for offset, group in enumerate(groups):
            if offset in failed_crops:
                values.append(dict(skills=[], review=True, source='技能行位置未确认'))
                continue
            fields = dict(skills=[])
            for _ in group:
                try:
                    level = parse_skill(next(texts))
                except ValueError:
                    level = None
                    fields['review'] = True
                    fields['source'] = '技能等级OCR未确认'
                fields['skills'].append(level)
            values.append(fields)
    return values


def attribute_number_crop(pixels, box, row):
    """按卡位裁剪属性表右侧的一行数值。"""
    left, top, right, _ = box.area
    y = top + 28 + row * 25
    return gray_ocr_line(pixels[y:y + 25, left + 84:right - 8])


def parse_attribute_number(text):
    """属性框只含数字，机械纠正形近字并去除非数字噪声。"""
    digits = re.sub(r'[^0-9]', '', text.translate(NUMERIC_OCR_TRANSLATION))
    return int(digits)


def read_attributes(pixels, boxes, numbers, state):
    """只读取属性页上的数值，按卡位和固定行号取框；单卡字段失败标为待核对。"""
    if state == 1:
        fields_by_row = enumerate(('durability', 'cannon', 'torpedo', 'air', 'reload', 'affinity'))
    elif state == 2:
        fields_by_row = enumerate(('antiaircraft', 'dodge', 'antisub', 'oil', 'power'), start=1)
    else:
        raise ValueError(f'未知属性页状态：{state}')
    fields_by_row = tuple(fields_by_row)
    values = []
    for start in range(0, len(boxes), 21):
        batch = boxes[start:start + 21]
        digits = [attribute_number_crop(pixels, box, row) for box in batch for row, _ in fields_by_row]
        readings = numbers.ocr_for_single_lines(digits)
        if len(readings) != len(digits):
            raise ValueError('船坞属性 OCR 返回数量与裁剪数量不一致')
        numbers_read = iter(readings)
        for _ in batch:
            fields = {'base_stats': {}}
            failed = []
            for _, key in fields_by_row:
                try:
                    value = parse_attribute_number(next(numbers_read))
                    if key == 'affinity' and value > 200:
                        raise ValueError('好感度超出范围')
                except ValueError:
                    failed.append(key)
                    continue
                target = fields if key in ('affinity', 'oil', 'power') else fields['base_stats']
                target[key] = value
            if failed:
                fields['review'] = True
                fields['source'] = f'属性{state}OCR未确认({",".join(failed)})'
            values.append(fields)
    return values


def merge_page(ships, boxes, reference, values):
    """所有卡位和读数通过检查后才修改结果，不将缺页或漏格静默拼入。"""
    check_layout(boxes, len(reference), reference)
    if len(ships) != len(reference) or len(values) != len(reference):
        raise ValueError('船坞属性页字段数量与默认页不一致')
    for ship, fields in zip(ships, values, strict=True):
        for key, value in fields.items():
            if key == 'base_stats':
                ship.setdefault(key, {}).update(value)
            elif key == 'review':
                if value and not ship.get('review'):
                    ship['detail_review'] = True
                ship['review'] = bool(ship.get('review') or value)
            elif key == 'source':
                ship['source'] = '；'.join(filter(None, (value, ship.get('source', ''))))[:200]
            else:
                ship[key] = value
