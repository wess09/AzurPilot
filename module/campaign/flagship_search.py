"""国服普通三油在编队选船页挑选 1 级舰船，不修改常用标记。"""

from functools import lru_cache

from module.exception import RequestHumanTakeover
from module.logger import logger
from module.retire.assets import DOCK_EMPTY
from module.retire.dock import DOCK_FAVOURITE
from module.retire.flagship_names import CV_NAMES
from module.retire.fleet_favourite import FavouriteScanner
from module.retire.fleet_management import FleetManagement, position_button
from module.retire.scanner import Ship
from module.retire.ship_name import ShipNameMatcher
from module.runtime.mind_calculator import find_ship
from module.runtime.ship_portraits import _portrait_templates, crop_portrait, match_portrait


@lru_cache(maxsize=1)
def _common_carrier_portraits():
    names = {find_ship(name)['group_type']: name for name in CV_NAMES.values()}
    keys = {key for key in _portrait_templates() if key[0] in names}
    return names, keys


@lru_cache(maxsize=1)
def _cn_names():
    return ShipNameMatcher('cn')


def _resolve_alias(image, x, y, raw):
    # 船坞已限定为普通航母。对别名要与其它普通航母及其改造模板一起比较，
    # 不能只看目标模板达没达到阈值，也不能覆盖另一艘明确识别的舰名。
    if not raw or _cn_names().exact(raw):
        return None
    names, keys = _common_carrier_portraits()
    if {group for group, retrofit in keys if not retrofit} != set(names):
        return None
    match = match_portrait(crop_portrait(image, x, y), keys)
    if match is not None and not match[1]:
        return names[match[0]]
    return None


def _verify_named_results(image, positions, captions, name):
    known = _cn_names()
    found = False
    for (x, y), caption in zip(positions, captions):
        if not caption:
            return False
        resolved = known.exact(caption) or _resolve_alias(image, x, y, caption)
        if resolved == name:
            found = True
        elif resolved is not None:
            return False
    # 有明确命中的结果才能接受；其余无法识别的别名不会被点选。
    return found


def _matches_card(image, card, name):
    ship = card.ship
    if ship.get('portrait_name') == name:
        return True
    if card.fleet == 0 and (ship.get('name') != name or ship.get('raw_name')):
        return False
    key = (find_ship(name)['group_type'], False)
    return match_portrait(crop_portrait(image, card.x, card.y), {key}) == key


def _search_page_matches(image, cards, name):
    found = False
    for card in cards:
        if _matches_card(image, card, name):
            found = True
        elif (card.fleet == 0 and not card.ship.get('portrait_name') and card.ship.get('raw_name')
              and not _cn_names().exact(card.ship['raw_name'])):
            continue
        else:
            return False
    return found


def eligible(card, name, minimum):
    ship = card.ship
    return (card.fleet == 0 and ship.get('level') == 1 and ship.get('name') == name
            and (not ship.get('raw_name') or ship.get('portrait_name') == name)
            and not ship.get('review') and ship.get('busy') is False
            and type(ship.get('emotion')) is int and minimum <= ship['emotion'] <= 150)


def _prepare(runner, faction='all'):
    dock = FleetManagement(config=runner.config, device=runner.device)
    scanner = FavouriteScanner(resolve_portrait=_resolve_alias)
    # 筛选默认降序，确认筛选后切到等级升序。
    dock._prepare_dock(sort='level', index='cv', faction=faction, rarity='common')
    dock.dock_sort_method_dsc_set(False)
    return dock, scanner


def _pick(runner, dock, scanner, card, name, minimum, *, searched=False):
    dock.device.screenshot()
    if searched and not dock.dock_search_matches(name):
        raise RequestHumanTakeover('点选前旗舰搜索状态异常')
    fresh = scanner.scan(dock.device.image, layout={card.y: [card.col]}, has_remove=False)
    if (len(fresh) != 1 or not eligible(fresh[0], name, minimum)
            or (fresh[0].x, fresh[0].y) != (card.x, card.y)
            or not _matches_card(dock.device.image, fresh[0], name)):
        raise RequestHumanTakeover('点选前旗舰卡位已变化')
    x, y = card.x, card.y
    button = position_button((x + 20, y + 40, x + 115, y + 145), '三油候补旗舰')
    runner._three_oil_selected_cv_name = name
    return [Ship(level=1, emotion=fresh[0].ship['emotion'], fleet=0, status='free', button=button)]


def find_filtered_flagship(runner, minimum):
    """非舰名搜索选项只走船坞筛选，必要时扫描后续页。"""
    preset = runner.config.GemsFarming_CommonCV
    faction = 'eagle' if preset == 'eagle' else 'all'
    if preset in ('any', 'eagle'):
        # 任意不等同于把默认优先列表当成命令逐个搜名。
        names = {name for key, name in CV_NAMES.items() if faction != 'eagle' or key != 'hermes'}
        priorities = [names]
    elif preset == 'custom':
        keys = runner.get_common_ship_filter(runner.config.GemsFarming_CommonCVFilter, ship_type='cv')
        priorities = [{CV_NAMES[key]} for key in keys if key in CV_NAMES]
    else:
        priorities = [{CV_NAMES[preset]}] if preset in CV_NAMES else []

    dock, scanner = _prepare(runner, faction)
    for names in priorities:
        for cards, _ in dock._dock_pages(scanner, max_rows=float('inf')):
            candidates = [card for card in cards if (name := card.ship.get('name')) in names
                          and eligible(card, name, minimum) and _matches_card(dock.device.image, card, name)]
            if candidates:
                card = max(candidates, key=lambda card: card.ship['emotion'])
                return _pick(runner, dock, scanner, card, card.ship['name'], minimum)
    return []


def find_flagship(runner, names, minimum):
    """仅显式按名模式逐个搜索。核实后保留当前结果，让换船流程确认并关闭搜索。"""
    dock, scanner = _prepare(runner)
    for name in names:
        logger.attr('全坞搜索旗舰', name)
        if not dock.dock_search_close() or DOCK_FAVOURITE.get(dock) != 'off':
            raise RequestHumanTakeover('无法确认全坞搜索，停止换船')
        if not dock.dock_search_name(
                name, verify_input=True,
                verify_results=lambda image, positions, captions: _verify_named_results(
                    image, positions, captions, name)):
            raise RequestHumanTakeover(f'无法核实旗舰搜索输入或结果：{name}')
        if dock.appear(DOCK_EMPTY, offset=(20, 20)):
            dock.device.screenshot()
            if dock.dock_search_matches(name) and dock.appear(DOCK_EMPTY, offset=(20, 20)):
                continue
        seen = False
        for cards, _ in dock._dock_pages(scanner, max_rows=float('inf')):
            seen = True
            if not dock.dock_search_matches(name):
                raise RequestHumanTakeover('翻页后旗舰搜索状态异常')
            if not _search_page_matches(dock.device.image, cards, name):
                raise RequestHumanTakeover(f'旗舰搜索结果与 {name} 不符')
            for card in cards:
                if eligible(card, name, minimum):
                    return _pick(runner, dock, scanner, card, name, minimum, searched=True)
        if not seen:
            raise RequestHumanTakeover('未确认船坞为空，也未识别到搜索结果')
    if not dock.dock_search_close():
        raise RequestHumanTakeover('无法关闭旗舰搜索')
    return []
