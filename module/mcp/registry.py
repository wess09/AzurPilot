"""AzurPilot MCP 工具的单一注册表与兼容名称映射。

默认端点只暴露 28 个常驻 ``azurpilot_`` 工具；旧名称仅在显式创建的兼容应用中登记。
"""
from dataclasses import dataclass
from typing import Any

from mcp.types import Tool, ToolAnnotations

from module.mcp.device_contract import KEYCODES, MAX_COORDINATE, MAX_SHELL_ARGUMENTS
from module.statistics.metric_catalog import CATEGORY_ORDER, STATISTICS_CATEGORIES


INSTANCE = {"type": "string", "minLength": 1, "maxLength": 64}
TASK = {"type": "string", "minLength": 1, "maxLength": 80}
REVISION = {"type": "string", "pattern": r"^[0-9a-f]{64}$"}
REQUEST_ID = {"type": "string", "minLength": 1, "maxLength": 128,
              "pattern": r"^[A-Za-z0-9_.:-]+$"}
LEASE_ID = {"type": "string", "pattern": r"^[0-9a-f]{32}$"}
FRAME_ID = {"type": "string", "pattern": r"^[0-9a-f]{32}$"}
COORDINATE = {"type": "integer", "minimum": 0, "maximum": MAX_COORDINATE}
# 坐标操作共用同一套观测帧语义：可携带 frame_id，尺寸或方向变化即拒绝执行。
FRAME_REFERENCE = {"type": "string", "pattern": r"^[0-9a-f]{32}$",
                   "description": "可选，azurpilot_observe_device 返回的 frame_id；"
                                  "用于确认坐标仍属于当前画面"}
VERIFY = {"type": "boolean", "default": True,
          "description": "动作后是否再采集一帧并比对画面变化，默认 true；为 true 时直接附带最新截图"}
