"""从已确认船坞台账解析指定替补，身份无法唯一确认时不操作设备。"""
from collections import Counter

from module.config.utils import filepath_config
from module.exception import FleetManagementError
from module.runtime.dock_data import report_snapshot
from module.runtime.fleet_database import FleetDatabase
from module.runtime.mind_calculator import find_ships

VANGUARD = {'驱逐', '轻巡', '重巡', '超巡', '导驱', '运输'}
MAIN = {'战列', '战巡', '航战', '正航', '轻航', '维修', '重炮'}
# 特殊舰种使用前后排筛选，避免依赖游戏对普通舰种按钮的归类。
INDEX = {'驱逐': 'dd', '轻巡': 'cl', '重巡': 'ca', '战列': 'bb', '战巡': 'bb',
         '正航': 'cv', '轻航': 'cv', '维修': 'repair'}
FACTIONS = {1: 'eagle', 2: 'royal', 3: 'sakura', 4: 'iron', 5: 'dragon', 6: 'sardegna',
            7: 'northern', 8: 'iris', 9: 'vichya', 11: 'tulipa', 12: 'pedreria',
            96: 'tempesta', 97: 'meta'}
RARITY = {'N': 'common', 'R': 'rare', 'SR': 'elite', 'SSR': 'super_rare', 'UR': 'ultra'}


def ledger_candidates(config, queue, slot):
    """台账ID只用于绑定快照；游戏中仍需重读舰名和等级并排除占用。"""
    rows = report_snapshot(FleetDatabase(filepath_config(config.config_name)).load())['ships']
    counts = Counter(row['name'] for row in rows)
    candidates = []
    for item in queue:
        name = item if isinstance(item, str) else item['name']
        matches = [row for row in rows if row['name'] == name
                   and (isinstance(item, str) or 'id' not in item or row['id'] == item['id'])]
        if not matches:
            continue
        if counts[name] != 1:
            raise FleetManagementError(f'指定替补{name}在台账中有同名副本，无法唯一确认，不执行换船')
        card = matches[0]
        if card.get('review'):
            continue
        infos = [info for info in find_ships(name) if info['group_type'] == card.get('group_type')]
        if len(infos) != 1:
            raise FleetManagementError(f'指定替补{name}的舰种身份未确认，不执行换船')
        info = infos[0]
        if info['type'] not in (MAIN if slot <= 3 else VANGUARD):
            raise FleetManagementError(f'指定替补{name}不适用于当前前后排舰位')
        filters = dict(index=INDEX.get(info['type'], 'main' if slot <= 3 else 'vanguard'),
                       faction=FACTIONS.get(info.get('nationality'), 'all'),
                       rarity=RARITY.get(card.get('rarity', info['rarity']), 'all'))
        candidates.append(dict(card, _dock_filters=filters, _favourite_only=False))
    return candidates
