"""国服三油旗舰在编队选船页直接搜索，不修改任何舰船的常用标记。"""

from module.exception import RequestHumanTakeover
from module.logger import logger
from module.retire.assets import DOCK_EMPTY
from module.retire.dock import DOCK_FAVOURITE
from module.retire.fleet_favourite import FavouriteScanner
from module.retire.fleet_management import FleetManagement, position_button
from module.retire.scanner import Ship
from module.runtime.mind_calculator import find_ship
from module.runtime.ship_portraits import crop_portrait, match_portrait


def _matches_card(image, card, name):
    # 已编队卡片不读舰名。即使搜索框已更新，也不能从混有旧船的页面取候选。
    ship = card.ship
    if card.fleet == 0 and (ship.get('name') != name or ship.get('raw_name')):
        return False
    key = (find_ship(name)['group_type'], False)
    return match_portrait(crop_portrait(image, card.x, card.y), {key}) == key


def eligible(card, name, minimum):
    ship = card.ship
    return (card.fleet == 0 and ship.get('level') == 1 and ship.get('name') == name
            and not ship.get('raw_name') and not ship.get('review') and ship.get('busy') is False
            and type(ship.get('emotion')) is int and minimum <= ship['emotion'] <= 150)


def find_flagship(runner, names, minimum):
    """按配置顺序逐名搜索。命中后保留当前结果，点选后由换船流程核实并关闭搜索。

    Pages:
        in: 编队旗舰选船页
        out: 编队旗舰选船页
    """
    dock = FleetManagement(config=runner.config, device=runner.device)
    scanner = FavouriteScanner()
    dock._prepare_dock(sort='level', index='cv', rarity='common')
    # 编队筛选默认降序，确认筛选后仅在这里切到等级升序。
    dock.dock_sort_method_dsc_set(False)
    for name in names:
        logger.attr('全坞搜索旗舰', name)
        if not dock.dock_search_close() or DOCK_FAVOURITE.get(dock) != 'off':
            raise RequestHumanTakeover('无法确认全坞搜索，停止换船')
        if not dock.dock_search_name(name, verify_input=True):
            raise RequestHumanTakeover(f'无法核实旗舰搜索输入：{name}')
        if dock.appear(DOCK_EMPTY, offset=(20, 20)):
            dock.device.screenshot()
            if dock.dock_search_matches(name) and dock.appear(DOCK_EMPTY, offset=(20, 20)):
                continue
        seen = False
        for cards, _ in dock._dock_pages(scanner, max_rows=float('inf')):
            seen = True
            if not dock.dock_search_matches(name):
                raise RequestHumanTakeover('翻页后旗舰搜索状态异常')
            if not cards or not all(_matches_card(dock.device.image, c, name) for c in cards):
                raise RequestHumanTakeover(f'旗舰搜索结果与 {name} 不符')
            for card in cards:
                if not eligible(card, name, minimum):
                    continue
                dock.device.screenshot()
                if not dock.dock_search_matches(name):
                    raise RequestHumanTakeover('点选前旗舰搜索状态异常')
                fresh = scanner.scan(dock.device.image, layout={card.y: [card.col]}, has_remove=False)
                if (len(fresh) != 1 or not eligible(fresh[0], name, minimum)
                        or (fresh[0].x, fresh[0].y) != (card.x, card.y)
                        or not _matches_card(dock.device.image, fresh[0], name)):
                    raise RequestHumanTakeover('点选前旗舰卡位已变化')
                x, y = card.x, card.y
                button = position_button((x + 20, y + 40, x + 115, y + 145), '按名旗舰')
                runner._three_oil_selected_cv_name = name
                return [Ship(level=1, emotion=fresh[0].ship['emotion'], fleet=0, status='free', button=button)]
        if not seen:
            raise RequestHumanTakeover('未确认船坞为空，也未识别到搜索结果')
    if not dock.dock_search_close():
        raise RequestHumanTakeover('无法关闭旗舰搜索')
    return []
