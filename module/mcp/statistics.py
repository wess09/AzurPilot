"""把 WebUI 统计页的报表适配成 MCP 的结构化结果。

本模块只做三件事：复用统计服务生成数据、把界面字段翻译成稳定的机器可读结构、
把「空数据 / 任务运行中 / 数据库不可读」翻译成明确的状态或错误码。所有统计口径
都来自 ``module.api.statistics_service`` 与 ``module.statistics``，不在这里重算。
"""
import re
import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

from module.api.protocol import ApiError
from module.api.statistics_service import report
from module.statistics.metric_catalog import (
    CATEGORY_FILTERS, CATEGORY_INFO, CATEGORY_ORDER, CATEGORY_TABLES, DYNAMIC_METRICS,
    ERROR_INFO, FILTER_INFO, METRIC_MEANINGS, RESOURCE_FIELDS, RESOURCE_LABELS,
    RESOURCE_MEANINGS, SERIES_INFO, STATE_INFO, STATISTICS_CATEGORIES, TABLE_INFO,
    metric_meaning, resolve_resource_label, series_info, table_header,
)

#: 与 WebUI 统计页固定的八类报表（overview 另行构建；flows 已拆分至 azurpilot_get_resource_flows）。
REPORT_CATEGORIES = ('resources', 'action', 'opsi', 'commission', 'ships', 'loot', 'research', 'storage')
ALL_CATEGORIES = CATEGORY_ORDER
#: 会触发仓库扫描的任务名；扫描期间仓库报表返回上一次完整快照。
LOADING_TASKS = {'storage': {'StorageStatistics'}}

#: 1970-01-01 的日期序数，与统计服务的 wallclock_micros 保持一致。
EPOCH = datetime(1970, 1, 1)
_LOOT_TASK_PATTERN = re.compile(r'^[a-z][a-z0-9_]{0,40}$')
_RESOURCE_KEY_PATTERN = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,100}$')
_FLOWS_ONLY_FIELDS = ('start', 'end', 'resource', 'through_id', 'offset', 'limit', 'include_zero')


def format_micros(value) -> str:
    """把统计服务下发的「协调世界时字段微秒」还原成本地墙上时间文本。"""
    try:
        seconds, micro = divmod(int(value), 1_000_000)
        moment = EPOCH + timedelta(seconds=seconds)
    except (TypeError, ValueError, OverflowError):
        return ''
    text = moment.isoformat(sep=' ')
    return f'{text}.{micro:06d}' if micro else text


def downsample(points: list, limit: int) -> tuple:
    """等距抽取真实点位（不聚合），保留首尾；返回 (采样后点位, 是否截断)。"""
    if limit <= 0 or len(points) <= limit:
        return points, False
    if limit == 1:
        return points[-1:], True
    step = (len(points) - 1) / (limit - 1)
    indices = sorted({round(index * step) for index in range(limit)})
    return [points[index] for index in indices], True


def running_task(instance: str):
    """返回实例当前正在执行的统计任务名；未运行或已停止时返回 None。"""
    from module.runtime.process_manager import ProcessManager
    manager = ProcessManager._processes.get(instance)
    if manager is None or getattr(manager, 'state', None) != 1:
        return None
    return getattr(manager, 'current_task', None)


