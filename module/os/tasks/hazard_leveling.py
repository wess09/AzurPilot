"""大世界侵蚀 1 等级提升模块。

在危险等级 1 的海域中反复战斗以提升舰船等级，包括：
- 独立运行和智能调度两种模式
- 作战补给凭证（代币）资源保护检查
- 舰船经验检测和等级追踪
- 海域里程 OCR 记录

继承自 CoinTaskMixin 和 OSMap，提供代币保护和地图导航能力，
是大世界中最常用的舰船经验 farming 方式。
"""

from datetime import timedelta

from module.base.timer import Timer
from module.config.time_source import now as current_time
from module.equipment.assets import EQUIPMENT_OPEN
from module.exception import MapDetectionError, ScriptError
from module.logger import logger
from module.os.assets import FLEET_FLAGSHIP
from module.os.map import OSMap
from module.os.ship_exp import ship_info_get_level_exp
from module.os.ship_exp_data import LIST_SHIP_EXP
from module.os.tasks.scheduling import CoinTaskMixin
from module.statistics.opsi_runtime import cl1_round_timer, record_cl1_akashi_encounter
from module.os.sea_miles_ocr import OCR_SEA_MILES_DIGIT
from module.os_handler.assets import MISSION_ENTER, MISSION_CHECK, MISSION_QUIT
from module.os_handler.assets import STRATEGIC_SEARCH_MAP_OPTION_OFF
from module.os_handler.resource_read import CoinReplenishRequired


