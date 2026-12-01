"""船坞立绘模板匹配。在文字识别有歧义时，用卡片中间的立绘来区分候选舰船。"""

import json
from functools import lru_cache

from module.retire.ship_name import ShipNameMatcher

PORTRAIT_CROP = (14, 54, 110, 114)


def crop_portrait(pixels, x, y):
    """只裁剪卡片中间的立绘区域，避开周围的等级、心情和编队徽标。"""
    left, top, right, bottom = PORTRAIT_CROP
    return pixels[y + top:y + bottom, x + left:x + right]


@lru_cache(maxsize=1)
def _portrait_templates():
    ship_names = json.loads(ShipNameMatcher.DATA_FILE.read_text(encoding='utf-8'))
    from module.ship_portrait import assets
    return {(int(group_type), mode == 'retrofit'): getattr(assets, template)
            for group_type, variants in ship_names.get('portrait_templates', {}).items()
            for mode, template in variants.items()}


def match_portrait(pixels, candidates):
    """仅在文字给出的候选范围内比对立绘，特征匹配分足够高且明显领先第二名时才确认。"""
    if not candidates or len({group for group, _ in candidates}) > 12:
        return None
    templates = _portrait_templates()
    available = candidates.intersection(templates)
    if {group for group, _ in available} != {group for group, _ in candidates}:
        return None

    from module.runtime.fleet_formation import PortraitMatcher
    matcher = PortraitMatcher(pixels)
    scores = sorted(((matcher.score(templates[key].image), key) for key in available), reverse=True)
    best, match = scores[0]
    if best < 12 or len(scores) > 1 and scores[1][0] >= max(12, best * .75):
        return None
    return match