def category_label(category: str) -> str:
    return (CATEGORY_INFO.get(category) or {}).get('label', category)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_statistics_arguments(arguments: dict):
    """校验 ``azurpilot_get_statistics`` 参数：按结构化选项组隔离，无平铺互斥陷阱。"""
    category = arguments.get('category')
    if category == 'flows':
        raise ApiError(
            'INVALID_PARAMS',
            'category=flows 已拆分为独立工具 azurpilot_get_resource_flows，请改用该工具查询资源流水',
            {'field': 'category', 'allowed_categories': list(STATISTICS_CATEGORIES),
             'use_tool': 'azurpilot_get_resource_flows'},
        )
    if category not in STATISTICS_CATEGORIES:
        raise ApiError(
            'INVALID_PARAMS',
            f'不支持的统计分类：{category}',
            {'field': 'category', 'allowed_categories': list(STATISTICS_CATEGORIES)},
        )

    for field in _FLOWS_ONLY_FIELDS:
        if field in arguments and arguments[field] is not None:
            raise ApiError(
                'INVALID_PARAMS',
                f'{field} 仅适用于 azurpilot_get_resource_flows',
                {'field': field, 'use_tool': 'azurpilot_get_resource_flows'},
            )

    period = arguments.get('period')
    if period is not None and period not in ('day', 'week', 'month'):
        raise ApiError(
            'INVALID_PARAMS',
            'period 必须是 day、week 或 month',
            {'field': 'period', 'allowed': ['day', 'week', 'month']},
        )

    days = arguments.get('days')
    if days is not None and (not _is_int(days) or not (1 <= days <= 365)):
        raise ApiError(
            'INVALID_PARAMS',
            'days 必须是 1 到 365 之间的整数',
            {'field': 'days', 'rule': 'range', 'minimum': 1, 'maximum': 365},
        )

    series_options = arguments.get('series_options')
    if series_options is not None:
        if 'series_options' not in CATEGORY_FILTERS.get(category, ()):
            allowed = [name for name, filters in CATEGORY_FILTERS.items()
                       if 'series_options' in filters]
            raise ApiError('INVALID_PARAMS',
                           f'series_options 不适用于 category={category}（该分类无时间线）',
                           {'field': 'series_options', 'category': category,
                            'allowed_categories': allowed})
        if not isinstance(series_options, dict):
            raise ApiError('INVALID_PARAMS', 'series_options 必须是对象',
                           {'field': 'series_options', 'rule': 'type'})
        unknown = [key for key in series_options if key not in ('include', 'max_points')]
        if unknown:
            raise ApiError('INVALID_PARAMS', f'series_options 包含未知字段：{unknown[0]}',
                           {'field': f'series_options.{unknown[0]}', 'rule': 'additionalProperties'})
        if 'include' in series_options and series_options['include'] is not None \
                and not isinstance(series_options['include'], bool):
            raise ApiError('INVALID_PARAMS', 'series_options.include 必须是布尔值',
                           {'field': 'series_options.include', 'rule': 'type'})
        max_points = series_options.get('max_points')
        if max_points is not None and (not _is_int(max_points) or not (0 <= max_points <= 5000)):
            raise ApiError('INVALID_PARAMS', 'series_options.max_points 必须是 0 到 5000 之间的整数',
                           {'field': 'series_options.max_points', 'rule': 'range',
                            'minimum': 0, 'maximum': 5000})

    research_options = arguments.get('research_options')
    if research_options is not None:
        if category != 'research':
            raise ApiError('INVALID_PARAMS', 'research_options 仅适用于 category=research',
                           {'field': 'research_options', 'allowed_categories': ['research']})
        if not isinstance(research_options, dict):
            raise ApiError('INVALID_PARAMS', 'research_options 必须是对象',
                           {'field': 'research_options', 'rule': 'type'})
        unknown = [key for key in research_options if key not in ('series', 'scope')]
        if unknown:
            raise ApiError('INVALID_PARAMS', f'research_options 包含未知字段：{unknown[0]}',
                           {'field': f'research_options.{unknown[0]}', 'rule': 'additionalProperties'})
        series = research_options.get('series')
        if series is not None and (not _is_int(series) or not (0 <= series <= 9)):
            raise ApiError('INVALID_PARAMS', 'research_options.series 必须是 0 到 9 之间的整数',
                           {'field': 'research_options.series', 'rule': 'range',
                            'minimum': 0, 'maximum': 9})
        scope = research_options.get('scope')
        if scope is not None and scope not in ('series', 'consumable'):
            raise ApiError('INVALID_PARAMS', 'research_options.scope 必须是 series 或 consumable',
                           {'field': 'research_options.scope', 'allowed': ['series', 'consumable']})

    if category != 'research' and (
        arguments.get('series') not in (None, 0) or arguments.get('scope') not in (None, 'series')
    ):
        raise ApiError('INVALID_PARAMS', 'series 与 scope 仅适用于 category=research（请使用 research_options）',
                       {'field': 'research_options', 'allowed_categories': ['research']})

    loot_options = arguments.get('loot_options')
    if loot_options is not None:
        if category != 'loot':
            raise ApiError('INVALID_PARAMS', 'loot_options 仅适用于 category=loot',
                           {'field': 'loot_options', 'allowed_categories': ['loot']})
        if not isinstance(loot_options, dict):
            raise ApiError('INVALID_PARAMS', 'loot_options 必须是对象',
                           {'field': 'loot_options', 'rule': 'type'})
        unknown = [key for key in loot_options if key not in ('task',)]
        if unknown:
            raise ApiError('INVALID_PARAMS', f'loot_options 包含未知字段：{unknown[0]}',
                           {'field': f'loot_options.{unknown[0]}', 'rule': 'additionalProperties'})
        loot_task = loot_options.get('task')
        if loot_task is not None:
            if not isinstance(loot_task, str):
                raise ApiError('INVALID_PARAMS', 'loot_options.task 必须是字符串',
                               {'field': 'loot_options.task', 'rule': 'type'})
            if loot_task and not _LOOT_TASK_PATTERN.match(loot_task):
                raise ApiError('INVALID_PARAMS', '大世界任务标识应为小写字母开头，仅含小写字母、数字与下划线',
                               {'field': 'loot_options.task', 'rule': 'pattern', 'value': loot_task})

    if 'task' in arguments and arguments['task'] is not None:
        if category != 'loot':
            raise ApiError('INVALID_PARAMS', 'task 仅适用于 category=loot（请使用 loot_options.task）',
                           {'field': 'loot_options.task', 'allowed_categories': ['loot']})
        if arguments['task'] and not _LOOT_TASK_PATTERN.match(str(arguments['task'])):
            raise ApiError('INVALID_PARAMS', '大世界任务标识应为小写字母开头，仅含小写字母、数字与下划线',
                           {'field': 'task', 'rule': 'pattern', 'value': arguments['task']})


