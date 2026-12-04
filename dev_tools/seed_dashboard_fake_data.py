"""
向指定 ALAS 实例写入统计仪表盘假数据，覆盖以下面板：

- 资源趋势 (resources)
- 资源管理 (management)
- 大世界趋势 (action)
- 大世界总结 (opsi)
- 委托收益 (commission)
- 舰船经验 (ships)
- 大世界掉落 (loot)
- 科研掉落 (research)
- 仓库物品 (storage)

数据真实写入 config/azurpilot.db，仅用于本地开发调试，请勿在正式实例上运行。

用法：
    uv run python dev_tools/seed_dashboard_fake_data.py --instance=alas
    uv run python dev_tools/seed_dashboard_fake_data.py --instance=alas --verify
"""
import argparse
import os
import random
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np

# 假数据不使用 NTP 校时，避免脚本启动时等待网络。
os.environ.setdefault('AZURPILOT_NTP_DISABLE', '1')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from module.base.device_id import get_device_id
from module.persistence.database import get_database, register_instance
from module.persistence.snapshots import FAMILIES, save_children, save_row
from module.statistics import resource_flow
from module.statistics.azurstats import AzurStats
from module.statistics.cl1_database import db as cl1_db
from module.statistics.ship_exp_stats import ShipExpStats
from module.statistics.storage_snapshot import save_snapshot
from module.storage.statistics_recognition import StorageCatalog

STORAGE_ITEM_IDS = (
    'PrototypeGearPartsT5', 'GearDesignPlanGunT5', 'GearDesignPlanTorpedoT5',
    'GearDesignPlanAntiAirT5', 'GearDesignPlanPlaneT5', 'SecretDesignPlanT5',
    'CognitiveChips', 'CognitiveChipsII', 'PlateGeneralT4', 'PlateGunT4',
    'PlateTorpedoT4', 'PlateAntiAirT4', 'PlatePlaneT4',
    'Ultra_High_Purity_Metals', 'Military_Grade_Electronic_Components',
    'HBX_Blend_Gunpowder', 'High_Durability_Elastomers',
    'Superconductive_Metals', 'Corrosion_Resistant_Alloys',
)

RESEARCH_PROJECTS = ('D-737-MI', 'G-037-MI', 'B-111-MI', 'F-114-MI')
RESEARCH_ITEMS = (
    'BlueprintDuncan', 'BlueprintMaxImmelmann', 'BlueprintValparaiso',
    'BlueprintOrage', 'Prototype_Carrier_Based_Ta_152_C_1_R14_T0',
)
OPSI_DROP_GENRES = ('opsi_abyssal', 'opsi_obscure', 'opsi_stronghold')
OPSI_ZONE_TYPES = {
    'opsi_abyssal': 'ABYSSAL',
    'opsi_obscure': 'OBSCURE',
    'opsi_stronghold': 'STRONGHOLD',
}
CATEGORIES = (
    'resources', 'action', 'opsi', 'commission', 'ships',
    'loot', 'research', 'storage',
)


def seed_resource_trend(instance, database, count=336, interval_minutes=15):
    """复用已有快照种子脚本生成资源趋势曲线。

    Args:
        instance (str): 实例名。
        database (BusinessDatabase): 总库句柄。
        count (int): 快照条数。
        interval_minutes (int): 快照间隔分钟数。
    """
    from dev_tools.seed_resource_snapshots import seed_snapshots

    seed_snapshots(instance=instance, count=count,
                   interval_minutes=interval_minutes, gap_prob=0.04,
                   store=database)


def seed_resource_management(instance, records=36):
    """写入收支流水与库存复核读数，供资源管理页聚合。

    Args:
        instance (str): 实例名。
        records (int): 流水条数。
    """
    config = SimpleNamespace(config_name=instance,
                             task=SimpleNamespace(command='FakeStatistics'))
    tasks = ('Commission', 'DailyCommission', 'OpsiAbyssal', 'Research', 'GuildDonate')
    for index in range(records):
        task = tasks[index % len(tasks)]
        changes = {
            'Oil': random.randint(-3000, 1200),
            'Coin': random.randint(-8000, 15000),
            'Gem': random.choice((0, 0, 20, 30, 60)),
            'Cube': random.choice((0, 0, 1, 2)),
        }
        changes = {name: amount for name, amount in changes.items() if amount}
        with resource_flow.task_session(instance, task):
            resource_flow.record(config, changes, f'假数据收支 {index + 1}')
    for name, value in (('Oil', 14800), ('Coin', 92000), ('Gem', 41200),
                        ('Cube', 760), ('Pt', 3200)):
        resource_flow.observe(config, name, value, source='fake')


