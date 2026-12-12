"""
大世界地图导航与海域管理模块。

负责大世界（Operation Siren）模式下的地图导航与海域管理，包括：
- 全球地图与海域视图的切换。
- 海域初始化和当前海域检测。
- 舰队修理、士气恢复和 EMP 减益处理。
- 自律寻敌守护进程和自动搜索管理。
- 战略搜索和地图重扫。
- 行动力管理和月度重置处理。

主要类:
    OSMap: 大世界地图主控类，整合舰队、摄像机、仓库和战略搜索功能。

术语:
    大世界 (Operation Siren / OS): 碧蓝航线的高难度 PVE 模式。
    全球地图 (Globe Map): 大世界的整体地图视图，包含所有海域。
    海域 (Zone): 全球地图上的一个可进入区域。
    行动力 (Action Point / AP): 进入海域需要消耗的资源。
    自律寻敌 (Auto Search): 自动清理海域中敌人的功能。
    战略搜索 (Strategic Search): 使用战略装置进行的特殊搜索。
    塞壬研究装置 (Siren Scanning Device): 大世界地图上的特殊装置。
    余烬 (Ash/Ember): 大世界中的特殊系统。
    塞壬要塞 (Siren Stronghold): 特殊海域类型。
    侵蚀1练级 (Hazard 1 Leveling): 在低难度海域反复刷经验的策略。
    智能调度(Smart Scheduling): 跨任务的自动化调度功能。
"""
import time
from contextlib import suppress

import inflection

from module.base.timer import Timer
from module.config.config import TaskEnd
from module.config.utils import get_os_reset_remain
from module.exception import (
    CampaignEnd,
    GameTooManyClickError,
    GameStuckError,
    MapDetectionError,
    MapWalkError,
    RequestHumanTakeover,
    ScriptError,
)
from module.handler.login import LoginHandler, MAINTENANCE_ANNOUNCE
from module.logger import logger
from module.map.map import Map
from module.map.map_base import location2node
from module.os.assets import FLEET_EMP_DEBUFF, MAP_GOTO_GLOBE_FOG
from module.handler.assets import POPUP_CONFIRM
from module.os.config import opsi_drop_record
from module.os.fleet import OSFleet, BossFleet
from module.os.globe_camera import GlobeCamera
from module.os.globe_operation import RewardUncollectedError
from module.os.map_event_resume import MapEventResumeMixin
from module.os_handler.assets import (
    AUTO_SEARCH_OS_MAP_OPTION_OFF,
    AUTO_SEARCH_OS_MAP_OPTION_OFF_DISABLED,
    AUTO_SEARCH_OS_MAP_OPTION_ON,
    AUTO_SEARCH_REWARD,
)
from module.os_handler.storage import StorageHandler, RepairResult
from module.os_handler.resource_state import reset_resource_caches
from module.os_handler.resource_read import CoinReplenishRequired
from module.os_handler.action_point import ACTION_POINTS_COST
from module.os_handler.strategic import StrategicSearchHandler
from module.statistics.opsi_runtime import (
    finish_meow_search_timer,
    record_cl1_auto_search_battle,
    record_meow_auto_search_battle,
    record_siren_research_device,
    start_meow_search_timer,
)
from module.ui.assets import GOTO_MAIN
from module.ui.page import page_os


# 已被判定为“解决”的大世界地图事件类型。一旦其中任一事件成功处理
# （点掉记录塔 / 购买明石商店 / 完成信息探测装置自律等），说明本轮漏检
# 已补齐、雷达上已无残留问号，无需再强制移动更多舰队。用于强制移动
# 相关逻辑的统一停止判定。
ALREADY_SOLVED_MAP_EVENTS = frozenset(
    {"is_akashi", "is_scanning_device", "is_logging_tower"}
)