#: 向后兼容别名；新代码请调用 validate_statistics_arguments / validate_flows_arguments。
validate_arguments = validate_statistics_arguments


def validate_flows_arguments(arguments: dict):
    """校验 ``azurpilot_get_resource_flows`` 参数。

    与 ``module.api.resource_service.resource_flows`` 口径对齐：
    - 省略 ``start`` 与 ``days`` 时默认 ``days = 7``；
    - 允许 ``end + days``；
    - 仅在同时显式传入 ``days`` 与 ``start`` 时报错。
    """
    days = arguments.get('days')
    days_provided = 'days' in arguments and days is not None
    if days_provided and (not _is_int(days) or not (1 <= days <= 365)):
        raise ApiError(
            'INVALID_PARAMS',
            'days 必须是 1 到 365 之间的整数',
            {'field': 'days', 'rule': 'range', 'minimum': 1, 'maximum': 365},
        )

    start_raw = arguments.get('start')
    start_provided = 'start' in arguments and start_raw is not None and start_raw != ''
    if days_provided and start_provided:
        raise ApiError(
            'INVALID_PARAMS',
            'days 与 start 不能同时传入；传入 start 时请省略 days，或仅传 end + days',
            {'field': 'days/start', 'rule': 'mutually_exclusive'},
        )

    start_dt = None
    if 'start' in arguments and start_raw is not None:
        if not isinstance(start_raw, str) or not start_raw.strip():
            raise ApiError('INVALID_PARAMS', 'start 必须是非空本地时间字符串',
                           {'field': 'start', 'rule': 'format'})
        try:
            start_dt = datetime.fromisoformat(start_raw)
        except ValueError as exc:
            raise ApiError('INVALID_PARAMS', 'start 时间格式无效，应为本地 ISO 时间',
                           {'field': 'start', 'rule': 'format'}) from exc
        if start_dt.tzinfo is not None:
            raise ApiError('INVALID_PARAMS', 'start 必须为不含时区偏移的本地时间',
                           {'field': 'start', 'rule': 'local_datetime'})

    end_raw = arguments.get('end')
    end_dt = None
    if 'end' in arguments and end_raw is not None:
        if not isinstance(end_raw, str) or not end_raw.strip():
            raise ApiError('INVALID_PARAMS', 'end 必须是非空本地时间字符串',
                           {'field': 'end', 'rule': 'format'})
        try:
            end_dt = datetime.fromisoformat(end_raw)
        except ValueError as exc:
            raise ApiError('INVALID_PARAMS', 'end 时间格式无效，应为本地 ISO 时间',
                           {'field': 'end', 'rule': 'format'}) from exc
        if end_dt.tzinfo is not None:
            raise ApiError('INVALID_PARAMS', 'end 必须为不含时区偏移的本地时间',
                           {'field': 'end', 'rule': 'local_datetime'})

    if start_dt is not None and end_dt is not None:
        if start_dt >= end_dt:
            raise ApiError('INVALID_PARAMS', 'start 必须早于 end',
                           {'field': 'start/end', 'rule': 'order'})
        if end_dt - start_dt > timedelta(days=366):
            raise ApiError('INVALID_PARAMS', '时间区间不能超过 366 天',
                           {'field': 'start/end', 'rule': 'max_span_days'})

    if 'resource' in arguments and arguments['resource'] is not None:
        resource = arguments['resource']
        if not isinstance(resource, str) or (resource and not _RESOURCE_KEY_PATTERN.match(resource)):
            raise ApiError('INVALID_PARAMS', 'resource 格式不合法',
                           {'field': 'resource', 'rule': 'pattern'})

    if 'task' in arguments and arguments['task'] is not None:
        task = arguments['task']
        if not isinstance(task, str) or len(task) > 80:
            raise ApiError('INVALID_PARAMS', 'task 必须是长度不超过 80 的字符串',
                           {'field': 'task', 'rule': 'type'})

    offset = arguments.get('offset')
    if offset is not None and (not _is_int(offset) or offset < 0):
        raise ApiError('INVALID_PARAMS', 'offset 必须是非负整数',
                       {'field': 'offset', 'rule': 'minimum', 'minimum': 0})

    limit = arguments.get('limit')
    if limit is not None and (not _is_int(limit) or not (1 <= limit <= 1000)):
        raise ApiError('INVALID_PARAMS', 'limit 必须是 1 到 1000 之间的整数',
                       {'field': 'limit', 'rule': 'range', 'minimum': 1, 'maximum': 1000})

    through_id = arguments.get('through_id')
    if through_id is not None and (not _is_int(through_id) or through_id < 0):
        raise ApiError('INVALID_PARAMS', 'through_id 必须是非负整数',
                       {'field': 'through_id', 'rule': 'minimum', 'minimum': 0})

    include_zero = arguments.get('include_zero')
    if include_zero is not None and not isinstance(include_zero, bool):
        raise ApiError('INVALID_PARAMS', 'include_zero 必须是布尔值',
                       {'field': 'include_zero', 'rule': 'type'})


