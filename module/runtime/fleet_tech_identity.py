"""科技扫描的稳定群组身份；保留同名舰和零科技舰，不使用心智计费目录。"""
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from module.runtime.fleet_tech import catalog
from module.runtime.mind_calculator import RARITIES
from module.runtime.mind_name import _similarity


def name_key(text):
    """仅规范标点及明确的兵装后缀字形，不删除小型、II 或 META 身份。"""
    text = unicodedata.normalize('NFKC', str(text)).casefold()
    text = re.sub(r'u(?=兵装)', 'μ', text)
    return ''.join(char for char in text if char.isalnum())


@lru_cache(maxsize=1)
def _surface_icon():
    return np.array(Image.open(Path(__file__).parents[2] / 'assets/ship/dock_battleship_icon.png').convert('L'))


def surface_icon(pixels, x, y):
    """大型炮舰字形（战列/战巡/超巡）；容忍原生像素相位，必须正向命中。"""
    white = (pixels[y:y + 30, x:x + 40].min(axis=2) > 205).astype(np.uint8) * 255
    return cv2.minMaxLoc(cv2.matchTemplate(white, _surface_icon(), cv2.TM_CCOEFF_NORMED))[1] >= .75


def aviation_icon(pixels, x, y):
    """科技任务使用自己的阈值，保留心智识别原有参数。"""
    from module.runtime.mind_recognition import _aircraft_icon
    white = (pixels[y:y + 30, x:x + 40].min(axis=2) > 205).astype(np.uint8) * 255
    return cv2.minMaxLoc(cv2.matchTemplate(white, _aircraft_icon(), cv2.TM_CCOEFF_NORMED))[1] >= .8


@lru_cache(maxsize=1)
def _retrofit_local_names():
    """改造舰的各服名称：{群组: [{语言: 名称}]}，来自共享舰船资料的改造行。"""
    import json
    shared = json.loads((Path(__file__).parents[2] / 'assets/ship/ship_data.json').read_text(encoding='utf-8'))
    names = defaultdict(list)
    for row in shared.values():
        if row['is_retrofit'] and row['group_type'] is not None:
            names[row['group_type']].append(row['name'])
    return names


@lru_cache(maxsize=4)
def _local_names(language):
    """本服舰船名单（assets/ship/ship_names.json）。"""
    from module.retire.ship_name import ShipNameMatcher
    return frozenset(ShipNameMatcher._load_names(language))


