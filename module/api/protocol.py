"""协议信封、错误码及参数类型模块。

定义前后端 WebSocket 通信协议信封、各接口请求参数模型及标准响应封装。
禁止隐式调用任意 Python 方法。
"""

from typing import Annotated, Any, Literal

from module.scheduler.models import Mode, ProgramDocument

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr

VERSION = 1


class ApiError(Exception):
    """可以安全展示给用户的业务异常类。

    Attributes:
        code (str): 错误代码标识。
        message (str): 面向用户的错误描述。
        details (Any, optional): 附加错误细节或诊断数据。
    """

    def __init__(self, code: str, message: str, details: Any = None):
        """初始化业务异常。

        Args:
            code (str): 错误代码。
            message (str): 错误信息。
            details (Any, optional): 细节数据。默认为 None。
        """
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


class Params(BaseModel):
    """API 入参基础模型，禁止额外字段并启用严格类型校验。"""
    model_config = ConfigDict(extra='forbid', strict=True)


class LauncherAutostartParams(Params):
    enabled: StrictBool


class PluginStorageParams(Params):
    id: StrictStr = Field(pattern=r'^[a-z0-9][a-z0-9._-]{0,79}$')
    instance: StrictStr | None = Field(default=None, max_length=128)
    key: StrictStr = Field(min_length=1, max_length=120)
    action: Literal['get', 'set', 'delete']
    value: Any = None


class LauncherCommandParams(Params):
    commandId: StrictStr = Field(min_length=1, max_length=100)


class LauncherTicketParams(Params):
    ticket: StrictStr = Field(min_length=1, max_length=128)


class RemotePairingParams(Params):
    """服务器生成的配对会话标识。"""
    id: StrictStr = Field(pattern=r'^[a-f0-9]{64}$')


class RemoteClientParams(Params):
    """本机生成的配对客户端标识。"""
    id: StrictStr = Field(pattern=r'^[a-f0-9]{32}$')


class MindShip(Params):
    """导入的舰船字段与核对状态；导出文件可原样导回，底账内部序号除外。"""
    name: StrictStr = Field(min_length=1, max_length=100)
    level: StrictInt = Field(ge=0, le=125)
    rarity: Literal['', 'N', 'R', 'SR', 'SSR', 'UR'] = ''
    base_rarity: Literal['', 'N', 'R', 'SR', 'SSR', 'UR'] = ''
    extra_exp: StrictInt | None = Field(default=None, ge=0)
    review: StrictBool = False
    source: StrictStr = Field(default='', max_length=200)
    group_type: StrictInt | None = Field(default=None, ge=1)
    full_star: StrictBool | None = None
    form: Literal['base', 'retrofit'] | None = None


class Request(Params):
    """API 顶层请求信封模型。"""
    v: Literal[1]
    type: Literal['request']
    id: StrictStr = Field(min_length=1, max_length=100)
    method: StrictStr = Field(min_length=1, max_length=80)
    params: dict[str, Any] = Field(default_factory=dict)


class AuthParams(Params):
    """鉴权请求参数模型。"""
    password: StrictStr = Field(default='', max_length=256)


class AnnouncementParams(Params):
    """公告查询参数模型。"""
    force: StrictBool = False


class SchemaParams(Params):
    """配置界面架构查询参数模型。"""
    language: Literal['zh-CN', 'en-US', 'ja-JP', 'zh-TW', 'zh-CN-neko'] = 'zh-CN'


class SearchContentParams(Params):
    """侧栏内容检索请求参数模型。"""
    query: StrictStr = Field(min_length=1, max_length=64)


class BackgroundUrlParams(Params):
    url: StrictStr = Field(min_length=8, max_length=2048)


class BackgroundGalleryAddParams(BackgroundUrlParams):
    name: StrictStr = Field(default='', max_length=120)


class BackgroundGalleryRemoveParams(Params):
    id: StrictStr = Field(min_length=1, max_length=128)


class InstanceParams(Params):
    """单实例操作通用入参模型。"""
    instance: StrictStr = Field(min_length=1, max_length=64)


class EmulatorOpenParams(InstanceParams):
    nonce: StrictStr = Field(pattern=r'^[0-9a-f]{32}$')
    proof: StrictStr = Field(pattern=r'^[0-9a-f]{64}$')