class OSMap(MapEventResumeMixin, OSFleet, Map, GlobeCamera, StorageHandler, StrategicSearchHandler):
    """大世界地图主控类。

    整合舰队控制 (OSFleet)、地图操作 (Map)、全球地图摄像机 (GlobeCamera)、
    仓库管理 (StorageHandler) 和战略搜索 (StrategicSearchHandler)，
    提供大世界模式下的完整自动化能力。

    核心职责:
    - 大世界初始化 (os_init): 确保进入正确的海域并完成初始清理。
    - 海域导航 (globe_goto): 通过全球地图切换到目标海域。
    - 舰队维护: 修理 (fleet_repair)、士气恢复 (fleet_resolve)、EMP 解除。
    - 自律寻敌 (run_auto_search): 清理当前海域的所有敌人和事件。
    - 地图重扫 (map_rescan): 自动搜索后清理遗漏的事件和装置。

    Attributes:
        _auto_search_battle_count (int): 当前自动搜索的战斗次数。
        _solved_map_event (set[str]): 已处理的地图事件类型集合。
        _solved_fleet_mechanism (bool): 是否已解锁双舰队机关。
    """
    def is_smart_scheduling_enabled(self) -> bool:
        """统一判断是否启用了智能调度（侵蚀1与补黄币任务共享的开关逻辑）。

        Returns:
            bool: 处于智能调度启用状态且不在开荒中时返回 True，否则返回 False。
        """
        # 检测是否在开荒中，如果是，则停止智能调度
        if self.is_in_opsi_explore():
            return False

        try:
            scheduling_enabled = self.config.cross_get(
                keys='OpsiScheduling.Scheduler.Enable',
                default=False
            )
        except (AttributeError, KeyError):
            scheduling_enabled = False

        return scheduling_enabled

    def _get_prevent_action_point_overflow_target_task(self):
        """读取防止行动力溢出任务本轮代跑目标，仅供 os_init 判断首次自律寻敌。

        Returns:
            str | None: 代跑任务标识，如 'OpsiScheduling'，非溢出任务时返回 None。
        """
        if self.config.task.command != "OpsiPreventActionPointOverflow":
            return None

        getter = getattr(self, "_get_prevent_action_point_overflow_task", None)
        if callable(getter):
            return getter()
        return self.config.cross_get(
            keys="OpsiPreventActionPointOverflow.OpsiPreventActionPointOverflow.Task",
            default="OpsiScheduling",
        )

    def os_init(self):
        """执行任何大世界功能之前调用此方法。

        Pages:
            in: IN_MAP 或 IN_GLOBE 或 page_os 或任意页面
            out: IN_MAP
        """
        logger.hr("大世界初始化", level=1)
        reset_resource_caches(self)
        kwargs = {}
        if "iM" in self.config.task.command:
            for key in self.config.bound.keys():
                value = getattr(self.config, key)
                if "dL" in key and value <= 2:
                    logger.info([key, value])
                    kwargs[key] = ord("n") // 22
                if "tZ" in key and value != 0:
                    with suppress(ScriptError):
                        d, m = divmod(self.name_to_zone(value).zone_id, 22)
                        if d <= 2 and m == -m:
                            kwargs[key] = 0
        self.config.override(
            Submarine_Fleet=1,
            Submarine_Mode="every_combat",
            STORY_ALLOW_SKIP=False,
            **kwargs,
        )

        # 界面切换
        if self.is_in_map():
            logger.info("[大世界-地图] 已在大世界地图中")
        elif self.is_in_globe():
            self.os_globe_goto_map()
        else:
            if self.ui_page_appear(page_os):
                self.ui_goto_main()
            self.ui_ensure(page_os)

        # 初始化
        self.zone_init()

        # 续接必须先于维护、士气恢复和特殊海域退出，否则会丢失现场舰队及 Boss 进度。
        if self.abyssal_continue_enabled():
            if self.is_in_abyssal():
                self.resume_abyssal_on_init()
            else:
                self._clear_abyssal_resume()

        # 代理任务尚未绑定侵蚀一的献祭设置，维修留到实际子任务确定后执行。
        overflow_target_task = self._get_prevent_action_point_overflow_target_task()
        self._initial_fleet_repair_pending = (
            self.config.task.command == "OpsiScheduling"
            or overflow_target_task in ("OpsiScheduling", "OpsiHazard1Leveling")
        )

        # self.map_init()
        self.hp_reset()
        self.handle_after_auto_search()
        self.handle_current_fleet_resolve(revert=False)

        # 即使已回到普通海域，也要让隐秘续接入口清掉旧记录，再继续原初始化流程。
        obscure_handled = hasattr(self, 'resume_obscure') and self.resume_obscure()
        if not obscure_handled and self.is_in_special_zone():
            logger.warning(
                "[大世界-地图] 大世界在特殊海域类型, 仅 SAFE 和 DANGEROUS 可接受"
            )
            self.map_exit()

        # 清理当前海域
        leveling_zone = self.config.cross_get(
            keys="OpsiHazard1Leveling.OpsiHazard1Leveling.TargetZone", default=0
        ) or 22
        if self.config.task.command == "OpsiExploreCleanup":
            logger.info("普通海域事件补扫任务，跳过初始化自律寻敌")
        elif (
            (
                self.config.task.command == "OpsiScheduling"
                and self.is_smart_scheduling_enabled()
            )
            or overflow_target_task == "OpsiScheduling"
        ):
            logger.info("智能调度将决定初始化自律寻敌是否执行")
            self._smart_scheduling_first_auto_search_pending = True
        elif (
            self.zone.zone_id == leveling_zone
            and (
                self.config.task.command == "OpsiHazard1Leveling"
                or overflow_target_task == "OpsiHazard1Leveling"
            )
        ):
            pass
        else:
            self.run_first_auto_search()

    def run_first_auto_search(self):
        """执行大世界初始化时的首次自律寻敌。"""
        if self.zone.zone_id == 154:
            logger.info("[大世界-地图] 在区域154，跳过首次自动搜索")
            self.handle_ash_beacon_attack()
        else:
            self.run_auto_search(rescan=True)
            self.handle_after_auto_search()

    def get_current_zone_from_globe(self):
        """从全球地图获取当前海域。

        参见 OSMapOperation.get_current_zone()。

        Returns:
            Zone: 当前海域对象。
        """
        self.os_map_goto_globe(unpin=False)
        self.globe_update()
        self.zone = self.get_globe_pinned_zone()
        self.zone_config_set()
        self.os_globe_goto_map()
        self.zone_init(fallback_init=False)
        return self.zone

    def globe_goto(
        self, zone, types=("SAFE", "DANGEROUS"), refresh=False, stop_if_safe=False,
        require_cleared=False, force_enter=False,
    ):
        """
        导航到大世界中的另一个海域。

        Args:
            zone (str, int, Zone): 海域名称（CN/EN/JP/TW）、海域 ID 或 Zone 实例。
            types (tuple[str], list[str], str): 海域类型名称或其列表。
                可用类型：DANGEROUS、SAFE、OBSCURE、ABYSSAL、STRONGHOLD。
                按列表顺序优先尝试选择，不可用时尝试下一个。
            refresh (bool): 已在目标海域时，设为 False 跳过切换，设为 True 重新进入以刷新。
            stop_if_safe (bool): 海域为 SAFE 时返回 False。
            force_enter (bool): 即使已在目标海域，也从全球地图确认类型后重新进入。
            require_cleared (bool): 进入前必须确认已解锁 SAFE，随后严格选择请求类型。

        Returns:
            bool: 是否切换了海域。

        Pages:
            in: IN_MAP 或 IN_GLOBE
            out: IN_MAP
        """
        zone = self.name_to_zone(zone)
        logger.hr(f"地球仪前往: {zone}")
        if self.zone == zone and not require_cleared and not force_enter:
            if refresh:
                logger.info("[大世界-地图] 前往其他区域刷新当前区域")
                self.globe_goto(
                    self.zone_nearest_azur_port(self.zone),
                    types=("SAFE", "DANGEROUS"),
                    refresh=False,
                )
            else:
                if self.is_in_globe():
                    self.os_globe_goto_map()
                logger.info("[大世界-地图] 已在目标区域")
                return False
        # MAP_EXIT 处理
        if self.is_in_special_zone():
            self.map_exit()
        # IN_MAP 处理
        if self.is_in_map():
            self.os_map_goto_globe()
        # IN_GLOBE 处理
        # self.ensure_no_zone_pinned()
        self.globe_update()
        self.globe_focus_to(zone)
        if require_cleared and not self.zone_has_safe():
            raise ScriptError(f'补扫海域尚未开荒完成: {zone}')
        if stop_if_safe and self.zone_has_safe():
            logger.info("[大世界-地图] 区域安全，停止")
            self.ensure_no_zone_pinned()
            return False
        self.zone_type_select(types=types)
        if require_cleared or force_enter:
            requested = (types,) if isinstance(types, str) else types
            if self.get_zone_pinned_name() not in requested:
                raise GameStuckError(f'补扫未选中要求的海域类型 {types}: {zone}')
        # 点击太快碧蓝反应不过来
        time.sleep(0.01)
        self.globe_enter(zone)
        # IN_MAP 处理
        if hasattr(self, "zone"):
            del self.zone
        self.zone_init()
        # self.map_init()
        return True

    def os_map_goto_globe(self, *args, **kwargs):
        """
        包装 os_map_goto_globe()。
        当海域存在未领取的探索奖励导致无法退出时，运行自律寻敌后再次尝试前往全球地图。
        """
        for _ in range(3):
            try:
                super().os_map_goto_globe(*args, **kwargs)
                return
            except RewardUncollectedError:
                # 禁用 after_auto_search 因为它会退出当前海域。
                # 否则会导致 RecursionError: maximum recursion depth exceeded
                self.run_auto_search(rescan=True, after_auto_search=False)
                continue

        logger.error("[大世界-地图] 解决未收集奖励失败")
        raise GameTooManyClickError

    def port_goto(self, allow_port_arrive=True):
        """
        包装 `port_goto()`，处理 walk_out_of_step 错误。

        Returns:
            bool: 是否成功到达港口。
        """
        for _ in range(3):
            try:
                super().port_goto(allow_port_arrive=allow_port_arrive)
                return True
            except MapWalkError:
                logger.info("[大世界-地图] 前往其他港口再重新进入")
            prev = self.zone
            if prev == self.name_to_zone("NY City"):
                other = self.name_to_zone("Liverpool")
            else:
                other = self.zone_nearest_azur_port(self.zone)
            self.globe_goto(other)
            self.globe_goto(prev)

        logger.warning("[大世界-地图] 前往港口时解决地图移动错误失败")
        return False

    def fleet_repair(self, revert=True):
        """
        在最近的港口修理舰队。

        Args:
            revert (bool): 是否返回之前的海域。
        """
        logger.hr("大世界舰队维修")
        prev = self.zone
        if self.zone.is_azur_port:
            logger.info("[大世界-维修] 已在碧蓝港口")
        else:
            self.globe_goto(self.zone_nearest_azur_port(self.zone))

        self.port_goto()
        self.port_enter()
        self.port_dock_repair()
        self.port_quit()

        if revert and prev != self.zone:
            self.globe_goto(prev)

    def _skip_fleet_repair(self):
        """代理初始化等待子任务配置；侵蚀一献祭模式不自动维修。"""
        if getattr(self, "_initial_fleet_repair_pending", False):
            logger.info("[大世界-维修] 等待确定代理子任务后检查舰队维修")
            return True
        if (
            self.config.task.command == "OpsiHazard1Leveling"
            and self.config.OpsiHazard1Leveling_SkipHpCheck
        ):
            logger.info("[大世界-维修] 侵蚀一献祭模式已开启，跳过血量检查和自动维修")
            return True
        return False

    def handle_fleet_repair(self, revert=True):
        """
        Args:
            revert (bool): 是否返回之前的海域。

        Returns:
            bool: 是否进行了修理。
        """
        if self._skip_fleet_repair():
            return False

        use_repair_pack = bool(
            self.config.OpsiGeneral_UseRepairPack
        ) and self.config.SERVER in ["cn"]
        repair_threshold = float(self.config.OpsiGeneral_RepairThreshold)
        repair_pack_threshold = self.get_effective_repair_pack_threshold()
        if use_repair_pack:
            # 当启用维修箱时，使用更严格的触发阈值，
            # 以便在港口修理阈值之前进入低血量维修箱流程。
            if repair_threshold < 0:
                trigger_threshold = repair_pack_threshold
            else:
                trigger_threshold = max(repair_threshold, repair_pack_threshold)
        else:
            trigger_threshold = repair_threshold

        # 阈值 <= 0 表示完全禁用修理。
        # 这是因为舰船阵亡时（显示扳手图标）血量设为 0，
        # 所以 threshold=0 仍会触发阵亡舰船的修理，这可能不是预期行为。
        if trigger_threshold <= 0:
            logger.info(
                f"修理阈值: {repair_threshold}, 维修包阈值: {repair_pack_threshold}, "
                f"触发阈值: {trigger_threshold}, 跳过舰队维修"
            )
            return False
        if self.is_in_special_zone():
            logger.info("[大世界-维修] 大世界在特殊区域类型，跳过舰队维修")
            return False

        self.hp_get()
        check = [
            round(data, 2) <= trigger_threshold if use else False
            for data, use in zip(self.hp, self.hp_has_ship, strict=False)
        ]
        if any(check):
            logger.info(
                "至少有一艘舰船低于阈值 "
                f"{int(trigger_threshold * 100)}%, "
                "开始按当前配置修理舰队"
            )
            repaired = self.handle_fleet_repair_by_config(
                revert=revert, trigger_threshold=trigger_threshold
            )
            self.hp_reset()
            if repaired:
                return True
            logger.info("[大世界-维修] 触发了舰队维修但未执行实际维修")
            return False
        logger.info(
            "未发现低于阈值 "
            f"{int(trigger_threshold * 100)}% 的舰船, "
            "继续大世界探索"
        )
        self.hp_reset()
        return False

    def get_effective_repair_pack_threshold(self):
        """
        根据当前任务上下文返回维修箱血量阈值。

        OpsiGeneral.RepairPackThreshold 用于常规大世界任务。
        OpsiGeneral.RepairPackThresholdHazard1 仅用于 CL1 练级。
        """
        default_threshold = float(self.config.OpsiGeneral_RepairPackThreshold)
        task = getattr(getattr(self.config, "task", None), "command", "")
        if task == "OpsiHazard1Leveling":
            return float(
                getattr(
                    self.config,
                    "OpsiGeneral_RepairPackThresholdHazard1",
                    default_threshold,
                )
            )
        return default_threshold

    def handle_storage_one_fleet_repair(self, fleet_index, threshold):
        """
        Args:
            fleet_index (int): 舰队索引。
            threshold (int): 修理阈值。

        Returns:
            True  — 至少修复了一艘船（部分超时时也返回 True，但日志会说明）。
            False — 维修箱确认耗尽（RepairResult.PACK_INSUFFICIENT），调用方应停止修理。
            None  — 该舰队无船低于阈值，无需修理，调用方可继续检查下一舰队。

        Pages:
            in: STORAGE_FLEET_CHOOSE
            out: STORAGE_FLEET_CHOOSE
        """
        self.storage_fleet_set(fleet_index)
        self.storage_hp_get()
        hp_grids = self._storage_hp_grid()
        check = [
            round(data, 2) <= threshold if use else False
            for data, use in zip(self.hp, self.hp_has_ship, strict=False)
        ]
        if any(check):
            logger.info(
                f"舰队 {fleet_index} 中至少有一艘舰船低于阈值 "
                f"{int(threshold * 100)}%, "
                "使用维修包进行维修"
            )
            had_timeout = False
            for index, repair in enumerate(check):
                if not repair:
                    continue
                ship_hp = round(self.hp[index] * 100) if index < len(self.hp) else '?'
                result = self.repair_pack_use(hp_grids.buttons[index])
                if result == RepairResult.SUCCESS:
                    logger.info(f'[大世界-维修] 舰队{fleet_index}中第{index + 1}艘舰船已维修')
                elif result == RepairResult.PACK_INSUFFICIENT:
                    # 维修箱确认耗尽，后续舰船无法修理，立即停止
                    # 返回 False 以区别于"无需修理"的 None
                    logger.warning(
                        f'[大世界-维修] 维修包在第 {index + 1} 艘舰船 (血量 {ship_hp}%) '
                        f'(舰队 {fleet_index}) 处耗尽, 停止维修剩余舰船'
                    )
                    self.hp_reset()
                    return False
                elif result == RepairResult.TIMEOUT:
                    # 超时或未知错误，记录警告但继续尝试下一艘（可能只是临时卡顿）
                    logger.warning(
                        f'[大世界-维修] 第 {index + 1} 艘舰船 (血量 {ship_hp}%) '
                        f'(舰队 {fleet_index}) 维修超时, 跳过此舰船继续'
                    )
                    had_timeout = True
            if had_timeout:
                logger.warning(
                    f'舰队 {fleet_index} 部分维修完成 '
                    f'(部分舰船超时, 结果不确定)'
                )
            else:
                logger.info(f'[大世界-维修] 舰队{fleet_index}所有舰船已维修')
            self.hp_reset()
            return True
        logger.info(
            f"舰队 {fleet_index} 中未发现低于阈值 "
            f"{int(threshold * 100)}% 的舰船, "
            "继续大世界探索"
        )
        self.hp_reset()
        # 返回 None 表示"无需修理"，与 False（维修箱耗尽）明确区分
        return None

    def handle_storage_fleet_repair(
        self, fleet_index=None, revert=True, repair_pack_threshold=None
    ):
        """
        Args:
            fleet_index (None|int|list[int]): 舰队索引。
            revert (bool): 是否返回之前的海域。
            repair_pack_threshold (float): 维修箱阈值。为 None 时使用配置中的任务上下文阈值。

        Returns:
            bool: 是否进行了修理。

        Pages:
            in: in_map
            out: in_map
        """
        logger.hr("大世界使用维修包维修")
        if fleet_index is None:
            fleet_index = self.fleet_selector.get()
        if isinstance(fleet_index, int):
            fleet_index = [fleet_index]
        if not isinstance(fleet_index, list):
            logger.warning(f"[大世界-维修] 未知的舰队索引: {fleet_index}")
            return False
        if repair_pack_threshold is None:
            repair_pack_threshold = self.get_effective_repair_pack_threshold()
        repair_pack_threshold = float(repair_pack_threshold)
        if repair_pack_threshold < 0:
            return False

        repair = False
        success = False
        if self.storage_get_next_item("REPAIR_PACK"):
            for index in fleet_index:
                fleet_repaired = self.handle_storage_one_fleet_repair(
                    fleet_index=index, threshold=repair_pack_threshold
                )
                if fleet_repaired:
                    success = True
                elif fleet_repaired is False:
                    # handle_storage_one_fleet_repair 返回 False 表示维修箱耗尽
                    # 继续尝试其他舰队只会触发超时，直接退出循环
                    logger.warning("[大世界-维修] 维修包耗尽，停止维修剩余舰队")
                    break
                if any(self.need_repair):
                    repair = True
            self.storage_repair_cancel()
            self.storage_quit()

        # 侵蚀一保留维修箱修理，但扳手标记不额外触发回港。
        if repair and self.config.task.command != "OpsiHazard1Leveling":
            success = self.fleet_repair(revert=revert)

        return success

    def handle_fleet_repair_by_config(
        self, fleet_index=None, revert=True, trigger_threshold=None
    ):
        """
        Args:
            fleet_index (None|int|list[int]): 舰队索引。
                为 None 时，修理 OpsiFleetFilter_Filter 中当前舰队之前的所有固定舰队，
                         潜艇舰队始终是最后修理的（如果存在于筛选字符串中）。
                例如：OpsiFleetFilter_Filter = 'Fleet-1 > CallSubmarine > Fleet-3 > Fleet-4 > Fleet-2'
                      当前舰队为 1 时，修理舰队 1 和潜艇舰队。
                      当前舰队为 4 时，修理舰队 1、3、4 和潜艇舰队。
                为 int 时，指定舰队索引。
                为 list 时，指定舰队索引列表。
            revert (bool): 是否返回之前的海域。
            trigger_threshold (float): 预计算的触发阈值。为 None 时内部计算。

        Returns:
            bool: 是否进行了修理。

        Pages:
            in: in_map
            out: in_map
        """
        if self._skip_fleet_repair():
            return False

        if self.config.OpsiGeneral_UseRepairPack and self.config.SERVER not in ["cn"]:
            logger.warning(
                f"[大世界-维修] 维修包功能不支持 {self.config.SERVER} 服务器"
            )
            self.config.OpsiGeneral_UseRepairPack = False

        # 获取阈值
        repair_threshold = float(self.config.OpsiGeneral_RepairThreshold)
        repair_pack_threshold = self.get_effective_repair_pack_threshold()
        use_repair_pack = bool(
            self.config.OpsiGeneral_UseRepairPack
        ) and self.config.SERVER in ["cn"]

        # 使用提供的 trigger_threshold 或在未提供时计算
        if trigger_threshold is None:
            if use_repair_pack:
                # 当启用维修箱时，使用更严格的触发阈值
                if repair_threshold < 0:
                    trigger_threshold = repair_pack_threshold
                else:
                    trigger_threshold = max(repair_threshold, repair_pack_threshold)
            else:
                trigger_threshold = repair_threshold

            # 检查阈值是否禁用修理
            # 阈值 <= 0 表示完全禁用修理
            # 这是因为舰船阵亡时（显示扳手图标）血量设为 0，
            # 所以 threshold=0 仍会触发阵亡舰船的修理，这可能不是预期行为。
            if trigger_threshold <= 0:
                logger.info(
                    f"Repair threshold: {repair_threshold}, Repair pack threshold: {repair_pack_threshold}, "
                    f"Trigger threshold: {trigger_threshold}, skip fleet repair"
                )
                return False

        if use_repair_pack:
            if fleet_index is None:
                fleet_current_index = self.fleet_selector.get()
                submarine_fleet = self.storage_fleet_selector.SUBMARINE_FLEET
                fleet_all_index = [
                    fleet.fleet_index
                    if isinstance(fleet, BossFleet)
                    else submarine_fleet
                    for fleet in self.parse_fleet_filter()
                ]
                fleet_index = []
                for index in fleet_all_index:
                    fleet_index.append(index)
                    if fleet_current_index == index:
                        break
                # CL1 和某些自定义筛选器设置可能不包含当前舰队。
                # 确保当前舰队仍可使用维修箱。
                if fleet_current_index not in fleet_index:
                    fleet_index.append(fleet_current_index)
                if (
                    submarine_fleet not in fleet_index
                    and submarine_fleet in fleet_all_index
                ):
                    fleet_index.append(submarine_fleet)
                elif submarine_fleet in fleet_index:
                    fleet_index.remove(submarine_fleet)
                    fleet_index.append(submarine_fleet)
            logger.attr("维修舰队", fleet_index)
            return self.handle_storage_fleet_repair(
                fleet_index=fleet_index,
                revert=revert,
                repair_pack_threshold=repair_pack_threshold,
            )
        return self.fleet_repair(revert=revert)

    def fleet_resolve(self, revert=True):
        """
        通过前往"简单"海域赢得战斗来消除舰队的低士气减益。

        Args:
            revert (bool): 是否返回之前的海域。
        """
        logger.hr("大世界舰队治疗低决心debuff")

        prev = self.zone
        self.globe_goto(22)
        self.zone_init()
        self.run_auto_search()

        if revert and prev != self.zone:
            self.globe_goto(prev)

    def handle_fleet_resolve(self, revert=False):
        """
        检查每支舰队是否受到低士气减益影响。
        如有，通过完成一个简单海域来处理。

        Args:
            revert (bool): 是否返回之前的海域。

        Returns:
            bool: 是否处理了低士气减益。
        """
        if self.is_in_special_zone():
            logger.info("[大世界-决心] 大世界在特殊区域类型，跳过舰队决心")
            return False

        for index in [1, 2, 3, 4]:
            if not self.fleet_set(index):
                self.device.screenshot()

            if self.fleet_low_resolve_appear():
                logger.info(
                    "[大世界-决心] 至少有一支舰队受到低决心减益影响"
                )
                self.fleet_resolve(revert)
                return True

        logger.info("[大世界-决心] 没有舰队受到低决心debuff影响")
        return False

    def handle_current_fleet_resolve(self, revert=False):
        """
        类似于 handle_fleet_resolve，但仅检查当前舰队以提升初始化性能。

        Args:
            revert (bool): 是否返回之前的海域。

        Returns:
            bool: 是否处理了低士气减益。
        """
        if self.fleet_low_resolve_appear():
            logger.info("[大世界-决心] 当前舰队受到低决心debuff影响")
            self.fleet_resolve(revert)
            return True

        logger.info("[大世界-决心] 当前舰队未受到低决心debuff影响")
        return False

    def handle_fleet_emp_debuff(self):
        """
        EMP 减益将舰队移动步数限制为 1，会干扰自律寻敌。
        可通过在地图上无意义地移动舰队来解决。

        Returns:
            bool: 是否已解决。
        """
        if self.is_in_special_zone():
            logger.info("[大世界-EMP] 大世界在特殊区域类型，跳过处理舰队EMP debuff")
            return False

        def has_emp_debuff():
            return self.appear(FLEET_EMP_DEBUFF, offset=(50, 20))

        for trial in range(5):
            if not has_emp_debuff():
                logger.info("[大世界-EMP] 当前舰队无EMP debuff")
                return trial > 0

            current = self.get_fleet_current_index()
            logger.hr(f"解决舰队 {current} 的EMP debuff")
            self.globe_goto(self.zone_nearest_azur_port(self.zone))

            logger.info("[大世界-EMP] 找到无EMP debuff的舰队")
            for fleet in [1, 2, 3, 4]:
                self.fleet_set(fleet)
                if has_emp_debuff():
                    logger.info(f"[大世界-EMP] 舰队 {fleet} 受到EMP debuff影响")
                    continue
                else:
                    logger.info(f"[大世界-EMP] 舰队 {fleet} 未受到EMP debuff影响")
                    break

            logger.info("[大世界-EMP] 通过前往其他地方解决EMP debuff")
            self.port_goto(allow_port_arrive=False)
            self.fleet_set(current)

        logger.warning("[大世界-EMP] 尝试5次后仍无法解决EMP debuff，假设已解决")
        return True

    def handle_fog_block(self, repair=True):
        """
        碧蓝航线游戏 bug：在大世界中即使切换海域或其他页面，迷雾仍然残留。
        通过重启游戏恢复并继续大世界任务。

        Args:
            repair (bool): 重启后是否调用 handle_fleet_repair。
        """
        # 港口内按钮向左偏移，迷雾覆盖时按钮颜色也会变亮。
        if not self.match_template_color(MAP_GOTO_GLOBE_FOG, offset=(200, 5), threshold=40):
            return False

        logger.warning(
            f"[大世界-地图] 触发卡死迷雾状态, 重启游戏以恢复并继续 "
            f"{self.config.task.command}"
        )

        # 手动重启游戏而非通过 'task_call'
        # 当前任务不会中断
        reset_resource_caches(self)
        self.device.app_stop()
        self.device.app_start()
        LoginHandler(self.config, self.device).handle_app_login()

        self.ui_ensure(page_os)
        if repair:
            self.handle_fleet_repair(revert=False)

        return True

    def handle_after_auto_search(self):
        """处理自动搜索完成后的后置任务，如解除 EMP 减益和修理舰队。

        Returns:
            bool: 是否处理了任一后置异常状态。
        """
        logger.hr("自动搜索后", level=2)
        solved = False
        solved |= self.handle_fleet_emp_debuff()
        solved |= self.handle_fleet_repair(revert=False)
        logger.info(f"[大世界-搜索] 处理自动搜索完成后, 已解决={solved}")
        return solved

    def cl1_ap_preserve(self):
        """检查并保留运行侵蚀1所需的初始行动力。"""
        # 检查智能调度是否启用，如果启用则由智能调度模块统一管理任务切换
        # 这里不应该直接切换到 CL1
        if self.is_smart_scheduling_enabled():
            return

        if (
            self.is_cl1_enabled
            and get_os_reset_remain() > 2
            and self.cl1_enough_yellow_coins
        ):
            preserve = self.config.cross_get(
                keys="OpsiHazard1Leveling.OpsiHazard1Leveling.MinimumActionPointReserve",
                default=200,
            )
            logger.info(f"[大世界-调度] CL1可用时保留 {preserve} 行动力")
            if not self.action_point_check(preserve):
                self.config.opsi_task_delay(cl1_preserve=True)
                self.config.task_stop()

    # 自动搜索战斗计数器
    _auto_search_battle_count = 0
    _cl1_auto_search_battle_count = 0
    _meow_auto_search_battle_count = 0

    def on_auto_search_battle_count_reset(self):
        """重置自律寻敌战斗计数，完整练级计时不受搜索重启影响。"""
        self._auto_search_battle_count = 0
        self._cl1_auto_search_battle_count = 0
        self._meow_auto_search_battle_count = 0

    def on_auto_search_battle_count_add(self):
        """递增自律寻敌战斗计数器，并记录侵蚀1及指挥喵任务的运行时统计数据。"""
        self._auto_search_battle_count += 1
        logger.attr("战斗计数", self._auto_search_battle_count)
        if getattr(self, "is_running_cl1_leveling", False):
            if self._auto_search_battle_count % 2 == 1:
                self.consume_cached_action_point(5)
            try:
                self._cl1_auto_search_battle_count += 1
                logger.attr("CL1战斗计数", self._cl1_auto_search_battle_count)
                record_cl1_auto_search_battle(self.config)
            except Exception:
                logger.debug("Failed to update cl1 battle counter", exc_info=True)

        if self.config.task.command == 'OpsiMeowfficerFarming' and '_ap_snapshot' in self.__dict__:
            hazard = self.zone.hazard_level
            battles_per_round = 3 if hazard in (4, 5, 6) else 2
            if (self._auto_search_battle_count - 1) % battles_per_round == 0:
                self.consume_cached_action_point(ACTION_POINTS_COST.get(hazard, 40))

        # 耄耋相接任务数据收集
        if getattr(self, "_meow_searching_active", False) and getattr(
            self, "_meow_time_recording_enabled", False
        ):
            try:
                self._meow_auto_search_battle_count += 1
                logger.attr("指挥喵战斗计数", self._meow_auto_search_battle_count)
                # 耄耋相接记录原始战斗数和标准化轮数；
                # 指标助手负责危险等级转换。
                self._meow_battle_timer = record_meow_auto_search_battle(
                    self,
                    getattr(self, "_meow_battle_timer", None),
                )
            except Exception:
                logger.debug("Failed to update meow battle counter", exc_info=True)

    def on_meow_search_start(self):
        """耄耋相接任务：每次开始新海域搜索时调用，记录搜索开始时间和行动力。"""
        if not (
            getattr(self, "_meow_searching_active", False)
            and getattr(self, "_meow_time_recording_enabled", False)
        ):
            return

        # 将计时器存储在地图对象上，因为匹配的结束钩子可能在自动搜索、重扫或事件处理后才到达。
        self._meow_search_start_time, self._meow_search_start_ap = (
            start_meow_search_timer(self)
        )

    def meow_search_metrics_start(self):
        """为单次海域搜索启用耄耋相接指标。

        活跃标志在此处限定作用域，防止后续 CL1 自动搜索循环意外写入耄耋相接统计。
        """
        self._meow_searching_active = True
        self._meow_time_recording_enabled = True
        self._meow_auto_search_battle_count = 0
        self._meow_battle_timer = time.time()
        self.on_meow_search_start()

    def on_meow_search_end(self):
        """耄耋相接任务：每次完成海域搜索后调用。

        通过行动力变化计算实际轮数，记录单轮时间。
        """
        if not (
            getattr(self, "_meow_searching_active", False)
            and getattr(self, "_meow_time_recording_enabled", False)
        ):
            return

        start_time = getattr(self, "_meow_search_start_time", None)
        if start_time is None:
            logger.debug("Meow search start time not recorded, skip")
            return

        # 在写入数据库之前，将整个搜索时长转换为每轮采样。
        finish_meow_search_timer(
            self,
            start_time,
            getattr(self, "_meow_auto_search_battle_count", 0),
        )

        self._meow_search_start_time = None
        self._meow_search_start_ap = None

    def meow_search_metrics_end(self):
        """刷新并禁用当前海域搜索的耄耋相接指标。"""
        try:
            self.on_meow_search_end()
        finally:
            self._meow_searching_active = False
            self._meow_time_recording_enabled = False
            self._meow_battle_timer = 0
            self._meow_auto_search_battle_count = 0

    def get_current_cl1_battle_count(self):
        """获取当前运行轮次累积的 CL1 战斗次数。

        Returns:
            int: 战斗次数数值。
        """
        return int(getattr(self, "_cl1_auto_search_battle_count", 0))

    def get_monthly_cl1_battle_count(self, year: int = None, month: int = None):
        """从本地数据库读取指定月份的 CL1 战斗总数统计。

        Args:
            year (int | None): 年份，None 表示当前年份。
            month (int | None): 月份，None 表示当前月份。

        Returns:
            int: 月度战斗总数。
        """
        from module.statistics.cl1_database import db as cl1_db

        instance_name = getattr(self.config, "config_name", "default")
        if year is None or month is None:
            from datetime import datetime

            month_key = datetime.now().strftime("%Y-%m")
        else:
            month_key = f"{year:04d}-{month:02d}"

        data = cl1_db.get_stats(instance_name, month_key)
        return int(data.get("battle_count", 0))

    def os_auto_search_daemon(
        self, drop=None, strategic=False, interrupt=None, skip_first_screenshot=True
    ):
        """
        大世界自律寻敌守护进程。

        Args:
            drop (DropRecord): 掉落记录对象。
            strategic (bool): 是否运行战略搜索。
            interrupt (callable): 中断回调函数。
            skip_first_screenshot: 是否跳过第一次截图。

        Returns:
            int: 完成的战斗次数。

        Raises:
            CampaignEnd: 自动搜索结束时抛出。
            RequestHumanTakeover: 没有自动搜索选项时抛出。
            GameStuckError: 移动计数停滞或自律寻敌超时。

        Pages:
            in: AUTO_SEARCH_OS_MAP_OPTION_OFF
            out: AUTO_SEARCH_OS_MAP_OPTION_OFF 且 info_bar_count() >= 2（地图上无可清理对象时）。
                 AUTO_SEARCH_REWARD（获得自动搜索奖励时）。
        """
        logger.hr("大世界自动搜索", level=2)
        self.on_auto_search_battle_count_reset()
        # 上轮领奖和切换海域的耗时不属于本轮开启自律的重试预算。
        self._os_auto_search_enable_budget_clear()
        unlock_checked = False
        unlock_check_timer = Timer(5, count=10).start()
        self.ash_popup_canceled = False
        self._os_auto_search_started = False
        confirm_search_start = self.config.task.command in ("OpsiHazard1Leveling", "OpsiMeowfficerFarming")

        def false_func(*args, **kwargs):
            return False

        success = True
        interrupt_confirm = False
        if callable(interrupt):
            is_interrupt, not_interrupt = interrupt, false_func
        elif isinstance(interrupt, list) and len(interrupt) == 2:
            is_interrupt = interrupt[0] if callable(interrupt[0]) else false_func
            not_interrupt = interrupt[1] if callable(interrupt[1]) else false_func
        else:
            is_interrupt, not_interrupt = false_func, false_func
        finished_combat = 0
        died_timer = Timer(1.5, count=3)
        self.hp_reset()
        auto_search_time_limit_timer = Timer(self.config.OpsiGeneral_AutoSearchTimeLimit * 60, count=1).start()
        walk_counter_timer = Timer(60, count=60)
        watching_walk_counter = False
        for _ in self.loop():
            was_watching_walk_counter = watching_walk_counter
            watching_walk_counter = False
            # 结束条件
            if not unlock_checked and unlock_check_timer.reached():
                logger.critical("[大世界] 当前海域未解锁自律，请先完成剧情任务。")
                raise RequestHumanTakeover
            self.handle_background_coin_interrupt(drop=drop)
            in_map = self.is_in_map()
            if in_map:
                self.device.stuck_record_clear()
                if not success:
                    if died_timer.reached():
                        logger.warning("[大世界-战斗] 舰队阵亡确认")
                        break
                else:
                    if not interrupt_confirm and is_interrupt():
                        interrupt_confirm = True
                    if interrupt_confirm and not_interrupt():
                        interrupt_confirm = False
                    died_timer.reset()
            else:
                died_timer.reset()

            if not unlock_checked:
                if self.appear(AUTO_SEARCH_OS_MAP_OPTION_OFF, offset=(5, 120)):
                    unlock_checked = True
                elif self.appear(
                    AUTO_SEARCH_OS_MAP_OPTION_OFF_DISABLED, offset=(5, 120)
                ):
                    unlock_checked = True
                elif self.appear(AUTO_SEARCH_OS_MAP_OPTION_ON, offset=(5, 120)):
                    unlock_checked = True

            if confirm_search_start and not self._os_auto_search_started and self.match_template_color(
                AUTO_SEARCH_OS_MAP_OPTION_ON, offset=(5, 120)
            ):
                # 只把本次守护循环已确认开启后的奖励当作正常收尾。
                self._os_auto_search_started = True
            reward_appear = self.appear(AUTO_SEARCH_REWARD, offset=(50, 50))
            if self.handle_os_auto_search_map_option(drop=drop, enable=success):
                unlock_checked = True
                # 发送点击不代表游戏已经响应，持续重试仍需受自律时限保护。
                if reward_appear:
                    auto_search_time_limit_timer.reset()
                elif auto_search_time_limit_timer.reached():
                    raise GameStuckError('自律寻敌卡死')
                continue
            if self.handle_retirement():
                # 退役会中断自动搜索，需要重试
                self.ash_popup_canceled = True
                auto_search_time_limit_timer.reset()
                continue
            if self.combat_appear():
                in_map = False  # 战斗交接后用下一帧重新确认移动计数。
                self.on_auto_search_battle_count_add()
                stop_event = self.config.stop_event
                if strategic and stop_event is not None and stop_event.is_set():
                    self.interrupt_auto_search(drop=drop)
                elif (
                    strategic
                    and not getattr(self.config, '_disable_task_switch', False)
                    and self.config.task_switched()
                ):
                    if self.config.task.command == "OpsiMeowfficerFarming":
                        logger.info("[大世界-搜索] 短时指挥喵搜索运行中，延迟任务切换直到搜索完成")
                    else:
                        self.interrupt_auto_search(drop=drop)
                if interrupt_confirm:
                    self.interrupt_auto_search(goto_main=False, drop=drop)
                result = self.auto_search_combat(drop=drop)
                if result:
                    finished_combat += 1
                elif self.config.task.command != "OpsiHazard1Leveling":
                    # 侵蚀一的单船维修标记不应打断后续战斗；等搜索结束并处理完事件再维修。
                    self.hp_get()
                    if (
                        any(self.need_repair)
                        and not self.config.OpsiHazard1Leveling_SkipHpCheck
                    ):
                        success = False
                        logger.warning("[大世界-战斗] 舰队阵亡，停止自动搜索")
                        auto_search_time_limit_timer.reset()
                        continue
                auto_search_time_limit_timer.reset()
            if self.handle_map_event(drop=drop):
                # 自动搜索无法处理塞壬搜索装置。
                auto_search_time_limit_timer.reset()
                continue
            if auto_search_time_limit_timer.reached():
                raise GameStuckError('自律寻敌卡死')

            if not (in_map and success
                    and self.match_template_color(AUTO_SEARCH_OS_MAP_OPTION_ON, offset=(5, 120))):
                continue
            if not was_watching_walk_counter:
                self.walk_counter_changed(reset=True)
            watching_walk_counter = True
            if self.walk_counter_changed() is not False:
                walk_counter_timer.reset()
            elif walk_counter_timer.reached_and_reset() and self.walk_counter_visible():
                raise GameStuckError('自律寻敌移动计数长时间未变化')

        return finished_combat

    def interrupt_auto_search(
        self, goto_main=True, end_task=True, skip_first_screenshot=True, drop=None
    ):
        """
        中断自动搜索。

        Args:
            goto_main (bool): 是否跳转到主页面。
            drop (DropImage, optional): 保留中断自律时结算的奖励。

        Raises:
            TaskEnd: 自动搜索中断时抛出。

        Pages:
            in: 任意页面，通常为 is_combat_executing
            out: page_main 或 IN_MAP
        """
        logger.info("[大世界-搜索] 中断自动搜索")
        is_loading = False
        pause_interval = Timer(0.5, count=1)
        in_main_timer = Timer(3, count=6)
        in_map_timer = Timer(1, count=6)
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            # 结束条件
            if self.is_in_main():
                logger.info("[大世界-搜索] 自动搜索已中断")
                self.config.task_stop()
            if not goto_main and self.is_in_map() and in_map_timer.reached():
                logger.info("[大世界-搜索] 自动搜索已中断")
                if end_task:
                    self.config.task_stop()
                return

            if self.appear(AUTO_SEARCH_REWARD, offset=(50, 50), interval=3):
                if drop:
                    drop.add(self.device.image)
                self.device.click(AUTO_SEARCH_REWARD)
                self.interval_clear(GOTO_MAIN)
                in_main_timer.reset()
                in_map_timer.reset()
                continue
            if pause_interval.reached() and (pause := self.is_combat_executing()):
                self.device.click(pause)
                self.interval_reset(MAINTENANCE_ANNOUNCE)
                is_loading = False
                pause_interval.reset()
                in_main_timer.reset()
                in_map_timer.reset()
                continue
            if self.handle_combat_quit():
                self.interval_reset(MAINTENANCE_ANNOUNCE)
                pause_interval.reset()
                in_main_timer.reset()
                in_map_timer.reset()
                continue
            if self.handle_combat_quit_reconfirm():
                self.interval_reset(MAINTENANCE_ANNOUNCE)
                pause_interval.reset()
                in_main_timer.reset()
                in_map_timer.reset()
                continue

            if goto_main and self.appear_then_click(
                GOTO_MAIN, offset=(20, 20), interval=3
            ):
                in_main_timer.reset()
                continue
            if self.ui_additional():
                continue
            if self.handle_map_event(drop=drop):
                continue
            # 仅在检测到时打印一次
            if not is_loading:
                if self.is_combat_loading():
                    is_loading = True
                    in_main_timer.clear()
                    in_map_timer.clear()
                    continue
                # page_main 的随机背景可能触发 EXP_INFO_*，不检查它们
                if in_main_timer.reached():
                    logger.info("[大世界-信息] 处理经验信息")
                    if self.handle_battle_status():
                        continue
                    if self.handle_exp_info():
                        continue
            elif self.is_combat_executing():
                is_loading = False
                in_main_timer.clear()
                in_map_timer.clear()
                continue

    def os_auto_search_run(self, drop=None, strategic=False, interrupt=None):
        """
        Args:
            drop (DropRecord): 掉落记录对象。
            strategic (bool): 是否使用战略搜索。
            interrupt (callable): 中断回调函数。

        Returns:
            int: 完成的战斗次数。
        """
        finished_combat = 0
        for _ in range(5):
            backup = self.config.temporary(Campaign_UseAutoSearch=True)
            try:
                if strategic:
                    self.strategic_search_start(skip_first_screenshot=True)
                combat = self.os_auto_search_daemon(
                    drop=drop, strategic=strategic, interrupt=interrupt
                )
                finished_combat += combat
            except CampaignEnd:
                logger.info("[大世界-搜索] 大世界自动搜索完成")
            finally:
                backup.recover()

            # 如果自动搜索被余烬弹窗中断则继续
            # 海域清理完毕则退出
            if self.config.is_task_enabled("OpsiAshBeacon"):
                if self.handle_ash_beacon_attack() or self.ash_popup_canceled:
                    strategic = False
                    continue
                break
            if self.info_bar_count() >= 2:
                break
            if self.ash_popup_canceled:
                continue
            break

        return finished_combat

    @property
    def _is_siren_research_enabled(self):
        """
        检查配置中是否启用了塞壬研究功能。

        Returns:
            bool: 是否启用。
        """
        if getattr(self.config, "_disable_siren_research", False):
            return False
        task = self.config.task.command
        if task not in ("OpsiHazard1Leveling", "OpsiMeowfficerFarming"):
            task = "OpsiHazard1Leveling"
        return self.config.cross_get(
            keys=f"{task}.OpsiSirenBug.SirenResearch_Enable", default=True
        )

    def _should_skip_siren_research(self, grid):
        """
        根据配置检查是否应跳过塞壬研究装置。

        Args:
            grid: 要检查的格子。

        Returns:
            bool: 是否应跳过（功能已禁用时为 True）。
        """
        if hasattr(grid, "is_scanning_device") and grid.is_scanning_device:
            if not self._is_siren_research_enabled:
                logger.info(f"[大世界] [预检查] 格子 {grid} 是塞壬信息收集装置,但功能未开启,跳过")
                return True
            logger.info(f"[大世界] [预检查] 格子 {grid} 是塞壬信息收集装置,功能已开启,继续处理")
        return False

    def _update_question_view(self):
        """定位当前舰队，雷达坐标换算后再对目标格识别事件。"""
        self.update_os()
        for cell in self.view:
            cell.is_current_fleet = cell.predict_current_fleet()
            cell.is_fleet = cell.is_current_fleet

    def clear_question(self, drop=None):
        """
        清理雷达上近距离（以及上方 3 格内）的问号。
        最多尝试 3 次，避免在双舰队机关上循环尝试。

        Args:
            drop: 掉落记录对象。

        Returns:
            bool: 是否清理了问号。
        """
        logger.hr("清除问号", level=2)
        attempts = 3
        for _ in range(attempts):
            grid = self.radar.predict_question(
                self.device.image, in_port=self.zone.is_port
            )
            if grid is None:
                logger.info("[大世界-搜索] 此雷达上当前舰队上方无问号")
                return False

            logger.info(f"[大世界-搜索] 在 {grid} 找到问号")
            self.handle_info_bar()

            self._update_question_view()

            # 摄像机漂移（视野中找不到当前舰队，如全图扫描后相机停留在扫描位置）时，
            # 回退换算会以摄像机中心当作舰队位置，可能点到错误的格子。
            # 先换队重新对焦提高换算准确性；对焦失败也继续走回退换算：
            # 点错后舰队移动会带动相机跟队解除漂移，未触发事件还有全图扫描兜底
            if self.view.select(is_current_fleet=True).count == 0:
                self._os_camera_recover_to_fleet()

            try:
                grid = self.convert_radar_to_local(grid)
            except KeyError:
                # 雷达问号越界到地图外（如舰队贴近边缘），该问号无法到达，丢弃并重新预测；
                # 但若视野中连当前舰队都没有，说明摄像机漂移未跟随舰队（偶发游戏Bug），
                # 先换队重新对焦再重试，避免把可见问号误判为越界
                if self.view.select(is_current_fleet=True).count == 0:
                    self._os_camera_recover_to_fleet()
                else:
                    logger.warning(f"[大世界-搜索] 雷达问号 {grid} 越界到地图外，跳过")
                continue

            # 只匹配问号所在格的事件模板，保留装置预检查和记录塔判断。
            grid.predict()
            if self._should_skip_siren_research(grid):
                record_siren_research_device(self)
                self._solved_map_event.add("is_scanning_device")
                return True

            self.is_siren_device_confirmed = False
            # 清掉上一次装置留下的模式：本次若没识别出模式，续查按“未知”
            # 只补一次自律，不能拿上一只装置的模式当这次的选择。
            self.siren_device_mode = None
            self.device.click(grid)
            with self.config.temporary(
                STORY_ALLOW_SKIP=False, OS_SIREN_DEVICE_USAGE="use_until_destroyed"
            ):
                result = self.wait_until_walk_stable(
                    drop=drop, walk_out_of_step=False, confirm_timer=Timer(3, count=4),
                    allow_event_finish=True,
                )
            # 点击被舰队选择栏吃掉时画面仍是地图：收起下拉栏后重新预测问号重试。
            self._close_fleet_bar_if_open()
            if "akashi" in result:
                self._solved_map_event.add("is_akashi")
                return True
            elif "event" in result and grid.is_logging_tower:
                self._solved_map_event.add("is_logging_tower")
                return True
            elif "event" in result and (
                grid.is_scanning_device or self.is_siren_device_confirmed
            ):
                # ========== 地图检测:检测到扫描装置 ==========
                logger.hr("[大世界] 检测到塞壬信息收集装置,开始处理", level=2)
                logger.info(
                    f"[地图检测] 格子 {grid} 被识别为塞壬信息收集装置 (grid.is_scanning_device=True)"
                )
                logger.info(f"[大世界] [地图检测] 移动结果: {result}")
                record_siren_research_device(self)

                # ========== 配置检查 ==========
                if not self._is_siren_research_enabled:
                    logger.warning("[大世界] [配置检查] 塞壬信息收集装置功能已禁用,标记但不处理")
                    self._solved_map_event.add("is_scanning_device")
                    return True

                # ========== 装置处理 ==========
                # 选项点击已由 wait_until_walk_stable -> info_handler.story_skip 处理

                # 装置对话已确认，先把待办记下来：后续自律中途卡死重启时，
                # 由续查流程补上剩下没跑完的自律。
                node = location2node(grid.location)
                self._save_pending_map_event("scanning_device", grid)

                # 检测选择的模式
                siren_mode = getattr(self, "siren_device_mode", None)
                logger.attr("塞壬装置模式", siren_mode)
                # 记下模式和需要补跑的自律次数：敌人模式 3 次（自律可能被
                # 游戏暂停，需要重新点击直到三次），资源模式 1 次。
                self._update_pending_map_event(
                    mode=siren_mode,
                    submitted=True,
                    remaining=self._siren_followup_run_count(siren_mode),
                )

                # 如果选择了敌人模式
                if siren_mode == "enemy":
                    logger.info("[大世界] [装置处理] 检测到敌人模式，执行特殊处理")

                    # 获取配置的舰队
                    task = self.config.task.command
                    if task not in ("OpsiHazard1Leveling", "OpsiMeowfficerFarming"):
                        task = "OpsiHazard1Leveling"
                    siren_fleet = self.config.cross_get(
                        keys=f"{task}.OpsiSirenBug.Siren_Fleet", default=0
                    )

                    # 记录当前舰队
                    current_fleet = self.fleet_selector.get()
                    logger.info(f"[大世界] [装置处理] 当前舰队: {current_fleet}")

                    # 如果配置了指定舰队，切换到指定舰队
                    if siren_fleet > 0:
                        logger.info(f"[大世界] [装置处理] 切换到指定舰队: {siren_fleet}")
                        self.fleet_set(siren_fleet)
                    else:
                        logger.info("[大世界] [装置处理] 使用当前舰队")

                    # 执行三次自律寻敌：自律可能被游戏暂停，需要逐次重新点击直到三次
                    for i in range(3):
                        logger.info(f"[大世界] [装置处理] 执行第 {i + 1}/3 次自律寻敌")
                        self.os_auto_search_run(drop=drop)
                        # 每跑完一次就落盘剩余次数，卡死重启后只补没跑完的
                        self._update_pending_map_event(remaining=2 - i)

                    # 如果切换了舰队，切换回原舰队
                    if siren_fleet > 0:
                        logger.info(f"[大世界] [装置处理] 切换回原舰队: {current_fleet}")
                        self.fleet_set(current_fleet)

                # 如果选择了资源模式
                elif siren_mode == "resource":
                    logger.info("[大世界] [装置处理] 检测到资源模式，执行标准处理")
                    # 执行一次自律寻敌
                    logger.info("[大世界] [装置处理] 执行自律寻敌")
                    self.os_auto_search_run(drop=drop)
                    self._update_pending_map_event(remaining=0)

                # 塞壬信息收集装置 / 探测装置产物柱子：点中间已主动点击完成，无需自律
                elif siren_mode == "collected":
                    logger.info("[大世界] [装置处理] 塞壬信息收集装置/柱子已主动点击完成")

                # 未知模式或资源不足
                else:
                    logger.info("[大世界] [装置处理] 未知模式或资源不足，执行标准处理")
                    # 执行一次自律寻敌
                    logger.info("[大世界] [装置处理] 执行自律寻敌")
                    self.os_auto_search_run(drop=drop)
                    self._update_pending_map_event(remaining=0)

                self._finish_pending_map_event("scanning_device", node=node)

                # 标记处理
                self._solved_map_event.add("is_scanning_device")

                return True

        # 连续 attempts 次都在雷达上看到问号却没清掉：舰队根本到不了
        #（视频实测游戏提示“目标点超出移动范围”）。记下来——这种“看到了却点不到”
        # 只能靠挪舰队解决，和行动力无关，上层必须为它挪一次。
        self._question_unreachable = True
        logger.warning(
            f"[大世界-地图] 前往问号{attempts}次尝试失败, "
            "可能是相邻双舰队机关, 已停止"
        )
        return False

    def clear_question_any_fleet(self, drop=None, rescan=True, skip_primary=False):
        """
        遍历舰队雷达，尝试用任意舰队清除近距离问号（PR #5865 思路的 fork 版）。

        明石/记录塔/信息探测装置有概率刷新在远离出击舰队的特殊位置，且图标会被
        舰队模型遮挡，导致常规 `clear_question()`（只查出击舰队上方的固定雷达偏移）
        和地图重扫都漏检。本方法把 1~4 号舰队依次激活后各自截雷达找“?”，
        每清完一个问号：若直接命中目标事件（明石/记录塔/信息探测装置）即停止；
        若只是清掉普通问号，则先做一次全图扫描把清问号后才显现的事件捞出来，
        仍无所获才切换下一支舰队，直到找到目标或扫完所有舰队。

        整轮结束后 `self._question_unreachable` 表示「有舰队看到了问号却清不掉」：
        换舰队点解决不了所有情况（目标本来就超出所有舰队的移动范围），
        调用方要为它挪一次舰队，且不受行动力门控限制。

        Args:
            drop: 掉落记录对象。
            rescan (bool): 清问号后是否立即补全图扫描。侵蚀 1 和隐秘海域仅查雷达时关闭。
            skip_primary (bool): 主队已查过，只查其余舰队并保留主队问号不可达的记录。

        Returns:
            bool: 是否解决了目标事件（明石/记录塔/信息探测装置）。
        """
        logger.hr("[大世界] 遍历舰队查找问号", level=2)
        cleanup = getattr(self, "_opsi_meowfficer_cleanup", False)
        primary = self.config.OpsiFleet_Fleet
        fleets = [f for f in [1, 2, 3, 4] if f != primary]
        if not skip_primary:
            fleets.insert(0, primary)
            self._question_unreachable = False
        for fleet in fleets:
            try:
                self.fleet_set(fleet)
                self.device.screenshot()
                if cleanup and self.fleet_selector.get() != fleet:
                    raise GameStuckError(f'补扫切换到舰队 {fleet} 失败')
                grid = self.radar.predict_question(
                    self.device.image, in_port=self.zone.is_port
                )
            except Exception as e:
                if cleanup:
                    raise
                logger.warning(f"[大世界-搜索] 舰队 {fleet} 雷达检测异常: {e}")
                continue
            if grid is None:
                logger.info(f"[大世界-搜索] 舰队 {fleet} 雷达上无问号")
                continue
            logger.info(f"[大世界-搜索] 舰队 {fleet} 雷达上找到问号 {grid}，前往处理")
            # 保持当前舰队处于激活状态再走原有清除逻辑（雷达坐标系跟随舰队）
            self.clear_question(drop=drop)
            # 短猫命中目标事件即停止；月度补扫还要检查其他事件与舰队。
            if self._solved_map_event & ALREADY_SOLVED_MAP_EVENTS and not cleanup:
                logger.info("[大世界-搜索] 已解决目标事件，停止遍历舰队")
                return True
            if not rescan:
                continue
            # 清问号后未命中目标事件：做一次全图扫描，把整张地图上被遮挡、
            # 清问号后才显现的事件捞出来；全图扫完仍没有，才继续切换下一支舰队。
            try:
                if cleanup:
                    if not self.map_rescan(rescan_mode="full", drop=drop):
                        raise GameStuckError('雷达补扫后的全图事件处理未完成')
                else:
                    self.map_rescan_once(rescan_mode="full", drop=drop)
            except (
                CoinReplenishRequired,
                TaskEnd,
                GameStuckError,
                GameTooManyClickError,
                RequestHumanTakeover,
            ):
                raise
            except Exception as e:
                if cleanup:
                    raise
                logger.debug(
                    f"[大世界-搜索] 清问号后全图扫描异常，继续: {e}", exc_info=True
                )
            # 全图扫描可能捞到目标事件，命中则停止遍历。
            if self._solved_map_event & ALREADY_SOLVED_MAP_EVENTS and not cleanup:
                logger.info("[大世界-搜索] 已解决目标事件，停止遍历舰队")
                return True
        if cleanup:
            logger.info("[大世界-搜索] 所有舰队雷达扫描结束")
            return bool(self._solved_map_event & ALREADY_SOLVED_MAP_EVENTS)
        logger.info("[大世界-搜索] 遍历所有舰队后仍未发现目标事件")
        return False

    def run_auto_search(
        self, question=True, rescan=None, after_auto_search=True, interrupt=None, exit_map=False,
        on_search_finished=None, on_map_scanned=None,
    ):
        """
        通过运行自律寻敌清理当前海域。需要先完成大世界剧情模式才能解锁自律寻敌。

        Args:
            question (bool): 自动搜索后是否清理近距离问号。
            rescan (bool, str): 运行自动搜索后是否重扫整个地图。
                这会清理塞壬扫描装置、塞壬日志塔、
                访问自动搜索遗漏的明石商店，以及解锁需要 2 支舰队的机关。
                也接受字符串：`current` 仅扫描当前摄像机视野，`full` 先扫描当前再重扫整个地图。
                特殊海域通常仅扫描当前视野；隐秘海域额外扫描由专属开关控制。
            after_auto_search (bool): 自动搜索后是否调用 handle_after_auto_search()。
            interrupt (callable): 中断回调函数。
            exit_map (bool): 清理后在同一掉落记录内退出特殊海域，包含退出时的奖励。
            on_search_finished (callable | None): 战斗结束后、清问号和扫描前调用，用于启动战后录像。
            on_map_scanned (callable | None): 常规扫描后、退出海域前调用，接收同一掉落记录。

        Returns:
            int: 完成的战斗次数。

        Pages:
            in: IN_MAP, 当前海域。
            out: IN_MAP, exit_map=True 时返回来源海域，否则留在当前海域。
        """
        if rescan is None:
            rescan = self.config.OpsiGeneral_DoRandomMapEvent
        if rescan is True:
            rescan = "full"
        self.handle_ash_beacon_attack()

        logger.info(f"[大世界-搜索] 运行自动搜索, 问号={question}, 重新扫描={rescan}")
        finished_combat = 0
        with self.stat.new(
            genre=inflection.underscore(self.config.task.command),
            method=opsi_drop_record(self.config),
        ) as drop:
            while 1:
                combat = self.os_auto_search_run(drop, interrupt=interrupt)
                finished_combat += combat

                drop.add(self.device.image)

                self.hp_reset()
                self.hp_get()
                if (
                    after_auto_search
                    and self.is_in_task_explore
                    and not self.zone.is_port
                ):
                    prev = self.zone
                    if self.handle_after_auto_search():
                        self.globe_goto(prev, types="DANGEROUS")
                        continue
                break

            drop.set_combat_count(self._auto_search_battle_count)

            if on_search_finished is not None:
                on_search_finished()

            # 重扫需要在 drop 上下文内进行。某些大世界奖励
            # 仅在清理问号或重扫地图时出现。
            self._solved_map_event = set()
            self._solved_fleet_mechanism = False
            if question:
                self.clear_question(drop=drop)
            if rescan:
                self.map_rescan(rescan_mode=rescan, drop=drop)

            if on_map_scanned is not None:
                on_map_scanned(drop=drop)

            if exit_map:
                self.map_exit(drop=drop)

            if drop.count <= 1:
                drop.clear()

        return finished_combat

    _solved_map_event = set()
    _solved_fleet_mechanism = 0
    # 是否有舰队在雷达上看到了问号却怎么也到不了（游戏提示“目标点超出移动范围”，
    # 即被其他舰队挡住/海域移动次数耗尽）。由 clear_question 置位、
    # clear_question_any_fleet 复位，_execute_fixed_patrol_scan 据此判断：
    # “看到了却点不到”必须挪舰队，不受行动力门控限制。
    _question_unreachable = False
    # 本轮重扫中已判定“到不了”的事件格子（node 字符串，如 'B7'）。
    # 整图重扫时同一格会出现在多个摄像机视野里，不记下来的话每个视野都会把
    # “换队点 + 强制移动”这套慢流程重跑一遍。每次 map_rescan_once 开头清空。
    _unreachable_event_nodes = set()

    def run_strategic_search(self):
        """
        Returns:
            bool: 正常完成返回 True，被中断返回 False（非 TaskEnd）。
        """
        self.handle_ash_beacon_attack()

        logger.hr("运行策略搜索", level=2)

        with self.stat.new(
            genre=inflection.underscore(self.config.task.command),
            method=opsi_drop_record(self.config),
        ) as drop:
            try:
                combat = self.os_auto_search_run(drop, strategic=True)
                drop.set_combat_count(combat)
                if drop.count:
                    drop.add(self.device.image)
                self.hp_reset()
                self.hp_get()
                return True
            except (
                CoinReplenishRequired,
                TaskEnd,
                GameStuckError,
                GameTooManyClickError,
                RequestHumanTakeover,
            ):
                # 任务切换和恢复型异常必须交给上层调度器处理。
                raise
            except Exception as e:
                logger.warning(f"[大世界-搜索] 策略搜索中断: {e}")
                return False
            finally:
                # 中断时可能只来得及记录一张奖励，没有地图帧仍应交给解析器保留。
                drop.set_combat_count(self._auto_search_battle_count)

    def map_rescan_current(self, drop=None, clicked_grids=None):
        """
        Args:
            drop: 掉落记录对象。

        Returns:
            bool: 是否解决了地图随机事件。
        """
        grids = self.view.select(is_exploration_container=True)
        if (
            "is_exploration_container" not in self._solved_map_event
            and grids
            and grids[0].is_exploration_container
        ):
            grid = grids[0]
            logger.info(f"[大世界-搜索] 在 {grid} 找到探索容器")
            self.device.click(grid)
            with self.config.temporary(STORY_ALLOW_SKIP=False, STORY_OPTION=1):
                result = self.wait_until_walk_stable(
                    drop=drop, walk_out_of_step=False, confirm_timer=Timer(1.5, count=4),
                    allow_event_finish=True,
                )
            if "event" in result:
                self._solved_map_event.add("is_exploration_container")
                return True
            return False

        grids = self.view.select(is_exploration_reward=True)
        if (
            "is_exploration_reward" not in self._solved_map_event
            and grids
            and grids[0].is_exploration_reward
        ):
            grid = grids[0]
            logger.info(f"[大世界-搜索] 在 {grid} 找到探索奖励")
            self.device.click(grid)
            result = self.wait_until_walk_stable(
                drop=drop, walk_out_of_step=False, confirm_timer=Timer(1.5, count=4),
                allow_event_finish=True,
            )
            if "event" in result:
                self._solved_map_event.add("is_exploration_reward")
                return True
            return False

        grids = self.view.select(is_akashi=True)
        if "is_akashi" not in self._solved_map_event and grids and grids[0].is_akashi:
            grid = grids[0]
            logger.info(f"[大世界-搜索] 在 {grid} 找到明石")
            # 明石可能和左下角的舰队选择栏/按钮重合，点击会落在 UI 上而永远
            # 打不开商店。先记录待办再动手：中途卡死重启时由续查流程重新找它。
            self._save_pending_map_event("akashi", grid)
            node = location2node(grid.location)
            fleet = self.convert_radar_to_local((0, 0))
            if fleet.distance_to(grid) > 1:
                self.device.click(grid)
                with self.config.temporary(STORY_ALLOW_SKIP=False):
                    walk_time = 1.5 + 0.6 * grid.distance_to(fleet)
                    result = self.wait_until_walk_stable(
                        confirm_timer=Timer(walk_time, count=4),
                        drop=drop,
                        walk_out_of_step=False,
                        allow_event_finish=True,
                    )
                if "akashi" in result:
                    self._solved_map_event.add("is_akashi")
                    self._finish_pending_map_event("akashi", node=node)
                    return True
                # 点击被舰队选择栏吃掉时画面仍是地图，先收起下拉栏再重新找明石。
                # 交互是有界的：一次点击只等固定时长，不再无界空转。
                # 行军失败的等待里 update_os() 只 load 不 predict，旧视图对象已经
                # 没有事件标记，必须重新截图并预测，否则 select 永远为空、这条
                # “同一舰队收起舰队栏后再点一次”的路径等于死代码。
                self._close_fleet_bar_if_open()
                self.device.screenshot()
                self.update_os()
                self.view.predict()
                grids = self.view.select(is_akashi=True)
                if "is_akashi" not in self._solved_map_event and grids and grids[0].is_akashi:
                    grid = grids[0]
                    fleet = self.convert_radar_to_local((0, 0))
                    if fleet.distance_to(grid) <= 1 and self._open_akashi_store(
                        grid, drop=drop
                    ):
                        self._solved_map_event.add("is_akashi")
                        self._finish_pending_map_event("akashi", node=node)
                        return True
                    logger.info("[大世界] 无法到达明石位置，先尝试换舰队前往")
                else:
                    # 明石在视图里“消失”了：刚才明明点过它却没能触发商店，
                    # 说明当前舰队到不了。明石图标会被舰队模型遮住，视图检测
                    # 本来就会闪断，不能因为没有重新识别到就当没事发生，否则
                    # 这一次点击白费、这只猫直接漏掉。照旧换舰队再试。
                    logger.info("[大世界] 明石未被重新识别，尝试换舰队前往")
                result = self._recover_unreachable_akashi(drop, node)
                self._finish_pending_map_event("akashi", node=node)
                return result
            else:
                logger.info(f"[大世界-搜索] 明石 ({grid}) 靠近当前舰队 ({fleet})")
                if self._open_akashi_store(grid, drop=drop):
                    self._solved_map_event.add("is_akashi")
                    self._finish_pending_map_event("akashi", node=node)
                    return True
                logger.info("[大世界] 明石点击多次没有反应，先尝试换舰队前往")
                result = self._recover_unreachable_akashi(drop, node)
                self._finish_pending_map_event("akashi", node=node)
                return result

        grids = self.view.select(is_scanning_device=True)
        if (
            "is_scanning_device" not in self._solved_map_event
            and grids
            and grids[0].is_scanning_device
        ):
            grid = grids[0]

            # ========== 地图选择:发现研究装置 ==========
            logger.hr("[大世界] 发现塞壬信息收集装置,开始处理", level=2)
            logger.info(f"[大世界] [地图选择] 在 {grid} 位置发现塞壬信息收集装置")
            record_siren_research_device(self)

            if not self._is_siren_research_enabled:
                logger.warning("[大世界] [配置检查] 塞壬信息收集装置功能已禁用,跳过处理")
                self._solved_map_event.add("is_scanning_device")
                return True

            # 先记录待办再点装置：装置对话/后续自律中途卡死重启时，
            # 由续查流程重新完成它，不能因为“已经开始处理”就当处理完了。
            self._save_pending_map_event("scanning_device", grid)
            node = location2node(grid.location)

            # ========== 移动并处理 ==========
            logger.info(f"[大世界] [移动装置] 开始移动到装置位置: {grid}")
            self.device.click(grid)

            # 重置标志位
            self.is_siren_device_confirmed = False
            # 清掉上一次装置留下的模式：本次若没识别出模式，续查按“未知”
            # 只补一次自律，不能拿上一只装置的模式当这次的选择。
            self.siren_device_mode = None

            # wait_until_walk_stable 会调用 handle_story_skip 处理选项
            logger.info("[大世界] [移动装置] 等待移动稳定...")
            with self.config.temporary(
                STORY_ALLOW_SKIP=False, OS_SIREN_DEVICE_USAGE="use_until_destroyed"
            ):
                result = self.wait_until_walk_stable(
                    drop=drop, walk_out_of_step=False, confirm_timer=Timer(3, count=4),
                    allow_event_finish=True,
                )
            logger.info(f"[大世界] [移动装置] 移动完成,结果: {result}")

            # 点击落在舰队选择栏上时画面仍是地图，装置对话不会出现。
            self._close_fleet_bar_if_open()

            # 行军被其他舰队挡住时装置对话不会触发，换其他舰队尝试点击装置
            if not getattr(self, "is_siren_device_confirmed", False):
                if node in self._unreachable_event_nodes:
                    logger.info(
                        f"[大世界] [装置处理] {node} 的装置本轮已判定无法到达，跳过重复尝试"
                    )
                    self._finish_pending_map_event("scanning_device", node=node)
                    return False
                if self._goto_scanning_device_with_other_fleets(drop=drop):
                    logger.info("[大世界] [装置处理] 已由其他舰队触发装置对话")

            if getattr(self, "is_siren_device_confirmed", False):
                # 检测选择的模式
                siren_mode = getattr(self, "siren_device_mode", None)
                logger.attr("塞壬装置模式", siren_mode)
                # 记下模式和需要补跑的自律次数：敌人模式 3 次（自律可能被
                # 游戏暂停，需要重新点击直到三次），资源模式 1 次。
                self._update_pending_map_event(
                    mode=siren_mode,
                    submitted=True,
                    remaining=self._siren_followup_run_count(siren_mode),
                )

                # 如果选择了敌人模式
                if siren_mode == "enemy":
                    logger.info("[大世界] [装置处理] 敌人模式，执行特殊处理")

                    # 获取配置的舰队
                    task = self.config.task.command
                    if task not in ("OpsiHazard1Leveling", "OpsiMeowfficerFarming"):
                        task = "OpsiHazard1Leveling"
                    siren_fleet = self.config.cross_get(
                        keys=f"{task}.OpsiSirenBug.Siren_Fleet", default=0
                    )

                    # 记录当前舰队
                    current_fleet = self.fleet_selector.get()
                    logger.info(f"[大世界] [装置处理] 当前舰队: {current_fleet}")

                    # 如果配置了指定舰队，切换到指定舰队
                    if siren_fleet > 0:
                        logger.info(f"[大世界] [装置处理] 切换到指定舰队: {siren_fleet}")
                        self.fleet_set(siren_fleet)
                    else:
                        logger.info("[大世界] [装置处理] 使用当前舰队")

                    # 执行三次自律寻敌：自律可能被游戏暂停，需要逐次重新点击直到三次
                    for i in range(3):
                        logger.info(f"[大世界] [装置处理] 执行第 {i + 1}/3 次自律寻敌")
                        self.os_auto_search_run(drop=drop)
                        # 每跑完一次就落盘剩余次数，卡死重启后只补没跑完的
                        self._update_pending_map_event(remaining=2 - i)

                    # 如果切换了舰队，切换回原舰队
                    if siren_fleet > 0:
                        logger.info(f"[大世界] [装置处理] 切换回原舰队: {current_fleet}")
                        self.fleet_set(current_fleet)

                # 如果选择了资源模式
                elif siren_mode == "resource":
                    logger.info("[大世界] [装置处理] 检测到资源模式，执行标准处理")
                    # 执行一次自律寻敌
                    logger.info("[大世界] [装置处理] 执行自律寻敌")
                    self.os_auto_search_run(drop=drop)
                    self._update_pending_map_event(remaining=0)

                # 塞壬信息收集装置 / 探测装置产物柱子：点中间已主动点击完成，无需自律
                elif siren_mode == "collected":
                    logger.info("[大世界] [装置处理] 塞壬信息收集装置/柱子已主动点击完成")

                # 未知模式或资源不足
                else:
                    logger.info("[大世界] [装置处理] 未知模式或资源不足，执行标准处理")
                    # 执行一次自律寻敌
                    logger.info("[大世界] [装置处理] 执行自律寻敌")
                    self.os_auto_search_run(drop=drop)
                    self._update_pending_map_event(remaining=0)

                self._finish_pending_map_event("scanning_device", node=node)

                # 先标记为已处理，防止二次重扫时再次处理塞壬装置
                self._solved_map_event.add("is_scanning_device")

                # 二次重扫，防止出现意外情况导致装置处理失败
                logger.info("[大世界] [装置处理] 执行二次重扫")
                self.map_rescan_current(drop=drop)
                return True

            # 所有舰队都到不了装置：交给强制移动兜底（把挡路的舰队挪开）。
            # 这里必须返回 False——以前无论成败都 return True，会让 map_rescan
            # 以为事件已处理，原地空转 5 轮反复点击同一个装置，最后还是没解决。
            logger.info("[大世界] [装置处理] 所有舰队均无法到达装置，执行强制移动")
            self._mark_event_unreachable(node)
            # 装置已经看见了，挪舰队找它和行动力无关：置位后 L2 直接执行，
            # 不再受当前行动力门槛限制，避免"看见了却因为 AP 不够放跑"。
            self._question_unreachable = True
            self._execute_fixed_patrol_scan(ExecuteFixedPatrolScan=True, recovery=True)
            self._finish_pending_map_event("scanning_device", node=node)
            return False

        grids = self.view.select(is_logging_tower=True)
        if (
            "is_logging_tower" not in self._solved_map_event
            and grids
            and grids[0].is_logging_tower
        ):
            grid = grids[0]
            logger.info(f"[大世界-搜索] 在 {grid} 找到记录塔")
            self.device.click(grid)
            with self.config.temporary(STORY_ALLOW_SKIP=False):
                result = self.wait_until_walk_stable(
                    drop=drop, walk_out_of_step=False, confirm_timer=Timer(3, count=4),
                    allow_event_finish=True,
                )
            if "event" in result:
                self._solved_map_event.add("is_logging_tower")
                return True
            return False

        grids = self.view.select(is_fleet_mechanism=True)
        if (
            self.is_in_task_explore
            and "is_fleet_mechanism" not in self._solved_map_event
            and grids
            and grids[0].is_fleet_mechanism
        ):
            grid = grids[0]
            logger.info(f"[大世界-搜索] 在 {grid} 找到舰队机关")
            self.device.click(grid)
            self.wait_until_walk_stable(
                drop=drop, walk_out_of_step=False, confirm_timer=Timer(1.5, count=4)
            )

            if self._solved_fleet_mechanism:
                logger.info("[大世界-搜索] 所有舰队机关已解决")
                self.os_auto_search_run(drop=drop)
                self._solved_map_event.add("is_fleet_mechanism")
                return True
            logger.info("[大世界-搜索] 一个舰队机关已解决")
            self._solved_fleet_mechanism = True
            return True

        logger.info("[大世界-事件] 无地图事件")
        return False

    def map_rescan_once(self, rescan_mode="full", drop=None):
        """
        Args:
            rescan_mode (str): `current` 仅扫描当前摄像机视野，`full` 先扫描当前再重扫整个地图。
            drop: 掉落记录对象。

        Returns:
            bool: 是否解决了地图随机事件。
        """
        result = False
        # 新一轮重扫重新给每个事件一次机会，清掉上一轮的“到不了”记录
        self._unreachable_event_nodes = set()

        # 先尝试当前摄像机
        logger.hr("重新扫描当前地图", level=2)
        self.map_data_init(map_=None)
        self.handle_info_bar()
        try:
            self.update()
        except MapDetectionError:
            if getattr(self, "_opsi_meowfficer_cleanup", False):
                raise
            # 地图可能已清理完毕，单应性变换无法检测到有效格子
            logger.warning(
                "[大世界-扫描] 当前地图重新扫描单应性变换失败 (分数低于0.8), "
                "地图可能已清理或检测不稳定, 可能遗漏未处理的事件"
            )
            return False
        if self.map_rescan_current(drop=drop):
            logger.info("[大世界-扫描] 地图重新扫描一次结束, 结果=True")
            return True

        if rescan_mode == "full":
            logger.hr("完全重新扫描地图", level=2)
            self.map_init(map_=None)
            queue = self.map.camera_data
            while len(queue) > 0:
                queue = queue.sort_by_camera_distance(self.camera)
                logger.hr(f"重新扫描 {queue[0]}")
                logger.attr("扫描相机/目标", f"{location2node(self.camera)} -> {queue[0]}")
                self.focus_to(queue[0], swipe_limit=(6, 5))
                self.focus_to_grid_center(0.3)

                if self.map_rescan_current(drop=drop):
                    result = True
                    break
                queue = queue[1:]

        logger.info(f"[大世界-扫描] 地图重新扫描一次结束, 结果={result}")
        return result

    def map_rescan(self, rescan_mode="full", drop=None):
        """对地图执行多次重新扫描直到所有事件解决或达到尝试上限。

        Args:
            rescan_mode (str): 重扫模式，'current' 或 'full'。默认 'full'。
            drop: 掉落记录对象。

        Returns:
            bool: 是否成功解决了地图事件。
        """
        if self.zone.is_port:
            logger.info("[大世界-扫描] 当前区域是港口，无需重新扫描")
            return False

        for _ in range(5):
            if not self._solved_fleet_mechanism:
                self.fleet_set(self.config.OpsiFleet_Fleet)
            else:
                self.fleet_set(self.get_second_fleet())
            if not self.is_in_task_explore and len(self._solved_map_event):
                logger.info("[大世界-扫描] 解决了地图事件且不在大世界探索中，停止重新扫描")
                logger.attr("已解决地图事件", self._solved_map_event)
                self.fleet_set(self.config.OpsiFleet_Fleet)
                return False
            result = self.map_rescan_once(rescan_mode=rescan_mode, drop=drop)
            if not result:
                logger.attr("已解决地图事件", self._solved_map_event)
                self.fleet_set(self.config.OpsiFleet_Fleet)
                return True

        logger.attr("已解决地图事件", self._solved_map_event)
        logger.warning("[大世界-扫描] 地图重新扫描尝试过多，停止")
        self.fleet_set(self.config.OpsiFleet_Fleet)
        return False

    def safe_swipe(self, start, end, duration=0.5, retries=2):
        """执行带重试的安全滑动。

        在多次滑动场景中，先尝试清理设备卡住记录，再执行滑动，
        通过重试提升滑动成功率。

        Args:
            start (tuple[int, int]): 滑动起点坐标。
            end (tuple[int, int]): 滑动终点坐标。
            duration (float, optional): 单次滑动时长（秒）。默认值为 0.5。
            retries (int, optional): 最大重试次数。默认值为 2。

        Returns:
            bool: 任一重试成功返回 True；全部失败返回 False。
        """
        for attempt in range(1, retries + 1):
            try:
                with suppress(Exception):
                    self.device.stuck_record_clear()
                self.device.swipe(start, end, duration=duration)
                time.sleep(0.45)
                return True
            except Exception as e:
                logger.warning(f"[大世界] 安全滑动第 {attempt} 次尝试失败: {e}")
                time.sleep(0.4)
                continue
        return False

    def _get_fixed_patrol_candidate_grids(self, target_loc, occupied_locations=None):
        """为强制移动生成候选落点，主目标失败后尝试移动到附近空位。"""
        occupied = set(occupied_locations or [])
        offsets = [
            (0, 0),
            (0, 1),
            (0, 2),
            (-1, 1),
            (1, 1),
            (-1, 2),
            (1, 2),
            (-1, 0),
            (1, 0),
            (0, 3),
        ]
        absolute_fallback_rows = (11, 12)  # 对应地图显示中的第 12、13 行
        candidates = []
        seen = set()
        for dx, dy in offsets:
            loc = (target_loc[0] + dx, target_loc[1] + dy)
            if loc in seen or loc not in self.map or loc in occupied:
                continue
            seen.add(loc)
            grid = self.map[loc]
            if (
                grid.is_land
                or grid.is_enemy
                or grid.is_siren
                or grid.is_boss
                or grid.is_fortress
            ):
                continue
            if getattr(grid, "is_mechanism_block", False) or getattr(
                grid, "is_fleet", False
            ):
                continue
            candidates.append(grid)

        for row in absolute_fallback_rows:
            loc = (target_loc[0], row)
            if loc in seen or loc not in self.map or loc in occupied:
                continue
            seen.add(loc)
            grid = self.map[loc]
            if (
                grid.is_land
                or grid.is_enemy
                or grid.is_siren
                or grid.is_boss
                or grid.is_fortress
            ):
                continue
            if getattr(grid, "is_mechanism_block", False) or getattr(
                grid, "is_fleet", False
            ):
                continue
            candidates.append(grid)
        return candidates

    def _try_fixed_patrol_move(self, fleet_index, target_grid, primary_target):
        """尝试将指定舰队移动到候选落点。"""
        self.focus_to(target_grid.location)
        self.update()
        try:
            clickable_grid = self.convert_global_to_local(target_grid.location)
        except KeyError:
            logger.warning(
                f"已将视角移动到 {target_grid.location}，但在视野中找不到可点击的格子。"
            )
            return False

        for try_idx in range(2):
            try:
                with suppress(Exception):
                    self.device.stuck_record_clear()
                time.sleep(0.1)
                self.device.click(clickable_grid)
                self.wait_until_walk_stable(confirm_timer=Timer(1.5, count=4))
                if target_grid.location == primary_target:
                    logger.info(f"[大世界] 舰队 {fleet_index} 已到达 {target_grid}。")
                else:
                    logger.info(
                        f"舰队 {fleet_index} 主目标 {self.map[primary_target]} 失败，已改停靠至备用点 {target_grid}。"
                    )
                return True
            except (MapWalkError, GameTooManyClickError) as e:
                if isinstance(e, MapWalkError) and str(e) == "walk_out_of_step":
                    logger.warning(
                        f"舰队 {fleet_index} 前往 {target_grid} 超出移动范围，放弃当前候选点并尝试其他落点"
                    )
                    return False
                logger.warning(f"[大世界] 舰队移动异常: {e}，尝试强制恢复（{try_idx + 1}/2）")
                recovered = False
                try:
                    recovered = self._force_move_recover(
                        target_zone=self.zone or None
                    )
                except Exception:
                    recovered = False
                if recovered:
                    time.sleep(0.5)
                    self.focus_to(target_grid.location)
                    self.update()
                    try:
                        clickable_grid = self.convert_global_to_local(
                            target_grid.location
                        )
                    except KeyError:
                        clickable_grid = None
                    if clickable_grid:
                        continue
                logger.warning("[大世界] 尝试软恢复（back / screenshot / rebuild view）")
                try:
                    for _ in range(3):
                        with suppress(Exception):
                            self.device.back()
                    self.device.screenshot()
                    try:
                        self.ui_ensure(page_os)
                        self.map_init(map_=None)
                        self.update()
                    except Exception:
                        logger.debug("[大世界] 重建视图失败（soft recovery）", exc_info=True)
                    try:
                        clickable_grid = self.convert_global_to_local(
                            target_grid.location
                        )
                    except KeyError:
                        clickable_grid = None
                    if clickable_grid:
                        logger.info("[大世界] 软恢复后找到格子，重试点击")
                        try:
                            time.sleep(0.3)
                            self.device.click(clickable_grid)
                            self.wait_until_walk_stable(
                                confirm_timer=Timer(1.5, count=4)
                            )
                            logger.info("[大世界] 软恢复成功，舰队已到达")
                            return True
                        except Exception:
                            logger.debug("[大世界] 软恢复重试点击失败", exc_info=True)
                except Exception as rec_e:
                    logger.debug(f"[大世界] 软恢复过程出现异常: {rec_e}")
                if try_idx == 1:
                    logger.warning("[大世界] 软恢复失败，尝试重启应用以恢复状态")
                    try:
                        reset_resource_caches(self)
                        self.device.app_stop()
                        time.sleep(1.0)
                        self.device.app_start()
                        LoginHandler(self.config, self.device).handle_app_login()
                        self.ui_ensure(page_os)
                        time.sleep(0.8)
                        try:
                            self.map_init(map_=None)
                            self.update()
                        except Exception:
                            logger.debug(
                                "重建地图数据失败（app restart）", exc_info=True
                            )
                        try:
                            clickable_grid = self.convert_global_to_local(
                                target_grid.location
                            )
                        except KeyError:
                            clickable_grid = None
                        if clickable_grid:
                            time.sleep(0.3)
                            self.device.click(clickable_grid)
                            self.wait_until_walk_stable(
                                confirm_timer=Timer(1.5, count=4)
                            )
                            logger.info("[大世界] 重启应用后恢复成功，舰队已到达")
                            return True
                    except Exception:
                        logger.error(
                            "应用重启恢复失败，当前候选点移动失败", exc_info=True
                        )
                time.sleep(0.5)

        return False

    # 基于ShaddockNH3极致侵蚀一的个人修改
    def _execute_fixed_patrol_scan(
        self, ExecuteFixedPatrolScan: bool = False, recovery: bool = False, radar_checked: bool = False, **kwargs
    ):
        """执行强制移动并触发全图重扫。

        侵蚀 1 战后先查主队雷达、重扫地图，再查其余舰队雷达，随后进入 L2 判断。
        独立恢复时从 L0 开始。

        L0/L1（零移动）：遍历 1~4 号舰队的雷达清剩余问号，只切换舰队看雷达、
                一支舰队都不挪动，速度最快；找到明石/记录塔/装置就处理，命中即止。
        L2（挪舰队）：逐个挪动舰队再整图重扫，把挡路的舰队让开。要不要挪分两种：
                ① 有舰队看到了问号却点不到（被别的舰队挡住/超出移动范围）：
                   必须挪，和行动力无关——已经看见的事件不能因为行动力不够放跑；
                ② 全队雷达都没线索：看界面上的当前行动力（不含药剂箱），
                   大于 `_FIXED_PATROL_L2_AP` 才挪，否则留给下一轮正常练级。

        短猫相接（OpsiMeowfficerFarming）不走这里：L2 把舰队挪到的 C1/D1/E1/F1
        是照侵蚀1 那张图定的，短猫跑的海域地图各不相同，挪了没意义。短猫的
        强制移动只有“换队扫雷达清问号”（`_meow_fixed_patrol_scan`）。

        Args:
            ExecuteFixedPatrolScan (bool, optional): 是否启用强制移动。
                为 False 时直接跳过。默认值为 False。
            recovery (bool, optional): 是否用于恢复“已经看见、但没处理完”的
                事件（卡死重启续查）。为 True 时不受“强制移动”开关限制：
                事件已经看见了，不能因为开关关着就把它漏掉。调用方如需连
                行动力门槛一起绕过，应先把 _question_unreachable 置 True。
                默认值为 False。
            radar_checked (bool): 本轮已遍历舰队雷达，保留问号不可达的判断。
            **kwargs: 预留参数，当前未使用。

        Returns:
            None
        """
        logger.hr("[大世界] 执行强制移动")

        if not ExecuteFixedPatrolScan:
            logger.info("[大世界] ExecuteFixedPatrolScan 未启用，跳过强制移动。")
            return
        if getattr(self, "_opsi_meowfficer_cleanup", False):
            logger.info('[大世界-补扫] 使用逐队雷达和事件移动，不执行侵蚀一固定坐标巡逻')
            return
        if self.config.task.command == "OpsiMeowfficerFarming":
            # 短猫相接不走这套共享强制移动：它的 L2 把舰队挪到固定的
            # C1/D1/E1/F1，那是照侵蚀1 那张图定的；短猫跑的海域地图各不相同，
            # 挪了没意义还可能把舰队挪到不该去的地方。短猫的强制移动只有
            # “换队扫雷达清问号”（_meow_fixed_patrol_scan）。
            logger.info("[大世界] 耄耋相接不走共享强制移动，只换队扫雷达")
            return
        if not self._forced_move_enabled():
            if not recovery:
                logger.info("[大世界] 强制移动已关闭，跳过。")
                return
            # 事件已经看见了，恢复流程不能因为开关关着就把这只猫/装置漏掉。
            logger.info("[大世界] 强制移动已关闭，但正在恢复已看见的事件，本次仍执行")

        self.map_init(map_=None)
        if not hasattr(self, "map") or not self.map.grids:
            logger.warning("[大世界] 无法获取当前地图网格数据，已跳过强制移动。")
            return

        if getattr(self, "_in_akashi_recovery", False):
            logger.info("[大世界] 已在强制恢复流程中，跳过嵌套调用")
            return

        self._in_akashi_recovery = True
        try:
            # ---- L0/L1：只切换舰队看雷达找问号（零移动，一支都不挪动） ----
            if not radar_checked:
                logger.hr("[大世界] 效率模式（仅切换舰队看雷达，不移动）")
                self._solved_map_event = set()
                self._solved_fleet_mechanism = False
                if self.clear_question_any_fleet():
                    return

            # ---- L2：挪舰队 ----
            # “看到了问号却点不到”只能靠挪舰队解决，和行动力无关：
            # 已经看见的猫不能因为行动力不够就放跑，先挪了再说。
            # 只有“全队雷达上什么都没有”这种没线索的情况才看行动力——
            # 这一轮是为找事件额外多开的，当前行动力不够就留给下一轮练级。
            if self._question_unreachable:
                logger.info("[大世界] 有舰队看到问号却无法到达，直接执行 L2 挪舰队")
            else:
                current_ap = self._read_current_action_point()
                if current_ap <= self._FIXED_PATROL_L2_AP:
                    logger.info(
                        f"[大世界] 没看到事件、当前行动力 {current_ap} 不超过 "
                        f"{self._FIXED_PATROL_L2_AP}，跳过 L2 挪舰队，留给下一轮练级"
                    )
                    return
                logger.info(
                    f"[大世界] 没看到事件、当前行动力 {current_ap} 大于 "
                    f"{self._FIXED_PATROL_L2_AP}，执行 L2 挪舰队"
                )
            logger.hr("[大世界] 强制移动 L2：逐队挪动舰队后整图重扫")
            self._move_fleets_and_rescan()
        finally:
            self._in_akashi_recovery = False
            # 复位主队，避免后续流程作用在错误的舰队上
            self.fleet_set(self.config.OpsiFleet_Fleet)

    # L2（挪舰队）要求的当前行动力下限：不超过该值就不挪，留给下一轮练级。
    # 侵蚀1 一次出击消耗 5 点行动力，当前行动力要大于 7 才有余量多开这一轮。
    _FIXED_PATROL_L2_AP = 7

    def _read_current_action_point(self):
        """读界面上的当前行动力（不含行动力药剂箱）。

        不能用 `action_point_check()`：那个比的是含箱总行动力，只要背包里还有
        药剂箱就恒为真，挡不住「当前行动力已经不够下一轮练级」。L2 挪舰队是为
        找事件额外多开的一轮，可能顺路开打，所以按当前行动力判断，并开一次
        弹窗读即时值（上一轮战斗消耗后的缓存值已经过期）。

        Returns:
            int: 当前行动力。
        """
        self.action_point_enter()
        self.action_point_safe_get()
        current = getattr(self, "_action_point_current", 0)
        self.action_point_quit()
        return current

    def _forced_move_enabled(self):
        """读取强制移动开关，并兼容旧版的等级配置。

        Returns:
            bool: 是否开启强制移动。
        """
        value = self.config.OpsiHazard1Leveling_ExecuteFixedPatrolScan
        if isinstance(value, str):
            value = value.strip().lower()
            if value in ("true", "1", "2", "3"):
                return True
            if value in ("false", "0", ""):
                return False
            return bool(value)
        if isinstance(value, bool):
            return value
        # 旧版等级配置：0=关闭，1=效率模式，2=保守模式
        #（保守模式已并入效率模式，统一视为开启）
        try:
            return int(value) > 0
        except (TypeError, ValueError):
            return bool(value)

    def _move_fleets_and_rescan(self):
        """L2：逐队挪动舰队 + 整图重扫，把挡路的舰队让开再找事件。

        按“主队先行、其余按编号升序”逐队：换队后先扫当前舰队的雷达，附近
        有事件（问号；明石/装置在雷达上同样显示为问号）就直接用当前舰队处理、
        命中即停；未扫到才移动到各自编号对应的列（1→C1、2→D1、3→E1、4→F1），
        每挪一队整图重扫一次，命中事件即停，不再挪剩余舰队。

        Returns:
            bool: 是否找到并解决了目标事件。
        """
        primary = self.config.OpsiFleet_Fleet
        location = {1: (2, 0), 2: (3, 0), 3: (4, 0), 4: (5, 0)}  # C1, D1, E1, F1
        order = [primary] + [f for f in [1, 2, 3, 4] if f != primary]
        backup = self.config.temporary(
            OpsiGeneral_RepairThreshold=-1, Campaign_UseAutoSearch=False
        )
        try:
            for fleet in order:
                # ---- 移动前雷达预检：换队后先扫当前舰队的雷达，附近有事件
                #（问号；明石/装置在雷达上同样显示为问号）则直接用当前舰队
                # 处理，省去一次无意义的强制移动。未扫到则照常移动该队。----
                self.fleet_set(fleet)
                self._solved_map_event = set()
                self._solved_fleet_mechanism = False
                self.clear_question(drop=None)
                if self._solved_map_event & ALREADY_SOLVED_MAP_EVENTS:
                    logger.info("[大世界] 强制移动 L2：移动前雷达预检解决事件，停止")
                    return True

                if not self._move_fleet_to_patrol(fleet, location[fleet]):
                    continue

                # 移开遮挡后整图重扫，看能否发现事件
                self._solved_map_event = set()
                self._solved_fleet_mechanism = False
                try:
                    self.map_rescan(rescan_mode="full")
                except (
                    TaskEnd,
                    GameStuckError,
                    GameTooManyClickError,
                    RequestHumanTakeover,
                ):
                    raise
                except Exception as e:
                    logger.debug(
                        f"[大世界] 单队移动后的重扫异常，继续: {e}", exc_info=True
                    )

                if self._solved_map_event & ALREADY_SOLVED_MAP_EVENTS:
                    logger.info("[大世界] 强制移动 L2：扫描命中事件，停止继续强制移动")
                    return True
        finally:
            backup.recover()
        return False

    def _move_fleet_to_patrol(self, fleet_index, target_loc):
        """将指定舰队强制移动到目标巡逻落点。

        视角复位后尝试主目标，走不动时回退到附近空位；舰队只要换过位置
        （主目标或备用点）都算移动成功，因为遮挡明石图标的舰队一旦挪开，
        随后的整图重扫即可发现明石。

        Args:
            fleet_index (int): 要移动的舰队编号 1~4。
            target_loc (tuple[int, int]): 目标格子坐标，如 (2, 0) 表示 C1。

        Returns:
            bool: 舰队是否已离开原位（到达主目标或停靠到备用点）。
        """
        target_grid_group = self.map.select(location=target_loc)
        if not target_grid_group:
            logger.warning(
                f"在地图上找不到坐标为 {target_loc} 的格子，跳过舰队 {fleet_index} 的移动。"
            )
            return False
        target_grid = target_grid_group[0]

        logger.hr(f"[大世界] 强制移动: 指挥舰队 {fleet_index} 前往 {target_grid}", level=2)
        self.fleet_set(fleet_index)

        logger.info("[大世界] 视角复位...")

        top_point = (640, 150)
        bottom_point = (640, 600)
        quick_ok = True
        try:
            for _ in range(2):
                self.device.swipe(top_point, bottom_point, duration=0.3)
                time.sleep(0.18)
        except Exception:
            quick_ok = False
            logger.debug("[大世界] 快速滑动复位遇到异常，尝试安全滑动")

        if not quick_ok and not self.safe_swipe(
            top_point, bottom_point, duration=0.55, retries=2
        ):
            logger.warning("[大世界] 视角复位失败，继续尝试下一步")
        elif not quick_ok:
            logger.info("[大世界] 视角复位完成。")
        else:
            logger.info("[大世界] 快速滑动复位完成。")
        time.sleep(0.45)

        candidate_grids = self._get_fixed_patrol_candidate_grids(target_loc)
        if not candidate_grids:
            logger.warning(
                f"舰队 {fleet_index} 在 {target_grid} 附近找不到可用落点，跳过本次移动。"
            )
            return False

        moved = False
        fallback_location = None
        for candidate_index, candidate_grid in enumerate(candidate_grids[:4]):
            if candidate_index > 0:
                logger.info(
                    f"舰队 {fleet_index} 改用备用落点 {candidate_grid}（原目标 {target_grid}）"
                )
            if self._try_fixed_patrol_move(fleet_index, candidate_grid, target_loc):
                if candidate_grid.location == target_loc:
                    moved = True
                    break

                fallback_location = candidate_grid.location
                logger.info(
                    f"舰队 {fleet_index} 已停靠备用点 {candidate_grid}，尝试返回真正目标 {target_grid}"
                )
                if self._try_fixed_patrol_move(fleet_index, target_grid, target_loc):
                    moved = True
                    logger.info(
                        f"舰队 {fleet_index} 已从备用点返回真正目标 {target_grid}"
                    )
                    break

                logger.warning(
                    f"舰队 {fleet_index} 从备用点 {candidate_grid} 返回真正目标 {target_grid} 失败，继续尝试其他候选点"
                )

        if not moved:
            if fallback_location is not None:
                logger.info(
                    f"舰队 {fleet_index} 无法回到真正目标 {target_grid}，暂时停靠在备用点 {self.map[fallback_location]}。"
                )
                moved = True
            else:
                logger.warning(
                    f"舰队 {fleet_index} 在 {target_grid} 及其备用落点均移动失败，继续后续流程。"
                )

        return moved

    def _radar_question_to_local(self):
        """把当前舰队雷达上的问号换算成本地视野里可点击的格子。

        明石/记录塔/装置刷新在舰队模型附近时图标会被挡住，视图的模板匹配
        会闪断，雷达小地图上的白色问号是纯颜色检测，稳定得多。视图里找不到
        目标事件时用本方法兜底定位（`clear_question` 一直就是这么找问号的）。

        Returns:
            OSGrid: 本地视野中的格子；雷达上没有问号，或问号越界到地图外时
                返回 None。
        """
        try:
            radar_grid = self.radar.predict_question(
                self.device.image, in_port=self.zone.is_port
            )
        except Exception as e:
            logger.warning(f"[大世界-搜索] 雷达问号检测异常: {e}")
            return None
        if radar_grid is None:
            return None
        try:
            return self.convert_radar_to_local(radar_grid)
        except KeyError:
            logger.warning(f"[大世界-搜索] 雷达问号 {radar_grid} 越界到地图外，忽略")
            return None

    def _mark_event_unreachable(self, node):
        """记下本轮重扫中判定“到不了”的事件格子。

        用重新赋值而不是原地 `add`：类属性上的默认 set 是所有实例共享的，
        原地 add 会把标记漏给别的实例。

        Args:
            node (str): 事件所在格子，如 'B7'。
        """
        self._unreachable_event_nodes = set(self._unreachable_event_nodes) | {node}

    def _close_fleet_bar_if_open(self):
        """点击事件落在左下角舰队选择栏上时，把下拉栏收起来。

        事件图标和各种按钮重合时（典型是明石/装置刷新在左下角），点击坐标会
        先命中“第一舰队 FLEET SELECT”并展开舰队下拉栏。下拉栏打开后画面仍是
        地图，按地图状态判断的循环不会自己退出，必须主动收起，否则后续点击
        和换队都会被它挡住。

        Returns:
            bool: 是否发现并收起了舰队下拉栏。
        """
        selector = getattr(self, "fleet_selector", None)
        if selector is None or not selector.bar_opened():
            return False
        logger.warning("[大世界-搜索] 点击落在舰队选择栏上，收起下拉栏")
        selector.close()
        return True

    def _open_akashi_store(self, grid, drop=None, attempts=3):
        """有界地点击明石，点不到就快速返回交给换舰队/强制移动。

        明石与左下角舰队栏重合时，点击会命中按钮而不是明石；
        handle_akashi_supply_buy 的 ui_click 会一直等 is_in_map，直到设备
        卡死检查抛 GameStuckError。这里用有界等待判断点击是否真的触发了明石
        商店，最多尝试 attempts 次，每次点击之间没有进展就直接返回。

        Args:
            grid (OSGrid): 明石所在格子。
            drop: 掉落记录对象。
            attempts (int, optional): 最多点击次数。默认值为 3。

        Returns:
            bool: 是否成功完成明石商店购买。
        """
        for index in range(attempts):
            logger.info(f"[大世界-搜索] 点击明石 {grid}（第 {index + 1}/{attempts} 次）")
            self.device.click(grid)
            with self.config.temporary(STORY_ALLOW_SKIP=False):
                result = self.wait_until_walk_stable(
                    drop=drop,
                    walk_out_of_step=False,
                    confirm_timer=Timer(1.5, count=4),
                    allow_event_finish=True,
                )
            if "akashi" in result:
                return True
            if self._close_fleet_bar_if_open():
                # 点击被舰队栏吃掉，画面其他内容没变，再点同一坐标也还是按钮。
                return False
            if not self.is_in_map():
                logger.warning("[大世界-搜索] 点击明石后已不在海域地图，停止重试")
                return False
        logger.warning(f"[大世界-搜索] 明石 {grid} 点击 {attempts} 次均无反应")
        return False

    def _recover_unreachable_akashi(self, drop, node):
        """明石够不着时的统一兜底：换其他舰队点 → 强制移动。

        明石图标被舰队模型遮住时视图检测会闪断，点完既没买到、也可能没重新
        识别到，这两条失败路径共用本方法。

        Args:
            drop: 掉落记录对象。
            node (str): 明石所在格子（如 'B7'）。整图重扫时同一格会出现在多个
                摄像机视野里，用它保证同一轮里这套慢流程只跑一次。

        Returns:
            bool: 是否已通过某支舰队完成明石购买。
        """
        if getattr(self, "_opsi_meowfficer_cleanup", False):
            # 复用可见明石的逐队移动，禁止调用只适合侵蚀一的固定坐标挪队。
            return self._goto_akashi_with_other_fleets(drop=drop)
        if self.config.task.command == "OpsiMeowfficerFarming":
            # 短猫相接不走这套共享兜底（换队点明石 + 挪舰队）。它的强制移动只有
            # “换队扫雷达清问号”（_meow_fixed_patrol_scan），这里交回上层，
            # 让那份雷达扫描去处理；扫不到就等下一轮。
            logger.info("[大世界] 耄耋相接不走共享兜底，交给换队扫雷达")
            return False
        if node in self._unreachable_event_nodes:
            logger.info(f"[大世界] {node} 的明石本轮已判定无法到达，跳过重复尝试")
            return False
        if self._goto_akashi_with_other_fleets(drop=drop):
            return True
        logger.info("[大世界] 所有舰队均无法到达明石，执行强制移动")
        self._mark_event_unreachable(node)
        # 明石已经看见了，挪舰队找它和行动力无关：置位后 L2 直接执行，
        # 不再受当前行动力门槛限制，避免"看见了却因为 AP 不够放跑这只猫"。
        self._question_unreachable = True
        self._execute_fixed_patrol_scan(ExecuteFixedPatrolScan=True, recovery=True)
        return False

    def _goto_akashi_with_other_fleets(self, drop=None):
        """当前舰队无法到达明石时，逐队切换其他舰队尝试点击明石。

        明石可见但行军失败（游戏提示“目标点超出移动范围”）通常是路径被其他
        闲置舰队挡住/海域移动次数耗尽。任意舰队都可以购买明石商店，因此依次
        切换其余舰队：若某队恰好在明石旁边则直接购买，否则由该队点击明石尝试
        行军。任一队成功即止，避免直接触发逐队定点的大规模强制移动。全部失败
        时恢复原舰队，交回上层走强制移动兜底。

        明石图标常被舰队模型遮挡，视图检测会闪断，因此某队视野里找不到明石时
        回退用该队雷达上的白色问号定位——这正是 `clear_question` 一直在用的
        检测方式，比模板匹配稳。

        Args:
            drop: 掉落记录对象。

        Returns:
            bool: 是否已通过某支舰队完成明石购买。
        """
        current = self.fleet_selector.get()
        logger.info(f"[大世界] 当前舰队 {current} 无法到达明石，尝试切换其他舰队")
        try:
            for fleet in [f for f in [1, 2, 3, 4] if f != current]:
                self.fleet_set(fleet)
                self.device.screenshot()
                self.update_os()
                self.view.predict()
                grids = self.view.select(is_akashi=True)
                if grids and grids[0].is_akashi:
                    grid = grids[0]
                else:
                    grid = self._radar_question_to_local()
                    if grid is None:
                        logger.info(f"[大世界] 舰队 {fleet} 视野内没有明石，切换下一队")
                        continue
                    logger.info(
                        f"[大世界] 舰队 {fleet} 视野内未识别到明石，回退用雷达问号定位"
                    )
                fleet_loc = self.convert_radar_to_local((0, 0))
                # “紧贴明石就直接购买”只在视图确认是明石时使用：雷达问号也可能是
                # 记录塔/装置等其他事件，那些要点击行军才能触发，不能当商店点开。
                if grid.is_akashi and fleet_loc.distance_to(grid) <= 1:
                    logger.info(f"[大世界] 明石 ({grid}) 靠近舰队 {fleet} ({fleet_loc})，直接购买")
                    if self._open_akashi_store(grid, drop=drop):
                        self._solved_map_event.add("is_akashi")
                        return True
                    logger.info(f"[大世界] 舰队 {fleet} 也无法购买明石，切换下一队")
                    continue
                logger.info(f"[大世界] 舰队 {fleet} 点击明石 ({grid}) 尝试前往")
                self.device.click(grid)
                with self.config.temporary(STORY_ALLOW_SKIP=False):
                    walk_time = 1.5 + 0.6 * grid.distance_to(fleet_loc)
                    result = self.wait_until_walk_stable(
                        confirm_timer=Timer(walk_time, count=4),
                        drop=drop,
                        walk_out_of_step=False,
                    )
                if "akashi" in result:
                    self._solved_map_event.add("is_akashi")
                    return True
                if self._close_fleet_bar_if_open():
                    logger.info(f"[大世界] 舰队 {fleet} 点击明石落在舰队栏上，收起后切换下一队")
                    continue
                logger.info(f"[大世界] 舰队 {fleet} 也无法到达明石，切换下一队")
            return False
        finally:
            # 无论成败都恢复原舰队，避免后续流程作用在错误的舰队上
            self.fleet_set(current)

    def _goto_scanning_device_with_other_fleets(self, drop=None):
        """当前舰队无法到达塞壬装置时，逐队切换其他舰队尝试点击装置。

        装置可见但行军失败（游戏提示“目标点超出移动范围”）通常是路径被其他
        闲置舰队挡住。任意舰队都可以点击装置打开对话，因此依次切换其余舰队
        尝试，任一队触发对话（is_siren_device_confirmed）即止。全部失败时
        恢复原舰队并返回 False，由上层走强制移动兜底。

        装置图标被舰队模型遮挡时视图检测会闪断，因此某队视野里找不到装置时
        回退用该队雷达上的白色问号定位（装置在雷达上同样显示为问号）。

        Args:
            drop: 掉落记录对象。

        Returns:
            bool: 是否已由某支舰队成功触发装置对话。
        """
        current = self.fleet_selector.get()
        logger.info(f"[大世界] 当前舰队 {current} 无法到达装置，尝试切换其他舰队")
        try:
            for fleet in [f for f in [1, 2, 3, 4] if f != current]:
                self.fleet_set(fleet)
                self.device.screenshot()
                self.update_os()
                self.view.predict()
                grids = self.view.select(is_scanning_device=True)
                if grids and grids[0].is_scanning_device:
                    grid = grids[0]
                else:
                    grid = self._radar_question_to_local()
                    if grid is None:
                        logger.info(f"[大世界] 舰队 {fleet} 视野内没有装置，切换下一队")
                        continue
                    logger.info(
                        f"[大世界] 舰队 {fleet} 视野内未识别到装置，回退用雷达问号定位"
                    )
                logger.info(f"[大世界] 舰队 {fleet} 点击装置 ({grid}) 尝试前往")
                self.device.click(grid)
                # 重置标志位，wait_until_walk_stable -> story_skip 会识别装置选项并置位
                self.is_siren_device_confirmed = False
                self.siren_device_mode = None
                with self.config.temporary(
                    STORY_ALLOW_SKIP=False, OS_SIREN_DEVICE_USAGE="use_until_destroyed"
                ):
                    self.wait_until_walk_stable(
                        drop=drop, walk_out_of_step=False, confirm_timer=Timer(3, count=4)
                    )
                if getattr(self, "is_siren_device_confirmed", False):
                    return True
                logger.info(f"[大世界] 舰队 {fleet} 也无法到达装置，切换下一队")
            return False
        finally:
            # 无论成败都恢复原舰队，避免后续流程作用在错误的舰队上
            self.fleet_set(current)

    def _os_camera_recover_to_fleet(self, fleet=None):
        """摄像机未跟随当前舰队时（偶发游戏Bug），通过换队强制重新对焦。

        游戏偶发摄像机停在别处不跟随当前舰队（自动搜索结束/事件处理后），
        此时本地视野中找不到当前舰队，雷达坐标无法转换成可点击格子，
        可见的事件会被误判为越界而跳过。切换到其他舰队再切回，利用换队
        时的镜头移动重新对准当前舰队（fleet_set 内部已含相机稳定等待）。

        Args:
            fleet: 需要对准的舰队编号，默认当前舰队。

        Returns:
            bool: 是否重新对焦成功（视野中找到当前舰队）。
        """
        if fleet is None:
            fleet = self.fleet_selector.get()
        logger.warning(f"[大世界-相机] 摄像机未跟随当前舰队，切换舰队重新对焦: {fleet}")
        other = 1 if fleet != 1 else 2
        self.fleet_set(other)
        self.fleet_set(fleet)
        self.device.screenshot()
        self._update_question_view()
        if self.view.select(is_current_fleet=True).count == 1:
            logger.info("[大世界-相机] 摄像机已重新对准当前舰队")
            return True
        logger.warning("[大世界-相机] 换队对焦后仍未找到当前舰队，视野检测可能异常")
        return False

    def _select_story_option_by_index(self, target_index, options_count=3):
        """按索引点击剧情选项按钮。

        在限定时间内识别剧情选项并尝试点击目标索引；当目标索引越界时，
        回退点击第一个选项。

        Args:
            target_index (int): 目标选项索引（从 0 开始）。
            options_count (int, optional): 期望识别到的选项数量。默认值为 3。

        Returns:
            bool: 点击目标索引成功返回 True；回退点击或超时返回 False。
        """
        option_confirm_timer = Timer(1.5, count=3).start()
        while option_confirm_timer.reached() is False:
            self.device.screenshot()
            # 识别所有选项
            options = self._story_option_buttons_2()
            if len(options) == options_count:
                try:
                    select = options[target_index]
                    self.device.click(select)
                    time.sleep(0.5)
                    return True
                except IndexError:
                    select = options[0]
                    self.device.click(select)
                    time.sleep(0.5)
                    return False
            time.sleep(0.3)
        return False

    def _click_story_confirm_button(self):
        """点击剧情确认按钮。

        在限定时间内轮询确认弹窗，出现后点击确认。

        Returns:
            bool: 成功点击确认返回 True；超时未出现返回 False。
        """
        confirm_timer = Timer(3, count=6).start()
        while confirm_timer.reached() is False:
            self.device.screenshot()
            if self.appear(POPUP_CONFIRM, offset=(20, 20), interval=0):
                self.device.click(POPUP_CONFIRM)
                time.sleep(0.5)
                return True
            time.sleep(0.3)
        return False