def seed_opsi_trend(instance, points=28):
    """写入行动力、海里数与凭证快照，供大世界趋势曲线使用。

    Args:
        instance (str): 实例名。
        points (int): 快照条数。
    """
    now = datetime.now()
    for index in range(points):
        stamp = now - timedelta(hours=(points - 1 - index) * 6)
        ap_total = 180 + (index % 6) * 10
        ap_current = max(0, int(ap_total * random.uniform(0.35, 0.9)))
        cl1_db.add_ap_snapshot(instance, ap_current, source='cl1',
                               distance=240 + index * 37, ap_total=ap_total,
                               observed_at=stamp)
        cl1_db.add_coins_snapshot(instance, yellow_coins=280 + index * 6,
                                  purple_coins=12 + index, source='cl1',
                                  observed_at=stamp)


def seed_opsi_summary(instance):
    """写入当月战斗、明石、装置与短猫统计，供大世界总结卡片使用。

    Args:
        instance (str): 实例名。
    """
    cl1_db.increment_battle_count(instance, delta=180)
    for _ in range(22):
        cl1_db.increment_akashi_encounter(instance)
        cl1_db.add_akashi_ap_entry(instance, amount=50, base=200,
                                   count=1, source='cl1')
    for _ in range(15):
        cl1_db.add_siren_research_device(instance, source='cl1')
    for hazard, rounds, battles_per_round in ((3, 24, 2), (5, 30, 3)):
        for _ in range(rounds * battles_per_round):
            cl1_db.increment_meow_battle_count(instance, hazard_level=hazard)
        for _ in range(rounds):
            cl1_db.add_meow_round_time(instance, random.uniform(110, 170),
                                       hazard_level=hazard)
            cl1_db.add_meow_battle_time(instance, random.uniform(22, 42),
                                        hazard_level=hazard)
        for _ in range(rounds // 5):
            cl1_db.add_siren_research_device(instance, source='meow',
                                             hazard_level=hazard)


def seed_commission(instance, records=24):
    """按跨时段的时间戳写入委托收益结算记录。

    生产写入路径固定使用当前时间；这里复用同一组持久化助手，只把 ts 换成
    分布在今天的假时间，让收益曲线有可读的形状。

    Args:
        instance (str): 实例名。
        records (int): 结算记录条数。
    """
    now = datetime.now()
    month = now.strftime('%Y-%m')
    with cl1_db._stats_transaction() as connection:
        register_instance(connection, instance)
        cl1_db._ensure_month_row(connection, instance, month, 1 << 17)
        ordinal = connection.execute(
            'SELECT COALESCE(MAX(ordinal), -1) + 1 FROM commission_income '
            'WHERE instance=? AND month=?', (instance, month)).fetchone()[0]
        for index in range(records):
            stamp = now - timedelta(minutes=(records - 1 - index) * 30)
            entry = {
                'ts': stamp.isoformat(),
                'items': {
                    'Gem': random.choice((10, 20, 30, 60)),
                    'Cube': random.choice((1, 2, 3)),
                    'Chip': random.randint(5, 40),
                    'Oil': random.randint(600, 2400),
                    'Coin': random.randint(2000, 9000),
                },
                'commission_count': random.randint(3, 8),
                'screenshots': [],
            }
            keys = {'instance': instance, 'month': month,
                    'ordinal': ordinal + index}
            row_id = save_row(connection, 'commission_income', keys, entry,
                              FAMILIES['commission_income_entries'][1],
                              {'instance': instance, 'month': month}, entry=True)
            save_children(connection, 'commission_income', row_id, entry,
                          {'instance': instance, 'month': month})


def seed_ship_exp(instance, battle_count):
    """写入舰船等级进度、战斗时长样本与最近七天的经验日报。

    Args:
        instance (str): 实例名。
        battle_count (int): 当前累计战斗数，用于计算检测后的进度。
    """
    stats = ShipExpStats(instance_name=instance)
    ships = [
        {'position': position, 'level': 119 + (position % 4),
         'current_exp': random.randint(0, 80000),
         'total_exp': random.randint(3000000, 6000000)}
        for position in range(1, 7)
    ]
    stats.save_ship_data(ships, target_level=125, fleet_index=1,
                         battle_count_at_check=max(0, battle_count - 40))
    for _ in range(60):
        stats._record_battle_time(random.uniform(38, 58), source='cl1')
    for _ in range(30):
        stats._record_battle_time(random.uniform(28, 45), source='meow')
    for _ in range(24):
        stats.record_round_time(random.uniform(110, 170), round_count=2)
    daily = {}
    for offset in range(7):
        day = (datetime.now().date() - timedelta(days=offset)).isoformat()
        battles = random.randint(120, 260)
        run_time = float(battles * random.randint(45, 70))
        daily[day] = {
            'total_run_time': run_time,
            'total_exp_gained': battles * 312,
            'battle_count': battles,
            'exp_per_hour': round(battles * 312 / run_time * 3600, 2),
        }
    stats.data['daily_stats'] = daily
    stats._save()


def seed_opsi_drops(instance, records=18):
    """写入大世界掉落明细与短猫收益缓存。

    Args:
        instance (str): 实例名。
        records (int): 掉落截图记录条数。
    """
    from module.statistics.opsi_drop_stats import SHOW_ITEMS

    now = datetime.now()
    device_id = get_device_id()
    rows = []
    for index in range(records):
        # 最新一条也要严格早于当前秒，避免按整秒过滤时刚好落在窗口右边界。
        stamp = now - timedelta(minutes=1, hours=(records - 1 - index) * 4)
        genre = OPSI_DROP_GENRES[index % len(OPSI_DROP_GENRES)]
        imgid = f'fake-opsi-{index:03d}'
        for item in random.sample(SHOW_ITEMS, random.randint(2, 4)):
            rows.append({
                'imgid': imgid, 'instance': instance, 'device_id': device_id,
                'genre': genre, 'server': 'CN-01', 'zone': 'FakeZone',
                'zone_type': OPSI_ZONE_TYPES[genre], 'zone_id': index + 1,
                'hazard_level': random.choice((3, 4, 5)), 'item': item,
                'amount': random.randint(1, 4), 'tag': '', 'combat_count': 3,
                'created_at': int(stamp.timestamp()),
            })
    AzurStats._insert_local_opsi_items(rows)

    # 短猫收益表读的是聚合缓存；直接写入六档汇总，避免页面只显示零值。
    farming = np.zeros((6, len(AzurStats.meowofficer_farming_labels)))
    for hazard in range(1, 7):
        farming[hazard - 1] = [
            hazard, int(now.timestamp()), 120 + hazard * 20,
            1400 + hazard * 120, 3.5 + hazard * 0.4,
            1.2 + hazard * 0.2, 0.6 + hazard * 0.1,
        ]
    AzurStats._write_meowofficer_farming(farming, instance)


def seed_research(instance, records=18):
    """写入科研领奖掉落，覆盖期数视图与心智/物资视图。

    Args:
        instance (str): 实例名。
        records (int): 领奖记录条数。
    """
    now = datetime.now()
    for index in range(records):
        stamp = now - timedelta(hours=(records - 1 - index) * 5)
        items = {}
        if index % 3:
            items[random.choice(RESEARCH_ITEMS)] = random.randint(1, 6)
        if index % 2 == 0:
            items['CognitiveChips'] = random.randint(10, 80)
            items['Coins'] = random.randint(1000, 6000)
        if not items:
            items[RESEARCH_ITEMS[index % len(RESEARCH_ITEMS)]] = 2
        cl1_db.add_research_drop(
            instance, project=RESEARCH_PROJECTS[index % len(RESEARCH_PROJECTS)],
            series=9 if index % 4 else 8, items=items,
            imgid=f'fake-research-{index:03d}',
            completed_at=stamp, ts=stamp)


def seed_storage(instance, database):
    """写入一周仓库扫描历史与最新一次完整扫描。

    Args:
        instance (str): 实例名。
        database (BusinessDatabase): 总库句柄。
    """
    catalog = StorageCatalog()
    definitions = {item['id']: item for item in catalog.items}
    items = [
        {'id': identifier, 'name': definitions[identifier]['name'],
         'group': definitions[identifier]['group'],
         'amount': random.randint(20, 900)}
        for identifier in STORAGE_ITEM_IDS
    ]
    now = datetime.now()
    with database.transaction() as connection:
        register_instance(connection, instance)
        for offset in range(7, 0, -1):
            stamp = now - timedelta(days=offset)
            cursor = connection.execute('''INSERT INTO storage_scans
                (instance, server, started_at, finished_at, pages, catalog_version)
                VALUES (?, ?, ?, ?, ?, ?)''', (
                    instance, 'CN-01',
                    (stamp - timedelta(minutes=5)).isoformat(sep=' ', timespec='seconds'),
                    stamp.isoformat(sep=' ', timespec='seconds'),
                    4, catalog.version))
            scan_id = cursor.lastrowid
            connection.executemany('''INSERT INTO storage_items
                (scan_id, item_id, name, item_group, amount) VALUES (?, ?, ?, ?, ?)''',
                [(scan_id, item['id'], item['name'], item['group'],
                  max(1, item['amount'] + random.randint(-30, 30))) for item in items])
    save_snapshot(instance, 'CN-01', items,
                  started_at=(now - timedelta(minutes=5)).isoformat(sep=' ', timespec='seconds'),
                  pages=4, catalog_version=catalog.version, database=database)


def verify(instance, database):
    """直接调用后端报表，打印各面板的数据量以确认假数据可被读取。

    Args:
        instance (str): 实例名。
        database (BusinessDatabase): 总库句柄。
    """
    from module.api.statistics_service import _report

    configs = SimpleNamespace(
        path=lambda name: database.directory / f'{name}.json', database=database)
    month = datetime.now().strftime('%Y-%m')
    print('\n验证报表：')
    for category in CATEGORIES:
        scopes = ('consumable', 'series') if category == 'research' else ('series',)
        for scope in scopes:
            # 前端默认「选定月份 + 科研第 9 期」，按同一口径校验。
            result = _report(configs, instance, category, month, days=7,
                             period='month', research_series=9,
                             research_scope=scope, include_series=True)
            points = sum(len(item['points']) for item in result['series'])
            rows = sum(len(table['rows']) for table in result['tables'])
            suffix = f'/{scope}' if category == 'research' else ''
            print(f'  {category + suffix:<20} 指标 {len(result["metrics"]):>2}'
                  f'  时序点 {points:>5}  表格行 {rows:>4}')
    now = datetime.now()
    report = resource_flow.report(instance, now - timedelta(days=30), now,
                                  None, None, 0, 20)
    print(f'  {"management":<20} 收支流水 {report["total"]:>4}'
          f'  资源 {len(report["resources"]):>3}')


def main():
    """解析参数并依次写入各面板假数据。"""
    parser = argparse.ArgumentParser(description='向 ALAS 实例写入仪表盘假数据')
    parser.add_argument('--instance', default='alas', help='实例名 (默认: alas)')
    parser.add_argument('--verify', action='store_true', help='写入后校验各报表数据量')
    args = parser.parse_args()

    database = get_database()
    print(f'数据库: {database.path}')
    print(f'实例:   {args.instance}')
    print()

    seed_resource_trend(args.instance, database)
    print('[1/9] 资源趋势')
    seed_resource_management(args.instance)
    print('[2/9] 资源管理')
    seed_opsi_trend(args.instance)
    print('[3/9] 大世界趋势')
    seed_opsi_summary(args.instance)
    print('[4/9] 大世界总结')
    seed_commission(args.instance)
    print('[5/9] 委托收益')
    battle_count = cl1_db.get_stats(args.instance, datetime.now().strftime('%Y-%m')).get('battle_count', 0)
    seed_ship_exp(args.instance, battle_count)
    print('[6/9] 舰船经验')
    seed_opsi_drops(args.instance)
    print('[7/9] 大世界掉落')
    seed_research(args.instance)
    print('[8/9] 科研掉落')
    seed_storage(args.instance, database)
    print('[9/9] 仓库物品')
    print('\n假数据写入完成。')
    if args.verify:
        verify(args.instance, database)


if __name__ == '__main__':
    main()
