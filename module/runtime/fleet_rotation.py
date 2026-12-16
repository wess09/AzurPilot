"""智能换船的规则、轮换进度及普通战役心情映射，不操作设备。"""

from copy import deepcopy
import json
import re

from module.campaign.stage_name import normalize_event_stage, normalize_post_loop_stage
from module.combat.emotion_state import EmotionRecoveryState


SUPPORTED_TASKS = {'Main', 'Main2', 'Main3', 'Main4', 'Main5', 'Event', 'Event2',
                   'EventA', 'EventB', 'EventC', 'EventD'}
ROTATION_PATH = 'FleetInfo.FleetRotation'
ACTIVE_ROLES = {'fleet1_all_fleet2_standby': (1,), 'fleet1_standby_fleet2_all': (2,),
                'fleet1_mob_fleet2_boss': (1, 2), 'fleet1_boss_fleet2_mob': (1, 2)}


def parse_rules(value):
    """校验六队的舰位、候补舰队与指定替补队列；空映射即全部不变。"""
    if isinstance(value, str):
        if len(value) > 20000:
            raise ValueError('智能换船规则不能超过20000字，请减少替补队列')
        try:
            value = json.loads(value)
        except (ValueError, TypeError) as exc:
            raise ValueError('智能换船规则必须为JSON对象') from exc
    if not isinstance(value, dict):
        raise ValueError('智能换船规则必须为对象')
    rules = {}
    for key, entry in value.items():
        if key not in tuple(str(number) for number in range(1, 7)) or not isinstance(entry, dict):
            raise ValueError('智能换船仅支持第一至第六水面舰队')
        if set(entry) - {'slots', 'sources', 'favourite', 'candidates'}:
            raise ValueError('智能换船规则含未知字段')
        fields = {}
        for field in ('slots', 'sources'):
            items = entry.get(field, [])
            if (not isinstance(items, list) or any(type(item) is not int or not 1 <= item <= 6 for item in items)
                    or len(items) != len(set(items))):
                raise ValueError('舰位和候补舰队必须为1至6的不重复整数列表')
            fields[field] = sorted(items)
        if int(key) in fields['sources']:
            raise ValueError('候补舰队不能包含目标舰队自身')
        if 'favourite' in entry:
            if type(entry['favourite']) is not bool:
                raise ValueError('常用候补必须为布尔开关')
            fields['favourite'] = entry['favourite']
        if 'candidates' in entry:
            queues = entry['candidates']
            if not isinstance(queues, dict) or any(slot not in tuple(str(n) for n in range(1, 7)) for slot in queues):
                raise ValueError('指定替补必须按1至6舰位配置')
            fields['candidates'] = {}
            for slot, queue in queues.items():
                if not isinstance(queue, list) or len(queue) > 100:
                    raise ValueError('每个舰位的指定替补必须为最多100艘的列表')
                selected, seen = [], set()
                for item in queue:
                    if isinstance(item, str):
                        name, candidate = item, item
                    elif isinstance(item, dict) and not set(item) - {'id', 'name'}:
                        name, candidate = item.get('name'), dict(item)
                        if 'id' in item and (type(item['id']) is not int or item['id'] <= 0):
                            raise ValueError('替补舰船台账ID必须为正整数')
                    else:
                        raise ValueError('指定替补仅接受舰名或台账id和name')
                    if not isinstance(name, str) or not name.strip() or len(name) > 64 or name != name.strip():
                        raise ValueError('替补舰名必须为1至64字且无首尾空白')
                    if name not in seen:
                        selected.append(candidate)
                        seen.add(name)
                fields['candidates'][slot] = selected
        rules[key] = fields
    return rules



def has_candidates(rule):
    """未启用的舰位队列不激活调度。"""
    return any(rule.get('candidates', {}).get(str(slot)) for slot in rule.get('slots', []))


