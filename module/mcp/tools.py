"""将统一 MCP 工具契约适配到配置、运行、设备与更新服务。"""
import base64
import copy
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jsonschema
from mcp.types import CallToolResult, ImageContent, TextContent

from module.api.config_service import ConfigService
from module.api.protocol import ApiError, ConfigChange
from module.api.runtime_service import RuntimeService
from module.api.update_service import update_service
from module.config.time_source import now as current_time
from module.mcp.device_contract import CONTROL_OPERATIONS, DeviceOperationError, load_frame, validate_shell
from module.mcp.execution import BoundedCalls, DEVICE_TIMEOUTS, DeviceCleanupError, cleanup_device, run_device
from module.mcp.registry import resolve, tool_definitions
from module.runtime.setting import State
from module.statistics.metric_catalog import resolve_resource_label


RETRYABLE_ERRORS = {'TOOL_BUSY', 'TOOL_TIMEOUT', 'DEVICE_TIMEOUT', 'UPDATE_BUSY',
                    'STATISTICS_LOADING'}
UNCERTAIN_ERRORS = {'TOOL_TIMEOUT', 'DEVICE_TIMEOUT'}
READ_ONLY_FIELDS = {'storage', 'stored', 'state', 'lock'}
READ_ONLY_DISPLAY = {'hide', 'disabled', 'readonly'}
LEASE_TTL_SECONDS = 1800
DEDUPLICATED_NOTE = '请求去重：复用同一 request_id 的既有操作，未重复执行'
LOG_LEVEL_ORDER = {'DEBUG': 10, 'INFO': 20, 'WARNING': 30, 'ERROR': 40, 'CRITICAL': 50}
LOG_LINE_PATTERN = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?) \| (DEBUG|INFO|WARNING|ERROR|CRITICAL) \| (.*)$'
)
_SEARCH_STOPWORDS_PATTERN = re.compile(
    r'(怎么样|在哪里|怎么|怎样|如何|在哪|哪里|什么|哪些|相关|一下|看看|'
    r'设置|配置|修改|更改|查看|开启|关闭|打开|禁用|启用|请问|帮我|我想|'
    r'的|任务|参数|选项|[？?，,。.!！、/]+)'
)
_SEARCH_EXTRA_TERMS = (
    '大世界商店', '隐秘海域', '塞壬要塞', '每月开荒', '深渊坐标', '档案坐标',
    '紧急委托', '三油低耗', '智能调度', '反和谐', '指挥喵', '大舰队',
    '大世界', '后宅', '心情', '委托', '科研', '研发', '演习', '活动',
    '主线', '出击', '捞船', '建造', '魔方', '仓库', '库存', '模拟器',
    '重启', '买菜', '清油', '倒油', '低耗', '侵蚀', '隐秘', '短猫',
    '练级', '开荒', '潜艇', '信标', '塞壬', '深渊', '要塞', '月度',
    '每日', '日常', '日课', '每周', '珍珠', '岛屿', '赤石', '舰队',
    '商店', '补给', '宿舍',
)

# 口语说法到配置文案的映射，避免 AI 用「日常」「清油」「买菜」这类常用词时搜不到配置。
TASK_SEARCH_ALIASES = {
    '日常': ('每日', 'daily'),
    '日课': ('每日', 'daily'),
    '每日': ('日常', 'daily'),
    '清日常': ('每日', 'daily'),
    'daily': ('每日', '日常'),
    '委托': ('commission', '后勤'),
    '后勤': ('委托', 'commission'),
    'commission': ('委托',),
    '科研': ('research', '研发'),
    '研发': ('科研', 'research'),
    'research': ('科研', '研发'),
    '大世界': ('opsi', '海域'),
    '海域': ('opsi', '大世界'),
    'opsi': ('大世界',),
    '买菜': ('opsishop', '大世界商店', 'shop'),
    '大世界商店': ('opsishop', '买菜'),
    '活动': ('event',),
    'event': ('活动',),
    '主线': ('main', '战役', '出击'),
    '战役': ('main', '主线'),
    '捞船': ('main', 'campaign', '主线', '活动'),
    'main': ('主线',),
    '演习': ('exercise',),
    '竞技': ('exercise', '演习'),
    'exercise': ('演习',),
    '后宅': ('dorm', '宿舍'),
    '宿舍': ('dorm', '后宅'),
    'dorm': ('后宅',),
    '大舰队': ('guild',),
    '舰队': ('guild', 'fleet', '大舰队'),
    'guild': ('大舰队',),
    '指挥喵': ('meowfficer', '猫'),
    '猫': ('meowfficer', '指挥喵'),
    '商店': ('shop', '补给'),
    '补给': ('shop', '商店'),
    '清油': ('oil', '低耗', '三油', 'oilcontrol'),
    '倒油': ('低耗', '三油', 'oil', 'gemsfarming'),
    '低耗': ('倒油', '三油', 'threeoillowcost'),
    '心情': ('emotion',),
    'emotion': ('心情',),
    '模拟器': ('emulator',),
    'emulator': ('模拟器',),
    '重启': ('restart',),
    'restart': ('重启',),
    '仓库': ('storage', '库存'),
    '库存': ('storage', '仓库'),
    'storage': ('仓库', '库存'),
    '赤石': ('island', '岛屿'),
    '岛屿': ('island', '赤石'),
    'island': ('岛屿', '赤石'),
    '魔方': ('build', 'gacha', '建造'),
    '建造': ('build', 'gacha', '魔方'),
    'build': ('建造', '魔方'),
    '侵蚀': ('hazard', 'opsi'),
    '隐秘': ('obscure', 'opsiobscure'),
    '短猫': ('meowfficerfarming', '耄耋'),
}


def brief(items, limit=12, sep=', '):
    """把后续调用必需的标识符列进文本摘要，兼容只展示文本的 MCP 客户端。"""
    items = list(items)
    shown = sep.join(items[:limit])
    if len(items) > limit:
        shown += f' …共 {len(items)} 项'
    return shown


def describe(value, limit=40):
    """把配置值压成单行文本，便于在摘要里展示修改前后对比。"""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = text.replace('\n', ' ')
    return text if len(text) <= limit else f'{text[:limit - 1]}…'


def _jpeg_dimensions(b64_data: str) -> tuple[int | None, int | None]:
    """仅用标准库解析 JPEG SOF 帧尺寸；非 JPEG 数据安全返回 (None, None)。"""
    try:
        raw = base64.b64decode(b64_data, validate=False)
    except Exception:
        return None, None
    if len(raw) < 4 or raw[:2] != b'\xff\xd8':
        return None, None
    idx = 2
    while idx + 4 <= len(raw):
        if raw[idx] != 0xFF:
            idx += 1
            continue
        while idx < len(raw) and raw[idx] == 0xFF:
            idx += 1
        if idx >= len(raw):
            break
        marker = raw[idx]
        idx += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if idx + 2 > len(raw):
            break
        seg_len = int.from_bytes(raw[idx:idx + 2], 'big')
        if seg_len < 2 or idx + seg_len > len(raw):
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if idx + 7 <= len(raw):
                height = int.from_bytes(raw[idx + 3:idx + 5], 'big')
                width = int.from_bytes(raw[idx + 5:idx + 7], 'big')
                return width, height
            break
        idx += seg_len
    return None, None


@dataclass
class ToolResult:
    payload: dict
    summary: str
    images: list[ImageContent] = field(default_factory=list)

    def content(self):
        return [TextContent(type='text', text=self.summary), *self.images]


@dataclass
class Operation:
    id: str
    tool: str
    instance: str | None
    request_key: tuple | None
    fingerprint: str
    status: str = 'pending'
    result: ToolResult | None = None
    error: dict | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: str | None = None

    def view(self):
        return {
            'operation_id': self.id,
            'tool': self.tool,
            'instance': self.instance,
            'status': self.status,
            'created_at': self.created_at,
            'completed_at': self.completed_at,
            'result': copy.deepcopy(self.result.payload) if self.result else None,
            'error': copy.deepcopy(self.error),
        }


@dataclass
class DeviceLease:
    """设备独占租约：调度器停止后，输入类工具凭此接管设备。"""
    id: str
    instance: str
    created_at: str
    expires_at: float
    ttl_seconds: int

    def view(self):
        return {
            'lease_id': self.id,
            'instance': self.instance,
            'created_at': self.created_at,
            'expires_at': datetime.fromtimestamp(self.expires_at, timezone.utc).isoformat(),
            'ttl_seconds': self.ttl_seconds,
        }


class OperationStore:
    """进程内操作台账；request_id 与参数指纹共同防止重试重复执行。"""

    def __init__(self, limit=256):
        self.limit = limit
        self.lock = threading.Lock()
        self.items = {}
        self.requests = {}

    def begin(self, spec, arguments):
        request_id = arguments.get('request_id')
        fingerprint = json.dumps(arguments, ensure_ascii=False, sort_keys=True, default=str)
        instance = arguments.get('instance')
        request_key = (spec.name, instance, request_id) if request_id else None
        with self.lock:
            if request_key in self.requests:
                operation = self.items[self.requests[request_key]]
                if operation.fingerprint != fingerprint:
                    raise ApiError('REQUEST_ID_CONFLICT', 'request_id 已用于不同参数，请使用新的 request_id')
                return operation, True
            operation = Operation(uuid.uuid4().hex, spec.name, instance, request_key, fingerprint)
            self.items[operation.id] = operation
            if request_key is not None:
                self.requests[request_key] = operation.id
            while len(self.items) > self.limit:
                oldest = next(iter(self.items))
                removed = self.items.pop(oldest)
                if removed.request_key is not None:
                    self.requests.pop(removed.request_key, None)
            return operation, False

    def succeed(self, operation, result):
        with self.lock:
            operation.status = 'success'
            operation.result = copy.deepcopy(result)
            operation.completed_at = datetime.now(timezone.utc).isoformat()

    def fail(self, operation, error):
        # 超时只表示调用方等待结束，真实工作可能仍在运行，保留 pending。
        if error['error']['code'] in UNCERTAIN_ERRORS:
            return
        with self.lock:
            operation.status = 'failed'
            operation.error = copy.deepcopy(error['error'])
            operation.completed_at = datetime.now(timezone.utc).isoformat()

    def get(self, operation_id):
        with self.lock:
            operation = self.items.get(operation_id)
            if operation is None:
                raise ApiError('NOT_FOUND', '操作不存在或已从内存台账淘汰')
            return copy.deepcopy(operation)