# 配置值可以是任意 JSON 类型。这里不用布尔 Schema（true/false），因为部分 MCP
# 客户端的 tools/list 校验器要求 properties 下的每一项都是对象形式的 Schema。
ANY_JSON = {"type": ["string", "number", "boolean", "object", "array", "null"]}
NEXT_STEP = {
    "type": "object",
    "properties": {
        "tool": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["tool", "reason"],
    "additionalProperties": False,
}


def object_schema(properties=None, required=()):
    """生成拒绝未知字段的对象 Schema。"""
    return {
        "type": "object",
        "properties": properties or {},
        "required": list(required),
        "additionalProperties": False,
    }


def input_schema(properties=None, required=()):
    return object_schema(properties, required)


ERROR_SCHEMA = object_schema({
    "code": {"type": "string"},
    "message": {"type": "string"},
    "retryable": {"type": "boolean"},
    "outcome_certain": {"type": "boolean"},
    "details": ANY_JSON,
}, ["code", "message", "retryable", "outcome_certain"])

# MCP 只有一份 outputSchema，客户端会用它同时校验成功与 isError=true 的
# structuredContent。失败信封若不含在声明里，客户端会以 -32602 拒绝整个响应，
# AI 反而拿不到错误码和下一步建议。
COMMON_OUTPUT = {
    "error": ERROR_SCHEMA,
    "next_step": NEXT_STEP,
    "operation_id": {"type": "string", "minLength": 32, "maxLength": 32},
    "deduplicated": {"type": "boolean"},
}


def output_schema(properties, pending=False):
    """声明成功、pending 与失败三类返回形状，供客户端校验结构化内容。"""
    pending = pending or "operation_id" in properties
    statuses = ["success", "pending", "failed"] if pending else ["success", "failed"]
    return object_schema({
        "status": {"type": "string", "enum": statuses},
        **COMMON_OUTPUT, **properties,
    }, ["status"])


def write_properties(properties, pending=False):
    return {
        "operation_id": {"type": "string", "minLength": 32, "maxLength": 32},
        "deduplicated": {"type": "boolean"},
        "next_step": NEXT_STEP,
        **properties,
    }


def control_properties(extra=None):
    """设备控制类工具的统一返回：命令已下发、画面已变化、任务已完成分开表达。"""
    return {
        "instance": INSTANCE,
        "lease_id": LEASE_ID,
        "command_dispatched": {
            "type": "boolean",
            "description": "输入命令已被设备接受，不代表界面已响应或任务已完成",
        },
        "frame_changed": {
            "type": ["boolean", "null"],
            "description": "动作前后画面是否变化；null 表示本次未验证",
        },
        "frame_difference": {
            "type": ["number", "null"],
            "description": "动作前后 32×32 灰度平均差，范围 0-255",
        },
        "frame_id": {
            "type": ["string", "null"],
            "description": "动作后采集的观测帧，可作为下一步坐标操作的 frame_id",
        },
        "width": {
            "type": ["integer", "null"],
            "description": "动作后截图宽度（像素）",
        },
        "height": {
            "type": ["integer", "null"],
            "description": "动作后截图高度（像素）",
        },
        "orientation": {
            "type": ["string", "null"],
            "enum": ["portrait", "landscape", None],
            "description": "动作后画面方向",
        },
        "mime_type": {
            "type": ["string", "null"],
            "enum": ["image/jpeg", None],
            "description": "附带校验截图的 MIME 类型（图像仅在 content images 中返回）",
        },
        "observation_verified": {
            "type": "boolean",
            "description": "操作前是否用 frame_id 校验过画面尺寸与方向",
        },
        "detail": {"type": "object", "description": "本次动作的实际参数与后端"},
        **(extra or {}),
    }


LEASE_VIEW_SCHEMA = object_schema({
    "lease_id": LEASE_ID,
    "instance": INSTANCE,
    "created_at": {"type": "string"},
    "expires_at": {"type": "string"},
    "ttl_seconds": {"type": "integer"},
}, ["lease_id", "instance", "created_at", "expires_at", "ttl_seconds"])

LOG_ENTRY_SCHEMA = object_schema({
    "id": {"type": "integer", "minimum": 1},
    "level": {"type": "string"},
    "text": {"type": "string"},
}, ["id", "level", "text"])

SCHEDULE_ITEM_SCHEMA = object_schema({
    "task": TASK,
    "display_name": {"type": "string"},
    "next_run": {"type": "string"},
    "state": {"type": "string", "enum": ["running", "pending", "waiting"]},
}, ["task", "display_name", "next_run", "state"])

CONFIG_FIELD_SCHEMA = object_schema({
    "path": {"type": "string"},
    "display_name": {"type": "string"},
    "value": ANY_JSON,
    "default": ANY_JSON,
    "type": {"type": "string"},
    "writable": {"type": "boolean"},
    "options": {"type": ["array", "null"], "items": ANY_JSON},
    "option_labels": {"type": "object", "additionalProperties": {"type": "string"}},
    "validation": ANY_JSON,
    "help": {"type": "string"},
}, ["path", "display_name", "value", "default", "type", "writable",
    "options", "option_labels", "validation", "help"])

CONFIG_GROUP_SCHEMA = object_schema({
    "display_name": {"type": "string"},
    "help": {"type": "string"},
    "arguments": {"type": "object", "additionalProperties": CONFIG_FIELD_SCHEMA},
}, ["display_name", "help", "arguments"])

TASK_OVERVIEW_ITEM = object_schema({
    "task": TASK,
    "display_name": {"type": "string"},
    "enabled": {"type": "boolean"},
    "next_run": {"type": ["string", "null"]},
}, ["task", "display_name", "enabled", "next_run"])

STATISTICS_METRIC = object_schema({
    "key": {"type": "string", "description": "稳定的机读指标键，例如 battles"},
    "label": {"type": "string", "description": "界面显示名"},
    "value": {"type": ["number", "null"], "description": "数值；null 表示无法计算或没有记录"},
    "unit": {"type": "string"},
    "meaning": {"type": "string", "description": "该指标的口径说明"},
    "icon": {"type": ["string", "null"], "description": "界面图标标识，可忽略"},
}, ["key", "label", "value", "unit", "meaning"])

STATISTICS_SERIES = object_schema({
    "key": {"type": "string"},
    "label": {"type": "string"},
    "unit": {"type": "string"},
    "meaning": {"type": "string"},
    "point_count": {"type": "integer", "minimum": 0, "description": "抽样前的原始点数"},
    "truncated": {"type": "boolean", "description": "是否因 max_points 抽样"},
    "points": {"type": "array", "items": object_schema({
        "time": {"type": "string", "description": "本地墙上时间 YYYY-MM-DD HH:MM:SS[.ffffff]"},
        "value": {"type": "number"},
        "source": {"type": ["string", "null"], "description": "采集来源；null 表示未标记"},
    }, ["time", "value"])},
}, ["key", "label", "unit", "meaning", "point_count", "truncated", "points"])

STATISTICS_TABLE = object_schema({
    "key": {"type": "string", "description": "稳定的表格键，例如 meow_runs"},
    "title": {"type": "string"},
    "meaning": {"type": "string"},
    "columns": {"type": "array", "items": {"type": "string"}},
    "column_keys": {"type": "array", "items": {"type": "string"},
                    "description": "与 columns 一一对应的机读列键"},
    "rows": {"type": "array", "items": {"type": "array", "items": ANY_JSON},
             "description": "每行按 column_keys 顺序排列"},
    "note": {"type": "string"},
    "truncated": {"type": "boolean"},
}, ["key", "title", "meaning", "columns", "column_keys", "rows", "note", "truncated"])

STATISTICS_RESOURCE = object_schema({
    "key": {"type": "string"},
    "label": {"type": "string"},
    "value": {"type": ["number", "null"]},
    "limit": {"type": ["number", "null"]},
    "total": {"type": ["number", "null"]},
    "record": {"type": ["string", "null"]},
    "observed": {"type": "boolean"},
    "group": {"type": ["string", "null"]},
    "income": {"type": ["number", "null"]},
    "expense": {"type": ["number", "null"]},
    "adjustment": {"type": ["number", "null"]},
    "records": {"type": ["integer", "null"]},
    "observed_at": {"type": ["string", "null"]},
    "meaning": {"type": "string"},
}, ["key", "label", "value", "limit", "total", "record", "observed",
    "group", "income", "expense", "adjustment", "records", "observed_at", "meaning"])

STATISTICS_WINDOW = object_schema({
    "month": {"type": ["string", "null"]},
    "period": {"type": "string"},
    "days": {"type": "integer"},
    "start": {"type": ["string", "null"]},
    "end": {"type": ["string", "null"]},
}, ["month", "period", "days", "start", "end"])

FLOWS_WINDOW = object_schema({
    "days": {"type": "integer"},
    "start": {"type": ["string", "null"]},
    "end": {"type": ["string", "null"]},
}, ["days", "start", "end"])

STATISTICS_PAGE = object_schema({
    "offset": {"type": ["integer", "null"]},
    "limit": {"type": ["integer", "null"]},
    "total": {"type": ["integer", "null"]},
    "has_more": {"type": "boolean"},
}, ["offset", "limit", "total", "has_more"])

STATISTICS_OUTPUT = output_schema({
    "instance": INSTANCE,
    "category": {"type": "string", "enum": list(STATISTICS_CATEGORIES)},
    "category_label": {"type": "string"},
    "generated_at": {"type": "string"},
    "window": STATISTICS_WINDOW,
    "state": {"type": "string", "enum": ["ready", "empty", "loading"]},
    "metrics": {"type": "array", "items": STATISTICS_METRIC},
    "series": {"type": "array", "items": STATISTICS_SERIES},
    "tables": {"type": "array", "items": STATISTICS_TABLE},
    "resources": {"type": "array", "items": STATISTICS_RESOURCE},
    "notes": {"type": "array", "items": {"type": "string"}},
    "hint": {"type": ["string", "null"]},
    "task_options": {"type": "array", "items": object_schema({
        "key": {"type": "string"}, "label": {"type": "string"},
        "count": {"type": ["integer", "null"]},
    }, ["key", "label", "count"])},
    "page": STATISTICS_PAGE,
    "truncated": {"type": "boolean"},
    "data_source": {"type": "string"},
})

RESOURCE_FLOWS_OUTPUT = output_schema({
    "instance": INSTANCE,
    "generated_at": {"type": "string"},
    "window": FLOWS_WINDOW,
    "state": {"type": "string", "enum": ["ready", "empty", "loading"]},
    "resources": {"type": "array", "items": STATISTICS_RESOURCE},
    "resource_summary": object_schema({
        "total_tracked": {"type": "integer", "minimum": 0},
        "active_count": {"type": "integer", "minimum": 0},
        "filtered_zero_count": {"type": "integer", "minimum": 0},
    }, ["total_tracked", "active_count", "filtered_zero_count"]),
    "tables": {"type": "array", "items": STATISTICS_TABLE},
    "notes": {"type": "array", "items": {"type": "string"}},
    "hint": {"type": ["string", "null"]},
    "task_options": {"type": "array", "items": object_schema({
        "key": {"type": "string"}, "label": {"type": "string"},
        "count": {"type": ["integer", "null"]},
    }, ["key", "label", "count"])},
    "page": STATISTICS_PAGE,
    "truncated": {"type": "boolean"},
    "data_source": {"type": "string"},
})

STATISTICS_CATALOG_OUTPUT = output_schema({
    "catalog_version": {"type": "integer"},
    "categories": {"type": "array", "items": object_schema({
        "category": {"type": "string", "enum": list(CATEGORY_ORDER)},
        "label": {"type": "string"},
        "tool": {"type": "string"},
        "description": {"type": "string"},
        "filters": {"type": "array", "items": object_schema({
            "name": {"type": "string"}, "type": {"type": "string"},
            "description": {"type": "string"},
        }, ["name", "type", "description"])},
        "metrics": {"type": "array", "items": object_schema({
            "key": {"type": "string"}, "meaning": {"type": "string"},
        }, ["key", "meaning"])},
        "dynamic_metrics": {"type": "array", "items": object_schema({
            "prefix": {"type": "string"}, "meaning": {"type": "string"},
        }, ["prefix", "meaning"])},
        "series": {"type": "array", "items": object_schema({
            "key": {"type": "string"}, "unit": {"type": "string"},
            "meaning": {"type": "string"},
        }, ["key", "unit", "meaning"])},
        "tables": {"type": "array", "items": object_schema({
            "key": {"type": "string"}, "title": {"type": "string"},
            "meaning": {"type": "string"},
            "columns": {"type": "array", "items": object_schema({
                "key": {"type": "string"}, "label": {"type": "string"},
                "meaning": {"type": "string"},
            }, ["key", "label", "meaning"])},
        }, ["key", "title", "meaning", "columns"])},
    }, ["category", "label", "tool", "description", "filters", "metrics",
        "dynamic_metrics", "series", "tables"])},
    "resource_fields": {"type": "object", "additionalProperties": {"type": "string"}},
    "states": {"type": "array", "items": object_schema({
        "state": {"type": "string"}, "meaning": {"type": "string"},
    }, ["state", "meaning"])},
    "error_codes": {"type": "array", "items": object_schema({
        "code": {"type": "string"}, "meaning": {"type": "string"},
        "retryable": {"type": "boolean"},
    }, ["code", "meaning", "retryable"])},
    "auth": object_schema({
        "scheme": {"type": "string"}, "note": {"type": "string"},
    }, ["scheme", "note"]),
})


@dataclass(frozen=True)
class ToolSpec:
    name: str
    handler: str
    description: str
    input: dict[str, Any]
    output: dict[str, Any]
    readonly: bool = False
    destructive: bool = False
    idempotent: bool = False
    mutating: bool = False
    device_operation: str | None = None
    long_running: bool = False

    def as_tool(self, *, name=None, schema=None, description=None) -> Tool:
        return Tool(
            name=name or self.name,
            description=description or self.description,
            inputSchema=schema or self.input,
            outputSchema=self.output,
            annotations=ToolAnnotations(
                readOnlyHint=self.readonly,
                destructiveHint=self.destructive,
                idempotentHint=self.idempotent,
                openWorldHint=False,
            ),
        )


@dataclass(frozen=True)
class LegacySpec:
    name: str
    target: str
    input: dict[str, Any]
    transform: str = "identity"


TOOL_REGISTRY = (
    ToolSpec(
        "azurpilot_list_instances", "list_instances",
        "管理端只读入口。返回全部实例的运行状态、当前任务、串口、区服及启用/待执行任务计数，"
        "适合快速了解「现在开了什么实例」。随后可对目标实例调用 azurpilot_get_context。",
        input_schema(),
        output_schema({
            "instances": {"type": "array", "items": object_schema({
                "name": INSTANCE,
                "status": {"type": "string", "enum": ["running", "stopped", "error", "updating"]},
                "current_task": {"type": ["string", "null"]},
                "serial": {"type": ["string", "null"]},
                "server": {"type": ["string", "null"]},
                "region": {"type": ["string", "null"]},
                "enabled_task_count": {"type": "integer", "minimum": 0},
                "pending_task_count": {"type": "integer", "minimum": 0},
            }, ["name", "status", "current_task", "serial", "server", "region",
                "enabled_task_count", "pending_task_count"])},
            "counts": object_schema({
                "total": {"type": "integer", "minimum": 0},
                "running": {"type": "integer", "minimum": 0},
                "stopped": {"type": "integer", "minimum": 0},
                "error": {"type": "integer", "minimum": 0},
                "updating": {"type": "integer", "minimum": 0},
            }, ["total", "running", "stopped", "error", "updating"]),
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_get_context", "get_context",
        "了解单个实例时优先使用。一次返回运行状态、当前任务、全部已启用任务计划与摘要、"
        "模拟器配置、中文资源卡片、近期错误与设备能力；不含截图与完整日志。",
        input_schema({
            "instance": INSTANCE,
            "include_schedule": {"type": "boolean", "default": True,
                                 "description": "是否返回已启用任务计划列表，默认 true"},
            "schedule_limit": {"type": "integer", "minimum": 0, "maximum": 200, "default": 0,
                               "description": "最多返回多少条已启用任务；0 表示返回全部已启用任务（默认 0）"},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE,
            "revision": REVISION,
            "instance_status": {"type": "string", "enum": ["running", "stopped", "error", "updating"]},
            "current_task": {"type": ["string", "null"]},
            "schedule_summary": object_schema({
                "total_enabled": {"type": "integer", "minimum": 0},
                "running": {"type": "integer", "minimum": 0},
                "pending": {"type": "integer", "minimum": 0},
                "waiting": {"type": "integer", "minimum": 0},
                "truncated": {"type": "boolean"},
            }, ["total_enabled", "running", "pending", "waiting", "truncated"]),
            "schedule": {"type": "array", "items": SCHEDULE_ITEM_SCHEMA},
            "emulator": object_schema({
                "serial": {"type": ["string", "null"]},
                "package_name": {"type": ["string", "null"]},
                "server_name": {"type": ["string", "null"]},
                "screenshot_method": {"type": ["string", "null"]},
                "control_method": {"type": ["string", "null"]},
            }, ["serial", "package_name", "server_name", "screenshot_method", "control_method"]),
            "resources": {"type": "object", "additionalProperties": object_schema({
                "label": {"type": "string"},
                "value": {"type": ["number", "null"]},
                "limit": {"type": ["number", "null"]},
                "total": {"type": ["number", "null"]},
                "record": {"type": ["string", "null"]},
            }, ["label", "value", "limit", "total", "record"])},
            "recent_error": {"anyOf": [object_schema({
                "id": {"type": "integer", "minimum": 1},
                "level": {"type": "string"},
                "text": {"type": "string"},
                "source": {"type": "string", "enum": ["memory", "file"]},
            }, ["id", "level", "text", "source"]), {"type": "null"}]},
            "device": object_schema({
                "observation_supported": {"type": "boolean"},
                "control_supported": {"type": "boolean"},
                "control_requires_lease": {"type": "boolean"},
                "lease": {"anyOf": [LEASE_VIEW_SCHEMA, {"type": "null"}]},
                "backend": {"type": "string"},
            }, ["observation_supported", "control_supported", "control_requires_lease",
                "lease", "backend"]),
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_search_config", "search_config",
        "按自然语言、简体中文或英文关键词搜索任务与具体配置路径（Task.Group.Arg），"
        "支持口语词别名映射（如「清油/倒油」「买菜」「日课」「委托」「捞船」「赤石」等）。"
        "摘要直接返回精简清单；找到目标后再调用 azurpilot_get_config 查看当前值、选项与说明。",
        input_schema({
            "query": {"type": "string", "maxLength": 100, "default": "",
                      "description": "搜索关键词或自然语言问题；留空时按 scope 列出前 limit 项"},
            "scope": {"type": "string", "enum": ["all", "tasks", "fields"], "default": "all"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
        }),
        output_schema({
            "query": {"type": "string"},
            "tasks": {"type": "array", "items": object_schema({
                "task": TASK,
                "display_name": {"type": "string"},
            }, ["task", "display_name"])},
            "fields": {"type": "array", "items": object_schema({
                "path": {"type": "string"},
                "display_name": {"type": "string"},
                "task_name": {"type": "string"},
                "group_name": {"type": "string"},
                "options_preview": {"type": "string"},
            }, ["path", "display_name", "task_name", "group_name", "options_preview"])},
            "truncated": {"type": "boolean"},
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_get_config", "get_config",
        "合并返回指定实例的当前配置值、中文名称/说明、类型、可选值（含当前服务器动态活动选项）、"
        "可写性与校验规则，并返回 revision。支持 4 种模式：省略 task/path 返回全部任务概览；"
        "传 task 或 1 段 path 返回任务参数组；传 2 段 Task.Group 返回参数组；传 3 段 Task.Group.Arg 返回单个字段。"
        "task 与 path 不能同时提供。",
        input_schema({
            "instance": INSTANCE,
            "task": TASK,
            "path": {"type": "string", "minLength": 1, "maxLength": 180,
                     "pattern": r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+){0,2}$"},
            "include_readonly": {"type": "boolean", "default": False,
                                 "description": "查询任务或组时是否包含只读/隐藏/Storage 字段，默认 false；直接点名 3 段路径时始终返回"},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE,
            "revision": REVISION,
            "target": {"type": ["string", "null"]},
            "kind": {"type": "string", "enum": ["overview", "task", "group", "argument"]},
            "tasks": {"type": "array", "items": TASK_OVERVIEW_ITEM},
            "groups": {"type": "object", "additionalProperties": CONFIG_GROUP_SCHEMA},
            "argument": CONFIG_FIELD_SCHEMA,
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_patch_config", "patch_config",
        "原子修改一个或多个配置字段。changes 使用键值映射 {\"Task.Group.Arg\": value}；"
        "revision 为可选 64 位十六进制 SHA256 版本号（省略则在事务锁内自动基于最新配置原子合并，传入则校验并发冲突）。"
        "dry_run=true 只校验并返回前后值，不写盘。重试时携带相同 request_id。",
        input_schema({
            "instance": INSTANCE,
            "revision": {**REVISION,
                         "description": "可选，64 位十六进制 SHA256 版本号；省略则在事务锁内自动基于最新配置原子合并，传入则校验并发冲突"},
            "changes": {"type": "object", "minProperties": 1, "maxProperties": 200,
                        "additionalProperties": ANY_JSON,
                        "description": "待修改配置映射，键为 Task.Group.Argument 完整路径，值为目标值"},
            "dry_run": {"type": "boolean", "default": False},
            "request_id": REQUEST_ID,
        }, ["instance", "changes"]),
        output_schema(write_properties({
            "instance": INSTANCE, "revision": REVISION, "dry_run": {"type": "boolean"},
            "changes": {"type": "array", "items": object_schema({
                "path": {"type": "string"}, "before": ANY_JSON, "after": ANY_JSON,
            }, ["path", "before", "after"])},
        })),
        destructive=True, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_set_task_schedule", "set_task_schedule",
        "精确设置指定可调度任务的启用状态和未来下次执行时间（YYYY-MM-DD HH:mm:ss，实例本地时间），至少提供一项。"
        "若要立即执行任务或运行独立辅助工具，请使用 azurpilot_run_task。",
        {
            **input_schema({
                "instance": INSTANCE, "task": TASK,
                "enabled": {"type": "boolean"},
                "next_run": {"type": "string",
                             "pattern": r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"},
                "request_id": REQUEST_ID,
            }, ["instance", "task"]),
            "anyOf": [
                {"type": "object", "required": ["enabled"]},
                {"type": "object", "required": ["next_run"]},
            ],
        },
        output_schema(write_properties({
            "instance": INSTANCE, "task": TASK, "enabled": {"type": "boolean"},
            "next_run": {"type": "string"}, "scheduled": {"type": "boolean"},
            "running": {"type": "boolean"}, "revision": REVISION,
        })),
        destructive=True, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_run_task", "run_task",
        "立即运行指定任务。调度任务会写入 NextRun='2020-01-01 00:00:00' 并启用，进入调度器优先级队列"
        "（可能受 other_pending_tasks 优先级影响，且执行后调度循环保持运行，不会单次运行后自动停止）；"
        "独立辅助工具（如 DockScan、Benchmark 等）会在实例停止时直接拉起执行。实例更新中（updating）拒绝执行。",
        input_schema({
            "instance": INSTANCE,
            "task": TASK,
            "start_if_stopped": {"type": "boolean", "default": True,
                                 "description": "实例当前未运行时是否同时启动调度器，默认 true"},
            "request_id": REQUEST_ID,
        }, ["instance", "task"]),
        output_schema(write_properties({
            "instance": INSTANCE,
            "task": TASK,
            "execution_mode": {"type": "string",
                               "enum": ["standalone", "scheduled_and_started",
                                        "scheduled_pending_start", "scheduled_next"]},
            "triggered": {"type": "boolean"},
            "instance_status": {"type": "string"},
            "current_task": {"type": ["string", "null"]},
            "next_run": {"type": ["string", "null"]},
            "other_pending_tasks": {"type": "array", "items": {"type": "string"}},
        })),
        destructive=False, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_get_logs", "get_logs",
        "读取实例运行日志（优先内存缓冲，为空时仅读取该实例当日磁盘日志文件）。"
        "默认 mode='tail' 返回最新 limit 条并按时间正序排列；传 mode='cursor' 或显式 after > 0 时按游标增量续读。"
        "level 按最低严重度阈值过滤（含该级别及更严重级别）。摘要直接附带日志正文。",
        input_schema({
            "instance": INSTANCE,
            "mode": {"type": "string", "enum": ["tail", "cursor"], "default": "tail"},
            "after": {"type": "integer", "minimum": 0, "default": 0},
            "level": {"type": "string", "enum": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]},
            "keyword": {"type": "string", "maxLength": 200},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE,
            "source": {"type": "string", "enum": ["memory", "file", "none"]},
            "next_cursor": {"type": "integer", "minimum": 0},
            "reset": {"type": "boolean"},
            "has_more": {"type": "boolean"},
            "entries": {"type": "array", "items": LOG_ENTRY_SCHEMA},
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_diagnose", "diagnose",
        "对单个实例进行综合健康诊断：汇总运行状态、设备租约、调度积压（过期未执行任务）、"
        "模拟器与容错关键配置、近期错误与尾部日志，并给出结构化问题发现与修复建议。"
        "可选 include_device=true 附带无租约只读 ADB 设备探测（探测失败不中止诊断）。",
        input_schema({
            "instance": INSTANCE,
            "log_lines": {"type": "integer", "minimum": 5, "maximum": 200, "default": 30},
            "include_device": {"type": "boolean", "default": False,
                               "description": "是否附带无租约只读 ADB 设备探测，默认 false"},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE,
            "instance_status": {"type": "string", "enum": ["running", "stopped", "error", "updating"]},
            "current_task": {"type": ["string", "null"]},
            "device_lease": {"anyOf": [LEASE_VIEW_SCHEMA, {"type": "null"}]},
            "schedule_summary": object_schema({
                "total_enabled": {"type": "integer", "minimum": 0},
                "running": {"type": "integer", "minimum": 0},
                "pending": {"type": "integer", "minimum": 0},
                "waiting": {"type": "integer", "minimum": 0},
                "overdue_pending_tasks": {"type": "array", "items": {"type": "string"}},
            }, ["total_enabled", "running", "pending", "waiting", "overdue_pending_tasks"]),
            "config_summary": object_schema({
                "serial": {"type": ["string", "null"]},
                "package_name": {"type": ["string", "null"]},
                "server_name": {"type": ["string", "null"]},
                "screenshot_method": {"type": ["string", "null"]},
                "control_method": {"type": ["string", "null"]},
                "handle_error": {"type": ["boolean", "null"]},
                "save_error": {"type": ["boolean", "null"]},
                "task_restart_limit": {"type": ["integer", "null"]},
            }, ["serial", "package_name", "server_name", "screenshot_method", "control_method",
                "handle_error", "save_error", "task_restart_limit"]),
            "recent_errors": {"type": "array", "items": LOG_ENTRY_SCHEMA},
            "recent_logs": {"type": "array", "items": LOG_ENTRY_SCHEMA},
            "device_probe": {"anyOf": [object_schema({
                "ok": {"type": "boolean"},
                "reachable": {"type": "boolean"},
                "adb_devices": {"type": "array", "items": {"type": "string"}},
                "display_size": {"type": ["string", "null"]},
                "foreground_window": {"type": ["string", "null"]},
                "screenshot_ok": {"type": "boolean"},
                "backend": {"type": ["string", "null"]},
                "preview_cached": {"type": "boolean"},
                "error": {"anyOf": [object_schema({
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                }, ["code", "message"]), {"type": "null"}]},
            }, ["ok", "reachable", "adb_devices", "display_size", "foreground_window",
                "screenshot_ok", "backend", "preview_cached", "error"]), {"type": "null"}]},
            "findings": {"type": "array", "items": object_schema({
                "severity": {"type": "string", "enum": ["error", "warning", "info"]},
                "code": {"type": "string"},
                "message": {"type": "string"},
                "suggestion": {"type": "string"},
            }, ["severity", "code", "message", "suggestion"])},
        }),
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_get_statistics", "get_statistics",
        "读取 WebUI 统计页与概览页的报表统计数据（资源流水请改用 azurpilot_get_resource_flows）。"
        "category 支持 overview/resources/action/opsi/commission/ships/loot/research/storage；"
        "时间线、科研与大世界掉落筛选通过 series_options、research_options、loot_options 结构化传入。"
        "需要先确认字段含义时调用 azurpilot_get_statistics_schema。",
        input_schema({
            "instance": INSTANCE,
            "category": {"type": "string", "enum": list(STATISTICS_CATEGORIES)},
            "month": {"type": "string", "pattern": r"^\d{4}-(0[1-9]|1[0-2])$",
                      "description": "统计月份 YYYY-MM；period=month 时作为汇总窗口"},
            "days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 7},
            "period": {"type": "string", "enum": ["day", "week", "month"], "default": "month"},
            "series_options": {
                **object_schema({
                    "include": {"type": "boolean", "default": True},
                    "max_points": {"type": "integer", "minimum": 0, "maximum": 5000, "default": 500},
                }),
                "description": "时间线选项，适用于 resources/action/commission/ships/storage",
            },
            "research_options": {
                **object_schema({
                    "series": {"type": "integer", "minimum": 0, "maximum": 9, "default": 0,
                               "description": "科研期数 1-9；0 表示最新有记录的一期"},
                    "scope": {"type": "string", "enum": ["series", "consumable"], "default": "series"},
                }),
                "description": "科研掉落选项，仅适用于 category=research",
            },
            "loot_options": {
                **object_schema({
                    "task": {"type": "string", "maxLength": 41,
                             "pattern": r"^([a-z][a-z0-9_]{0,40})?$"},
                }),
                "description": "大世界掉落选项，仅适用于 category=loot（如 opsi_abyssal）",
            },
        }, ["instance", "category"]),
        STATISTICS_OUTPUT,
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_get_resource_flows", "get_resource_flows",
        "查询实例的资源管理库存与区间收支流水明细（由原统计工具拆出）。"
        "省略 days 与 start 时默认查询最近 7 天；禁止同时传 days 与 start（允许 end + days）。"
        "默认过滤零活动且未观测资源（include_zero=true 可看全量）。",
        input_schema({
            "instance": INSTANCE,
            "days": {"type": "integer", "minimum": 1, "maximum": 365,
                     "description": "最近天数（1-365）；与 start 互斥，缺省且未传 start 时默认 7"},
            "start": {"type": "string", "maxLength": 32,
                      "description": "区间起点（不含时区的本地 ISO 时间）；禁止与 days 同时传入"},
            "end": {"type": "string", "maxLength": 32,
                    "description": "区间终点（不含时区的本地 ISO 时间，不含）；可与 start 或 days 搭配"},
            "resource": {"type": "string", "maxLength": 101,
                         "pattern": r"^[A-Za-z][A-Za-z0-9_]{0,100}$",
                         "description": "只看某个资源键（如 Oil）"},
            "task": {"type": "string", "maxLength": 80,
                     "description": "只看某个任务名的流水（如 Main）"},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
            "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
            "through_id": {"type": "integer", "minimum": 0,
                           "description": "分页锚点流水 ID"},
            "include_zero": {"type": "boolean", "default": False,
                             "description": "是否包含零收支、零调整且未观测的冷门资源，默认 false"},
        }, ["instance"]),
        RESOURCE_FLOWS_OUTPUT,
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_get_statistics_schema", "get_statistics_schema",
        "返回统计分类、指标键、时间线单位、表格列与筛选参数的中文含义，以及 state 与错误码说明。"
        "说明每个分类应调用 azurpilot_get_statistics 还是 azurpilot_get_resource_flows。"
        "category 可选，省略时返回全部十个分类。",
        input_schema({
            "category": {"type": "string", "enum": list(CATEGORY_ORDER)},
        }),
        STATISTICS_CATALOG_OUTPUT,
        readonly=True, idempotent=True,
    ),
    ToolSpec(
        "azurpilot_observe_device", "observe_device",
        "查看设备画面：source='live'（默认）会拉起设备子进程实时截图并返回可用于坐标校验的 frame_id；"
        "source='preview' 读取运行中实例已缓存的最新预览帧（不启设备进程，无 frame_id，无缓存时返回 NO_PREVIEW_FRAME）。",
        input_schema({
            "instance": INSTANCE,
            "source": {"type": "string", "enum": ["live", "preview"], "default": "live"},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE,
            "source": {"type": "string", "enum": ["live", "preview"]},
            "frame_id": {"type": ["string", "null"]},
            "width": {"type": ["integer", "null"], "minimum": 1},
            "height": {"type": ["integer", "null"], "minimum": 1},
            "orientation": {"type": ["string", "null"], "enum": ["portrait", "landscape", None]},
            "captured_at": {"type": "string"},
            "cached": {"type": "boolean"},
            "backend": {"type": "string"},
            "mime_type": {"type": "string", "enum": ["image/jpeg", "image/png", "image/webp"]},
        }),
        readonly=True, idempotent=True, device_operation="get_screenshot",
    ),
    ToolSpec(
        "azurpilot_acquire_device_control", "acquire_device_control",
        "接管设备前必须先调用。要求该实例的调度器已停止，成功返回 lease_id，后续所有输入类工具都要带上它。"
        "重复调用会续期并返回同一个 lease_id（already_held=true），不会产生两个租约。"
        "实例仍在运行时返回 DEVICE_IN_USE，请先用 azurpilot_stop_instance 停止。",
        input_schema({
            "instance": INSTANCE,
            "ttl_seconds": {"type": "integer", "minimum": 60, "maximum": 7200, "default": 1800},
        }, ["instance"]),
        output_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "ttl_seconds": {"type": "integer"}, "expires_at": {"type": "string"},
            "already_held": {"type": "boolean"},
            "instance_status": {"type": "string",
                                "enum": ["running", "stopped", "error", "updating"]},
        }),
        idempotent=True,
    ),
    ToolSpec(
        "azurpilot_release_device_control", "release_device_control",
        "结束设备接管并释放租约，必须提供 acquire 时返回的 lease_id。释放后输入类工具立即失效；"
        "需要恢复自动挂机时再调用 azurpilot_start_instance。",
        input_schema({"instance": INSTANCE, "lease_id": LEASE_ID}, ["instance", "lease_id"]),
        output_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID, "released": {"type": "boolean"},
        }),
        idempotent=True,
    ),
    ToolSpec(
        "azurpilot_click", "click",
        "在已接管设备上点击一个坐标。前置条件：持有 azurpilot_acquire_device_control 的 lease_id，"
        "并用 azurpilot_observe_device 取得 frame_id；verify=true 时直接返回动作后截图与新 frame_id。"
        "command_dispatched、frame_changed 与任务是否完成是三件事。",
        input_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "x": COORDINATE, "y": COORDINATE,
            "frame_id": FRAME_REFERENCE, "verify": VERIFY,
        }, ["instance", "lease_id", "x", "y"]),
        output_schema(control_properties()),
        idempotent=False, device_operation="click",
    ),
    ToolSpec(
        "azurpilot_swipe", "swipe",
        "在已接管设备上从 (x1,y1) 滑动到 (x2,y2)，坐标为观测帧像素坐标，距离小于 10px 会被拒绝。"
        "verify=true 时直接返回动作后截图与新 frame_id。",
        input_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "x1": COORDINATE, "y1": COORDINATE, "x2": COORDINATE, "y2": COORDINATE,
            "duration_ms": {"type": "integer", "minimum": 100, "maximum": 5000, "default": 300},
            "frame_id": FRAME_REFERENCE, "verify": VERIFY,
        }, ["instance", "lease_id", "x1", "y1", "x2", "y2"]),
        output_schema(control_properties()),
        idempotent=False, device_operation="swipe",
    ),
    ToolSpec(
        "azurpilot_long_press", "long_press",
        "在已接管设备上长按一个坐标，默认 1000 毫秒。verify=true 时直接返回动作后截图与新 frame_id。",
        input_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "x": COORDINATE, "y": COORDINATE,
            "duration_ms": {"type": "integer", "minimum": 200, "maximum": 10000, "default": 1000},
            "frame_id": FRAME_REFERENCE, "verify": VERIFY,
        }, ["instance", "lease_id", "x", "y"]),
        output_schema(control_properties()),
        idempotent=False, device_operation="long_press",
    ),
    ToolSpec(
        "azurpilot_input_text", "input_text",
        "向已接管设备的当前输入框输入文本，只支持 ASCII 字母、数字、空格与 ., _ : / @ + - =；"
        "不发送回车或确认键，需要时再用 azurpilot_press_key。verify=true 时直接返回动作后截图。",
        input_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "text": {"type": "string", "minLength": 1, "maxLength": 200,
                     "pattern": r"^[A-Za-z0-9 .,_:/@+\-=]+$"},
            "frame_id": FRAME_REFERENCE, "verify": VERIFY,
        }, ["instance", "lease_id", "text"]),
        output_schema(control_properties()),
        idempotent=False, device_operation="input_text",
    ),
    ToolSpec(
        "azurpilot_press_key", "press_key",
        "向已接管设备发送一个明确的 Android 按键（HOME、BACK、ENTER、APP_SWITCH 等），"
        "不接受任意数字键码。verify=true 时直接返回动作后截图与新 frame_id。",
        input_schema({
            "instance": INSTANCE, "lease_id": LEASE_ID,
            "key": {"type": "string", "enum": sorted(KEYCODES)},
            "frame_id": FRAME_REFERENCE, "verify": VERIFY,
        }, ["instance", "lease_id", "key"]),
        output_schema(control_properties()),
        idempotent=False, device_operation="press_key",
    ),
    ToolSpec(
        "azurpilot_adb_shell", "adb_shell",
        "在目标设备上执行受限只读诊断命令，无需设备租约，也不中断运行中的实例。"
        "支持 dumpsys / getprop / wm size|density / pm list|path / ps / pidof / df / uname；"
        "参数以 argv 数组传入，白名单外或含可变参数的命令返回 ADB_SHELL_DENIED。",
        input_schema({
            "instance": INSTANCE,
            "argv": {"type": "array", "minItems": 1, "maxItems": MAX_SHELL_ARGUMENTS,
                     "items": {"type": "string", "minLength": 1, "maxLength": 64,
                               "pattern": r"^[A-Za-z0-9_.:/-]+$"}},
            "timeout_ms": {"type": "integer", "minimum": 1000, "maximum": 20000, "default": 10000},
        }, ["instance", "argv"]),
        output_schema({
            "instance": INSTANCE,
            "argv": {"type": "array", "items": {"type": "string"}},
            "output": {"type": "string"},
            "truncated": {"type": "boolean"},
        }),
        readonly=True, idempotent=True, device_operation="adb_shell",
    ),
    ToolSpec(
        "azurpilot_start_instance", "start_instance",
        "启动指定实例的 alas 调度进程。前置条件是实例存在且未运行；成功表示进程已启动，"
        "不表示游戏任务已完成。可用 get_context 确认运行状态。重试时携带 request_id。",
        input_schema({"instance": INSTANCE, "request_id": REQUEST_ID}, ["instance"]),
        output_schema(write_properties({
            "instance": INSTANCE, "instance_status": {"type": "string"},
            "current_task": {"type": ["string", "null"]},
        })),
        destructive=False, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_stop_instance", "stop_instance",
        "停止指定实例的工作进程，会中断该实例正在执行的任务，不影响其他实例。"
        "成功表示全部相关工作进程已确认停止；可用 get_context 复核。重试时携带 request_id。",
        input_schema({"instance": INSTANCE, "request_id": REQUEST_ID}, ["instance"]),
        output_schema(write_properties({
            "instance": INSTANCE, "instance_status": {"type": "string"},
            "current_task": {"type": ["string", "null"]},
        })),
        destructive=True, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_restart_instance", "restart_instance",
        "安全重启指定实例的工作进程：若正在运行则先以不关闭游戏/模拟器的非关停方式停止，再重新启动主调度器；"
        "也支持从 error 或 stopped 状态直接拉起。更新中（updating）的实例会拒绝重启。重试时携带 request_id。",
        input_schema({"instance": INSTANCE, "request_id": REQUEST_ID}, ["instance"]),
        output_schema(write_properties({
            "instance": INSTANCE,
            "was_running": {"type": "boolean"},
            "previous_status": {"type": "string", "enum": ["running", "stopped", "error", "updating"]},
            "instance_status": {"type": "string"},
            "current_task": {"type": ["string", "null"]},
        })),
        destructive=True, idempotent=True, mutating=True,
    ),
    ToolSpec(
        "azurpilot_restart_emulator", "restart_emulator",
        "重启指定实例绑定的模拟器，会中断该设备上的游戏与连接，不重启全局 ADB。"
        "成功仅表示重启流程执行完毕；设备是否可交互须再调用 observe_device。"
        "超时或重试使用同一 request_id，并通过 get_operation 查询。",
        input_schema({"instance": INSTANCE, "request_id": REQUEST_ID}, ["instance"]),
        output_schema(write_properties({
            "instance": INSTANCE, "restart_executed": {"type": "boolean"},
        }, pending=True)),
        destructive=True, idempotent=True, mutating=True,
        device_operation="restart_emulator", long_running=True,
    ),
    ToolSpec(
        "azurpilot_restart_adb", "restart_adb",
        "重启全局 ADB 服务，会影响此服务连接的多个设备，不只影响可选 instance。"
        "kill-server 会让 127.0.0.1:<port> 这类网络设备掉线，本工具会用各实例配置的串口重新 connect，"
        "并返回当前在线设备列表供确认。已在线且仍有替代连接时可重试。",
        input_schema({"instance": INSTANCE, "request_id": REQUEST_ID}),
        output_schema(write_properties({
            "scope": {"type": "string", "enum": ["global"]},
            "adb_restarted": {"type": "boolean"},
            "adb_path": {"type": "string"},
            "reconnected": {"type": "array", "items": {"type": "string"}},
            "devices": {"type": "array", "items": {"type": "string"}},
        }, pending=True)),
        destructive=True, idempotent=True, mutating=True,
        device_operation="restart_adb", long_running=True,
    ),
    ToolSpec(
        "azurpilot_update_application", "update_application",
        "请求后台执行 AzurPilot Git 拉取、依赖同步与监督重启，影响整个应用和所有实例。"
        "返回 pending/accepted 只表示请求已接受，不表示更新完成；必须用 get_operation 查询终态。"
        "需要 WebUI 监督重启能力；非监督模式下返回 UPDATE_UNAVAILABLE。重试时携带相同 request_id。",
        input_schema({"request_id": REQUEST_ID}),
        output_schema(write_properties({
            "accepted": {"type": "boolean"}, "update_completed": {"type": "boolean"},
        }, pending=True)),
        destructive=True, idempotent=True, mutating=True, long_running=True,
    ),
    ToolSpec(
        "azurpilot_get_operation", "get_operation",
        "查询调度、配置写入、重启或更新操作的当前状态与已确定结果。超时或 pending 后优先调用本工具，"
        "不要直接重放写操作；未知 operation_id 返回 NOT_FOUND。",
        input_schema({"operation_id": {"type": "string", "minLength": 32, "maxLength": 32,
                                       "pattern": r"^[0-9a-f]{32}$"}}, ["operation_id"]),
        output_schema({"operation": {"type": "object"}}),
        readonly=True, idempotent=True,
    ),
)