def validate_fixed_candidates(rules, result):
    """保存规则时排除仍固定在水面编队或潜艇队中的舰船。"""
    if not isinstance(result, dict):
        return
    fixed = set()
    for category, teams in result.items():
        if not isinstance(teams, dict):
            continue
        for fleet, entries in teams.items():
            moving = rules.get(str(fleet), {}).get('slots', []) if category in ('main', 'vanguard') else []
            for ship in entries:
                if isinstance(ship, dict) and ship.get('occupied', True) and ship.get('slot') not in moving:
                    fixed.add(ship.get('name'))
    for rule in rules.values():
        for slot in rule.get('slots', []):
            queue = rule.get('candidates', {}).get(str(slot), [])
            if any((item if isinstance(item, str) else item['name']) in fixed for item in queue):
                raise ValueError('指定替补不能包含固定舰位中的舰船')


def hard_event_stage(name):
    """活动 C/D、HT/TH 与 EX 不使用港区普通编队。"""
    return bool(re.match(r'^(?:[cd]\d|(?:ht|th)\d|ex(?:_ex)?$)', str(name).strip().lower()))


def _event_stage_without_rotation(name, folder):
    name = str(name).strip().lower()
    normalized = normalize_post_loop_stage(normalize_event_stage(name, folder), folder)
    # 裸 SP 是特别关；SP1 等普通活动关不在此列。
    return any(stage in ('sp', 'ex_sp', 'extra') or hard_event_stage(stage) for stage in (name, normalized))


def supported(task, mode, folder, stage=''):
    return (task in SUPPORTED_TASKS and mode == 'normal'
            and (folder == 'campaign_main'
                 or (str(folder).startswith('event_') and not _event_stage_without_rotation(stage, folder))))


def rotation_allowed(campaign, mode, folder, stage):
    """只操作允许脚本选择、且会实际出击的港区舰队。"""
    config = campaign.config
    if (config.Emotion_Mode == 'ignore' or config.Fleet_SkipPreparation
            or config.Campaign_Mode != 'normal' or campaign.map_is_hard_mode
            or not supported(config.task.command, mode, folder, stage)):
        return False
    roles = ACTIVE_ROLES.get(config.Fleet_FleetOrder, ())
    if not roles or set(active_fleets(config)) != set(roles):
        return False
    # 活动入口的章节分类与地图导航一致；裸 SP 与普通 SP1/SP2 不同。
    chapter, _ = campaign._campaign_separate_name(stage)
    return chapter not in ('ex_sp', 'ex_ex') and not campaign._campaign_name_is_hard(stage)


def active_fleets(config):
    """将战斗角色1/2映射到港区实际舰队号，待命角色不触发换船。"""
    return {role: getattr(config, f'Fleet_Fleet{role}')
            for role in ACTIVE_ROLES.get(config.Fleet_FleetOrder, ())
            if type(getattr(config, f'Fleet_Fleet{role}')) is int and 1 <= getattr(config, f'Fleet_Fleet{role}') <= 6}


def rank_sources(rule, readings, needed=0, *, selected_only=False):
    """候补按整队或勾选舰位的最低实测心情降序，同值按编号升序。"""
    available = []
    for source in rule['sources']:
        ships = readings.get(source, {})
        minimum = minimum_morale({slot: ships.get(slot) for slot in rule['slots']} if selected_only else ships)
        if minimum is not None and minimum >= needed and all(slot in ships for slot in rule['slots']):
            available.append((source, minimum))
    return [source for source, _ in sorted(available, key=lambda item: (-item[1], item[0]))]


def recorded_morale(result, fleet):
    """读取舰船信息中的实际舰位；旧版无舰位数据不能按数组顺序猜位置。"""
    readings = {}
    if not isinstance(result, dict):
        return readings
    for category in ('main', 'vanguard'):
        for ship in result.get(category, {}).get(str(fleet), []):
            slot = ship.get('slot')
            if type(slot) is int and ship.get('occupied', True):
                if slot in readings:
                    return {}
                readings[slot] = ship.get('emotion')
    return readings