def _partial_update_schema(schema):
    """局部更新的缺失字段必须保持缺失，禁止客户端填入默认 null。"""
    for field in schema.get('properties', {}).values():
        field.pop('default', None)


class DockConfigureParams(InstanceParams):
    """共享扫描范围；跨字段校验由服务在事务内执行。"""
    min_level: int = Field(ge=1, le=125, strict=True)
    max_level: int = Field(ge=1, le=125, strict=True)
    scan_attributes: StrictBool = None
    scan_skills: StrictBool = None
    overwrite_scan: StrictBool = None


NonNegativeInt = Annotated[StrictInt, Field(ge=0)]
SkillLevel = Annotated[StrictInt, Field(ge=1, le=10)]


class DockBaseStats(Params):
    model_config = ConfigDict(extra='forbid', strict=True, json_schema_extra=_partial_update_schema)
    durability: NonNegativeInt = None
    cannon: NonNegativeInt = None
    torpedo: NonNegativeInt = None
    air: NonNegativeInt = None
    reload: NonNegativeInt = None
    antiaircraft: NonNegativeInt = None
    dodge: NonNegativeInt = None
    antisub: NonNegativeInt = None


class DockDetailFields(Params):
    model_config = ConfigDict(extra='forbid', strict=True, json_schema_extra=_partial_update_schema)
    affinity: StrictInt | None = Field(default=None, ge=0, le=200)
    oil: NonNegativeInt | None = None
    power: NonNegativeInt | None = None
    skills: list[SkillLevel | None] | None = None
    base_stats: DockBaseStats | None = None
    detail_updated_at: StrictStr | None = Field(default=None, min_length=1, max_length=64)
    stars: NonNegativeInt | None = None
    max_stars: NonNegativeInt | None = None


class DockCardChange(DockDetailFields):
    """按物理副本 ID 局部编辑底账；缺失 ID 表示新增。"""
    id: StrictInt | None = Field(default=None, ge=1)
    delete: StrictBool = False
    group_type: StrictInt | None = Field(default=None, ge=1)
    name: StrictStr = Field(default=None, min_length=1, max_length=100)
    level: StrictInt = Field(default=None, ge=0, le=125)
    rarity: Literal['', 'N', 'R', 'SR', 'SSR', 'UR'] = None
    base_rarity: Literal['', 'N', 'R', 'SR', 'SSR', 'UR'] = None
    extra_exp: StrictInt | None = Field(default=None, ge=0)
    full_star: StrictBool | None = None
    form: Literal['base', 'retrofit'] | None = None
    review: StrictBool = None
    source: StrictStr = Field(default=None, max_length=200)


class DockPatchParams(InstanceParams):
    revision: StrictStr = Field(min_length=64, max_length=64)
    changes: list[DockCardChange] = Field(min_length=1, max_length=5000)


class DockImportShip(MindShip, DockDetailFields):
    """舰船 JSON 可以包含扫描详情；保留旧记录的必需身份字段。"""


class DockStageImportParams(InstanceParams):
    revision: StrictStr = Field(min_length=64, max_length=64)
    ships: list[DockImportShip] = Field(min_length=1, max_length=5000)


class CultivationParams(InstanceParams):
    revision: StrictStr = Field(min_length=64, max_length=64)
    ship_ids: list[StrictInt] = Field(max_length=5000)
    target_level: Literal[120, 125] = 120


class DockReviewDecision(Params):
    """每个候选项独立决定；可显式指定要更新的物理副本。"""
    id: StrictStr = Field(min_length=1, max_length=100)
    accept: StrictBool
    ship_id: StrictInt | None = Field(default=None, ge=1)


class DockPendingParams(InstanceParams):
    revision: StrictStr = Field(min_length=64, max_length=64)
    pending_revision: StrictStr = Field(min_length=64, max_length=64)


class DockReviewParams(DockPendingParams):
    decisions: list[DockReviewDecision] = Field(min_length=1, max_length=10000)


class FleetTechChange(Params):
    """只修改明确提供的人工字段；科技里程碑仅接受完成或未完成。"""
    model_config = ConfigDict(extra='forbid', strict=True, json_schema_extra=_partial_update_schema)
    group_type: StrictInt = Field(ge=1)
    owned: StrictBool = False
    full_star: StrictBool = False
    lv120: StrictBool = False
    awakening_pending: StrictBool = False