def normalize_window(arguments: dict, now: datetime) -> dict:
    """回显本次统计使用的窗口；报表分类用月份与周期。"""
    month = arguments.get('month')
    days = arguments.get('days')
    return {
        'month': month or now.strftime('%Y-%m'),
        'period': arguments.get('period') or 'month',
        'days': 7 if days is None else int(days),
        'start': None,
        'end': None,
    }


def normalize_metrics(category: str, metrics: list) -> list:
    result = []
    for item in metrics or []:
        key = item.get('key') or item.get('label') or 'metric'
        result.append({
            'key': str(key),
            'label': str(item.get('label') or key),
            'value': item.get('value'),
            'unit': str(item.get('unit') or ''),
            'meaning': item.get('meaning') or metric_meaning(category, str(key), str(item.get('label') or '')),
            'icon': item.get('icon'),
        })
    return result


def normalize_series(category: str, series_list: list, max_points: int) -> tuple:
    result, truncated = [], False
    for item in series_list or []:
        key = str(item.get('key') or item.get('label') or 'series')
        unit, meaning = series_info(category, key)
        raw_points = item.get('points') or []
        points, clipped = downsample(raw_points, max_points)
        truncated = truncated or clipped
        result.append({
            'key': key,
            'label': str(item.get('label') or key),
            'unit': unit,
            'meaning': meaning,
            'point_count': len(raw_points),
            'truncated': clipped,
            'points': [{
                'time': format_micros(point.get('t')),
                'value': point.get('v'),
                'source': point.get('s'),
            } for point in points],
        })
    return result, truncated


def normalize_tables(tables: list) -> list:
    result = []
    for item in tables or []:
        key = str(item.get('key') or item.get('title') or 'table')
        columns = [str(column) for column in item.get('columns') or []]
        column_keys = [str(column) for column in item.get('column_keys') or []]
        if len(column_keys) != len(columns):
            column_keys = [f'column_{index + 1}' for index in range(len(columns))]
        result.append({
            'key': key,
            'title': str(item.get('title') or key),
            'meaning': str(item.get('meaning') or (TABLE_INFO.get(key) or {}).get('meaning', '')),
            'columns': columns,
            'column_keys': column_keys,
            'rows': item.get('rows') or [],
            'note': str(item.get('note') or ''),
            'truncated': bool(item.get('truncated')),
        })
    return result


def normalize_task_options(items) -> list:
    result = []
    for item in items or []:
        if isinstance(item, str):
            result.append({'key': item, 'label': item, 'count': None})
            continue
        key = str(item.get('key') or '')
        result.append({'key': key, 'label': str(item.get('label') or key), 'count': item.get('count')})
    return result