LEGACY_REGISTRY = (
    LegacySpec("list_instances", "azurpilot_list_instances", input_schema()),
    LegacySpec("get_status", "azurpilot_list_instances", input_schema()),
    LegacySpec("list_tasks", "azurpilot_search_config", input_schema(), "list_tasks"),
    LegacySpec("get_task_help", "azurpilot_get_config",
               input_schema({"instance": INSTANCE, "task_name": TASK}, ["task_name"]), "task_help"),
    LegacySpec("get_resources", "azurpilot_get_context", input_schema({"instance": INSTANCE}, ["instance"])),
    LegacySpec("get_current_running_task", "azurpilot_get_context", input_schema({"instance": INSTANCE}, ["instance"])),
    LegacySpec("get_scheduler_queue", "azurpilot_get_context", input_schema({"instance": INSTANCE}, ["instance"])),
    LegacySpec("get_config", "azurpilot_get_config", input_schema({
        "instance": INSTANCE, "task": TASK,
    }, ["instance"])),
    LegacySpec("update_config", "azurpilot_patch_config", input_schema({
        "instance": INSTANCE, "task": TASK, "group": TASK, "arg": TASK, "value": ANY_JSON,
        "request_id": REQUEST_ID,
    }, ["instance", "task", "group", "arg", "value"]), "update_config"),
    LegacySpec("get_recent_logs", "azurpilot_get_logs", input_schema({
        "instance": INSTANCE, "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
    }, ["instance"]), "recent_logs"),
    LegacySpec("trigger_task", "azurpilot_run_task", input_schema({
        "instance": INSTANCE, "task": TASK, "request_id": REQUEST_ID,
    }, ["instance", "task"]), "trigger_task"),
    LegacySpec("start_instance", "azurpilot_start_instance", input_schema({
        "instance": INSTANCE, "request_id": REQUEST_ID,
    }, ["instance"])),
    LegacySpec("stop_instance", "azurpilot_stop_instance", input_schema({
        "instance": INSTANCE, "request_id": REQUEST_ID,
    }, ["instance"])),
    LegacySpec("get_screenshot", "azurpilot_observe_device", input_schema({
        "instance": INSTANCE,
    }, ["instance"])),
    LegacySpec("restart_emulator", "azurpilot_restart_emulator", input_schema({
        "instance": INSTANCE, "request_id": REQUEST_ID,
    }, ["instance"])),
    LegacySpec("restart_adb", "azurpilot_restart_adb", input_schema({
        "instance": INSTANCE, "request_id": REQUEST_ID,
    })),
    LegacySpec("update_alas", "azurpilot_update_application", input_schema({"request_id": REQUEST_ID})),
    # 批量停用任务仅保留在显式兼容入口，不进入新默认目录。
    LegacySpec("clear_scheduler_queue", "azurpilot_clear_scheduler_queue_legacy", input_schema({
        "instance": INSTANCE,
    }, ["instance"]), "clear_scheduler_queue"),
)