class FleetTechPatchParams(InstanceParams):
    revision: StrictStr = Field(min_length=64, max_length=64)
    changes: list[FleetTechChange] = Field(default_factory=list, max_length=1000)
    nations: dict[str, StrictInt | None] = Field(default_factory=dict, max_length=4)


class MindFileParams(InstanceParams):
    filename: StrictStr = Field(min_length=1, max_length=200)
    content: StrictStr = Field(min_length=1, max_length=8_000_000)


class StockRegisterParams(InstanceParams):
    """只注册实例股票；交易账户由群内官方机器人注册。"""
    username: StrictStr = Field(min_length=2, max_length=32)
    noticeVersion: StrictStr = ''


class StockRebuildParams(InstanceParams):
    """先返回实际重建范围，用户确认后才重建本地股票身份。"""
    confirm: StrictBool = False
    scope: Literal['instance', 'all'] = 'instance'


class CreateEmulatorParams(Params):
    """首次设置随实例一起保存的模拟器参数。"""

    serial: StrictStr = Field(min_length=1, max_length=256)
    package_name: StrictStr = Field(min_length=1, max_length=128)
    server_name: StrictStr = Field(min_length=1, max_length=64)


class CreateParams(Params):
    """新建实例请求参数模型。"""
    name: StrictStr = Field(min_length=1, max_length=64)
    source: StrictStr | None = None
    import_file: StrictStr | None = None
    emulator: CreateEmulatorParams | None = None


class ImportParams(Params):
    """上传一份配置文件到导入目录，供创建实例时选用。"""

    name: StrictStr = Field(min_length=1, max_length=64)
    content: StrictStr = Field(min_length=2, max_length=2_000_000)


class TaskParams(InstanceParams):
    """单任务控制请求参数模型。"""
    task: StrictStr = Field(min_length=1, max_length=80)


class ProgramValidateParams(InstanceParams):
    """调度程序草稿的校验请求。"""

    document: ProgramDocument
    mode: Mode = 'takeover'


class ProgramSaveParams(InstanceParams):
    """按修订号保存调度程序草稿。"""

    document: ProgramDocument
    revision: StrictStr


class ProgramApplyParams(InstanceParams):
    """把草稿应用到运行中的调度器。"""

    revision: StrictStr
    mode: Mode


class ProgramSimulateParams(ProgramValidateParams):
    """带模拟上下文与步数上限的试运行请求。"""

    context: dict[str, Any] = Field(default_factory=dict)
    outcomes: list[Literal['completed', 'yielded', 'recoverable', 'failed']] = Field(default_factory=list, max_length=1000)
    steps: StrictInt = Field(default=100, ge=1, le=1000)


class ConfigChange(Params):
    """单个配置项修改条目模型。"""
    path: StrictStr = Field(min_length=1, max_length=180)
    value: Any
    expected: Any = Field(default_factory=lambda: None)


class PatchParams(InstanceParams):
    """批量配置修改请求参数模型。"""
    revision: StrictStr | None = Field(default=None, min_length=1, max_length=64)
    changes: list[ConfigChange] = Field(min_length=1, max_length=200)


class RevisionParams(InstanceParams):
    """带版本校验的请求参数模型。"""
    revision: StrictStr


class ConfigReplaceParams(RevisionParams):
    """Explicitly replace an existing instance's JSON configuration."""

    content: StrictStr = Field(min_length=2, max_length=2_000_000)


class SubscribeParams(Params):
    """WebSocket 主题订阅请求参数模型。"""
    instance: StrictStr | None = None
    topics: list[Literal['instances', 'overview', 'logs', 'preview', 'stock', 'notifications', 'launcher', 'plugins']] = Field(max_length=8)


class LogsParams(InstanceParams):
    """日志获取请求参数模型。"""
    after: StrictInt = Field(default=0, ge=0)


class StatisticsParams(InstanceParams):
    """单资源图表统计请求参数模型。"""
    days: StrictInt = Field(default=7, ge=1, le=90)
    resource: Literal['Oil', 'Coin', 'Gem', 'Cube', 'Pt', 'ActionPoint', 'Core', 'Medal', 'Merit', 'GuildCoin', 'YellowCoin', 'PurpleCoin'] = 'Oil'