def empty_hint(category: str) -> str:
    return {
        'overview': '实例尚未同步资源；运行调度器并完成一次资源识别后，概览卡片才会更新。',
        'resources': '所选区间没有资源快照；任务运行并采集后才有数据，可调整月份或周期再试。',
        'action': '所选月份没有行动力记录；先运行大世界任务再查询。',
        'opsi': '所选月份没有大世界运行记录；可切换月份或先运行大世界任务。',
        'commission': '所选周期没有委托结算记录；可切换为选定月份扩大范围。',
        'ships': '尚未检测舰船经验；运行舰船经验相关任务后再查询。',
        'loot': '所选区间没有大世界掉落记录；可切换汇总周期或月份扩大范围。',
        'research': '所选区间没有科研掉落记录；科研领奖时会自动统计。',
        'storage': '尚未运行仓库统计任务；完成一次完整扫描后才会更新物品数量。',
        'flows': '所选区间没有资源流水；资源管理在任务结算时记录收支，可扩大区间或先运行任务。',
    }.get(category, '所选范围没有统计数据。')


def is_empty(category: str, metrics: list, series_list: list, tables: list, resources: list) -> bool:
    """按分类判断「真的没有数据」，避免把固定指标行或固定物品清单当成有数据。"""
    by_key = {item['key']: item.get('value') for item in metrics}
    if category == 'overview':
        return not any(item.get('observed') for item in resources)
    if category == 'flows':
        return not any(item.get('value') is not None for item in resources) \
            and not any((item.get('income') or 0) + (item.get('expense') or 0)
                        + abs(item.get('adjustment') or 0) for item in resources) \
            and not any(table.get('rows') for table in tables if table['key'] == 'flows_entries')
    if category == 'resources':
        return not any(item.get('points') for item in series_list)
    if category == 'action':
        return not any(item.get('points') for item in series_list)
    if category == 'storage':
        table = next((item for item in tables if item['key'] == 'storage_items'), None)
        return not table or not any(row[3] is not None for row in table['rows'] if len(row) > 3)
    if category in ('opsi', 'commission', 'loot', 'research'):
        counter = {'opsi': 'battles', 'commission': 'commissions',
                   'loot': 'drops', 'research': 'drops'}[category]
        return not by_key.get(counter)
    if category == 'ships':
        return not any(by_key.get(key) for key in ('today_battles', 'today_exp'))
    return not metrics and not series_list and not tables


def summarize(category: str, state: str, metrics: list, series_list: list, tables: list,
              resources: list, hint: str) -> str:
    label = category_label(category)
    if state == 'empty':
        return f'{label}（{category}）：{hint or empty_hint(category)}'
    if state == 'loading':
        return f'{label}（{category}）：统计任务正在运行，当前返回已有快照。{hint or ""}'.strip()
    if category == 'overview':
        cards = [f"{item['label']}={item['value']}" for item in resources
                 if item.get('value') is not None][:8]
        return f'概览资源（overview）：' + ('，'.join(cards) if cards else '暂无已同步资源')
    parts = [f"{item['label']}={item['value']}{item['unit']}"
             for item in metrics if item.get('value') is not None][:8]
    if series_list:
        parts.append(f'{len(series_list)} 条时间线')
    if tables:
        parts.append('表格：' + '、'.join(item['title'] for item in tables[:3]))
    detail = '，'.join(parts) if parts else '无可展示指标'
    return f'{label}（{category}）：{detail}'