class Tools:
    """MCP 工具集适配器，统一校验、分发、操作去重和错误响应。"""

    def __init__(self, configs=None, runtime=None, *, allow_legacy=False):
        self.configs = configs
        self.runtime = runtime
        self.allow_legacy = allow_legacy
        self.calls = BoundedCalls()
        self.devices = BoundedCalls(limit=2)
        self.operations = OperationStore()
        self.initialize_lock = threading.Lock()
        self.lease_lock = threading.Lock()
        self.leases = {}
        self.failed_devices = []

    def definitions(self):
        return tool_definitions(self.allow_legacy)

    def initialize(self):
        """在工作线程中按需惰性初始化配置服务和运行时服务。"""
        with self.initialize_lock:
            if self.configs is None:
                self.configs = ConfigService()
            if self.runtime is None:
                self.runtime = RuntimeService(self.configs)

    @staticmethod
    def error_payload(code, message, *, retryable=False, outcome_certain=True,
                      next_step=None, details=None, operation_id=None):
        error = {
            'code': code,
            'message': message,
            'retryable': retryable,
            'outcome_certain': outcome_certain,
        }
        if details is not None:
            error['details'] = details
        payload = {'status': 'failed', 'error': error}
        if operation_id:
            payload['operation_id'] = operation_id
        if next_step:
            payload['next_step'] = next_step
        return payload

    @staticmethod
    def error_result(payload):
        error = payload['error']
        text = (f"{error['code']}: {error['message']}\n"
                f"可重试：{error['retryable']}，结果确定：{error['outcome_certain']}")
        if payload.get('next_step'):
            text += f"\n下一步：{payload['next_step']['tool']}（{payload['next_step']['reason']}）"
        if payload.get('operation_id'):
            text += f"\noperation_id={payload['operation_id']}（先查询终态，不要直接重试）"
        if payload.get('deduplicated'):
            text += f"\n{DEDUPLICATED_NOTE}"
        if error.get('details'):
            text += f"\n详情：{json.dumps(error['details'], ensure_ascii=False)}"
        return CallToolResult(
            content=[TextContent(type='text', text=text)],
            structuredContent=payload,
            isError=True,
        )

    @staticmethod
    def validate_arguments(arguments, schema):
        if not isinstance(arguments, dict):
            raise ApiError('INVALID_PARAMS', '工具参数必须是 JSON 对象',
                           {'field': None, 'rule': 'type'})
        try:
            jsonschema.validate(instance=arguments, schema=schema)
        except jsonschema.ValidationError as exc:
            parts = [str(part) for part in exc.absolute_path]
            if exc.validator == 'required':
                missing = None
                if isinstance(exc.validator_value, list):
                    instance_obj = exc.instance if isinstance(exc.instance, dict) else {}
                    for req_key in exc.validator_value:
                        if req_key not in instance_obj:
                            missing = req_key
                            break
                if not missing:
                    match = re.search(r"'([^']+)' is a required property", exc.message)
                    if match:
                        missing = match.group(1)
                if missing:
                    parts.append(str(missing))
            elif exc.validator == 'additionalProperties':
                unknown = None
                if isinstance(exc.instance, dict) and isinstance(exc.schema, dict):
                    allowed = set((exc.schema.get('properties') or {}).keys())
                    for key in exc.instance:
                        if key not in allowed:
                            unknown = key
                            break
                if not unknown:
                    match = re.search(r"\('([^']+)' was unexpected\)", exc.message)
                    if match:
                        unknown = match.group(1)
                if unknown:
                    parts.append(str(unknown))
            field = '.'.join(parts) or None
            details = {'field': field, 'rule': exc.validator}
            raise ApiError('INVALID_PARAMS', f'参数校验失败：{exc.message}', details) from exc

    def transform_legacy(self, legacy, arguments):
        if legacy is None or legacy.transform == 'identity':
            return arguments
        result = dict(arguments)
        if legacy.transform == 'list_tasks':
            result.setdefault('scope', 'tasks')
            result.setdefault('query', '')
        elif legacy.transform == 'task_help':
            result['task'] = result.pop('task_name')
        elif legacy.transform == 'update_config':
            path = '.'.join(result.pop(key) for key in ('task', 'group', 'arg'))
            result.update(changes={path: result.pop('value')}, dry_run=False)
        elif legacy.transform == 'recent_logs':
            result['limit'] = min(result.pop('lines', 50), 500)
            result.setdefault('mode', 'tail')
        elif legacy.transform == 'trigger_task':
            result.setdefault('start_if_stopped', True)
        return result

    async def call(self, name, arguments):
        """执行工具并始终返回含结构化内容的 MCP CallToolResult。"""
        spec, legacy = resolve(name, self.allow_legacy)
        if spec is None:
            return self.error_result(self.error_payload(
                'UNKNOWN_TOOL', f'未知或当前端点未启用的工具：{name}'))
        operation = None
        try:
            schema = legacy.input if legacy else spec.input
            self.validate_arguments(arguments, schema)
            canonical = self.transform_legacy(legacy, arguments)
            if spec.mutating:
                operation, duplicate = self.operations.begin(spec, canonical)
                if duplicate:
                    return self.duplicate_result(operation)
            if spec.name == 'azurpilot_observe_device' and canonical.get('source', 'live') == 'preview':
                result = await self.calls.run(self.tool_observe_preview, canonical)
            elif spec.name == 'azurpilot_diagnose':
                collected = await self.calls.run(self._collect_diagnose, canonical)
                probe = None
                if canonical.get('include_device'):
                    probe = await self._run_diagnose_probe_async(
                        canonical['instance'], collected['preview_cached']
                    )
                result = self._finalize_diagnose(collected, probe)
            elif spec.device_operation:
                await self.calls.run(self.validate_device, spec, canonical)
                raw = await self.devices.run(
                    self.device_operation, spec, canonical.get('instance'), canonical,
                    timeout=DEVICE_TIMEOUTS[spec.device_operation] + 30)
                result = self.device_result(spec, canonical, raw)
            else:
                result = await self.calls.run(self.dispatch, spec, canonical)
            if operation:
                result = self.attach_operation(result, operation)
                if result.payload.get('status') == 'pending':
                    operation.result = copy.deepcopy(result)
                else:
                    self.operations.succeed(operation, result)
            return CallToolResult(content=result.content(), structuredContent=result.payload)
        except ApiError as exc:
            payload = self.api_error_payload(spec, exc, canonical if 'canonical' in locals() else arguments,
                                             operation)
            if operation:
                self.operations.fail(operation, payload)
            return self.error_result(payload)
        except Exception as exc:
            certain = not spec.mutating
            payload = self.error_payload(
                'INTERNAL_ERROR', str(exc), outcome_certain=certain,
                next_step=self.next_step(spec, arguments, operation),
                operation_id=operation.id if operation else None)
            if operation:
                self.operations.fail(operation, payload)
            return self.error_result(payload)

    def attach_operation(self, result, operation):
        result.payload['operation_id'] = operation.id
        if result.payload.get('status') == 'pending':
            result.payload['next_step'] = {
                'tool': 'azurpilot_get_operation',
                'reason': f'使用 operation_id={operation.id} 查询最终结果，不要重复提交',
            }
        return result

    def duplicate_result(self, operation):
        if operation.status == 'pending':
            if operation.result is not None:
                result = copy.deepcopy(operation.result)
            else:
                result = ToolResult({'status': 'pending'}, '操作仍在执行，请查询操作状态')
            result = self.attach_operation(result, operation)
            result.payload['deduplicated'] = True
            result.summary = f'{result.summary}\n{DEDUPLICATED_NOTE}'
            return CallToolResult(content=result.content(), structuredContent=result.payload)
        if operation.status == 'failed':
            error = operation.error or {'code': 'OPERATION_FAILED', 'message': '操作失败',
                                        'retryable': False, 'outcome_certain': True}
            return self.error_result({
                'status': 'failed', 'error': error, 'operation_id': operation.id,
                'deduplicated': True,
                'next_step': {'tool': 'azurpilot_get_operation', 'reason': '查看已确定的失败结果'},
            })
        result = copy.deepcopy(operation.result)
        result.payload['deduplicated'] = True
        result.summary = f'{result.summary}\n{DEDUPLICATED_NOTE}'
        return CallToolResult(content=result.content(), structuredContent=result.payload)

    def next_step(self, spec, arguments, operation=None):
        if operation:
            return {'tool': 'azurpilot_get_operation', 'reason': '先确认操作终态，避免重复产生副作用'}
        if spec.name == 'azurpilot_patch_config':
            return {'tool': 'azurpilot_get_config', 'reason': '重新读取配置和 revision 后修正请求'}
        if isinstance(arguments, dict) and arguments.get('instance'):
            return {'tool': 'azurpilot_get_context', 'reason': '确认实例与当前任务状态后再决定下一步'}
        if spec.name != 'azurpilot_list_instances':
            return {'tool': 'azurpilot_list_instances', 'reason': '确认可用实例和服务状态'}
        return None

    def api_error_payload(self, spec, error, arguments, operation):
        code = error.code
        next_step = self.next_step(spec, arguments, operation)
        retryable = code in RETRYABLE_ERRORS
        if code == 'CONFLICT':
            next_step = {'tool': 'azurpilot_get_config', 'reason': '配置已变化，重新读取 revision 后再提交'}
        elif code in ('DEVICE_NOT_ACQUIRED', 'LEASE_EXPIRED', 'LEASE_NOT_HELD'):
            next_step = {'tool': 'azurpilot_acquire_device_control',
                         'reason': '先接管设备并取得 lease_id，再执行输入操作'}
        elif code == 'DEVICE_IN_USE':
            next_step = {'tool': 'azurpilot_get_context',
                         'reason': '确认实例状态；接管设备前需由管理端停止实例'}
        elif code == 'INSTANCE_RUNNING' and spec.name == 'azurpilot_run_task':
            next_step = {'tool': 'azurpilot_stop_instance',
                         'reason': '独立辅助工具需在实例停止时运行，请先停止实例'}
        elif code == 'UPDATE_BUSY':
            next_step = {'tool': 'azurpilot_get_context',
                         'reason': '实例正在更新中，等待更新完成后再重试'}
        elif code == 'NO_PREVIEW_FRAME':
            next_step = {'tool': 'azurpilot_observe_device',
                         'reason': '改用 source="live" 实时采集设备截图'}
        elif code == 'STALE_OBSERVATION':
            next_step = {'tool': 'azurpilot_observe_device',
                         'reason': '重新采集画面，用新的 frame_id 重新定位坐标'}
        elif code == 'OUT_OF_RANGE':
            next_step = {'tool': 'azurpilot_observe_device',
                         'reason': '按返回帧的像素尺寸重新指定坐标'}
        elif code in ('UNSUPPORTED_TEXT', 'ADB_SHELL_DENIED'):
            next_step = {'tool': spec.name, 'reason': '按 details 中的允许范围修正参数'}
        elif code == 'INVALID_PARAMS':
            next_step = {'tool': spec.name, 'reason': '按 details.field 和 rule 修正参数后重试'}
        elif code == 'TASK_NOT_SCHEDULABLE':
            next_step = {'tool': 'azurpilot_run_task',
                         'reason': '该任务为独立辅助工具，请改用 azurpilot_run_task 直接运行'}
        elif code == 'STATISTICS_LOADING':
            target_tool = (spec.name if spec.name in ('azurpilot_get_statistics', 'azurpilot_get_resource_flows')
                           else 'azurpilot_get_statistics')
            next_step = {'tool': target_tool,
                         'reason': '统计库正在写入或初始化，稍后重试同一查询'}
        elif code in ('STATISTICS_UNAVAILABLE', 'PERMISSION_DENIED'):
            # 这两类失败无法靠换一个工具解决：前者要检查统计库，后者要检查文件权限。
            next_step = None
        elif code == 'NOT_FOUND' and spec.name in ('azurpilot_get_config', 'azurpilot_run_task'):
            next_step = {'tool': 'azurpilot_search_config',
                         'reason': '先用关键词搜索确认任务与配置路径，再继续操作'}
        elif code in ('NOT_FOUND', 'READ_ONLY') and spec.name in (
                'azurpilot_patch_config', 'azurpilot_set_task_schedule'):
            next_step = {'tool': 'azurpilot_get_config',
                         'reason': '按配置定义确认可写路径与类型后重试；本次未写入任何配置'}
        if spec.device_operation in CONTROL_OPERATIONS and code == 'DEVICE_TIMEOUT':
            # 输入命令可能已下发也可能没有，直接重放会重复产生副作用。
            retryable = False
            next_step = {'tool': 'azurpilot_observe_device',
                         'reason': '命令可能已下发，先观测画面确认是否已响应，不要直接重试'}
        return self.error_payload(
            code, error.message, retryable=retryable,
            outcome_certain=code not in UNCERTAIN_ERRORS,
            next_step=next_step, details=error.details,
            operation_id=operation.id if operation else None)

    async def close(self):
        """关闭工具队列并清理残留设备进程。"""
        import asyncio
        await asyncio.gather(self.calls.close(), self.devices.close())
        for process in self.failed_devices[:]:
            await asyncio.to_thread(cleanup_device, process)
            self.failed_devices.remove(process)

    def _run_device_op(self, operation_name, instance, params):
        try:
            return run_device(operation_name, instance, params)
        except DeviceCleanupError as exc:
            with self.devices.lock:
                self.devices.closed = True
                self.failed_devices.append(exc.process)
            raise

    def device_operation(self, spec, instance, params):
        return self._run_device_op(spec.device_operation, instance, params)

    def require_lease(self, instance, lease_id):
        """输入类工具的前置条件：持有该实例的未过期租约，且调度器未重新接管。"""
        now = time.time()
        with self.lease_lock:
            lease = self.leases.get(instance)
            if lease is None or lease.id != lease_id:
                raise ApiError('DEVICE_NOT_ACQUIRED',
                               '尚未接管该设备，或 lease_id 与当前租约不一致',
                               {'instance': instance})
            if lease.expires_at <= now:
                self.leases.pop(instance, None)
                raise ApiError('LEASE_EXPIRED', '设备租约已过期，请重新获取后再操作',
                               {'instance': instance})
            lease.expires_at = now + lease.ttl_seconds
        status = self.runtime.overview(instance)['status']
        if status == 'running':
            # 调度器恢复后设备控制权回到实例，旧租约立即作废。
            with self.lease_lock:
                self.leases.pop(instance, None)
            raise ApiError('DEVICE_IN_USE', '该实例的调度器已开始运行，设备接管已失效',
                           {'instance_status': status})

    def validate_device(self, spec, arguments):
        self.initialize()
        if spec.device_operation != 'restart_adb' or arguments.get('instance') is not None:
            self.configs.path(arguments['instance'])
        if spec.device_operation in CONTROL_OPERATIONS:
            self.require_lease(arguments['instance'], arguments.get('lease_id'))
        if spec.device_operation == 'adb_shell':
            try:
                validate_shell(arguments['argv'])
            except DeviceOperationError as exc:
                raise ApiError(exc.code, exc.message, exc.details) from exc
        observed = arguments.get('frame_id')
        if observed and load_frame(arguments['instance'], observed) is None:
            # 先在本进程查观测帧，避免为一个已失效的参照启动设备子进程。
            raise ApiError('STALE_OBSERVATION', '观测帧不存在或已淘汰，请重新观测后再操作',
                           {'frame_id': observed})

    def tool_observe_preview(self, arguments):
        self.initialize()
        instance = arguments['instance']
        self.configs.path(instance)
        frame = self.runtime.capture(instance)
        raw_image = frame.get('image') if isinstance(frame, dict) else None
        if not raw_image:
            raise ApiError(
                'NO_PREVIEW_FRAME',
                '当前没有可用的缓存预览帧；实例可能未运行或尚未产生截图，请改用 source="live"',
                {'instance': instance},
            )
        mime_type = 'image/jpeg'
        b64_data = str(raw_image)
        if b64_data.startswith('data:') and ';base64,' in b64_data:
            header, b64_data = b64_data.split(';base64,', 1)
            if '/' in header:
                mime_type = header[5:] or 'image/jpeg'
        width, height = _jpeg_dimensions(b64_data)
        orientation = ('landscape' if width >= height else 'portrait') if width and height else None
        captured_at = str(frame.get('capturedAt') or frame.get('captured_at') or '')
        payload = {
            'status': 'success',
            'instance': instance,
            'source': 'preview',
            'frame_id': None,
            'width': width,
            'height': height,
            'orientation': orientation,
            'captured_at': captured_at,
            'cached': True,
            'backend': 'preview_cache',
            'mime_type': mime_type,
        }
        dims = f'{width}×{height} ' if width and height else ''
        summary = (f"已读取 {instance} 的缓存预览帧 {dims}（source=preview，不含 frame_id，不可直接用于坐标校验）；"
                   f"captured_at={captured_at or '未知'}")
        return ToolResult(payload, summary, [ImageContent(type='image', data=b64_data, mimeType=mime_type)])

    def device_result(self, spec, arguments, raw):
        operation = spec.device_operation
        if operation == 'get_screenshot':
            payload = {
                'status': 'success',
                'instance': arguments['instance'],
                'source': 'live',
                **{key: raw[key] for key in ('frame_id', 'width', 'height', 'orientation',
                                             'captured_at', 'cached', 'backend')},
                'mime_type': 'image/jpeg',
            }
            image = ImageContent(type='image', data=raw['image'], mimeType='image/jpeg')
            return ToolResult(
                payload,
                f"已采集 {arguments['instance']} 的 {payload['width']}×{payload['height']} 截图；"
                f"frame_id={payload['frame_id']}，方向={payload['orientation']}，"
                f"cached={payload['cached']}，backend={payload['backend']}",
                [image],
            )
        elif operation == 'adb_shell':
            argv = list(raw.get('argv') or arguments.get('argv') or [])
            output = str(raw.get('output') or '')
            truncated = bool(raw.get('truncated'))
            payload = {
                'status': 'success',
                'instance': arguments['instance'],
                'argv': argv,
                'output': output,
                'truncated': truncated,
            }
            cmd_text = ' '.join(argv)
            note = '；输出已截断' if truncated else ''
            summary = f"已执行只读诊断命令 {cmd_text}（无租约，不改变设备状态）{note}\n输出：{output[:400]}"
            return ToolResult(payload, summary)
        elif operation == 'diagnose_probe':
            return ToolResult({'status': 'success', **raw}, '已完成只读设备探测')
        elif operation == 'restart_emulator':
            return ToolResult({'status': 'success', 'instance': arguments['instance'], 'restart_executed': True},
                              '模拟器重启流程已执行；请重新观测设备确认可用')
        elif operation in CONTROL_OPERATIONS:
            image_b64 = raw.get('image') or ''
            mime_type = (raw.get('mime_type') or 'image/jpeg') if image_b64 else raw.get('mime_type')
            payload = {
                'status': 'success',
                'instance': arguments['instance'],
                'lease_id': arguments['lease_id'],
                'command_dispatched': True,
                'frame_changed': raw.get('frame_changed'),
                'frame_difference': raw.get('frame_difference'),
                'frame_id': raw.get('frame_id'),
                'width': raw.get('width'),
                'height': raw.get('height'),
                'orientation': raw.get('orientation'),
                'mime_type': mime_type,
                'observation_verified': bool(raw.get('observation_verified')),
                'detail': raw.get('detail') or {},
            }
            images = [ImageContent(type='image', data=image_b64, mimeType=mime_type)] if image_b64 else []
            return ToolResult(payload, self.control_summary(operation, payload), images)
        else:
            payload = {'status': 'success', 'scope': 'global', 'adb_restarted': True,
                       'adb_path': raw.get('adb_path', ''),
                       'reconnected': raw.get('reconnected', []),
                       'devices': raw.get('devices', [])}
            online = '、'.join(payload['devices']) if payload['devices'] else '无'
            return ToolResult(
                payload,
                f"ADB 服务已重启（{payload['adb_path'] or 'adb'}），重连 {len(payload['reconnected'])} 个串口；"
                f"当前在线设备：{online}。请对目标实例调用 azurpilot_observe_device 确认可交互")

    @staticmethod
    def control_summary(operation, payload):
        """把「命令已下发」「画面已变化」「任务已完成」三件事分开陈述。"""
        detail = payload['detail']
        if operation == 'click':
            action = f"点击已发送 ({detail['target'][0]}, {detail['target'][1]})"
        elif operation == 'swipe':
            action = f"滑动已发送 {detail['from']} → {detail['to']}"
        elif operation == 'long_press':
            action = (f"长按已发送 ({detail['target'][0]}, {detail['target'][1]}, "
                      f"{detail['duration_ms']}ms)")
        elif operation == 'input_text':
            action = f"已输入 {detail['text_length']} 个字符，未发送确认键"
        elif operation == 'press_key':
            action = f"已发送按键 {detail['key']}({detail['keycode']})"
        else:
            action = f"已执行操作 {operation}"

        changed = payload['frame_changed']
        if changed is None:
            screen = '画面变化未验证'
        elif changed:
            screen = f"画面已变化（差异 {payload['frame_difference']}）"
        else:
            screen = f"画面未变化（差异 {payload['frame_difference']}）"
        text = (f"{action}；{screen}；任务是否完成未知，"
                f"请用 azurpilot_observe_device 或 azurpilot_get_context 确认")
        if payload.get('frame_id'):
            text += f"；frame_id={payload['frame_id']}"
        return text

    @staticmethod
    def at_path(data, path):
        value = data
        for part in path.split('.'):
            if not isinstance(value, dict) or part not in value:
                raise ApiError('NOT_FOUND', f'配置路径不存在：{path}')
            value = value[part]
        return value

    def dispatch(self, spec, arguments):
        self.initialize()
        handler = getattr(self, f'tool_{spec.handler}', None)
        if handler is None:
            raise ApiError('UNKNOWN_TOOL', f'工具尚未实现：{spec.name}')
        return handler(arguments)

    def _safe_translations(self):
        translations = getattr(self.configs, 'translations', None)
        return translations if isinstance(translations, dict) else {}

    def _en_translations(self):
        if hasattr(self, '_en_i18n_cache'):
            return self._en_i18n_cache
        result = {}
        root = getattr(self.configs, 'root', None)
        if isinstance(root, (str, Path)):
            try:
                path = Path(root) / 'module/config/i18n/en-US.json'
                if path.is_file():
                    loaded = json.loads(path.read_text(encoding='utf-8'))
                    if isinstance(loaded, dict):
                        result = loaded
            except Exception:
                result = {}
        self._en_i18n_cache = result
        return result

    def _group_i18n(self, translations, task, group_name):
        top = translations.get(group_name)
        if isinstance(top, dict):
            return top
        nested = (translations.get(task) or {}).get(group_name)
        return nested if isinstance(nested, dict) else {}

    def _logs_root(self) -> Path:
        root = getattr(self.configs, 'root', None)
        if isinstance(root, (str, Path)):
            return Path(root)
        directory = getattr(self.configs, 'directory', None)
        if isinstance(directory, (str, Path)):
            return Path(directory).parent
        return Path('.')

    def _read_disk_logs(self, instance: str) -> list[dict]:
        from module.logger import get_log_file_path
        path = get_log_file_path(instance, root=self._logs_root())
        if not path.is_file():
            return []
        try:
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError:
            return []
        entries = []
        current = None
        for line in lines:
            match = LOG_LINE_PATTERN.match(line)
            if match:
                if current is not None:
                    entries.append(current)
                current = {
                    'id': len(entries) + 1,
                    'level': match.group(2),
                    'text': line[:12000],
                }
            elif current is not None:
                combined = f"{current['text']}\n{line}"
                current['text'] = combined[:12000]
            elif line.strip():
                current = {
                    'id': len(entries) + 1,
                    'level': 'INFO',
                    'text': line[:12000],
                }
        if current is not None:
            entries.append(current)
        return entries

    def _read_logs_with_fallback(self, instance: str, *, after: int = 0, mode: str = 'tail') -> dict:
        mem = self.runtime.logs(instance, after=0 if mode == 'tail' else after)
        mem_entries = mem.get('entries') or []
        mem_cursor = int(mem.get('cursor') or 0)
        if mem_entries or mem_cursor > 0:
            return {
                'source': 'memory',
                'entries': mem_entries,
                'cursor': mem_cursor,
                'reset': bool(mem.get('reset', False)) if mode == 'cursor' else False,
            }
        disk_entries = self._read_disk_logs(instance)
        if disk_entries:
            total = len(disk_entries)
            if mode == 'cursor':
                reset = after > total
                sliced = disk_entries if reset else [entry for entry in disk_entries if entry['id'] > after]
            else:
                reset = False
                sliced = disk_entries
            return {
                'source': 'file',
                'entries': sliced,
                'cursor': total,
                'reset': reset,
            }
        return {
            'source': 'none',
            'entries': [],
            'cursor': mem_cursor,
            'reset': bool(mem.get('reset', False)) if mode == 'cursor' else False,
        }

    def tool_list_instances(self, arguments):
        raw_instances = self.runtime.instances()
        now_str = current_time().isoformat(sep=' ')
        instances = []
        counts = {'total': 0, 'running': 0, 'stopped': 0, 'error': 0, 'updating': 0}
        for item in raw_instances:
            name = item['name']
            status = item['status']
            enabled_count = 0
            pending_count = 0
            try:
                read_result = self.configs.read(name)
                if isinstance(read_result, tuple) and len(read_result) == 2 and isinstance(read_result[0], dict):
                    data = read_result[0]
                    for groups in data.values():
                        if not isinstance(groups, dict):
                            continue
                        scheduler = groups.get('Scheduler')
                        if isinstance(scheduler, dict) and scheduler.get('Enable'):
                            enabled_count += 1
                            next_run = str(scheduler.get('NextRun', '')).replace('T', ' ')
                            if next_run <= now_str:
                                pending_count += 1
            except Exception:
                pass
            entry = {
                'name': name,
                'status': status,
                'current_task': item.get('currentTask'),
                'serial': item.get('serial'),
                'server': item.get('server'),
                'region': item.get('region'),
                'enabled_task_count': enabled_count,
                'pending_task_count': pending_count,
            }
            instances.append(entry)
            counts['total'] += 1
            if status in counts:
                counts[status] += 1

        if instances:
            items_text = '、'.join(
                f"{inst['name']}({inst['status']}, 任务={inst['current_task'] or '无'}, "
                f"已启用={inst['enabled_task_count']})"
                for inst in instances
            )
            summary = (
                f"共 {counts['total']} 个实例（运行中 {counts['running']}，停止 {counts['stopped']}，"
                f"异常 {counts['error']}）：{items_text}"
            )
        else:
            summary = '共 0 个实例（未发现已配置的实例）'
        return ToolResult({'status': 'success', 'instances': instances, 'counts': counts}, summary)

    def active_lease(self, instance, status=None):
        now = time.time()
        with self.lease_lock:
            lease = self.leases.get(instance)
            if lease is None or lease.expires_at <= now:
                self.leases.pop(instance, None)
                return None
        if (status or self.runtime.overview(instance)['status']) == 'running':
            # 调度器恢复后设备控制权回到实例，租约作废，不能继续报告为可用。
            with self.lease_lock:
                if self.leases.get(instance) is lease:
                    self.leases.pop(instance, None)
            return None
        return lease.view()

    def tool_get_context(self, arguments):
        instance = arguments['instance']
        include_schedule = arguments.get('include_schedule', True)
        schedule_limit = arguments.get('schedule_limit', 0)
        overview = self.runtime.overview(instance)
        all_tasks = overview.get('tasks') or []
        running = next((task['name'] for task in all_tasks if task.get('state') == 'running'), None)

        translations = self._safe_translations()
        task_labels = translations.get('Task') if isinstance(translations.get('Task'), dict) else {}

        running_count = sum(1 for task in all_tasks if task.get('state') == 'running')
        pending_count = sum(1 for task in all_tasks if task.get('state') == 'pending')
        waiting_count = sum(1 for task in all_tasks if task.get('state') == 'waiting')

        if include_schedule:
            if schedule_limit and schedule_limit > 0:
                selected = all_tasks[:schedule_limit]
                truncated = len(all_tasks) > schedule_limit
            else:
                selected = all_tasks
                truncated = False
            schedule = [{
                'task': task['name'],
                'display_name': str((task_labels.get(task['name']) or {}).get('name') or task['name']),
                'next_run': str(task.get('nextRun', '')),
                'state': task.get('state', 'waiting'),
            } for task in selected]
        else:
            schedule = []
            truncated = bool(all_tasks)

        schedule_summary = {
            'total_enabled': len(all_tasks),
            'running': running_count,
            'pending': pending_count,
            'waiting': waiting_count,
            'truncated': truncated,
        }

        emulator_raw = overview.get('emulator') or {}
        emulator = {
            'serial': emulator_raw.get('Serial'),
            'package_name': emulator_raw.get('PackageName'),
            'server_name': emulator_raw.get('ServerName'),
            'screenshot_method': emulator_raw.get('ScreenshotMethod'),
            'control_method': emulator_raw.get('ControlMethod'),
        }

        resources = {}
        for item in overview.get('resources') or []:
            key = str(item.get('name') or '')
            label = resolve_resource_label(key, item.get('label') or '', translations)
            resources[key] = {
                'label': label,
                'value': item.get('value'),
                'limit': item.get('limit'),
                'total': item.get('total'),
                'record': item.get('record'),
            }

        log_snapshot = self._read_logs_with_fallback(instance, after=0, mode='tail')
        log_source = log_snapshot['source'] if log_snapshot['source'] in ('memory', 'file') else 'memory'
        errors = [entry for entry in log_snapshot['entries']
                  if entry.get('level') in ('ERROR', 'CRITICAL')]
        recent_error = ({**errors[-1], 'source': log_source} if errors else None)

        lease = self.active_lease(instance, overview['status'])
        payload = {
            'status': 'success',
            'instance': instance,
            'revision': overview['revision'],
            'instance_status': overview['status'],
            'current_task': running,
            'schedule_summary': schedule_summary,
            'schedule': schedule,
            'emulator': emulator,
            'resources': resources,
            'recent_error': recent_error,
            'device': {
                'observation_supported': True,
                'control_supported': True,
                'control_requires_lease': True,
                'lease': lease,
                'backend': 'spawned_device_worker',
            },
        }
        summary = (
            f"{instance}：{overview['status']}，当前任务：{running or '无'}，"
            f"已启用 {schedule_summary['total_enabled']} 个任务（待执行 {pending_count}，等待 {waiting_count}）"
        )
        if lease:
            summary += f"；已接管设备 lease_id={lease['lease_id']}"
        if recent_error:
            summary += f"；近期错误[{recent_error['source']}]：{describe(recent_error['text'], 80)}"
        return ToolResult(payload, summary)

    def _known_search_terms(self, translations: dict) -> tuple[tuple[str, ...], frozenset[str]]:
        cached = getattr(self, '_search_terms_cache', None)
        if cached is not None and cached[0] is translations:
            return cached[1], cached[2]
        terms = {str(k).casefold() for k in TASK_SEARCH_ALIASES}
        for values in TASK_SEARCH_ALIASES.values():
            for v in values:
                if v and len(str(v)) >= 2:
                    terms.add(str(v).casefold())
        for t in _SEARCH_EXTRA_TERMS:
            terms.add(t.casefold())
        task_map = translations.get('Task') if isinstance(translations.get('Task'), dict) else {}
        for info in task_map.values():
            if isinstance(info, dict) and isinstance(info.get('name'), str):
                name = info['name'].strip().casefold()
                if len(name) >= 2:
                    terms.add(name)
        for key, group_val in translations.items():
            if key in ('Menu', 'Task') or not isinstance(group_val, dict):
                continue
            info = group_val.get('_info')
            if isinstance(info, dict) and isinstance(info.get('name'), str):
                name = info['name'].strip().casefold()
                if len(name) >= 2:
                    terms.add(name)
        ordered = tuple(sorted(terms, key=lambda item: (-len(item), item)))
        frozen = frozenset(terms)
        self._search_terms_cache = (translations, ordered, frozen)
        return ordered, frozen

    def _tokenize_search_query(self, query: str, translations: dict | None = None) -> list[str]:
        stripped = _SEARCH_STOPWORDS_PATTERN.sub(' ', query.strip())
        raw_tokens = [token.casefold() for token in stripped.split() if token.strip()]
        if not raw_tokens and query.strip():
            raw_tokens = [token.casefold() for token in query.strip().split() if token.strip()]
        if translations is None:
            return raw_tokens
        ordered_terms, term_set = self._known_search_terms(translations)
        result = []
        for token in raw_tokens:
            if len(token) <= 2 or token in term_set or token.isascii():
                result.append(token)
                continue
            extracted = []
            buf = []
            idx = 0
            has_known = False
            while idx < len(token):
                matched_term = None
                for term in ordered_terms:
                    if token.startswith(term, idx):
                        matched_term = term
                        break
                if matched_term is not None:
                    if buf:
                        leftover = ''.join(buf)
                        if len(leftover) >= 2:
                            extracted.append(leftover)
                        buf.clear()
                    extracted.append(matched_term)
                    has_known = True
                    idx += len(matched_term)
                elif token[idx] in ('和', '与', '及'):
                    if buf:
                        leftover = ''.join(buf)
                        if len(leftover) >= 2 or not has_known:
                            extracted.append(leftover)
                        buf.clear()
                    idx += 1
                else:
                    buf.append(token[idx])
                    idx += 1
            if buf:
                leftover = ''.join(buf)
                if len(leftover) >= 2 or not has_known:
                    extracted.append(leftover)
            if has_known and extracted:
                result.extend(extracted)
            elif not has_known and any(sep in token for sep in ('和', '与', '及')):
                parts = [p for p in re.split(r'[和与及]+', token) if p]
                result.extend(parts or [token])
            else:
                result.append(token)
        # 去重并保持顺序
        deduped = []
        seen = set()
        for tok in result:
            if tok and tok not in seen:
                seen.add(tok)
                deduped.append(tok)
        return deduped

    @staticmethod
    def match_rank(variants, layers):
        """按命中层级打分：精确匹配最高，其次包含、中层、弱层。"""
        strong, medium, weak = layers
        if any(variant == text for variant in variants for text in strong):
            return 4
        if any(variant in text for variant in variants for text in strong):
            return 3
        if any(variant in text for variant in variants for text in medium):
            return 2
        if any(variant in text for variant in variants for text in weak):
            return 1
        return None

    def _task_layers(self, task, translations, en_translations):
        task_zh = (translations.get('Task') or {}).get(task) or {}
        task_en = (en_translations.get('Task') or {}).get(task) or {}
        strong = [task, task_zh.get('name', ''), task_en.get('name', '')]
        medium = [task_zh.get('help', ''), task_en.get('help', '')]
        weak = []
        for group, fields in (self.configs.args.get(task) or {}).items():
            if group == 'Storage' or not isinstance(fields, dict):
                continue
            group_zh = self._group_i18n(translations, task, group)
            group_en = self._group_i18n(en_translations, task, group)
            medium.extend((
                group,
                (group_zh.get('_info') or {}).get('name', ''),
                (group_en.get('_info') or {}).get('name', ''),
            ))
            for name, metadata in fields.items():
                if not isinstance(metadata, dict):
                    continue
                arg_zh = group_zh.get(name) or {}
                arg_en = group_en.get(name) or {}
                weak.extend((
                    name,
                    arg_zh.get('name', ''), arg_zh.get('help', ''),
                    arg_en.get('name', ''), arg_en.get('help', ''),
                ))
                for option in metadata.get('option') or []:
                    opt_key = str(option)
                    weak.extend((opt_key, str(arg_zh.get(opt_key, '')), str(arg_en.get(opt_key, ''))))
        return ([str(t).casefold() for t in strong if t],
                [str(t).casefold() for t in medium if t],
                [str(t).casefold() for t in weak if t])

    def _score_layers(self, tokens, layers):
        matched_count = 0
        total_rank = 0
        min_rank = 5
        max_rank = 0
        for token in tokens:
            variants = [item.casefold() for item in (token, *TASK_SEARCH_ALIASES.get(token, ()))]
            rank = self.match_rank(variants, layers)
            if rank is not None:
                matched_count += 1
                total_rank += rank
                if rank < min_rank:
                    min_rank = rank
                if rank > max_rank:
                    max_rank = rank
        if matched_count == 0:
            return None
        return matched_count, min_rank, max_rank, total_rank

    def tool_search_config(self, arguments):
        raw_query = arguments.get('query', '') or ''
        query = raw_query.strip()
        scope = arguments.get('scope', 'all')
        limit = arguments.get('limit', 15)
        translations = self._safe_translations()
        en_translations = self._en_translations()
        task_i18n_map = translations.get('Task') if isinstance(translations.get('Task'), dict) else {}
        tokens = self._tokenize_search_query(query, translations) if query else []

        matched_tasks = []
        if scope in ('all', 'tasks'):
            if tokens:
                all_scored = []
                for index, task in enumerate(self.configs.args):
                    score = self._score_layers(tokens, self._task_layers(task, translations, en_translations))
                    if score is not None:
                        matched_count, min_rank, max_rank, total_rank = score
                        strong_all = 1 if (matched_count == len(tokens) and min_rank >= 2) else 0
                        has_strong = 1 if max_rank >= 3 else 0
                        all_scored.append((
                            (-strong_all, -has_strong, -matched_count, -total_rank, -min_rank, index),
                            task,
                        ))
                all_scored.sort(key=lambda item: item[0])
                ranked_tasks = [(item[0], item[0][-1], item[1]) for item in all_scored]
            else:
                ranked_tasks = [(None, index, task) for index, task in enumerate(self.configs.args)]
            for _, _, task in ranked_tasks:
                task_zh = task_i18n_map.get(task) or {}
                matched_tasks.append({
                    'task': task,
                    'display_name': str(task_zh.get('name', task)),
                })

        matched_fields = []
        if scope in ('all', 'fields'):
            all_scored_fields = []
            seq = 0
            for task, groups in self.configs.args.items():
                if not isinstance(groups, dict):
                    continue
                task_zh = task_i18n_map.get(task) or {}
                task_en = (en_translations.get('Task') or {}).get(task) or {}
                task_display = str(task_zh.get('name', task))
                for group_name, fields in groups.items():
                    if group_name == 'Storage' or not isinstance(fields, dict):
                        continue
                    group_zh = self._group_i18n(translations, task, group_name)
                    group_en = self._group_i18n(en_translations, task, group_name)
                    group_display = str((group_zh.get('_info') or {}).get('name') or group_name)
                    group_en_name = str((group_en.get('_info') or {}).get('name') or '')
                    for arg_name, metadata in fields.items():
                        if not isinstance(metadata, dict):
                            continue
                        if metadata.get('display') == 'hide' or metadata.get('type') == 'storage':
                            continue
                        arg_zh = group_zh.get(arg_name) or {}
                        arg_en = group_en.get(arg_name) or {}
                        path = f'{task}.{group_name}.{arg_name}'
                        arg_display = str(arg_zh.get('name') or arg_name)
                        if tokens:
                            strong = [path, arg_name, arg_display, str(arg_en.get('name') or '')]
                            medium = [
                                task, task_display, str(task_en.get('name') or ''),
                                group_name, group_display, group_en_name,
                                str(arg_zh.get('help') or ''), str(arg_en.get('help') or ''),
                            ]
                            weak = []
                            for opt in metadata.get('option') or []:
                                opt_key = str(opt)
                                weak.extend((opt_key, str(arg_zh.get(opt_key, '')), str(arg_en.get(opt_key, ''))))
                            layers = (
                                [str(t).casefold() for t in strong if t],
                                [str(t).casefold() for t in medium if t],
                                [str(t).casefold() for t in weak if t],
                            )
                            score = self._score_layers(tokens, layers)
                            if score is None:
                                seq += 1
                                continue
                        else:
                            score = (1, 0, 0, 0)
                        if metadata.get('type') == 'checkbox' or isinstance(metadata.get('value'), bool):
                            t_label = str(arg_zh.get('True', '是'))
                            f_label = str(arg_zh.get('False', '否'))
                            options_preview = f'true({t_label}), false({f_label})'
                        elif metadata.get('option'):
                            opts = list(metadata['option'])
                            shown_opts = []
                            for opt in opts[:6]:
                                opt_key = str(opt)
                                opt_lbl = str(arg_zh.get(opt_key, ''))
                                shown_opts.append(f'{opt_key}({opt_lbl})' if opt_lbl and opt_lbl != opt_key else opt_key)
                            options_preview = ', '.join(shown_opts) + ('…' if len(opts) > 6 else '')
                        else:
                            options_preview = ''
                        all_scored_fields.append((
                            score, seq,
                            {
                                'path': path,
                                'display_name': arg_display,
                                'task_name': task_display,
                                'group_name': group_display,
                                'options_preview': options_preview,
                            },
                        ))
                        seq += 1
            if tokens:
                ranked_fields = sorted(
                    all_scored_fields,
                    key=lambda item: (
                        -(1 if (item[0][0] == len(tokens) and item[0][1] >= 2) else 0),
                        -(1 if item[0][2] >= 3 else 0),
                        -item[0][0],
                        -item[0][3],
                        -item[0][1],
                        item[1],
                    ),
                )
            else:
                ranked_fields = all_scored_fields
            matched_fields = [item[2] for item in ranked_fields]

        tasks_out = matched_tasks[:limit]
        fields_out = matched_fields[:limit]
        truncated = (len(matched_tasks) > limit) or (len(matched_fields) > limit)

        summary_parts = []
        if tasks_out:
            task_str = '、'.join(
                f"{t['task']}({t['display_name']})" if t['display_name'] != t['task'] else t['task']
                for t in tasks_out
            )
            summary_parts.append(f'任务：{task_str}')
        if fields_out:
            field_str = '、'.join(
                f"{f['path']}({f['display_name']})" if f['display_name'] != f['path'].split('.')[-1] else f['path']
                for f in fields_out
            )
            summary_parts.append(f'配置项：{field_str}')

        if summary_parts:
            summary = '\n'.join(summary_parts)
            if truncated:
                summary += '\n（结果已截断，可缩小关键词或调大 limit）'
        else:
            summary = f'未找到与「{query}」匹配的任务或配置项；可改用更短的关键词或英文标识'

        return ToolResult({
            'status': 'success',
            'query': raw_query,
            'tasks': tasks_out,
            'fields': fields_out,
            'truncated': truncated,
        }, summary)

    def _build_config_field(self, task, group_name, arg_name, metadata, value, translations, dynamic_options):
        group_i18n = self._group_i18n(translations, task, group_name)
        arg_i18n = group_i18n.get(arg_name) if isinstance(group_i18n, dict) else {}
        if not isinstance(arg_i18n, dict):
            arg_i18n = {}
        default = metadata.get('value')
        raw_type = str(metadata.get('type', 'input'))
        path = f'{task}.{group_name}.{arg_name}'
        is_bool = raw_type == 'checkbox' or isinstance(default, bool)
        if is_bool:
            field_type = 'boolean'
            options = [True, False]
            option_labels = {
                'True': str(arg_i18n.get('True', '是')),
                'False': str(arg_i18n.get('False', '否')),
            }
        else:
            field_type = raw_type
            dyn = dynamic_options.get(path)
            options = list(dyn) if dyn is not None else metadata.get('option')
            option_labels = {
                str(opt): str(arg_i18n.get(str(opt), str(opt)))
                for opt in (options or [])
            }
        writable = (
            group_name != 'Storage'
            and metadata.get('display') not in READ_ONLY_DISPLAY
            and metadata.get('type') not in READ_ONLY_FIELDS
        )
        return {
            'path': path,
            'display_name': str(arg_i18n.get('name', arg_name)),
            'value': value,
            'default': default,
            'type': field_type,
            'writable': bool(writable),
            'options': options,
            'option_labels': option_labels,
            'validation': metadata.get('validate'),
            'help': str(arg_i18n.get('help', '')),
        }

    def tool_get_config(self, arguments):
        if arguments.get('task') and arguments.get('path'):
            raise ApiError(
                'INVALID_PARAMS',
                'task 与 path 不能同时提供',
                {'field': 'task/path', 'rule': 'mutually_exclusive'},
            )
        instance = arguments.get('instance')
        if instance is None:
            names = self.configs.names() if hasattr(self.configs, 'names') else []
            if names:
                instance = names[0]
                data, revision = self.configs.read(instance)
            else:
                instance = 'template'
                data = copy.deepcopy(getattr(self.configs, 'template', {}))
                revision = '0' * 64
        else:
            data, revision = self.configs.read(instance)
        data.pop('_stockInstance', None)

        translations = self._safe_translations()
        dynamic_options = {}
        if hasattr(self.configs, '_dynamic_options'):
            try:
                candidate = self.configs._dynamic_options(data)
                if isinstance(candidate, dict):
                    dynamic_options = candidate
            except Exception:
                dynamic_options = {}

        include_readonly = bool(arguments.get('include_readonly', False))
        raw_target = arguments.get('path') or arguments.get('task')

        if not raw_target:
            task_i18n_map = translations.get('Task') if isinstance(translations.get('Task'), dict) else {}
            tasks_overview = []
            for task, task_args in self.configs.args.items():
                if not isinstance(task_args, dict):
                    continue
                task_data = data.get(task) if isinstance(data.get(task), dict) else {}
                sched = task_data.get('Scheduler') if isinstance(task_data.get('Scheduler'), dict) else {}
                next_run = str(sched['NextRun']) if sched.get('NextRun') is not None else None
                tasks_overview.append({
                    'task': task,
                    'display_name': str((task_i18n_map.get(task) or {}).get('name', task)),
                    'enabled': bool(sched.get('Enable', False)),
                    'next_run': next_run,
                })
            payload = {
                'status': 'success',
                'instance': instance,
                'revision': revision,
                'target': None,
                'kind': 'overview',
                'tasks': tasks_overview,
            }
            enabled_names = [t['task'] for t in tasks_overview if t['enabled']]
            summary = (
                f"已读取 {instance} 任务概览（共 {len(tasks_overview)} 个任务，已启用 {len(enabled_names)} 个），"
                f"revision={revision}"
            )
            return ToolResult(payload, summary)

        parts = raw_target.split('.')
        task = parts[0]
        task_args = self.configs.args.get(task)
        if not isinstance(task_args, dict):
            raise ApiError('NOT_FOUND', f'任务不存在：{task}')

        if len(parts) == 1:
            groups_out = {}
            for group_name, fields in task_args.items():
                if not isinstance(fields, dict):
                    continue
                if group_name == 'Storage' and not include_readonly:
                    continue
                group_i18n = self._group_i18n(translations, task, group_name)
                group_info = group_i18n.get('_info') if isinstance(group_i18n.get('_info'), dict) else {}
                args_out = {}
                for arg_name, metadata in fields.items():
                    if not isinstance(metadata, dict):
                        continue
                    val = ((data.get(task) or {}).get(group_name) or {}).get(arg_name, metadata.get('value'))
                    field_obj = self._build_config_field(
                        task, group_name, arg_name, metadata, val, translations, dynamic_options
                    )
                    if not include_readonly and not field_obj['writable']:
                        continue
                    args_out[arg_name] = field_obj
                if args_out or include_readonly:
                    groups_out[group_name] = {
                        'display_name': str(group_info.get('name', group_name)),
                        'help': str(group_info.get('help', '')),
                        'arguments': args_out,
                    }
            payload = {
                'status': 'success',
                'instance': instance,
                'revision': revision,
                'target': task,
                'kind': 'task',
                'groups': groups_out,
            }
            field_count = sum(len(g['arguments']) for g in groups_out.values())
            summary = f"已读取 {instance} 任务 {task}（{len(groups_out)} 个组，{field_count} 个字段），revision={revision}"
            return ToolResult(payload, summary)

        if len(parts) == 2:
            group_name = parts[1]
            fields = task_args.get(group_name)
            if not isinstance(fields, dict):
                raise ApiError('NOT_FOUND', f'配置组不存在：{raw_target}')
            group_i18n = self._group_i18n(translations, task, group_name)
            group_info = group_i18n.get('_info') if isinstance(group_i18n.get('_info'), dict) else {}
            args_out = {}
            if group_name != 'Storage' or include_readonly:
                for arg_name, metadata in fields.items():
                    if not isinstance(metadata, dict):
                        continue
                    val = ((data.get(task) or {}).get(group_name) or {}).get(arg_name, metadata.get('value'))
                    field_obj = self._build_config_field(
                        task, group_name, arg_name, metadata, val, translations, dynamic_options
                    )
                    if not include_readonly and not field_obj['writable']:
                        continue
                    args_out[arg_name] = field_obj
            groups_out = {
                group_name: {
                    'display_name': str(group_info.get('name', group_name)),
                    'help': str(group_info.get('help', '')),
                    'arguments': args_out,
                }
            }
            payload = {
                'status': 'success',
                'instance': instance,
                'revision': revision,
                'target': raw_target,
                'kind': 'group',
                'groups': groups_out,
            }
            summary = f"已读取 {instance} 配置组 {raw_target}（{len(args_out)} 个字段），revision={revision}"
            return ToolResult(payload, summary)

        group_name, arg_name = parts[1], parts[2]
        fields = task_args.get(group_name)
        metadata = fields.get(arg_name) if isinstance(fields, dict) else None
        if not isinstance(metadata, dict):
            raise ApiError('NOT_FOUND', f'配置路径不存在：{raw_target}')
        val = ((data.get(task) or {}).get(group_name) or {}).get(arg_name, metadata.get('value'))
        field_obj = self._build_config_field(
            task, group_name, arg_name, metadata, val, translations, dynamic_options
        )
        payload = {
            'status': 'success',
            'instance': instance,
            'revision': revision,
            'target': raw_target,
            'kind': 'argument',
            'argument': field_obj,
        }
        summary = (
            f"已读取 {instance} 配置 {raw_target}（{field_obj['display_name']}）= "
            f"{describe(field_obj['value'])}，writable={field_obj['writable']}，revision={revision}"
        )
        return ToolResult(payload, summary)

    def tool_patch_config(self, arguments):
        instance = arguments['instance']
        before, _ = self.configs.read(instance)
        revision = arguments.get('revision')
        changes_map = arguments['changes']
        changes = [ConfigChange(path=path, value=value) for path, value in changes_map.items()]
        dry_run = bool(arguments.get('dry_run', False))
        result = self.configs.patch(
            instance, revision, changes,
            require_revision=(revision is not None), dry_run=dry_run,
        )
        diff = [{
            'path': path,
            'before': self.at_path(before, path),
            'after': self.at_path(result['values'], path),
        } for path in changes_map]
        payload = {
            'status': 'success',
            'instance': instance,
            'revision': result['revision'],
            'dry_run': dry_run,
            'changes': diff,
        }
        pairs = brief([f"{item['path']}: {describe(item['before'])} → {describe(item['after'])}"
                       for item in diff], 5)
        summary = (
            f'校验通过，未写入 {len(diff)} 项配置（revision 仍为 {result["revision"]}）：{pairs}'
            if dry_run else
            f'已原子提交 {len(diff)} 项配置（新 revision={result["revision"]}）：{pairs}'
        )
        return ToolResult(payload, summary)

    def tool_set_task_schedule(self, arguments):
        instance, task = arguments['instance'], arguments['task']
        task_args = self.configs.args.get(task)
        if not isinstance(task_args, dict):
            raise ApiError('NOT_FOUND', f'任务不存在：{task}')
        if not isinstance(task_args.get('Scheduler'), dict):
            from module.submodule.utils import get_available_func
            if task in get_available_func():
                raise ApiError(
                    'TASK_NOT_SCHEDULABLE',
                    f'任务 {task} 为独立辅助工具，没有 Scheduler 调度组；请改用 azurpilot_run_task 直接运行',
                    {'task': task, 'use_tool': 'azurpilot_run_task'},
                )
            raise ApiError(
                'TASK_NOT_SCHEDULABLE',
                f'任务 {task} 没有 Scheduler 调度组，无法设置调度计划',
                {'task': task},
            )
        _, revision = self.configs.read(instance)
        changes = []
        if 'enabled' in arguments:
            changes.append(ConfigChange(path=f'{task}.Scheduler.Enable', value=arguments['enabled']))
        if 'next_run' in arguments:
            changes.append(ConfigChange(path=f'{task}.Scheduler.NextRun', value=arguments['next_run']))
        result = self.configs.patch(instance, revision, changes, require_revision=True)
        scheduler = result['values'][task]['Scheduler']
        overview = self.runtime.overview(instance)
        running = any(item['name'] == task and item['state'] == 'running' for item in overview['tasks'])
        payload = {'status': 'success', 'instance': instance, 'task': task,
                   'enabled': scheduler['Enable'], 'next_run': str(scheduler['NextRun']),
                   'scheduled': scheduler['Enable'], 'running': running, 'revision': result['revision']}
        return ToolResult(
            payload,
            f"任务 {task} 已更新调度安排：enabled={scheduler['Enable']}, "
            f"next_run={scheduler['NextRun']}, 已排入调度={payload['scheduled']}, "
            f"正在执行={running}；不表示任务已执行完成")

    def tool_run_task(self, arguments):
        from module.submodule.utils import get_available_func

        instance = arguments['instance']
        task = arguments['task']
        start_if_stopped = bool(arguments.get('start_if_stopped', True))

        overview = self.runtime.overview(instance)
        if overview['status'] == 'updating':
            raise ApiError(
                'UPDATE_BUSY',
                '实例正在更新中，请等待更新完成后再运行任务',
                {'instance': instance, 'instance_status': 'updating'},
            )

        standalone_funcs = set(get_available_func())
        task_args = self.configs.args.get(task)
        has_scheduler = isinstance(task_args, dict) and isinstance(task_args.get('Scheduler'), dict)
        is_standalone = task in standalone_funcs

        if task_args is None and not is_standalone:
            raise ApiError('NOT_FOUND', f'任务不存在：{task}', {'task': task})
        if not has_scheduler and not is_standalone:
            raise ApiError(
                'INVALID_PARAMS',
                f'「{task}」属于纯配置容器，不可直接运行（无 Scheduler 且非独立辅助工具）',
                {'field': 'task', 'rule': 'runnable'},
            )

        other_pending_tasks = [
            item['name'] for item in overview.get('tasks') or []
            if item['name'] != task and item.get('state') in ('running', 'pending')
        ]

        if is_standalone and not has_scheduler:
            if overview['status'] == 'running':
                running_now = next(
                    (t['name'] for t in overview.get('tasks') or [] if t.get('state') == 'running'), None
                )
                raise ApiError(
                    'INSTANCE_RUNNING',
                    f'实例 {instance} 正在运行，独立辅助工具 {task} 需在实例停止后启动',
                    {'instance': instance, 'instance_status': 'running', 'current_task': running_now},
                )
            new_overview = self.runtime.start(instance, task)
            execution_mode = 'standalone'
            next_run = None
        elif is_standalone and has_scheduler and overview['status'] != 'running' and start_if_stopped:
            new_overview = self.runtime.start(instance, task)
            execution_mode = 'standalone'
            next_run = None
        else:
            scheduler_args = task_args['Scheduler']
            enable_meta = scheduler_args.get('Enable') or {}
            enable_writable = (
                enable_meta.get('display') not in READ_ONLY_DISPLAY
                and enable_meta.get('type') not in READ_ONLY_FIELDS
            )
            next_run_default = (scheduler_args.get('NextRun') or {}).get('value') or '2020-01-01 00:00:00'
            changes = [ConfigChange(path=f'{task}.Scheduler.NextRun', value=next_run_default)]
            if enable_writable:
                changes.insert(0, ConfigChange(path=f'{task}.Scheduler.Enable', value=True))
            patched = self.configs.patch(instance, None, changes, require_revision=False)
            next_run = str(patched['values'][task]['Scheduler'].get('NextRun', next_run_default))
            if overview['status'] == 'running':
                new_overview = self.runtime.overview(instance)
                execution_mode = 'scheduled_next'
            elif start_if_stopped:
                new_overview = self.runtime.start(instance)
                execution_mode = 'scheduled_and_started'
            else:
                new_overview = self.runtime.overview(instance)
                execution_mode = 'scheduled_pending_start'

        current_task = next(
            (item['name'] for item in new_overview.get('tasks') or [] if item.get('state') == 'running'),
            None,
        )
        payload = {
            'status': 'success',
            'instance': instance,
            'task': task,
            'execution_mode': execution_mode,
            'triggered': True,
            'instance_status': new_overview['status'],
            'current_task': current_task,
            'next_run': next_run,
            'other_pending_tasks': other_pending_tasks,
        }
        if execution_mode == 'standalone':
            summary = f'已启动独立工具任务 {task}（实例={instance}，状态={new_overview["status"]}）'
        else:
            pending_note = (
                f"；注意其他待执行/运行中任务 {brief(other_pending_tasks, 6)} 可能按优先级先于 {task} 执行"
                if other_pending_tasks else ''
            )
            summary = (
                f"已将 {task} 设为立即调度（mode={execution_mode}，next_run={next_run}，"
                f"实例状态={new_overview['status']}，当前任务={current_task or '无'}）"
                f"{pending_note}；调度任务完成后调度循环会保持运行，不会单次自动停止"
            )
        return ToolResult(payload, summary)

    def tool_get_logs(self, arguments):
        instance = arguments['instance']
        after = arguments.get('after', 0)
        mode = arguments.get('mode')
        if mode is None:
            mode = 'cursor' if after > 0 else 'tail'
        level = arguments.get('level')
        min_severity = LOG_LEVEL_ORDER.get(level, 0) if level else 0
        keyword = (arguments.get('keyword') or '').casefold()
        limit = arguments.get('limit', 50)

        snapshot = self._read_logs_with_fallback(instance, after=after, mode=mode)
        source = snapshot['source']
        filtered = [
            entry for entry in snapshot['entries']
            if LOG_LEVEL_ORDER.get(entry.get('level', 'INFO'), 20) >= min_severity
            and (not keyword or keyword in entry.get('text', '').casefold())
        ]
        if mode == 'tail':
            entries = filtered[-limit:]
            has_more = len(filtered) > limit
            next_cursor = snapshot['cursor']
        else:
            entries = filtered[:limit]
            has_more = len(filtered) > limit
            next_cursor = entries[-1]['id'] if has_more and entries else snapshot['cursor']

        payload = {
            'status': 'success',
            'instance': instance,
            'source': source,
            'next_cursor': next_cursor,
            'reset': snapshot['reset'],
            'has_more': has_more,
            'entries': entries,
        }
        header = (
            f"日志（{instance}，来源={source}，模式={mode}，返回 {len(entries)} 条，"
            f"next_cursor={next_cursor}{'，还有更多' if has_more else ''}）"
        )
        if not entries:
            summary = f'{header}：无匹配日志'
        else:
            lines = []
            total_chars = 0
            for entry in reversed(entries):
                line = f"[{entry['id']}] {entry['level']} | {entry['text']}"
                if len(line) > 1000:
                    line = line[:997] + '...'
                if total_chars + len(line) + 1 > 6000 and lines:
                    break
                lines.append(line)
                total_chars += len(line) + 1
            lines.reverse()
            omitted = len(entries) - len(lines)
            prefix = f'（摘要省略前 {omitted} 条较旧日志）\n' if omitted > 0 else ''
            summary = f'{header}\n{prefix}' + '\n'.join(lines)
        return ToolResult(payload, summary)

    def _collect_diagnose(self, arguments):
        self.initialize()
        instance = arguments['instance']
        log_lines = arguments.get('log_lines', 30)
        overview = self.runtime.overview(instance)
        data, _ = self.configs.read(instance)
        instance_status = overview['status']
        all_tasks = overview.get('tasks') or []
        current_task = next((t['name'] for t in all_tasks if t.get('state') == 'running'), None)
        device_lease = self.active_lease(instance, instance_status)

        now_dt = current_time()
        overdue_cutoff = (now_dt - timedelta(minutes=15)).isoformat(sep=' ')
        running_count = sum(1 for t in all_tasks if t.get('state') == 'running')
        pending_count = sum(1 for t in all_tasks if t.get('state') == 'pending')
        waiting_count = sum(1 for t in all_tasks if t.get('state') == 'waiting')
        overdue_pending = [
            t['name'] for t in all_tasks
            if t.get('state') == 'pending' and str(t.get('nextRun', '')).replace('T', ' ') < overdue_cutoff
        ]
        schedule_summary = {
            'total_enabled': len(all_tasks),
            'running': running_count,
            'pending': pending_count,
            'waiting': waiting_count,
            'overdue_pending_tasks': overdue_pending,
        }

        alas = data.get('Alas') if isinstance(data.get('Alas'), dict) else {}
        emulator = alas.get('Emulator') if isinstance(alas.get('Emulator'), dict) else {}
        error_cfg = alas.get('Error') if isinstance(alas.get('Error'), dict) else {}
        config_summary = {
            'serial': emulator.get('Serial'),
            'package_name': emulator.get('PackageName'),
            'server_name': emulator.get('ServerName'),
            'screenshot_method': emulator.get('ScreenshotMethod'),
            'control_method': emulator.get('ControlMethod'),
            'handle_error': error_cfg.get('HandleError'),
            'save_error': error_cfg.get('SaveError'),
            'task_restart_limit': error_cfg.get('TaskRestartLimit'),
        }

        log_snapshot = self._read_logs_with_fallback(instance, after=0, mode='tail')
        all_entries = log_snapshot['entries']
        recent_logs = all_entries[-log_lines:]
        recent_errors = [e for e in all_entries if e.get('level') in ('ERROR', 'CRITICAL')][-10:]

        preview_cached = False
        try:
            preview = self.runtime.capture(instance)
            preview_cached = bool(isinstance(preview, dict) and preview.get('image'))
        except Exception:
            preview_cached = False

        return {
            'instance': instance,
            'instance_status': instance_status,
            'current_task': current_task,
            'device_lease': device_lease,
            'schedule_summary': schedule_summary,
            'config_summary': config_summary,
            'recent_errors': recent_errors,
            'recent_logs': recent_logs,
            'preview_cached': preview_cached,
        }

    async def _run_diagnose_probe_async(self, instance: str, preview_cached: bool) -> dict:
        try:
            raw = await self.devices.run(
                self._run_device_op, 'diagnose_probe', instance, {},
                timeout=DEVICE_TIMEOUTS['diagnose_probe'] + 30,
            )
            return self._normalize_probe(raw, preview_cached)
        except DeviceCleanupError:
            raise
        except ApiError as exc:
            if exc.code == 'SERVICE_STOPPING':
                raise
            return {
                'ok': False,
                'reachable': False,
                'adb_devices': [],
                'display_size': None,
                'foreground_window': None,
                'screenshot_ok': False,
                'backend': None,
                'preview_cached': preview_cached,
                'error': {'code': exc.code, 'message': exc.message},
            }

    @staticmethod
    def _normalize_probe(raw: dict, preview_cached: bool) -> dict:
        err = raw.get('error')
        if isinstance(err, dict):
            err = {'code': str(err.get('code') or 'DEVICE_PROBE_FAILED'),
                   'message': str(err.get('message') or '')}
        else:
            err = None
        return {
            'ok': bool(raw.get('ok')),
            'reachable': bool(raw.get('reachable')),
            'adb_devices': [str(d) for d in (raw.get('adb_devices') or [])],
            'display_size': raw.get('display_size'),
            'foreground_window': raw.get('foreground_window'),
            'screenshot_ok': bool(raw.get('screenshot_ok', False)),
            'backend': raw.get('backend'),
            'preview_cached': bool(preview_cached),
            'error': err,
        }

    def _finalize_diagnose(self, collected: dict, probe: dict | None) -> ToolResult:
        findings = []
        status = collected['instance_status']
        if status == 'error':
            findings.append({
                'severity': 'error',
                'code': 'INSTANCE_ERROR',
                'message': '实例当前处于异常停止（error）状态',
                'suggestion': '检查 recent_errors 后可调用 azurpilot_restart_instance 恢复运行',
            })
        elif status == 'updating':
            findings.append({
                'severity': 'warning',
                'code': 'INSTANCE_UPDATING',
                'message': '实例当前正在更新中',
                'suggestion': '等待更新结束后再执行启动、重启或运行任务操作',
            })
        if collected['device_lease'] is not None:
            findings.append({
                'severity': 'info',
                'code': 'DEVICE_LEASE_ACTIVE',
                'message': f"设备控制租约生效中（lease_id={collected['device_lease']['lease_id']}）",
                'suggestion': '调试结束后可调用 azurpilot_release_device_control 释放租约并重启调度器',
            })
        if collected['recent_errors']:
            findings.append({
                'severity': 'error',
                'code': 'RECENT_LOG_ERRORS',
                'message': f"日志中存在 {len(collected['recent_errors'])} 条近期 ERROR/CRITICAL 记录",
                'suggestion': '查看 recent_errors 详情或调用 azurpilot_get_logs 定位异常原因',
            })
        overdue = collected['schedule_summary']['overdue_pending_tasks']
        if overdue:
            findings.append({
                'severity': 'warning',
                'code': 'OVERDUE_PENDING_TASKS',
                'message': f"存在 {len(overdue)} 个已到点但积压待执行的任务：{brief(overdue, 5)}",
                'suggestion': '若实例已停止可调用 azurpilot_start_instance，若运行中则按优先级依次执行',
            })
        if collected['config_summary'].get('handle_error') is False:
            findings.append({
                'severity': 'warning',
                'code': 'HANDLE_ERROR_DISABLED',
                'message': 'Alas.Error.HandleError 已关闭，异常时可能无法自动恢复',
                'suggestion': '建议在 Alas.Error.HandleError 启用异常处理',
            })
        if probe is not None:
            if not probe['ok']:
                err = probe.get('error') or {}
                findings.append({
                    'severity': 'error',
                    'code': err.get('code') or 'DEVICE_PROBE_FAILED',
                    'message': f"设备只读探测未通过：{err.get('message') or '设备不可达或截图失败'}",
                    'suggestion': '检查模拟器是否运行与 Serial 配置，必要时调用 azurpilot_restart_adb 或 azurpilot_restart_emulator',
                })
            else:
                findings.append({
                    'severity': 'info',
                    'code': 'DEVICE_PROBE_OK',
                    'message': f"设备连接与截图探测正常（分辨率 {probe.get('display_size') or '未知'}）",
                    'suggestion': '设备链路正常，无需额外恢复操作',
                })
        if not findings:
            findings.append({
                'severity': 'info',
                'code': 'HEALTHY',
                'message': '实例状态、调度队列与日志未发现异常',
                'suggestion': '可继续正常调度或按需执行任务',
            })

        payload = {
            'status': 'success',
            'instance': collected['instance'],
            'instance_status': status,
            'current_task': collected['current_task'],
            'device_lease': collected['device_lease'],
            'schedule_summary': collected['schedule_summary'],
            'config_summary': collected['config_summary'],
            'recent_errors': collected['recent_errors'],
            'recent_logs': collected['recent_logs'],
            'device_probe': probe,
            'findings': findings,
        }
        findings_text = '；'.join(f"[{f['severity']}] {f['message']}" for f in findings[:4])
        summary = (
            f"诊断 {collected['instance']}：状态={status}，当前任务={collected['current_task'] or '无'}，"
            f"近期错误={len(collected['recent_errors'])} 条；发现：{findings_text}"
        )
        return ToolResult(payload, summary)

    def tool_diagnose(self, arguments):
        """同步诊断入口（供直接单元测试调用）；异步服务走 call() 以隔离设备槽位。"""
        collected = self._collect_diagnose(arguments)
        probe = None
        if arguments.get('include_device'):
            try:
                raw = self._run_device_op('diagnose_probe', arguments['instance'], {})
                probe = self._normalize_probe(raw, collected['preview_cached'])
            except DeviceCleanupError:
                raise
            except ApiError as exc:
                if exc.code == 'SERVICE_STOPPING':
                    raise
                probe = {
                    'ok': False,
                    'reachable': False,
                    'adb_devices': [],
                    'display_size': None,
                    'foreground_window': None,
                    'screenshot_ok': False,
                    'backend': None,
                    'preview_cached': collected['preview_cached'],
                    'error': {'code': exc.code, 'message': exc.message},
                }
        return self._finalize_diagnose(collected, probe)

    def tool_get_statistics(self, arguments):
        from module.mcp import statistics as statistics_tools
        statistics_tools.validate_statistics_arguments(arguments)
        category = arguments['category']
        if category == 'overview':
            payload, summary = statistics_tools.build_overview(self.runtime, arguments)
        else:
            payload, summary = statistics_tools.build_report(self.configs, self.runtime, arguments)
        return ToolResult(payload, summary)

    def tool_get_resource_flows(self, arguments):
        from module.mcp import statistics as statistics_tools
        payload, summary = statistics_tools.build_flows(self.configs, arguments)
        return ToolResult(payload, summary)

    def tool_get_statistics_schema(self, arguments):
        from module.mcp import statistics as statistics_tools
        payload = statistics_tools.catalog_payload(arguments.get('category'))
        return ToolResult(payload, statistics_tools.catalog_summary(payload))

    def tool_acquire_device_control(self, arguments):
        instance = arguments['instance']
        ttl = arguments.get('ttl_seconds', LEASE_TTL_SECONDS)
        overview = self.runtime.overview(instance)
        if overview['status'] == 'running':
            raise ApiError('DEVICE_IN_USE', '该实例的调度器仍在运行，无法接管设备',
                           {'instance_status': 'running',
                            'hint': '先调用 azurpilot_stop_instance 停止实例，再重新获取接管'})
        now = time.time()
        with self.lease_lock:
            lease = self.leases.get(instance)
            already_held = lease is not None and lease.expires_at > now
            if already_held:
                lease.expires_at = now + ttl
                lease.ttl_seconds = ttl
            else:
                lease = DeviceLease(uuid.uuid4().hex, instance,
                                    datetime.now(timezone.utc).isoformat(), now + ttl, ttl)
                self.leases[instance] = lease
        payload = {'status': 'success', 'instance': instance, 'lease_id': lease.id,
                   'ttl_seconds': ttl,
                   'expires_at': datetime.fromtimestamp(
                       lease.expires_at, timezone.utc).isoformat(),
                   'already_held': already_held,
                   'instance_status': overview['status']}
        summary = (f"已接管 {instance} 设备，lease_id={lease.id}，有效期 {ttl} 秒"
                   + ('（复用已有租约并续期）' if already_held else '')
                   + '；先 observe_device 取 frame_id，再做坐标操作')
        return ToolResult(payload, summary)

    def tool_release_device_control(self, arguments):
        instance, lease_id = arguments['instance'], arguments['lease_id']
        with self.lease_lock:
            lease = self.leases.get(instance)
            if lease is None or lease.id != lease_id:
                raise ApiError('LEASE_NOT_HELD',
                               '没有与该 lease_id 匹配的租约，可能已释放、过期或被调度器收回')
            del self.leases[instance]
        return ToolResult(
            {'status': 'success', 'instance': instance, 'lease_id': lease_id, 'released': True},
            f'已释放 {instance} 的设备租约 {lease_id}；输入类工具不再可用')

    def tool_get_operation(self, arguments):
        operation = self.operations.get(arguments['operation_id'])
        if operation.tool == 'azurpilot_update_application' and operation.status == 'pending':
            status = update_service.status()
            if status.get('error'):
                error = {'code': 'UPDATE_FAILED', 'message': status['error'],
                         'retryable': False, 'outcome_certain': True}
                self.operations.fail(operation, {'error': error})
            elif not status.get('busy'):
                result = operation.result or ToolResult(
                    {'status': 'pending', 'accepted': True, 'update_completed': False}, '更新已接受')
                result.payload.update(status='success', update_completed=True)
                result.summary = '应用更新流程已结束'
                self.operations.succeed(operation, result)
            operation = self.operations.get(arguments['operation_id'])
        view = operation.view()
        return ToolResult({'status': 'success', 'operation': view},
                          f"操作 {operation.id[:8]} 状态：{operation.status}")

    def tool_start_instance(self, arguments):
        overview = self.runtime.start(arguments['instance'])
        running = next((task['name'] for task in overview['tasks'] if task['state'] == 'running'), None)
        return ToolResult({'status': 'success', 'instance': arguments['instance'],
                           'instance_status': overview['status'], 'current_task': running},
                          f"实例 {arguments['instance']} 已启动")

    def tool_stop_instance(self, arguments):
        overview = self.runtime.stop(arguments['instance'])
        return ToolResult({'status': 'success', 'instance': arguments['instance'],
                           'instance_status': overview['status'], 'current_task': None},
                          f"实例 {arguments['instance']} 已确认停止")

    def tool_restart_instance(self, arguments):
        instance = arguments['instance']
        overview = self.runtime.restart(instance)
        running = next((task['name'] for task in overview.get('tasks') or []
                        if task.get('state') == 'running'), None)
        payload = {
            'status': 'success',
            'instance': instance,
            'was_running': bool(overview.get('was_running')),
            'previous_status': overview.get('previous_status', 'stopped'),
            'instance_status': overview['status'],
            'current_task': running,
        }
        return ToolResult(
            payload,
            f"实例 {instance} 已安全重启（原状态={payload['previous_status']}，"
            f"当前={payload['instance_status']}，当前任务={running or '无'}）",
        )

    def tool_update_application(self, arguments):
        if State.restart_event is None or State.dependency_sync_event is None:
            raise ApiError('UPDATE_UNAVAILABLE', '独立 MCP 或未启用监督重启的服务不支持安全更新，请通过 WebUI 更新')
        result = update_service.start('apply')
        if not result.get('accepted'):
            raise ApiError('UPDATE_FAILED', '更新请求未被接受')
        return ToolResult({'status': 'pending', 'accepted': True, 'update_completed': False},
                          '应用更新请求已接受，尚未完成；请查询操作状态')

    def tool_clear_scheduler_queue(self, arguments):
        """仅供旧兼容端点使用；新契约要求明确指定任务。"""
        data, _ = self.configs.read(arguments['instance'])
        cleared, retained = [], []
        for task, groups in data.items():
            if not isinstance(groups, dict) or not groups.get('Scheduler', {}).get('Enable', False):
                continue
            try:
                self.configs.validate(f'{task}.Scheduler.Enable', False)
            except ApiError as exc:
                if exc.code not in ('READ_ONLY', 'NOT_FOUND'):
                    raise
                retained.append(task)
            else:
                cleared.append(task)
        if cleared:
            _, revision = self.configs.read(arguments['instance'])
            changes = [ConfigChange(path=f'{task}.Scheduler.Enable', value=False) for task in cleared]
            self.configs.patch(arguments['instance'], revision, changes, require_revision=True)
        return ToolResult({'status': 'success', 'cleared': cleared, 'retained': retained},
                          f'兼容操作已停用 {len(cleared)} 个任务，保留 {len(retained)} 个只读任务')