class StatisticsReportParams(InstanceParams):
    """综合统计报表请求参数模型。"""
    category: Literal['resources', 'action', 'opsi', 'commission', 'ships', 'loot', 'research', 'storage'] = 'resources'
    month: StrictStr | None = Field(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    days: StrictInt = Field(default=7, ge=1, le=365)
    period: Literal['day', 'week', 'month'] = 'month'
    # 科研统计专用：只看某一期（1~9），0 表示最新有记录的一期（界面不再提供该项）
    series: StrictInt = Field(default=0, ge=0, le=20)
    # 科研统计专用：视图口径。series = 按期；consumable = 心智/物资（不分期）。
    # 不分期的口径忽略 series——只有彩装备与舰船图纸绑定期数，心智与物资各期混着出。
    scope: Literal['series', 'consumable'] = 'series'
    # 大世界掉落专用：只看某个大世界任务（任务名转下划线，如 opsi_abyssal）；空表示全部
    task: StrictStr | None = Field(default=None, pattern=r'^[a-z][a-z0-9_]{0,40}$')
    # 图表与原始记录都被隐藏时前端传 false，后端跳过序列的查询与构造
    include_series: StrictBool = True
    # 仓库物品详情：与库存表图标列相同的稳定标识，不按显示名称匹配。
    storage_item: StrictStr | None = None


class ResourceFlowsParams(InstanceParams):
    """资源管理只读区间与明细分页，不触发设备操作。"""
    days: StrictInt = Field(default=7, ge=1, le=365)
    start: StrictStr | None = Field(default=None, max_length=32)
    end: StrictStr | None = Field(default=None, max_length=32)
    resource: StrictStr | None = Field(default=None, pattern=r'^[A-Za-z][A-Za-z0-9_]{0,100}$')
    task: StrictStr | None = Field(default=None, pattern=r'^[A-Za-z][A-Za-z0-9_]{0,100}$')
    offset: StrictInt = Field(default=0, ge=0)
    limit: StrictInt = Field(default=100, ge=1, le=1000)
    through_id: StrictInt | None = Field(default=None, ge=0)


class MeowfficerScoreReportParams(InstanceParams):
    """指挥喵评分报告的只读查询。"""

    limit: StrictInt = Field(default=100, ge=1, le=500)


class MeowfficerClearReportParams(InstanceParams):
    """清空指挥喵评分报告（删掉 json / md / html 三份产物）。"""


class DeployParams(Params):
    """部署配置修改请求参数模型。"""
    values: dict[str, Any]


class UpdateStatusParams(Params):
    localOnly: StrictBool = False


class CommitsParams(Params):
    """Git 提交记录查询参数模型。"""
    offset: StrictInt = Field(default=0, ge=0)
    limit: StrictInt = Field(default=50, ge=1, le=100)


class StartupParams(InstanceParams):
    """开机启动设置请求参数模型。"""
    enabled: StrictBool | None = None
    remember: StrictBool | None = None


class AccountParams(InstanceParams):
    """独立实例密码只用于当前请求，禁止进入普通配置系统。"""
    action: Literal['create', 'unlock', 'lock', 'list', 'capture', 'select', 'enable', 'password', 'delete', 'bind_tpm', 'unbind_tpm', 'bind_local', 'unbind_local']
    password: StrictStr = Field(default='', max_length=256, repr=False)
    new_password: StrictStr = Field(default='', max_length=256, repr=False)
    label: StrictStr = Field(default='', max_length=64)
    profile: StrictStr = Field(default='', max_length=32)
    enabled: StrictBool = False


def response(request_id, result):
    """组装成功的标准响应协议字典。

    Args:
        request_id (str): 对应的请求 ID。
        result (Any): 返回的业务结果。

    Returns:
        dict: 封装后的响应报文。
    """
    return {'v': VERSION, 'type': 'response', 'id': request_id, 'ok': True, 'result': result}


def failure(request_id, error: ApiError):
    """组装失败的标准错误响应协议字典。

    Args:
        request_id (str): 对应的请求 ID。
        error (ApiError): 业务异常对象。

    Returns:
        dict: 封装后的错误响应报文。
    """
    return {'v': VERSION, 'type': 'response', 'id': request_id, 'ok': False,
            'error': {'code': error.code, 'message': error.message, 'details': error.details}}