def build_report(configs, runtime, arguments: dict) -> tuple:
    """生成报表类统计的结构化结果，返回 (payload, 摘要)。"""
    instance = arguments['instance']
    category = arguments['category']
    configs.path(instance)
    now = datetime.now()
    month = arguments.get('month')
    period = arguments.get('period') or 'month'
    days_arg = arguments.get('days')
    days = 7 if days_arg is None else int(days_arg)
    series_options = arguments.get('series_options') or {}
    include_series = series_options.get('include')
    if include_series is None:
        include_series = arguments.get('include_series', True)
    max_points = series_options.get('max_points')
    if max_points is None:
        max_points = arguments.get('max_points', 500)
    research_options = arguments.get('research_options') or {}
    research_series = research_options.get('series')
    if research_series is None:
        research_series = arguments.get('series', 0)
    research_scope = research_options.get('scope') or arguments.get('scope') or 'series'
    loot_options = arguments.get('loot_options') or {}
    loot_task = loot_options.get('task') if 'task' in loot_options else arguments.get('task')

    try:
        raw = report(configs, instance, category, month, days, period,
                     research_series=research_series,
                     research_scope=research_scope,
                     loot_task=loot_task,
                     include_series=include_series)
    except ApiError:
        raise
    except PermissionError as exc:
        raise ApiError('PERMISSION_DENIED', f'无权读取统计库：{exc.strerror or exc}',
                       {'filename': exc.filename}) from exc
    except sqlite3.OperationalError as exc:
        if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
            raise ApiError('STATISTICS_LOADING', '统计库正在写入或初始化，请稍后重试',
                           {'reason': str(exc)}) from exc
        raise ApiError('STATISTICS_UNAVAILABLE', f'统计库不可用：{exc}') from exc
    except OSError as exc:
        raise ApiError('STATISTICS_UNAVAILABLE', f'读取统计库失败：{exc}') from exc

    metrics = normalize_metrics(category, raw.get('metrics'))
    series_list, series_truncated = normalize_series(category, raw.get('series'), max_points) \
        if include_series else ([], False)
    tables = normalize_tables(raw.get('tables'))
    notes = [str(note) for note in raw.get('notes') or []]
    task_options = normalize_task_options(raw.get('taskOptions'))

    state = 'empty' if is_empty(category, metrics, series_list, tables, []) else 'ready'
    active = running_task(instance)
    loading_task = next((name for name in LOADING_TASKS.get(category, set()) if name == active), None)
    hint = None
    if loading_task:
        state = 'loading'
        hint = f'{loading_task} 正在运行；当前展示上一次完整快照，任务结束后重试可获取最新数量。'
    elif state == 'empty':
        hint = empty_hint(category)

    payload = {
        'status': 'success',
        'instance': instance,
        'category': category,
        'category_label': category_label(category),
        'generated_at': now.astimezone().isoformat(timespec='seconds'),
        'window': normalize_window(arguments, now),
        'state': state,
        'metrics': metrics,
        'series': series_list,
        'tables': tables,
        'resources': [],
        'notes': notes,
        'hint': hint,
        'task_options': task_options,
        'page': {'offset': None, 'limit': None, 'total': None, 'has_more': False},
        'truncated': series_truncated,
        'data_source': 'statistics_service.report',
    }
    return payload, summarize(category, state, metrics, series_list, tables, [], hint)


def overview_meaning(key: str) -> str:
    return RESOURCE_MEANINGS.get(key, '概览页资源卡片的当前值、上限、总量与最近同步时间。')


def build_overview(runtime, arguments: dict) -> tuple:
    """生成概览页资源卡片的结构化结果。"""
    instance = arguments['instance']
    overview = runtime.overview(instance)
    translations = getattr(getattr(runtime, 'configs', None), 'translations', None)
    resources = []
    for item in overview.get('resources') or []:
        record = item.get('record')
        record = str(record) if record else None
        observed = bool(record) and record > '2020-01-01' and item.get('value') is not None
        key = str(item.get('name') or '')
        label = resolve_resource_label(key, item.get('label') or '', translations)
        resources.append({
            'key': key,
            'label': label,
            'value': item.get('value'),
            'limit': item.get('limit'),
            'total': item.get('total'),
            'record': record,
            'observed': observed,
            'group': None,
            'income': None,
            'expense': None,
            'adjustment': None,
            'records': None,
            'observed_at': None,
            'meaning': overview_meaning(key),
        })
    state = 'ready' if any(item['observed'] for item in resources) else 'empty'
    hint = None if state == 'ready' else empty_hint('overview')
    now = datetime.now()
    payload = {
        'status': 'success',
        'instance': instance,
        'category': 'overview',
        'category_label': category_label('overview'),
        'generated_at': now.astimezone().isoformat(timespec='seconds'),
        'window': {'month': now.strftime('%Y-%m'), 'period': 'month', 'days': 0,
                   'start': None, 'end': None},
        'state': state,
        'metrics': [],
        'series': [],
        'tables': [],
        'resources': resources,
        'notes': ['资源卡片与 WebUI 概览页同源：Dashboard 配置中的当前值、上限与总量，'
                  '加上本月大世界海里数与行动力资产。'],
        'hint': hint,
        'task_options': [],
        'page': {'offset': None, 'limit': None, 'total': None, 'has_more': False},
        'truncated': False,
        'data_source': 'runtime.overview',
    }
    return payload, summarize('overview', state, [], [], [], resources, hint)