class FleetTechIdentity:
    """按群组建立多值名称索引，图标只消除有正向依据的舰种歧义。"""
    # 只在实机核对过船坞名称条的服务器上加入本服名称
    LOCAL_LANGUAGES = ('en', 'jp')

    def __init__(self, language=None):
        if language is None:
            import module.config.server as server
            language = server.server
        self.language = language if language in self.LOCAL_LANGUAGES else 'cn'
        self._raw_length = {}
        self.ships = {row['group_type']: row for row in catalog()['ships']}
        self.names = defaultdict(list)
        for row in self.ships.values():
            self.names[name_key(row['name'])].append((row['group_type'], False))
            for name in row['retrofit_names']:
                self.names[name_key(name)].append((row['group_type'], True))
        if self.language != 'cn':
            self._add_local_names()
        self.families = defaultdict(set)
        self.ii_families = {key[:-2] for key in self.names if key.endswith('ii') and key[:-2] in self.names}
        for key, identities in self.names.items():
            stem = re.sub(r'μ兵装$|meta$|(?<!i)ii$', '', key)
            if any(self.ships[gid]['variant'] == 'child' for gid, _ in identities):
                stem = stem.removeprefix('小')
            self.families[stem].update(gid for gid, _ in identities)

    def _add_local_names(self):
        """加入本服舰名（如 EN 的 "Belfast" / "Belfast (Retrofit)"），身份仍指向同一群组。"""
        self._raw_length = {}

        def add(local, identity):
            key = name_key(local)
            self._raw_length[key] = max(self._raw_length.get(key, 0), len(local))
            if identity not in self.names[key]:
                self.names[key].append(identity)

        for gid, row in self.ships.items():
            local = (row.get('names') or {}).get(self.language)
            if local:
                add(local, (gid, False))
            retrofits = [names.get(self.language) for names in _retrofit_local_names().get(gid, [])]
            base = (row.get('names') or {}).get(self.language)
            if row['retrofit_names'] and base and self.language == 'en':
                # 部分改造舰在共享资料中只有国服“改”名；EN 名单统一写作 "X (Retrofit)"，
                # 只采用本服名单中确实存在的名称
                retrofits.append(f'{base.strip()} (Retrofit)' if f'{base.strip()} (Retrofit)' in _local_names(
                    self.language) else None)
            for local in retrofits:
                if local:
                    add(local, (gid, True))

    def _local_identities(self, text):
        """本服名称条：精确名、截断名的唯一前缀补全，返回 (身份列表, 是否截断)。

        EN 船坞名称条约 11 个字符后显示 "..": "Belfast (Re.." 只可能是 Belfast (Retrofit)；
        前缀对应多个名称时全部返回，由后续群组判断要求人工核对，不按顺序猜测。
        """
        text = str(text)
        cut = re.search(r'\.\.|…|⋯', text)
        if not cut:
            key = name_key(text)
            if key not in self.names and re.fullmatch(r'1\d+', key) and 'i' + key[1:] in self.names:
                # "I-404" 的细 I 常被读作 1；舰名不以数字 1 开头，只在原读数无匹配时替换
                key = 'i' + key[1:]
            return self.names.get(key, []), False
        prefix = name_key(text[:cut.start()])
        if len(prefix) < 3:
            return [], True
        # 出现 ".." 说明全名比可见部分更长："San Diego (.." 不能是 "San Diego"。
        # 按游戏原文字符数比较（含空格）："Helena META " 带尾随空格，名称条显示为 "Helena META.."
        shown = len(text[:cut.start()].rstrip())
        found = [identity for key, identities in self.names.items()
                 if key.startswith(prefix) and self._raw_length.get(key, len(key)) > shown
                 for identity in identities]
        return list(dict.fromkeys(found)), True

    def _local_retrofit(self, gid, local, frame_rarity):
        """同一群组改造前后都匹配时：完整名称读数优先，其次卡框稀有度，否则待核对。"""
        full = {retrofit for identities, cut in local if not cut for item_gid, retrofit in identities
                if item_gid == gid}
        if len(full) == 1:
            return full.pop()
        by_frame = [retrofit for retrofit in (False, True) if self._info(gid, retrofit)['rarity'] == frame_rarity]
        return by_frame[0] if frame_rarity and len(by_frame) == 1 else None

    def needs_retry(self, info):
        key = name_key(info['name'])
        stem = re.sub(r'μ兵装$|meta$|(?<!i)ii$', '', key)
        if info.get('variant') == 'child':
            stem = stem.removeprefix('小')
        return len(self.families.get(stem, ())) > 1 or bool(info.get('variant'))

    def _info(self, gid, retrofit=False):
        row = self.ships[gid]
        # 科技目录的 PR/DR 是科研分类；扫描与底账统一使用标准稀有度。
        base_rarity = {'PR': 'SSR', 'DR': 'UR'}.get(row['rarity'], row['rarity'])
        rarity = base_rarity
        if retrofit and base_rarity in RARITIES:
            # 改造只提升显示档位，心智费用仍按基础稀有度计算。
            rarity = RARITIES[max(0, RARITIES.index(base_rarity) - 1)]
        return dict(row, rarity=rarity, base_name=row['name'], base_rarity=base_rarity,
                    group='改造' if retrofit else 'META' if row['nationality'] == 97 else '',
                    name=row['retrofit_names'][0] if retrofit else row['name'])

    def candidates(self, texts, *, ellipsis=False):
        reads = [name_key(text) for text in texts]
        exact = {gid for read in reads for gid, _ in self.names.get(read, [])}
        if exact:
            return sorted(exact)
        ranked = [(max((_similarity(read, key, ellipsis) for read in reads), default=0), gid)
                  for key, ids in self.names.items() for gid, _ in ids]
        ranked.sort(reverse=True)
        return sorted({gid for score, gid in ranked if score >= .55 and ranked[0][0] - score <= .05})

    def match(self, texts, frame_rarity='', *, ellipsis=False, meta_frame=False,
              aviation=False, surface=False, fuzzy=False, portrait=None):
        reads = [name_key(text) for text in texts]
        local = [self._local_identities(text) for text in texts] if self.language != 'cn' else []
        require_meta = meta_frame or any(re.search(r'met[a-z0-9]?$', read) for read in reads)
        # 截断名补全后只剩 META 舰（"Glorious ME.."）同样要求 META 身份
        require_meta = require_meta or any(
            cut and identities and all(self.ships[gid]['nationality'] == 97 for gid, _ in identities)
            for identities, cut in local)
        require_retrofit = any(read.endswith('改') for read in reads)
        require_mu = any('μ' in read or '兵装' in read for read in reads)
        ordinary_small = any(any(self.ships[gid]['variant'] != 'child' for gid, _ in self.names.get(read, []))
                             for read in reads if read.startswith('小'))
        require_child = any(read.startswith('小') for read in reads) and not ordinary_small
        require_ii = sum(read.endswith('ii') and read[:-2] in self.ii_families for read in reads) >= 2
        roman_uncertain = (not require_ii and any(
            read.endswith('i') and not self.names.get(read) and read.rstrip('i') in self.ii_families
            and not re.search(r'(?<!i)ii$', read) for read in reads))
        if local:
            exact = Counter(identity for identities, _ in local for identity in identities)
        else:
            exact = Counter((gid, retrofit) for read in reads for gid, retrofit in self.names.get(read, []))

        def eligible(gid, retrofit):
            row = self.ships[gid]
            if require_meta != (row['nationality'] == 97) or require_retrofit and not retrofit:
                return False
            if require_mu and row['variant'] != 'mu' or require_child and row['variant'] != 'child':
                return False
            if require_ii and not name_key(row['name']).endswith('ii'):
                return False
            if aviation and not surface and not set(row['scan_types']).intersection((6, 7, 10, 17)):
                return False
            if surface and not aviation and not set(row['scan_types']).intersection((4, 5, 13, 18)):
                return False
            return True

        if portrait is not None:
            from module.runtime.ship_portraits import match_portrait
            groups = set(self.candidates(texts, ellipsis=ellipsis))
            # 本服名称（含截断名补全）给出的群组同样交给立绘比对；国服 local 为空，不受影响
            groups.update(gid for identities, _ in local for gid, _ in identities)
            if ellipsis or roman_uncertain:
                for read in reads:
                    stem = read.rstrip('i') if roman_uncertain and not self.names.get(read) else read
                    groups.update(self.families.get(stem, ()))
            candidates = {(gid, retrofit) for gid in groups
                          for retrofit in (False, True)
                          if (not retrofit or self.ships[gid]['retrofit_names']) and eligible(gid, retrofit)}
            matched = match_portrait(portrait, candidates)
            if matched is not None:
                info = self._info(*matched)
                return info, f'舰名结合立绘确认：{info["name"]}'
            return None, '立绘匹配无法唯一区分候选舰船'
        if roman_uncertain:
            return None, '罗马后缀未确认，待核对'

        chosen = {(gid, retrofit) for gid, retrofit in exact if eligible(gid, retrofit)}
        if (not any(cut for _, cut in local)
                and len({name_key(self.ships[gid]['name']) for gid, _ in chosen}) > 1 and frame_rarity):
            compatible = {item for item in chosen if self._info(*item)['base_rarity'] == frame_rarity}
            if len({gid for gid, _ in compatible}) == 1 and sum(exact[item] for item in compatible) >= 2:
                chosen = compatible
        # 同名同舰种不能以稀有度、排序、全收藏假设或最高等级猜测。
        gids = {gid for gid, _ in chosen}
        if len(gids) > 1 and len({self.ships[gid]['type'] for gid in gids}) == 1:
            return None, '同名同舰种需要人工确认'
        if len(gids) > 1:
            return None, '同名舰缺少能够唯一确认舰种的图标证据'
        if len(gids) == 1:
            gid = next(iter(gids))
            retrofit = any(item[0] == gid and item[1] for item in chosen)
            if local and {(gid, False), (gid, True)} <= chosen:
                retrofit = self._local_retrofit(gid, local, frame_rarity)
                if retrofit is None:
                    return None, '截断名称无法区分改造前后，待核对'
            info = self._info(gid, retrofit)
            if len({item[0] for item in exact}) > 1 and sum(exact[item] for item in chosen) < 2:
                return None, '多轮身份后缀不一致，待核对'
            # 本服截断名已枚举全部同前缀名称，唯一群组即可确认；国服仍按原规则核对特殊版本
            if (not local and ellipsis and self.needs_retry(info)
                    and not (require_mu or require_child or require_ii)):
                return None, '截断名称存在特殊版本候选，待核对'
            return info, f'群组 {gid}，船名与舰种证据确认'
        if not fuzzy or local:
            # 本服名称不做模糊匹配：相似度阈值按国服汉字名标定，英文截断名会误配到其他舰

            return None, '舰船群组未能唯一确认'
        ranked = []
        for key, identities in self.names.items():
            if not ellipsis and sum(sum('\u4e00' <= char <= '\u9fff' for char in read)
                                    > sum('\u4e00' <= char <= '\u9fff' for char in key) for read in reads) >= 2:
                # 汉字是名称内容，不能把反复出现的额外汉字当边框噪声丢弃。
                continue
            scores = sorted((_similarity(read, key, ellipsis or str(text).endswith(('..', '…', '⋯')))
                             for text, read in zip(texts, reads)), reverse=True)
            if len(scores) < 2 or scores[1] < .55:
                continue
            for gid, retrofit in identities:
                if eligible(gid, retrofit):
                    ranked.append((scores[1], gid, retrofit))
        ranked.sort(reverse=True)
        if not ranked:
            return None, '舰名文字不足或与群组目录不符，待核对'
        best = ranked[0][0]
        close = [item for item in ranked if best - item[0] <= .05]
        same_names = defaultdict(set)
        for _, gid, _ in close:
            same_names[name_key(self.ships[gid]['name'])].add(gid)
        if any(len(gids) > 1 for gids in same_names.values()):
            return None, '同名舰缺少唯一身份依据，需要人工确认'
        compatible = [item for item in close if self._info(item[1], item[2])['base_rarity'] == frame_rarity]
        if compatible:
            close = compatible
        if len({item[1] for item in close}) != 1:
            return None, '舰船群组存在多个候选，需要人工确认'
        _, gid, retrofit = close[0]
        info = self._info(gid, retrofit)
        if name_key(info['name'])[:-2] in self.ii_families and not require_ii:
            return None, '罗马后缀未确认，待核对'
        return info, f'群组 {gid}，多轮名称与舰种证据确认'
