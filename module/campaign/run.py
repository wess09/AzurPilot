"""战役任务运行器模块。

提供战役任务的完整运行框架，包括：
- 战役地图模块的动态加载与实例化
- 多种停止条件检测（运行次数、等级、石油、金币、活动 PT 等）
- 关卡名称的标准化处理（活动名称映射、特殊 SP 名称转换、关卡循环）
- 自动搜索续战逻辑
- 委托通知处理

本模块是战役任务的顶层编排器，被 alas.py 中的任务方法调用。
负责从加载地图文件到循环执行战役的完整生命周期管理。
"""

import copy
import importlib
import os
import random

from module.campaign.campaign_base import CampaignBase
from module.campaign.campaign_event import CampaignEvent
from module.campaign.stage_name import normalize_event_stage, normalize_post_loop_stage
from module.shop.shop_status import ShopStatus
from module.campaign.campaign_ui import MODE_SWITCH_1
from module.config.config import AzurLaneConfig, TaskEnd
from module.exception import (CampaignEnd, FleetRotationBlocked, GameStuckError,
                              GameTooManyClickError, RequestHumanTakeover, ScriptEnd)
from module.handler.fast_forward import map_files, to_map_file_name
from module.logger import logger
from module.notify import handle_notify
from module.ui.page import page_campaign