def begin_round(rule, previous, ranked_sources=None):
    """实测优先级决定本轮来源；未完成的一轮保持来源和已完成舰位。"""
    previous = deepcopy(previous) if isinstance(previous, dict) else {}
    if previous.get('pending'):
        raise ValueError('上次换船结果未确认，请核对游戏编队后清空轮换记录')
    if previous.get('source') is not None:
        if previous.get('policy') != 'same_slot_morale_v1':
            raise ValueError('旧版轮换记录不能按新舰位策略续接，请核对编队后清空记录')
        if previous.get('rule') != rule:
            raise ValueError('未完成轮换期间规则发生变化，请先核对编队并清空轮换记录')
        return previous
    sources = rule['sources'] if ranked_sources is None else ranked_sources
    if not rule['slots'] or not sources:
        return None
    last = previous.get('last_source')
    return dict(last_source=last, source=sources[0], done=[], pending=None, rule=deepcopy(rule),
                policy='same_slot_morale_v1')


def minimum_morale(ships):
    """仅对实际占用舰位取最低心情；未知读数不能冒充实测值。"""
    values = list(ships.values())
    if not values or any(type(value) is not int or not 0 <= value <= 150 for value in values):
        return None
    return min(values)


def calibration_changes(data, readings, stamp):
    """将实际舰队最低心情联动到普通主线/活动任务，重建数值、时间与相位。"""
    changes = {}
    for task, values in data.items():
        campaign = values.get('Campaign', {})
        fields = values.get('Emotion', {})
        if (task not in SUPPORTED_TASKS or campaign.get('Mode') != 'normal' or fields.get('Mode') == 'ignore'
                or values.get('Fleet', {}).get('SkipPreparation') is True):
            continue
        if task.startswith('Event') and _event_stage_without_rotation(
                campaign.get('Name', ''), campaign.get('Event')):
            continue
        for role in (1, 2):
            actual = values.get('Fleet', {}).get(f'Fleet{role}')
            if type(actual) is not int or actual not in readings:
                continue
            prefix = f'Fleet{role}'
            base = f'{task}.Emotion.{prefix}'
            value = minimum_morale(readings[actual])
            # 互换改变了实体，即使本次读数未知也不能沿用旧船的恢复相位。
            changes[base + 'RecoveryState'] = None
            if value is None:
                continue
            try:
                state = EmotionRecoveryState.calibrate(value, stamp, fields[prefix + 'Recover'],
                                                       fields[prefix + 'Oath'], fields[prefix + 'Onsen'])
            except (ValueError, KeyError):
                continue
            changes.update({base + 'Value': value, base + 'Record': stamp,
                            base + 'RecoveryState': state.export()})
            changes[f'{task}.Emotion.RecoveryWait'] = None
    # 公海只在所有关联任务明确使用同一个实际舰队时同步；否则使旧相位失效。
    public = data.get('General', {}).get('PublicEmotion', {})
    if public.get('Enable'):
        tasks = [task.strip() for task in str(public.get('Tasks', '')).split(',') if task.strip()]
        actuals = set()
        for task in tasks:
            values = data.get(task, {})
            roles = ACTIVE_ROLES.get(values.get('Fleet', {}).get('FleetOrder'), ())
            campaign = values.get('Campaign', {})
            if (values.get('Emotion', {}).get('Mode') == 'ignore'
                    or values.get('Fleet', {}).get('SkipPreparation') is True):
                continue
            if (task not in SUPPORTED_TASKS or campaign.get('Mode') != 'normal' or len(roles) != 1
                    or (task.startswith('Event') and _event_stage_without_rotation(
                        campaign.get('Name', ''), campaign.get('Event')))):
                actuals.add(None)
            else:
                actuals.add(values['Fleet'].get(f'Fleet{roles[0]}'))
        if actuals.intersection(readings):
            base = 'General.PublicEmotion.Fleet'
            changes[base + 'RecoveryState'] = None
            if len(actuals) == 1:
                value = minimum_morale(readings[next(iter(actuals))])
                if value is not None:
                    state = EmotionRecoveryState.calibrate(value, stamp, public['FleetRecover'],
                                                           public['FleetOath'], public['FleetOnsen'])
                    changes.update({base + 'Value': value, base + 'Record': stamp,
                                    base + 'RecoveryState': state.export()})
    return changes