class OpsiHazard1Leveling(CoinTaskMixin, OSMap):
    def _cl1_resource_check(self, yellow_coins):
        """侵蚀 1 独立运行时的资源保护检查。

        Args:
            yellow_coins (int): 当前作战补给凭证（黄币）数量。
        """
        if self.is_running_smart_scheduling_task():
            return

        cl1_preserve = self.config.OpsiHazard1Leveling_OperationCoinsPreserve
        if yellow_coins < cl1_preserve:
            logger.info(
                f"作战补给凭证不足 ({yellow_coins} < {cl1_preserve})，推迟侵蚀 1 任务至次日"
            )
            self.config.task_delay(server_update=True)
            self.config.task_stop()

    def _cl1_ap_check(self):
        """检查最低行动力保留，不足时推迟任务并视情况推送通知。"""
        min_reserve = self.config.OS_ACTION_POINT_PRESERVE
        if self._action_point_total < min_reserve:
            logger.warning(
                f"行动力低于最低保留 ({self._action_point_total} < {min_reserve})"
            )

            _previous_ap_insufficient = getattr(
                self.config, "OpsiHazard1_PreviousApInsufficient", False
            )
            if not _previous_ap_insufficient:
                _previous_ap_insufficient = True
                self.notify_push(
                    title="[AzurPilot info] 侵蚀 1 - 行动力低于最低保留",
                    content=f"总行动力 {self._action_point_total} 低于最低保留 {min_reserve}，已推迟任务",
                )
            else:
                logger.info("[大世界-侵蚀1练级] 上次检查行动力低于最低保留，跳过推送通知")

            logger.info("[大世界-侵蚀1练级] 推迟侵蚀 1 任务 50 分钟")
            self.config.task_delay(minute=50)
            self.config.OpsiHazard1_PreviousApInsufficient = _previous_ap_insufficient
            self.config.task_stop()
        else:
            _previous_ap_insufficient = False
        self.config.OpsiHazard1_PreviousApInsufficient = _previous_ap_insufficient

    def _cl1_run_battle(self):
        """执行侵蚀 1 战后的战略搜索与事件检索逻辑。"""
        try:
            search_completed = self.run_strategic_search()
        except CoinReplenishRequired:
            self._cl1_next_search_ready = False
            self.handle_after_auto_search()
            raise

        if not search_completed and search_completed is not None:
            logger.warning("[大世界-侵蚀1练级] 战略搜索返回 False，可能已被提前中断")

        # debug 录屏：只录“战后找事件 + 处理事件 + 强制移动”这一段
        # 事件/强制移动处理完进入下一轮前结束。每一轮都保留，不论有没有遇到事件。
        from module.base.debug_clip import cleanup_clips_if_due, clip_recording

        # 过期录像清理：与本次是否开启录制无关，避免关掉录制后旧录像一直堆着。
        # 内部有节流，不会每轮战斗都真的扫目录。
        cleanup_clips_if_due(self.config)

        with clip_recording(
            self.config,
            self.config.OpsiHazard1Leveling_DebugClip,
        ):
            # 舰队模型可能挡住明石。先查出击舰队雷达，未解决再扫图、换队、挪舰队。
            self._solved_map_event = set()
            self._solved_fleet_mechanism = False
            self._question_unreachable = False
            self.device.screenshot()
            self.clear_question()
            if not self._solved_map_event:
                self.map_rescan()
            if not self._solved_map_event and self._forced_move_enabled():
                if self.clear_question_any_fleet(rescan=False, skip_primary=True):
                    self.fleet_set(self.config.OpsiFleet_Fleet)
                else:
                    self._execute_fixed_patrol_scan(ExecuteFixedPatrolScan=True, radar_checked=True)

            self.handle_after_auto_search()

        # 明石遭遇记录
        solved_events = getattr(self, "_solved_map_event", set())
        if "is_akashi" in solved_events:
            # 明石遭遇计数归入运行时指标，任务仅报告明石事件已解决
            record_cl1_akashi_encounter(self.config)
        self._cl1_next_search_ready = bool(solved_events) and self.is_in_map() and self.match_template_color(
            STRATEGIC_SEARCH_MAP_OPTION_OFF, offset=(20, 20),
        )

    def _cl1_handle_telemetry(self):
        """在后台异步线程中提交侵蚀 1 遥测数据指标。"""
        try:
            if not getattr(self.config, "DropRecord_TelemetryReport", True):
                logger.info("[大世界-侵蚀1练级] [错误] 遥测上报已关闭")
            else:

                def run_telemetry():
                    try:
                        from module.statistics.cl1_data_submitter import (
                            get_cl1_submitter,
                        )

                        instance_name = getattr(self.config, "config_name", None)
                        submitter = get_cl1_submitter(instance_name=instance_name)
                        raw_data = submitter.collect_data()
                        if raw_data.get("battle_count", 0) > 0:
                            metrics = submitter.calculate_metrics(raw_data)
                            submitter.submit_data(metrics)
                            logger.info(
                                f"侵蚀 1 数据提交已排队，实例名称: {instance_name}"
                            )
                    except Exception as e:
                        logger.debug(f"[大世界-侵蚀1练级] 侵蚀 1 数据提交后台执行失败: {e}")

                from module.base.async_executor import async_executor

                async_executor.submit(run_telemetry)
        except Exception as e:
            logger.debug(f"[大世界-侵蚀1练级] 侵蚀 1 数据提交触发失败: {e}")

    def _cl1_can_reuse_zone(self):
        if not self.__dict__.pop('_cl1_next_search_ready', False) or not self.is_in_map():
            return False

        # 行动力耗尽会退回同一普通海域，计划作战按钮仍然可见。
        name = self.get_zone_name()
        if not self.is_zone_name_hidden:
            return False
        try:
            return self.name_to_zone(name) == self.zone
        except ScriptError:
            # 当前截图的标题可能未显示完整，交给原来的海域识别流程重读。
            return False

    def os_hazard1_leveling(self):
        """侵蚀 1 练级任务入口。"""
        self.run_hazard1_leveling()

    def run_hazard1_leveling(self):
        """执行大世界侵蚀 1 练级任务。"""
        logger.hr("大世界-侵蚀1练级", level=1)

        while True:
            try:
                self.run_hazard1_leveling_once()
            except CoinReplenishRequired:
                self._cl1_resource_check(self._last_yellow_coins)
            self.config.check_task_switch()

    def run_hazard1_leveling_once(self, ap_preserve=None, fresh_ap=None):
        """执行一轮侵蚀 1 练级，由独立任务或 OpsiScheduling 调用。

        Args:
            ap_preserve (int | None): 行动力最低保留阈值。为 None 时从配置中读取。
            fresh_ap (tuple[int, int] | None): 调用方刚读到的
                (总行动力, 当前行动力)。仅在读数与本次调用之间没有任何
                行动力消耗时传入（智能调度决策读）；行动力足够开工时
                复用它跳过行动点弹窗。
        """
        with cl1_round_timer(self.config):
            self._run_hazard1_leveling_once(ap_preserve=ap_preserve, fresh_ap=fresh_ap)

    def _run_hazard1_leveling_once(self, ap_preserve=None, fresh_ap=None):
        """执行包含开工检查、海里检测、战略搜索和战后清理的完整流程。"""
        # 启用随机事件以获得收益。调度器直接调用单轮时也需要保持该行为。
        self.config.override(
            OpsiGeneral_DoRandomMapEvent=True,
        )

        # 读取行动力保留值
        if ap_preserve is None:
            ap_preserve = getattr(
                self.config, "OpsiHazard1Leveling_MinimumActionPointReserve", 200
            )
        self.config.OS_ACTION_POINT_PRESERVE = int(ap_preserve)

        if (
            self.config.is_task_enabled("OpsiAshBeacon")
            and not self._ash_fully_collected
            and self.config.cross_get("OpsiAshBeacon.OpsiAshBeacon.EnsureFullyCollected", True)
        ):
            logger.info("[大世界-侵蚀1练级] 余烬信标未收集满，暂时忽略行动力限制")
            self.config.OS_ACTION_POINT_PRESERVE = 0
        logger.attr(
            "OS_ACTION_POINT_PRESERVE", self.config.OS_ACTION_POINT_PRESERVE
        )

        fresh_ap = self._prepare_scheduling_action_point(
            fresh_ap, cost=120, avoid_ap_overflow=True,
        )

        try:
            if not self._cl1_can_reuse_zone():
                self.get_current_zone()
        except MapDetectionError as e:
            logger.error("[大世界-侵蚀1练级] 大世界地图区域识别失败，请确保游戏已进入大世界海域地图界面")
            logger.error(f"[大世界-侵蚀1练级] OCR识别错误: {e}")
            raise

        # 侵蚀 1 练级时，行动力优先用于此任务，而非耄耋相接。
        # 防溢出：当前行动力 100-119 时直接开工不开启行动力箱；
        # 低于 100 时开箱后达到或超过 200 满值的箱子不开启。
        # 智能调度代跑时决策读刚读过行动力：达到开工线时弹窗只会
        # 读数再关掉，复用它跳过；不足 100 时仍需弹窗开箱/购买。
        if self.action_point_reusable(fresh_ap, cost=120, avoid_ap_overflow=True):
            _fresh_total, _fresh_current = fresh_ap
            logger.debug(
                f'[大世界-侵蚀1练级] 复用刚读到的行动力'
                f'(当前={_fresh_current}, 总={_fresh_total})，跳过行动点弹窗'
            )
        else:
            self.action_point_set(
                cost=120, keep_current_ap=True, check_rest_ap=True,
                avoid_ap_overflow=True, routine=True,
            )

        if not self.is_running_smart_scheduling_task():
            yellow_coins = self.get_routine_yellow_coins()
            self._cl1_resource_check(yellow_coins)
            self.check_and_notify_action_point_threshold()
            self._cl1_ap_check()

        # ===== 确保在安全海域地图上（战前导航）=====
        if self.config.OpsiHazard1Leveling_TargetZone != 0:
            zone = self.config.OpsiHazard1Leveling_TargetZone
            if self.zone.zone_id != zone or not self.is_zone_name_hidden:
                self.globe_goto(self.name_to_zone(zone), types="SAFE", refresh=True)
        elif self.zone.hazard_level != 1 or not self.is_zone_name_hidden:
            self.globe_goto(self.name_to_zone(22), types="SAFE", refresh=True)
        self.fleet_set(self.config.OpsiFleet_Fleet)

        # ===== 续查上次看到却没处理完的地图事件（卡死重启后）=====
        # 明石/探测装置/塞壬装置在点击或后续自律途中卡死重启时，重启后本轮
        # 先把它做完，避免重开一局把这只猫/这个装置漏掉。完整走完一遍全图
        # 扫描与强制移动仍没看到事件时，续查会自行清除记录并继续下一轮。
        self._resume_pending_map_event()

        # ===== 海里数记录（按配置的天数间隔检测）=====
        sea_miles = None
        if self._sea_miles_record_due():
            try:
                sea_miles = self.detect_and_record_sea_miles()
                if sea_miles is not None:
                    self.config.OpsiHazard1Leveling_SeaMilesLastRecord = current_time().replace(microsecond=0)
                    logger.info(f"[大世界-侵蚀1练级] 海里数检测完成: {sea_miles}")
                else:
                    logger.warning("[大世界-侵蚀1练级] 海里数检测失败，但不影响后续流程")
            except Exception as e:
                logger.error(f"[大世界-侵蚀1练级] 海里数检测异常: {e}，但不影响后续流程")

        # ===== 货币与体力记录（始终执行，包含海里数）=====
        self._record_ap_and_coins(sea_miles=sea_miles)

        # ===== 执行侵蚀 1 战略搜索与战后处理 =====
        self._cl1_run_battle()

        # ===== 处理遥测数据提交 =====
        self._cl1_handle_telemetry()

    def os_check_leveling(self, *, open_ship_info=None):
        """检查大世界阵容练级进度。

        Args:
            open_ship_info (callable | None): 自动配队复查时使用的舰船详情入口。
        """
        check_interval = self.config.OpsiCheckLeveling_CheckInterval
        if not isinstance(check_interval, int) or check_interval < 1:
            check_interval = 24
            logger.warning("[大世界-侵蚀1练级] 检测间隔无效，使用默认值 24 小时")
        
        time_run = self.config.OpsiCheckLeveling_LastRun + timedelta(hours=check_interval)
        if current_time().replace(microsecond=0) < time_run:
            logger.debug(f"[大世界-侵蚀1练级] 练级检查未到期，下次运行: {time_run}")
            return
        target_level = self.config.OpsiCheckLeveling_TargetLevel
        if not isinstance(target_level, int) or target_level < 0 or target_level > 125:
            logger.error(f"[大世界-侵蚀1练级] 目标等级无效: {target_level}，必须是 0 到 125 之间的整数")
            raise ScriptError(f"Invalid opsi ship target level: {target_level}")
        if target_level == 0:
            logger.debug("[大世界-侵蚀1练级] 目标等级为 0，跳过")
            return

        logger.hr("大世界-侵蚀1练级检查", level=1)
        logger.attr("大世界危险海域上次运行", self.config.OpsiCheckLeveling_LastRun)

        # 到期的练度检查需要进入舰队界面，不能带着决策面板导航。
        self._cl1_next_search_ready = False
        self._close_scheduling_action_point()
        logger.attr("[大世界-侵蚀1练级] 待检查舰队", self.config.OpsiFleet_Fleet)
        
        enable_custom_check = self.config.OpsiCheckLeveling_EnableCustomCheck
        custom_positions_value = self.config.OpsiCheckLeveling_CustomCheckPositions
        custom_positions_str = str(custom_positions_value) if custom_positions_value is not None else ''
        custom_positions = []
        if enable_custom_check and custom_positions_str.strip():
            try:
                custom_positions = [int(p.strip()) for p in custom_positions_str.split(',') if p.strip()]
                invalid_positions = [p for p in custom_positions if p < 1 or p > 6]
                if invalid_positions:
                    logger.warning(f"[大世界-侵蚀1练级] 自定义舰位包含无效值: {invalid_positions}，有效范围为1-6，将检测所有舰船")
                    custom_positions = []
                else:
                    logger.info(f"[大世界-侵蚀1练级] 自定义检测舰位: {custom_positions}")
            except (ValueError, AttributeError):
                logger.warning(f"[大世界-侵蚀1练级] 自定义舰位格式错误: {custom_positions_str}，将检测所有舰船")
                custom_positions = []
        
        if not self._check_auto_change_prerequisite(enable_custom_check, custom_positions):
            logger.info("[大世界-侵蚀1练级] 自动配队前置条件不满足，禁用自动配队")
            self.config.OpsiFleetAutoChange_Enable = False

        if open_ship_info is None:
            open_ship_info = self.equip_enter
        if enable_custom_check and custom_positions:
            ship_data_result = self._collect_custom_positions_data(target_level, custom_positions, open_ship_info)
        else:
            ship_data_result = self._collect_ship_data_with_retry(target_level, open_ship_info)
        
        if ship_data_result['ships'] is None:
            error_msg = ship_data_result['error'] or "未知错误"
            logger.error(f"[大世界-侵蚀1练级] 舰船数据收集失败: {error_msg}")
            report = self._format_check_report(
                None, target_level, self.config.OpsiFleet_Fleet, error_msg=error_msg
            )
            self.notify_push(
                title="舰船经验检测失败",
                content=f"<{self.config.config_name}>\n\n{report}",
            )
            self.config.OpsiCheckLeveling_LastRun = current_time().replace(microsecond=0)
            logger.info("[大世界-侵蚀1练级] 检测失败，下次检测时间设为24小时后")
            return
        
        ships = ship_data_result['ships']
        
        try:
            from module.statistics.ship_exp_stats import save_ship_exp_data
            from module.statistics.opsi_month import get_opsi_stats

            instance_name = (
                self.config.config_name if hasattr(self.config, "config_name") else None
            )

            current_battles = (
                get_opsi_stats(instance_name=instance_name)
                .summary()
                .get("total_battles", 0)
            )

            save_ship_exp_data(
                ships=ships,
                target_level=target_level,
                fleet_index=self.config.OpsiFleet_Fleet,
                battle_count_at_check=current_battles,
                instance_name=instance_name,
            )
        except Exception as e:
            logger.warning(f"[大世界-侵蚀1练级] 保存舰船经验数据失败: {e}")

        report = self._format_check_report(
            ships, target_level, self.config.OpsiFleet_Fleet, custom_positions=custom_positions if enable_custom_check else None
        )
        self.notify_push(
            title="舰船经验检测报告",
            content=f"<{self.config.config_name}>\n\n{report}",
        )

        if enable_custom_check and custom_positions:
            self._check_custom_positions_full_exp(
                ships, target_level, custom_positions
            )
        else:
            all_full_exp = all(
                ship['total_exp'] >= LIST_SHIP_EXP[target_level - 1]
                for ship in ships
            )
            if all_full_exp:
                logger.info(
                    f"舰队 {self.config.OpsiFleet_Fleet} 的所有舰船均已满经验（等级 {target_level} 或更高）"
                )
                self.notify_push(
                    title="练级检查通过",
                    content=f"<{self.config.config_name}> {self.config.task} 已达到等级限制 {target_level}。",
                )
                
                if self.config.OpsiFleetAutoChange_Enable:
                    logger.info("[大世界-侵蚀1练级] 检测到自动配队已启用，开始执行自动配队")
                    try:
                        from module.os.tasks.fleet_auto_change import OpsiFleetAutoChange
                        auto_change = OpsiFleetAutoChange(config=self.config, device=self.device)
                        auto_change.run()
                        logger.info("[大世界-侵蚀1练级] 自动配队执行完成")
                    except Exception as e:
                        logger.error(f"[大世界-侵蚀1练级] 自动配队执行失败: {e}")
                
                if self.config.OpsiCheckLeveling_DelayAfterFull:
                    logger.info("[大世界-侵蚀1练级] 所有舰船满经验后延迟任务")
                    self.delay_opsi_active_task(server_update=True, task='OpsiHazard1Leveling')
                    self.config.task_stop()
        
        self.config.OpsiCheckLeveling_LastRun = current_time().replace(microsecond=0)

    def _check_auto_change_prerequisite(self, enable_custom_check, custom_positions):
        """检查自动配队的前置条件是否满足。

        Args:
            enable_custom_check (bool): 是否启用自定义舰船检测。
            custom_positions (list[int]): 自定义检查的舰位列表。

        Returns:
            bool: 满足前置条件或未启用自动配队时返回 True，否则返回 False。
        """
        if not self.config.OpsiFleetAutoChange_Enable:
            return True

        if not enable_custom_check:
            logger.warning("[大世界-侵蚀1练级] 自动配队需要启用自定义舰船检测，将禁用自动配队")
            return False

        if not custom_positions:
            logger.warning("[大世界-侵蚀1练级] 自动配队需要有效的自定义舰位配置，将禁用自动配队")
            return False

        logger.info(f"[大世界-侵蚀1练级] 自动配队前置条件满足: 启用自定义检测，舰位 {custom_positions}")
        return True

    def _format_check_report(self, ship_data_list, target_level, fleet_index, error_msg=None, custom_positions=None):
        """格式化练级经验检测报告，用于推送通知。

        Args:
            ship_data_list (list[dict] | None): 舰船数据列表，失败时为 None。
            target_level (int): 目标等级。
            fleet_index (int): 待检测的舰队索引。
            error_msg (str | None): 错误描述信息，成功时为 None。
            custom_positions (list[int] | None): 自定义舰位列表，为 None 时展示全部舰位。

        Returns:
            str: 格式化后的排版报告文本。
        """
        lines = []
        lines.append("【舰船经验检测报告】")
        lines.append("")
        
        if error_msg:
            lines.append("检测状态: 失败")
            lines.append(f"错误信息: {error_msg}")
            return "\n".join(lines)
        
        lines.append("检测状态: 成功")
        lines.append(f"检测舰队: 第 {fleet_index} 舰队")
        lines.append(f"目标等级: Lv.{target_level}")
        if custom_positions:
            lines.append(f"检测舰位: {', '.join(map(str, custom_positions))}")
        lines.append("")
        
        target_exp = LIST_SHIP_EXP[target_level - 1] if 1 <= target_level <= 125 else 0
        
        try:
            from module.statistics.ship_exp_stats import get_ship_exp_stats
            stats = get_ship_exp_stats(
                instance_name=self.config.config_name if hasattr(self.config, 'config_name') else None
            )
            exp_per_hour = stats.get_exp_per_hour()
        except Exception:
            exp_per_hour = 22000.0
        
        ships_to_report = ship_data_list
        if custom_positions:
            ships_to_report = [s for s in ship_data_list if s.get('position') in custom_positions]
        
        for ship in ships_to_report:
            position = ship.get('position', 0)
            level = ship.get('level', 0)
            current_exp = ship.get('current_exp', 0)
            total_exp = ship.get('total_exp', 0)
            
            if target_exp > 0:
                progress = min(100, total_exp / target_exp * 100)
                progress_str = f"{progress:.1f}%"
            else:
                progress_str = "100%"
            
            if total_exp >= target_exp:
                status = "已满"
                time_str = "0分钟"
            else:
                status = progress_str
                exp_needed = target_exp - total_exp
                if exp_per_hour > 0:
                    hours_needed = exp_needed / exp_per_hour
                    time_seconds = hours_needed * 3600
                    hours = int(time_seconds // 3600)
                    minutes = int((time_seconds % 3600) // 60)
                    if hours > 0:
                        time_str = f"{hours}小时{minutes}分钟"
                    else:
                        time_str = f"{minutes}分钟"
                else:
                    time_str = "未知"
            
            lines.append(f"舰位{position}: Lv.{level} | 经验：{current_exp:,} | 进度：{status} │ 预计时间：{time_str}")
            lines.append("")
        
        all_full = all(ship.get('total_exp', 0) >= target_exp for ship in ships_to_report)
        if all_full:
            if custom_positions:
                lines.append(f"★ 指定舰位 {', '.join(map(str, custom_positions))} 已满经验！")
            else:
                lines.append("★ 所有舰船已满经验！")
        else:
            not_full = [s for s in ships_to_report if s.get('total_exp', 0) < target_exp]
            lines.append(f"未满经验舰位: {len(not_full)} 艘")
        
        lines.append(f"检测时间: {current_time().strftime('%Y-%m-%d %H:%M:%S')}")
        
        return "\n".join(lines)

    def _collect_custom_positions_data(self, target_level, custom_positions, open_ship_info):
        """收集指定自定义舰位的舰船经验数据。

        Args:
            target_level (int): 目标等级。
            custom_positions (list[int]): 自定义舰位列表，如 [1, 3, 6]。
            open_ship_info (callable): 打开指定舰位的舰船详情。

        Returns:
            dict: 收集结果字典：
                - 'ships' (list[dict] | None): 舰船数据列表，失败时为 None。
                - 'error' (str | None): 错误描述信息，成功时为 None。
        """
        from module.os_handler.assets import (
            OS_FLEET_SLOT_NAV_1_BUTTON,
            OS_FLEET_SLOT_NAV_2_BUTTON,
            OS_FLEET_SLOT_NAV_3_BUTTON,
            OS_FLEET_SLOT_NAV_4_BUTTON,
            OS_FLEET_SLOT_NAV_5_BUTTON,
            OS_FLEET_SLOT_NAV_6_BUTTON,
        )

        logger.info(f"[大世界-侵蚀1练级] 开始收集指定舰位数据: {custom_positions}")

        slot_buttons = {
            1: OS_FLEET_SLOT_NAV_1_BUTTON,
            2: OS_FLEET_SLOT_NAV_2_BUTTON,
            3: OS_FLEET_SLOT_NAV_3_BUTTON,
            4: OS_FLEET_SLOT_NAV_4_BUTTON,
            5: OS_FLEET_SLOT_NAV_5_BUTTON,
            6: OS_FLEET_SLOT_NAV_6_BUTTON,
        }

        ship_data_list = []

        self.fleet_set(self.config.OpsiFleet_Fleet)

        for position in sorted(custom_positions):
            button = slot_buttons.get(position)
            if not button:
                logger.warning(f"[大世界-侵蚀1练级] 无效的舰位: {position}")
                continue

            logger.info(f"[大世界-侵蚀1练级] 检测舰位 {position}")

            open_ship_info(button, check_button=EQUIPMENT_OPEN, long_click=True)

            self.device.screenshot()
            level, exp = ship_info_get_level_exp(main=self)

            if level < 1 or level > len(LIST_SHIP_EXP):
                logger.warning(f"[大世界-侵蚀1练级] 舰位 {position} 等级识别异常: {level}")
                ship_data_list.append({
                    "position": position,
                    "level": level,
                    "current_exp": exp,
                    "total_exp": 0,
                })
            else:
                total_exp = LIST_SHIP_EXP[level - 1] + exp
                logger.info(
                    f"舰位 {position}: 等级 {level}, 经验 {exp}, 总经验 {total_exp}"
                )
                ship_data_list.append({
                    "position": position,
                    "level": level,
                    "current_exp": exp,
                    "total_exp": total_exp,
                })

            self.ui_back(check_button=self.is_in_map)
            self.device.sleep(0.5)

        if not ship_data_list:
            return {'ships': None, 'error': '未收集到任何舰船数据'}

        logger.info(f"[大世界-侵蚀1练级] 指定舰位数据收集完成，共 {len(ship_data_list)} 艘")
        return {'ships': ship_data_list, 'error': None}

    def _collect_ship_data_with_retry(self, target_level, open_ship_info):
        """收集整队舰船的等级与经验数据，支持重试。

        Args:
            target_level (int): 目标等级。
            open_ship_info (callable): 打开旗舰详情。

        Returns:
            dict: 收集结果字典：
                - 'ships' (list[dict] | None): 舰船数据列表，失败时为 None。
                - 'error' (str | None): 错误描述信息，成功时为 None。
        """
        max_retry = 3
        non_standard_retry_count = 0
        for attempt in range(max_retry):
            logger.info(f"[大世界-侵蚀1练级] 开始收集舰船数据 (尝试 {attempt + 1}/{max_retry})")

            self.fleet_set(self.config.OpsiFleet_Fleet)
            open_ship_info(FLEET_FLAGSHIP)

            ship_data_list = []
            position = 1

            while True:
                self.device.screenshot()
                level, exp = ship_info_get_level_exp(main=self)
                if level < 1 or level > len(LIST_SHIP_EXP):
                    logger.warning(f"[大世界-侵蚀1练级] 舰船等级识别异常: {level}")
                    ship_data_list.append(
                        {
                            "position": position,
                            "level": level,
                            "current_exp": exp,
                            "total_exp": 0,
                        }
                    )
                    if not self.equip_view_next():
                        break
                    position += 1
                    continue
                total_exp = LIST_SHIP_EXP[level - 1] + exp
                logger.info(
                    f"位置: {position}, 等级: {level}, 经验: {exp}, 总经验: {total_exp}, 目标经验: {LIST_SHIP_EXP[target_level - 1]}"
                )

                ship_data_list.append(
                    {
                        "position": position,
                        "level": level,
                        "current_exp": exp,
                        "total_exp": total_exp,
                    }
                )

                if not self.equip_view_next():
                    break
                position += 1

            self.ui_back(appear_button=EQUIPMENT_OPEN, check_button=self.is_in_map)

            validation_result = self._validate_ship_data(ship_data_list)
            if validation_result['valid']:
                if validation_result.get('need_retry', False):
                    current_ship_count = len(ship_data_list)
                    non_standard_retry_count += 1

                    if non_standard_retry_count >= 3:
                        logger.info(f"[大世界-侵蚀1练级] 非标准舰船数量({current_ship_count}艘)已重试3次，使用当前检测结果")
                        return {'ships': ship_data_list, 'error': None}

                    logger.warning(f"[大世界-侵蚀1练级] 舰船数量非标准({current_ship_count}艘)，重试确认 ({non_standard_retry_count}/3)")
                    if attempt < max_retry - 1:
                        logger.info("[大世界-侵蚀1练级] 等待1秒后重试...")
                        self.device.click_record_clear()
                        import time
                        time.sleep(1)
                    else:
                        logger.info(f"[大世界-侵蚀1练级] 已达到最大重试次数，使用当前检测结果({current_ship_count}艘)")
                        return {'ships': ship_data_list, 'error': None}
                else:
                    logger.info("[大世界-侵蚀1练级] 舰船数据验证通过")
                    return {'ships': ship_data_list, 'error': None}
            else:
                logger.warning(f"[大世界-侵蚀1练级] 舰船数据验证失败: {validation_result['reason']}")
                last_error = validation_result['reason']
                if attempt < max_retry - 1:
                    logger.info("[大世界-侵蚀1练级] 等待1秒后重试...")
                    self.device.click_record_clear()
                    import time
                    time.sleep(1)
                else:
                    logger.error("[大世界-侵蚀1练级] 已达到最大重试次数，舰船数据收集失败")
                    return {'ships': None, 'error': f"验证失败: {last_error}"}

        return {'ships': None, 'error': "未知错误"}

    def _validate_ship_data(self, ship_data_list):
        """验证收集到的舰船数据有效性。

        Args:
            ship_data_list (list[dict]): 待校验的舰船数据列表。

        Returns:
            dict: 校验结果字典：
                - 'valid' (bool): 数据是否有效。
                - 'reason' (str): 验证失败或重试的原因说明。
                - 'need_retry' (bool, optional): 是否建议重试确认。
        """
        if not ship_data_list:
            return {'valid': False, 'reason': '舰船数据为空'}
        
        ship_count = len(ship_data_list)
        if ship_count < 1 or ship_count > 6:
            return {
                'valid': False, 
                'reason': f'舰船数量异常: {ship_count}，应为1-6艘'
            }
        
        positions = [ship['position'] for ship in ship_data_list]
        if len(positions) != len(set(positions)):
            return {
                'valid': False, 
                'reason': f'存在重复的舰船位置: {positions}'
            }
        
        for ship in ship_data_list:
            if ship['level'] < 1 or ship['level'] > 125:
                return {
                    'valid': False, 
                    'reason': f"舰船等级异常: {ship['level']}"
                }
        
        if ship_count != 6:
            return {
                'valid': True, 
                'reason': f'舰船数量为{ship_count}，非标准6艘',
                'need_retry': True
            }
        
        return {'valid': True, 'reason': ''}

    def _check_custom_positions_full_exp(self, ship_data_list, target_level, custom_positions):
        """检查自定义舰位是否均已满经验，若满经验则触发自动配队或延迟任务。

        Args:
            ship_data_list (list[dict]): 舰船数据列表。
            target_level (int): 目标等级。
            custom_positions (list[int]): 自定义舰位列表，如 [4, 5]。
        """
        target_exp = LIST_SHIP_EXP[target_level - 1]
        
        detected_positions = [ship['position'] for ship in ship_data_list]
        positions_full = []
        positions_not_full = []
        positions_not_exist = []
        
        for position in custom_positions:
            if position not in detected_positions:
                logger.warning(f"[大世界-侵蚀1练级] 舰位 {position} 不存在于当前舰队中，已检测到的舰位: {detected_positions}")
                positions_not_exist.append(str(position))
                continue
            
            for ship in ship_data_list:
                if ship['position'] == position:
                    if ship['total_exp'] >= target_exp:
                        positions_full.append(str(position))
                        logger.info(f"[大世界-侵蚀1练级] 舰位 {position} 已满经验")
                    else:
                        positions_not_full.append(str(position))
                        logger.info(f"[大世界-侵蚀1练级] 舰位 {position} 未满经验")
                    break
        
        if positions_not_exist:
            logger.warning(f"[大世界-侵蚀1练级] 以下舰位不存在: {', '.join(positions_not_exist)}")
        
        if positions_not_full:
            logger.info(
                f"自定义舰位未满经验: {', '.join(positions_not_full)}"
            )
        elif positions_not_exist:
            logger.warning("[大世界-侵蚀1练级] 存在未检测到的自定义舰位，本次不判定为满经验")
        else:
            logger.info(
                f"所有自定义舰位均已满经验: {', '.join(positions_full)}"
            )
            self.notify_push(
                title="自定义舰位练级检查通过",
                content=f"<{self.config.config_name}> 自定义舰位 {', '.join(positions_full)} 已达到等级限制 {target_level}。",
            )
            
            if self.config.OpsiFleetAutoChange_Enable:
                logger.info("[大世界-侵蚀1练级] 检测到自动配队已启用，开始执行自动配队")
                try:
                    from module.os.tasks.fleet_auto_change import OpsiFleetAutoChange
                    auto_change = OpsiFleetAutoChange(config=self.config, device=self.device)
                    auto_change.run()
                    logger.info("[大世界-侵蚀1练级] 自动配队执行完成")
                except Exception as e:
                    logger.error(f"[大世界-侵蚀1练级] 自动配队执行失败: {e}")
            
            if self.config.OpsiCheckLeveling_DelayAfterFull:
                logger.info("[大世界-侵蚀1练级] 自定义舰位满经验后延迟任务")
                self.delay_opsi_active_task(server_update=True, task='OpsiHazard1Leveling')
                self.config.task_stop()

    def _sea_miles_record_due(self):
        """关闭时跳过，按上次成功检测时间判断是否已满指定天数。"""
        interval = self.config.OpsiHazard1Leveling_RecordSeaMiles
        if interval < 0:
            return False
        if interval == 0:
            return True
        last_record = self.config.OpsiHazard1Leveling_SeaMilesLastRecord
        return last_record is None or (current_time() - last_record).days >= interval

    def _record_ap_and_coins(self, sea_miles=None):
        """记录货币及独立海里数；行动力实测由完整面板读取入口记录。

        Args:
            sea_miles (int | None): 海里数，由 `detect_and_record_sea_miles` 识别传入。
        """
        try:
            if sea_miles is not None:
                from module.statistics.opsi_runtime import record_ap_snapshot
                record_ap_snapshot(
                    config=self.config,
                    ap_current=None,
                    source='sea_miles',
                    distance=sea_miles,
                )

            logger.info("[大世界-侵蚀1练级] 读取当前货币")
            yellow_coins = self.get_routine_yellow_coins()
            from module.statistics.cl1_database import db as cl1_db
            instance_name = getattr(self.config, 'config_name', 'default')
            # 读取历史紫币只为图表连续，由后台在同一统计事务内完成。
            cl1_db.async_add_coins_snapshot(
                instance_name, yellow_coins, source='hazard1', carry_purple=True,
            )
        except Exception as e:
            logger.error(f"[大世界-侵蚀1练级] 体力/货币记录异常: {e}")

    def detect_and_record_sea_miles(self):
        """进入情报页面检测并记录当前大世界航行海里数。

        Returns:
            int | None: 识别出的海里数数值，识别失败时返回 None。
        """
        logger.info("[大世界-侵蚀1练级] 开始海里数检测")
        
        try:
            logger.info("[大世界-侵蚀1练级] 确保在大世界地图上")
            if not self.is_in_map():
                logger.info("[大世界-侵蚀1练级] 当前不在大世界地图，返回大世界地图")
                self.ui_back(check_button=self.is_in_map)
            
            logger.info("[大世界-侵蚀1练级] 进入情报页面")
            skip_first_screenshot = True
            confirm_timer = Timer(3, count=6).start()
            while 1:
                if skip_first_screenshot:
                    skip_first_screenshot = False
                else:
                    self.device.screenshot()
                
                if self.appear(MISSION_CHECK, offset=(20, 20)):
                    break
                
                if confirm_timer.reached():
                    logger.warning("[大世界-侵蚀1练级] 进入情报页面超时")
                    return None
                
                if self.appear_then_click(MISSION_ENTER, offset=(200, 5), interval=3):
                    continue
            
            logger.info("[大世界-侵蚀1练级] 识别海里数")
            self.device.screenshot()
            sea_miles = OCR_SEA_MILES_DIGIT.ocr(self.device.image)
            
            if sea_miles <= 0:
                logger.warning(f"[大世界-侵蚀1练级] 海里数识别异常: {sea_miles}")
                return None
            
            logger.info(f"[大世界-侵蚀1练级] 海里数识别成功: {sea_miles}")

            logger.info("[大世界-侵蚀1练级] 退出情报页面")
            self.ui_click(
                MISSION_QUIT,
                check_button=self.is_in_map,
                offset=(20, 20),
                skip_first_screenshot=True
            )

            return sea_miles
            
        except Exception as e:
            logger.error(f"[大世界-侵蚀1练级] 海里数检测失败: {e}")
            try:
                if self.appear(MISSION_CHECK, offset=(20, 20)):
                    self.ui_click(
                        MISSION_QUIT, 
                        check_button=self.is_in_map,
                        offset=(20, 20),
                        skip_first_screenshot=True
                    )
            except Exception:
                pass
            return None