class CampaignRun(CampaignEvent, ShopStatus):
    """战役任务运行器。

    管理战役任务的完整生命周期：从动态加载战役地图模块，到循环执行战役并
    检测各种停止条件。是所有战役类任务（Main、Event、GemsFarming 等）的
    基础运行框架。

    通过 load_campaign() 动态导入 campaign/ 目录下的地图定义文件，
    实例化对应的 Campaign 对象，然后通过 run() 方法循环执行战役。

    Attributes:
        folder (str): campaign/ 下的地图文件夹名称，如 'campaign_main'。
        name (str): 地图文件名，如 '7-2'、'a1'、'sp3'。
        stage (str): 关卡标识，由 name 计算得出，用于 UI 导航。
        module: 动态加载的地图模块对象。
        config (AzurLaneConfig): 配置对象。
        campaign (CampaignBase): 当前战役的执行实例。
        run_count (int): 已完成的运行次数。
        run_limit (int): 运行次数限制。
        is_stage_loop (bool): 是否处于关卡循环模式。
    """
    folder: str
    name: str
    stage: str
    module = None
    config: AzurLaneConfig
    campaign: CampaignBase
    run_count: int
    run_limit: int
    is_stage_loop = False

    def load_campaign(self, name, folder='campaign_main'):
        """加载战役地图模块。

        Args:
            name (str): campaign 目录下 .py 文件的名称。
            folder (str): campaign 下的文件夹名称。默认 'campaign_main'。

        Returns:
            bool: 成功加载返回 True，若已加载相同模块则返回 False。

        Raises:
            RequestHumanTakeover: 地图文件不存在时抛出。
        """
        if name == getattr(self, 'name', None) and folder == getattr(self, 'folder', None):
            return False

        self.name = name
        self.folder = folder

        if folder.startswith('campaign_'):
            self.stage = '-'.join(name.split('_')[1:3])
        if folder.startswith('event') or folder.startswith('war_archives'):
            self.stage = name

        try:
            self.module = importlib.import_module('.' + name, f'campaign.{folder}')
        except ModuleNotFoundError:
            logger.warning(f'Map file not found: campaign.{folder}.{name}')
            logger.warning('[战役] 未找到地图文件。通常是用户出击未适配的地图，或者运行目录有误。')
            if not os.path.exists(f'./campaign/{folder}'):
                logger.warning(f'[战役-运行] 文件夹不存在: ./campaign/{folder}')
            else:
                files = map_files(folder)
                logger.warning(f'[战役-运行] 现有文件: {files}')

            logger.critical(f'[战役] 可能的原因1: 这个活动 ({folder}) 没有 {name}')
            logger.critical(f'[战役] 可能的原因2: 你使用的AzurPilot版本太旧，请检查更新，或者使用dev_tools/map_extractor.py自行制作地图文件')
            raise RequestHumanTakeover

        config = copy.deepcopy(self.config).merge(self.module.Config())
        device = self.device
        self.campaign = self.module.Campaign(config=config, device=device)

        return True

    def triggered_stop_condition(self, oil_check=True):
        """检查是否触发战役停止条件。

        检测包括运行次数、舰船等级、石油储量、金币上限、获得新舰船、活动 PT 上限
        及任务均衡器触发等条件。

        Args:
            oil_check (bool): 是否执行石油与金币相关检查。默认 True。

        Returns:
            bool: 若触发任一停止条件则返回 True，否则返回 False。
        """
        # 运行次数限制
        if self.run_limit and self.config.StopCondition_RunCount <= 0:
            logger.hr('触发停止条件: 运行次数')
            self.config.StopCondition_RunCount = 0
            self.config.Scheduler_Enable = False
            handle_notify(
                self.config.Error_OnePushConfig,
                title=f"AzurPilot <{self.config.config_name}> campaign finished",
                content=f"<{self.config.config_name}> {self.name} reached run count limit"
            )
            return True
        # 等级限制
        if self.config.StopCondition_ReachLevel and self.campaign.config.LV_TRIGGERED:
            logger.hr(f'触发停止条件: 达到等级 {self.config.StopCondition_ReachLevel}')
            self.config.Scheduler_Enable = False
            handle_notify(
                self.config.Error_OnePushConfig,
                title=f"AzurPilot <{self.config.config_name}> campaign finished",
                content=f"<{self.config.config_name}> {self.name} reached level limit"
            )
            return True
        # 石油限制
        if oil_check:
            # 钻石限制
            self.status_get_gems()
            # 金币限制
            self.get_coin()
            oil = self.get_oil()
            runtime = self.config.__dict__.get('_scheduler_runtime')
            if runtime is not None and runtime.oil_control.target_reached(self.config, oil):
                logger.hr('石油控制: 已降到目标以下')
                return True
            if oil < max(self.config.StopCondition_OilLimitHardFloor, self.config.StopCondition_OilLimit):
                logger.hr('触发停止条件: 石油上限')
                self.config.task_delay(minute=(120, 240))
                return True
        # 金币限制
        if oil_check and self.coin_limit_triggered():
            logger.hr('触发停止条件: 物资上限')
            return True
        # 自动搜索石油限制
        if self.campaign.auto_search_oil_limit_triggered:
            runtime = self.config.__dict__.get('_scheduler_runtime')
            if runtime is not None and runtime.oil_control.target_reached(self.config):
                logger.hr('石油控制: 已降到目标以下')
                return True
            logger.hr('触发停止条件: 自动搜索石油上限')
            self.config.task_delay(minute=(120, 240))
            return True
        # 获得新舰船
        if self.config.StopCondition_GetNewShip and self.campaign.config.GET_SHIP_TRIGGERED:
            logger.hr('触发停止条件: 获得新舰船')
            self.config.Scheduler_Enable = False
            handle_notify(
                self.config.Error_OnePushConfig,
                title=f"AzurPilot <{self.config.config_name}> campaign finished",
                content=f"<{self.config.config_name}> {self.name} got new ship"
            )
            return True
        # 活动限制
        if oil_check and self.campaign.event_pt_limit_triggered():
            logger.hr('触发停止条件: 活动PT上限')
            return True
        # 自动搜索任务均衡器
        if self.config.TaskBalancer_Enable and self.campaign.auto_search_coin_limit_triggered:
            logger.hr('触发停止条件: 自动搜索物资上限')
            self.handle_task_balancer()
            return True
        # 任务均衡器
        if oil_check and self.run_count >= 1:
            if self.config.TaskBalancer_Enable and self.triggered_task_balancer():
                logger.hr('触发停止条件: 物资上限')
                self.handle_task_balancer()
                return True

        return False

    def handle_stage_name(self, name, folder, mode='normal'):
        """依次规范化名称、选择目录和循环关卡，再应用对应的运行约束。

        循环选出的名称只转小写，不重新经过活动转换；is_stage_loop 也不在
        未命中时复位，保持同一个运行器的原有状态语义。

        Args:
            name (str): 关卡原始名称。
            folder (str): 目标关卡文件夹。
            mode (str): 运行模式，如 'normal' 或 'hard'。默认 'normal'。

        Returns:
            tuple[str, str]: (标准化后的关卡名称, 最终确定的文件夹路径)。
        """
        name = to_map_file_name(name)
        folder = self._select_stage_folder(name, folder)
        # 文件存在才启用 D3 三战撤退别名，必须使用刚选定的活动目录。
        if name in ['d3-3', 'd3_3'] and folder \
                and os.path.exists(f'./campaign/{folder}/d3_3.py'):
            name = 'd3_3'
            logger.info('[战役-运行] 关卡名转换为d3_3 (三战撤退逻辑)')
        name = normalize_event_stage(name, folder)
        self._apply_event_stage_overrides(name, folder)

        for name in self._iter_stage_loop(name, folder):
            self.is_stage_loop = True
            logger.info('[战役-运行] 禁用连续清除')
            self.config.override(StopCondition_MapAchievement='non_stop')
            self.config.override(StopCondition_StageIncrease=False)

        # 困难地图选择发生在循环之后，且必须有实际地图文件。
        if mode == 'hard' and folder == 'campaign_main' and name in map_files('campaign_hard'):
            folder = 'campaign_hard'
        self._apply_event_achievement_fallback(folder)
        return normalize_post_loop_stage(name, folder), folder

    def _select_stage_folder(self, name, folder):
        """选择低耗任务的主线或活动目录，其他任务沿用调用方的目录。

        Args:
            name (str): 关卡名称。
            folder (str): 预设文件夹名称。

        Returns:
            str: 选定后的目录名称。
        """
        # GemsFarming 和 ThreeOilLowCost 自动选择活动或主线章节
        if self.config.task.command in ['GemsFarming', 'ThreeOilLowCost']:
            if self.stage_is_main(name):
                logger.info(f'Stage name {name} is from campaign_main')
                folder = 'campaign_main'
            else:
                event = getattr(self.config, 'Campaign_Event', None)
                if event and event != 'campaign_main':
                    folder = event
                elif folder and folder != 'campaign_main':
                    pass
                else:
                    folder = self.config.cross_get('GemsFarming.Campaign.Event')
                if folder is not None:
                    logger.info(f'Stage name {name} is from event {folder}')
                else:
                    logger.warning(f'Cannot get the latest event, fallback to campaign_main')
                    folder = 'campaign_main'
        return folder

    def _apply_event_stage_overrides(self, name, folder):
        """应用循环选择前的特殊章节限制，包括限时地图的舰队配置。

        Args:
            name (str): 关卡名称。
            folder (str): 关卡所属文件夹。
        """
        # TH 章节没有 map_percentage 和 3_stars
        if folder == 'event_20221124_cn' and name.startswith('th'):
            if self.config.StopCondition_MapAchievement not in ['non_stop', 'non_stop_clear_all']:
                logger.info(f'[战役-运行] 运行 event_20221124_cn 的 TH 章节时，'
                            f'StopCondition.MapAchievement 强制设置为 threat_safe')
                self.config.override(StopCondition_MapAchievement='threat_safe')
        if folder == 'event_20250724_cn' and name.startswith('ts'):
            if self.config.StopCondition_MapAchievement not in ['non_stop', 'non_stop_clear_all']:
                logger.info(f'[战役-运行] 运行 event_20250724_cn 的 TS 章节时，'
                            f'StopCondition.MapAchievement 强制设置为 threat_safe')
                self.config.override(StopCondition_MapAchievement='threat_safe')
        # event_20211125_cn 的 TSS 地图为限时地图
        if folder == 'event_20211125_cn' and 'tss' in name:
            self.config.override(
                StopCondition_OilLimit=0,  # 不消耗石油
                StopCondition_MapAchievement='100_percent_clear',
                StopCondition_StageIncrease=True,
                Emotion_Mode='ignore',  # 不消耗心情
                Fleet_Fleet2=0,  # 仅一个舰队
                Submarine_Fleet=0,  # 不使用潜艇
            )

    def _iter_stage_loop(self, name, folder):
        """按别名字典顺序选择关卡，允许结果继续命中后续别名。

        每选出一个名称就交还调用方应用运行约束，随后继续匹配；不重新
        规范化名称，也不在第一处匹配后提前结束。

        Args:
            name (str): 当前关卡名称。
            folder (str): 当前关卡目录。

        Yields:
            str: 循环选出的下一个关卡名称。
        """
        for alias, stages in self.config.STAGE_LOOP_ALIAS.items():
            alias_folder, alias = alias
            if folder == alias_folder and name == alias.lower():
                stages = [i.strip(' \t\r\n') for i in stages.split('>')]
                cycle = len(stages)
                count = int(self.config.StopCondition_RunCount)
                if count == 0:
                    stage = random.choice(stages)
                    logger.info(f'Loop stages in {name.upper()}, run random stage: {stage}')
                else:
                    index = count % cycle
                    index = 0 if index == 0 else cycle - index
                    stage = stages[index]
                    logger.info(f'Loop stages in {name.upper()} with remain run_count={count}, '
                                f'run ordered stage: {stage}')
                name = stage.lower()
                yield name

    def _apply_event_achievement_fallback(self, folder):
        """在循环选择之后处理缺少安全威胁指示器的活动。

        Args:
            folder (str): 活动目录名称。
        """
        # event_20240912_cn 没有 "威胁：安全" 指示器，回退 MapAchievement
        if folder == 'event_20240912_cn':
            if self.config.StopCondition_MapAchievement == 'threat_safe':
                logger.info(
                    'In event_20240912_cn, MapAchievement=threat_safe fallback to map_3_stars')
                self.config.override(StopCondition_MapAchievement='map_3_stars')
            if self.config.StopCondition_MapAchievement == 'threat_safe_without_3_stars':
                logger.info(
                    'In event_20240912_cn, MapAchievement=threat_safe_without_3_stars fallback to 100_percent_clear')
                self.config.override(StopCondition_MapAchievement='100_percent_clear')

    def can_use_auto_search_continue(self):
        """检查是否可以继续使用自动搜索。

        当已在自动搜索菜单中、已完成至少一次运行、且无需检查地图成就或活动 PT 时，
        可以跳过 ensure_campaign_ui 直接继续自动搜索。

        Returns:
            bool: 是否可以继续自动搜索。
        """
        # 自动搜索菜单中无法更新地图信息
        # 如果设置了地图成就则关闭
        if self.config.StopCondition_MapAchievement != 'non_stop':
            return False

        # 自律菜单无法读取活动 PT，设置上限时回到选图页复用原有停止检查。
        if self.campaign.get_event_pt_limit() > 0:
            logger.info('[战役-运行] 活动 PT 上限已启用，返回选图页检查')
            return False

        return self.run_count > 0 and self.campaign.map_is_auto_search

    def after_campaign_run(self):
        """单次战役完成后的扩展钩子。"""
        pass

    def handle_commission_notice(self):
        """检查委托通知。

        如果发现委托完成，停止当前任务并调用委托处理。

        Raises:
            TaskEnd: 发现委托通知时抛出。

        Pages:
            in: page_campaign
        """
        runtime = self.config.__dict__.get('_scheduler_runtime')
        if runtime is not None and runtime.oil_control.is_farming(self.config):
            return
        if self.config.is_task_enabled('Commission') and self.campaign.commission_notice_show_at_campaign():
            logger.info('[战役-运行] 发现委托通知')
            self.config.task_call('Commission')
            self.config.task_stop('Commission notice found')

    @staticmethod
    def _call_fleet_rotation(action, *args):
        """换船的有界失败与普通战斗故障分开，不交给通用重启恢复。"""
        try:
            return action(*args)
        except (RequestHumanTakeover, GameStuckError, GameTooManyClickError) as exc:
            raise FleetRotationBlocked(str(exc)) from exc

    def run(self, name, folder='campaign_main', mode='normal', total=0, resume=False):
        """完成战役调用后，在同一任务归因范围内核对末轮资源。"""
        from module.campaign.recovery import CAMPAIGN_RESTART_ERRORS, capture_campaign_recovery
        from module.statistics.resource_tracking import observe_campaign_end
        resume = self.__dict__.pop('_resume_campaign_run', False) or resume
        expected = self.__dict__.pop('_resume_campaign_kwargs', None)
        if expected is not None and expected != dict(name=name, folder=folder, mode=mode, total=total):
            self.config.task_stop('任务入口已切换关卡，停止使用原续接断点')
        try:
            result = self._run(name, folder=folder, mode=mode, total=total, resume=resume)
        except CAMPAIGN_RESTART_ERRORS:
            if hasattr(self, 'campaign'):
                capture_campaign_recovery(self, dict(name=name, folder=folder, mode=mode, total=total))
            raise
        except TaskEnd:
            observe_campaign_end(self.config, self.device)
            raise
        observe_campaign_end(self.config, self.device)
        return result

    def _run(self, name, folder='campaign_main', mode='normal', total=0, resume=False):
        """运行战役任务主流程。

        Args:
            name (str): .py 文件名称。
            folder (str): campaign 下的文件夹名称。默认 'campaign_main'。
            mode (str): 战役模式，如 `normal` 或 `hard`。默认 'normal'。
            total (int): 总运行次数限制。默认 0。
        """
        if resume:
            name, folder = self.name, self.folder
        else:
            name, folder = self.handle_stage_name(name, folder, mode=mode)
            self.config.override(Campaign_Name=name, Campaign_Event=folder)
            self.load_campaign(name, folder=folder)
            self.run_count = 0
            self.run_limit = self.config.StopCondition_RunCount
        resume_map = resume and self.__dict__.pop('_resume_map', False)
        while 1:
            # 结束条件
            if total and self.run_count >= total:
                break
            if self.campaign.event_time_limit_triggered():
                self.config.task_stop()

            # 日志
            logger.hr(name, level=1)
            logger.info(f'Campaign run: event="{folder}", name={name}')
            if self.config.StopCondition_RunCount > 0:
                logger.info(f'[战役-运行] 剩余次数: {self.config.StopCondition_RunCount}')
            else:
                logger.info(f'[战役-运行] 次数: {self.run_count}')

            # 确保 UI 状态
            self.device.stuck_record_clear()
            self.device.click_record_clear()
            if not self.device.has_cached_image:
                self.device.screenshot()
            self.campaign.device.image = self.device.image
            if not resume_map:
                from module.campaign.fleet_training import recover_reading
                self._call_fleet_rotation(recover_reading, self, mode)
            if resume_map:
                logger.info('[战役续接] 跳过选关与入场，恢复原战役状态循环')
            elif self.campaign.is_in_map():
                logger.info('[战役] 已在地图中，执行撤退。')
                try:
                    self.campaign.withdraw()
                except CampaignEnd:
                    pass
                self.campaign.ensure_campaign_ui(name=self.stage, mode=mode)
            elif self.campaign.is_in_auto_search_menu():
                if self.can_use_auto_search_continue():
                    logger.info('[战役] 在自动搜索菜单中，跳过 ensure_campaign_ui。')
                else:
                    logger.info('[战役] 在自动搜索菜单中，关闭。')
                    # 因为 event_20240725 任务均衡器删除了 self.campaign.ensure_auto_search_exit()
                    self.campaign.ensure_campaign_ui(name=self.stage, mode=mode)
            else:
                self.campaign.ensure_campaign_ui(name=self.stage, mode=mode)
            self.config.override(Campaign_Mode=self.campaign.config.Campaign_Mode)
            if not resume_map:
                self.disable_raid_on_event()
                self.handle_commission_notice()

            # 如果在困难模式，检查剩余次数
            if not resume_map and self.ui_page_appear(page_campaign) and MODE_SWITCH_1.get(main=self) == 'normal':
                from module.hard.hard import OCR_HARD_REMAIN
                remain = OCR_HARD_REMAIN.ocr(self.device.image)
                if not remain:
                    logger.info('[战役-运行] 困难模式剩余次数为0，延迟任务到明天')
                    self.config.task_delay(server_update=True)
                    break

            # 结束条件
            if self.triggered_stop_condition(oil_check=not resume_map and not self.campaign.is_in_auto_search_menu()):
                if not resume_map:
                    break
                self.campaign._restart_stop_requested = True

            # 更新配置
            if len(self.config.modified):
                logger.info('[战役-运行] 更新仪表盘配置')
                self.config.update()

            # 运行
            self.device.stuck_record_clear()
            self.device.click_record_clear()
            completed_count = 1
            try:
                self.campaign._resume_after_restart = resume_map
                from module.campaign.fleet_rotation import preflight_rotation
                self.campaign._fleet_rotation_preflight = lambda battle: self._call_fleet_rotation(
                    preflight_rotation, self, battle, mode)
                from module.campaign.fleet_training import after_battle_due
                self.campaign._fleet_training_after_battle = lambda: self._call_fleet_rotation(
                    after_battle_due, self, mode)
                from module.campaign.multiple_sorties import multiple_sorties_count
                batch_count = multiple_sorties_count(
                    self.config, remaining=self.config.StopCondition_RunCount,
                    total_remaining=max(total - self.run_count, 0),
                    one_time=self.campaign.config.MAP_IS_ONE_TIME_STAGE or self.is_stage_loop)
                eligible = batch_count and self.config.task.command in (
                    'Main', 'Main2', 'Main3', 'Event', 'Event2', 'Event3',
                    'EventA', 'EventB', 'EventC', 'EventD')
                if batch_count and eligible and not resume_map:
                    if self.campaign.get_event_pt_limit() > 0:
                        if batch_count > 1:
                            logger.info(f'[连续作战] 活动 PT 上限生效，本批次数 {batch_count} -> 1')
                        batch_count = 1
                    self.campaign._multiple_sorties_should_stop = self.config.task_switched
                    completed_count = self.campaign.run_multiple_sorties(batch_count)
                else:
                    self.campaign.run()
                resume_map = False
            except ScriptEnd as e:
                logger.hr('脚本结束')
                logger.info(str(e))
                # 撤退后关闭任务：禁用当前任务，调度器将运行后续任务
                if str(e) == 'DefeatWithdraw=withdraw_stop':
                    self.config.Scheduler_Enable = False
                break

            # 更新配置
            if len(self.campaign.config.modified):
                logger.info('[战役-运行] 更新仪表盘配置')
                self.campaign.config.update()
            # 运行后处理
            if completed_count == 0:
                self.config.task_delay(minute=5)
                break
            self.run_count += completed_count
            if self.config.StopCondition_RunCount:
                self.config.StopCondition_RunCount = max(
                    self.config.StopCondition_RunCount - completed_count, 0)
            for _ in range(completed_count):
                self.after_campaign_run()
            # 结束条件
            if self.triggered_stop_condition(oil_check=False):
                break
            # 一次性关卡限制
            if self.campaign.config.MAP_IS_ONE_TIME_STAGE:
                if self.run_count >= 1:
                    logger.hr('触发一次性关卡限制')
                    self.campaign.handle_map_stop()
                    break
            # 关卡循环
            if self.is_stage_loop:
                if self.run_count >= 1:
                    logger.hr('触发循环关卡切换')
                    break
            # 调度器
            if self.config.task_switched():
                self.campaign.ensure_auto_search_exit()
                self.config.task_stop()

        self.campaign.ensure_auto_search_exit()