TOOL_BY_NAME = {spec.name: spec for spec in TOOL_REGISTRY}
LEGACY_BY_NAME = {spec.name: spec for spec in LEGACY_REGISTRY}


def resolve(name: str, allow_legacy: bool = False) -> tuple[ToolSpec | None, LegacySpec | None]:
    """解析规范名称；旧名称只在兼容端点启用时解析。"""
    spec = TOOL_BY_NAME.get(name)
    if spec is not None:
        return spec, None
    if not allow_legacy:
        return None, None
    legacy = LEGACY_BY_NAME.get(name)
    if legacy is None:
        return None, None
    if legacy.target.endswith("_legacy"):
        return ToolSpec(
            legacy.target, "clear_scheduler_queue", "兼容入口：批量停用全部可编辑任务。",
            legacy.input, output_schema({"cleared": {"type": "array"}, "retained": {"type": "array"}}),
            destructive=True, idempotent=True, mutating=True,
        ), legacy
    return TOOL_BY_NAME[legacy.target], legacy


def tool_definitions(allow_legacy: bool = False) -> list[Tool]:
    """按注册表固定顺序生成工具目录，兼容名称追加在末尾。"""
    tools = [spec.as_tool() for spec in TOOL_REGISTRY]
    if allow_legacy:
        for legacy in LEGACY_REGISTRY:
            spec, _ = resolve(legacy.name, allow_legacy=True)
            tools.append(spec.as_tool(
                name=legacy.name,
                schema=legacy.input,
                description=f"[已弃用，请改用 {spec.name}] {spec.description}",
            ))
    return tools