def _is_active_flow_resource(entry: dict) -> bool:
    if entry.get('observed') or entry.get('value') is not None:
        return True
    return bool(
        (entry.get('income') or 0) != 0
        or (entry.get('expense') or 0) != 0
        or (entry.get('adjustment') or 0) != 0
        or (entry.get('records') or 0) > 0
    )


def build_flows(configs, arguments: dict) -> tuple:
    """生成资源管理页的库存与区间收支（``azurpilot_get_resource_flows``）。"""
    from module.api.resource_service import resource_flows

    validate_flows_arguments(arguments)
    instance = arguments['instance']
    start_arg = arguments.get('start')
    days_arg = arguments.get('days')
    effective_days = 7 if (not start_arg and days_arg is None) else (int(days_arg) if days_arg is not None else 7)
    resource_arg = arguments.get('resource') or None
    include_zero = bool(arguments.get('include_zero', False))
    translations = getattr(configs, 'translations', None)

    params = SimpleNamespace(
        instance=instance,
        days=effective_days,
        start=start_arg or None,
        end=arguments.get('end') or None,
        resource=resource_arg,
        task=arguments.get('task') or None,
        offset=arguments.get('offset', 0),
        limit=arguments.get('limit', 100),
        through_id=arguments.get('through_id'),
    )
    try:
        raw = resource_flows(configs, params)
    except ApiError:
        raise
    except PermissionError as exc:
        raise ApiError('PERMISSION_DENIED', f'无权读取资源流水库：{exc.strerror or exc}',
                       {'filename': exc.filename}) from exc
    except sqlite3.OperationalError as exc:
        if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
            raise ApiError('STATISTICS_LOADING', '资源流水库正在写入，请稍后重试',
                           {'reason': str(exc)}) from exc
        raise ApiError('STATISTICS_UNAVAILABLE', f'资源流水库不可用：{exc}') from exc
    except OSError as exc:
        raise ApiError('STATISTICS_UNAVAILABLE', f'读取资源流水库失败：{exc}') from exc

    all_resources = [{
        'key': str(item.get('key') or ''),
        'label': resolve_resource_label(str(item.get('key') or ''), item.get('label') or '', translations),
        'value': item.get('current'),
        'limit': None,
        'total': None,
        'record': item.get('observedAt'),
        'observed': item.get('current') is not None and bool(item.get('observedAt')),
        'group': item.get('group'),
        'income': item.get('income'),
        'expense': item.get('expense'),
        'adjustment': item.get('adjustment'),
        'records': item.get('count'),
        'observed_at': item.get('observedAt'),
        'meaning': RESOURCE_MEANINGS.get(str(item.get('key') or ''),
                                         '库存、区间收入、支出与调整的汇总。'),
    } for item in raw.get('resources') or []]

    total_tracked = len(all_resources)
    active_count = sum(1 for item in all_resources if _is_active_flow_resource(item))
    if resource_arg:
        resources = [item for item in all_resources if item['key'] == resource_arg]
        filtered_zero_count = 0
    elif include_zero:
        resources = all_resources
        filtered_zero_count = 0
    else:
        resources = [item for item in all_resources if _is_active_flow_resource(item)]
        filtered_zero_count = total_tracked - len(resources)

    resource_summary = {
        'total_tracked': total_tracked,
        'active_count': active_count,
        'filtered_zero_count': filtered_zero_count,
    }

    def table(key, title, rows):
        header = table_header(key)
        return {
            'key': key,
            'title': title,
            'meaning': (TABLE_INFO.get(key) or {}).get('meaning', ''),
            'columns': header['labels'],
            'column_keys': header['keys'],
            'rows': rows,
            'note': '',
            'truncated': False,
        }

    tables = [
        table('flows_detail', '资源流向汇总', [[
            item.get('resource'), item.get('task'), item.get('operation'), item.get('evidence'),
            item.get('income'), item.get('expense'), item.get('count'),
        ] for item in raw.get('flows') or []]),
        table('flows_entries', '资源流水明细', [[
            item.get('ts'), item.get('resource'), item.get('amount'), item.get('task'),
            item.get('operation'), item.get('evidence'), item.get('run_id'),
        ] for item in raw.get('entries') or []]),
    ]
    total = int(raw.get('total') or 0)
    page = {
        'offset': int(raw.get('offset') or 0),
        'limit': int(raw.get('limit') or 0),
        'total': total,
        'has_more': int(raw.get('offset') or 0) + len(raw.get('entries') or []) < total,
    }
    state = 'empty' if is_empty('flows', [], [], tables, resources) else 'ready'
    hint = None if state == 'ready' else empty_hint('flows')
    now = datetime.now()
    if days_arg is not None:
        window_days = int(days_arg)
    elif start_arg and raw.get('start') and raw.get('end'):
        try:
            window_days = max(0, (datetime.fromisoformat(raw['end']) - datetime.fromisoformat(raw['start'])).days)
        except ValueError:
            window_days = 0
    else:
        window_days = 7

    payload = {
        'status': 'success',
        'instance': instance,
        'generated_at': now.astimezone().isoformat(timespec='seconds'),
        'window': {
            'days': window_days,
            'start': raw.get('start'),
            'end': raw.get('end'),
        },
        'state': state,
        'resources': resources,
        'resource_summary': resource_summary,
        'tables': tables,
        'notes': ['资源流向来自任务结算时写入的流水；手工调整单独计入 adjustment，不计入收入或支出。'],
        'hint': hint,
        'task_options': normalize_task_options(raw.get('tasks')),
        'page': page,
        'truncated': bool(page['has_more']),
        'data_source': 'resource_service.resource_flows',
    }
    if state == 'ready':
        income = sum(item.get('income') or 0 for item in resources)
        expense = sum(item.get('expense') or 0 for item in resources)
        filtered_note = f'（已过滤 {filtered_zero_count} 项零活动资源）' if filtered_zero_count else ''
        summary = (f"资源流向：{len(resources)}/{total_tracked} 项资源{filtered_note}，"
                   f"{page['total']} 条流水；区间总收入 {income}、总支出 {expense}"
                   f"{'（仅显示当前页）' if page['has_more'] else ''}")
    else:
        summary = summarize('flows', state, [], [], tables, resources, hint)
    return payload, summary


def catalog_payload(category: str = None) -> dict:
    """返回统计分类、指标键、字段说明与错误码的目录。"""
    categories = [item for item in CATEGORY_ORDER if not category or item == category]
    items = []
    for name in categories:
        info = CATEGORY_INFO[name]
        metrics = [{'key': key, 'meaning': meaning}
                   for (owner, key), meaning in METRIC_MEANINGS.items() if owner == name]
        series_list = [{'key': key, 'unit': unit, 'meaning': meaning}
                       for key, (unit, meaning) in (SERIES_INFO.get(name) or {}).items()]
        tables = [{
            'key': key,
            'title': TABLE_INFO[key]['title'],
            'meaning': TABLE_INFO[key]['meaning'],
            'columns': [{'key': column[0], 'label': column[1], 'meaning': column[2]}
                        for column in TABLE_INFO[key]['columns']],
        } for key in CATEGORY_TABLES.get(name, ())]
        items.append({
            'category': name,
            'label': info['label'],
            'tool': info['tool'],
            'description': info['description'],
            'filters': [{'name': field, **FILTER_INFO[field]} for field in CATEGORY_FILTERS[name]],
            'metrics': metrics,
            'dynamic_metrics': DYNAMIC_METRICS.get(name, []),
            'series': series_list,
            'tables': tables,
        })
    return {
        'status': 'success',
        'catalog_version': 2,
        'categories': items,
        'resource_fields': RESOURCE_FIELDS,
        'states': [{'state': key, 'meaning': value} for key, value in STATE_INFO.items()],
        'error_codes': [{'code': code, 'meaning': meaning, 'retryable': retryable}
                        for code, (meaning, retryable) in ERROR_INFO.items()],
        'auth': {
            'scheme': 'Bearer / X-API-Key / ?key=',
            'note': '凭据复用 WebUI 密码；缺失或无效时 SSE 端点在工具执行前返回 HTTP 401。',
        },
    }


def catalog_summary(payload: dict) -> str:
    names = [f"{item['category']}({item['label']}→{item['tool']})" for item in payload['categories']]
    return (f"统计目录 v{payload['catalog_version']}：{len(names)} 个分类——"
            + '、'.join(names)
            + '。flows 请使用 azurpilot_get_resource_flows，其余分类使用 azurpilot_get_statistics；'
            '指标键、时间线、表格列与筛选参数见结构化内容。')
