"""战斗系统核心处理器。

整合所有战斗相关的功能模块，提供完整的战斗流程管理。

继承自多个战斗子模块：
- Level: 等级检测
- HPBalancer: 血量平衡管理
- Retirement: 退役处理（船坞满时自动退役）
- SubmarineCall: 潜艇呼叫
- CombatAuto: 自动战斗模式
- CombatManual: 手动战斗模式
- AutoSearchHandler: 自动搜索处理

战斗流程：
1. combat_appear() 检测战斗画面
2. handle_combat_automation() 设置自动/手动模式
3. handle_combat_low_emotion() 处理低情绪警告
4. handle_retirement() 处理退役提示
5. 等待战斗结束（combat_status）
6. 处理战斗结果（经验、掉落等）
"""

import numpy as np

from module.base.timer import Timer
from module.base.decorator import cached_property
from module.base.utils import color_similar, get_color, lower_template_match_similarity
from module.combat.assets import *
from module.combat.combat_auto import CombatAuto
from module.combat.combat_manual import CombatManual, SCUTTLE_JOYSTICK_OFFSET, SCUTTLE_MANUAL_MODES
from module.combat.hp_balancer import HPBalancer
from module.combat.level import Level
from module.combat.result import CombatResult
from module.combat.submarine import SubmarineCall
from module.combat_ui.assets import *
from module.equipment.equipment_config import EquipmentConfigHandler
from module.handler.auto_search import AutoSearchHandler
from module.logger import logger
from module.map.assets import MAP_OFFENSIVE
from module.retire.retirement import Retirement
from module.statistics.azurstats import DropImage
from module.template.assets import TEMPLATE_COMBAT_LOADING
from module.ui.assets import BACK_ARROW, EXERCISE_CHECK, MUNITIONS_CHECK


class Combat(Level, HPBalancer, Retirement, EquipmentConfigHandler, SubmarineCall, CombatAuto, CombatManual, AutoSearchHandler):
    """战斗系统核心处理器。

    整合等级检测、血量平衡、退役、潜艇、自动/手动战斗和自动搜索等功能，
    提供从战斗开始到结束的完整流程管理。

    通过多重继承组合各子模块的能力，子模块各自处理战斗的特定方面。

    Attributes:
        _automation_set_timer (Timer): 自动化模式设置的防抖计时器。
        battle_status_click_interval (int): 战斗状态点击间隔。
        battle_result_retry_interval (float): 评价页的默认间隔及经验页的重试间隔。
    """
    _automation_set_timer = Timer(1)
    battle_status_click_interval = 2
    battle_result_retry_interval = 2
    combat_shipwreck_emotion = True
    combat_weapon_release_disabled_modes: tuple[str, ...] = ()

    @cached_property
    def combat_result(self):
        """单场上下文按实例创建，直接调用结算处理器时默认不管理心情。"""
        return CombatResult()

    def combat_result_reset(self, emotion_reduce=False, fleet_index=1):
        """在战斗入口重置结果；基础心情仍在确认进入战斗后扣减。"""
        self.combat_result = CombatResult(fleet_index=fleet_index, emotion_reduce=emotion_reduce)

    def combat_result_record(self, rank=None, defeated=False, fleet_unavailable=False):
        """记录正向识别结果，同一场非 S 或战败最多额外扣减一次。"""
        result = self.combat_result
        if rank is not None:
            result.rank = rank
        if fleet_unavailable and not result.fleet_unavailable:
            logger.info('[战斗-结算] 战败舰队已无法成型，等待游戏自动换队')
        result.fleet_unavailable |= fleet_unavailable
        defeated |= fleet_unavailable
        first_defeat = defeated and not result.defeated
        result.defeated |= defeated
        if result.emotion_reduce and self.combat_shipwreck_emotion \
                and result.needs_shipwreck_penalty and not result.shipwreck_reduced:
            self.emotion.reduce(result.fleet_index, shipwreck=True)
            result.shipwreck_reduced = True
        if first_defeat:
            logger.warning('[战斗-结算] 已确认战败结算')
            self.combat_defeat_recovery()

    def combat_defeat_recovery(self):
        """任务按自身流程恢复；普通战斗只记录结果并推进结算。"""

    def handle_combat_defeat(self, drop=None):
        """识别 C/D 共用的 DEFEAT 画面，先记录战败再点击关闭。

        Pages:
            in: OPTS_INFO_D
            out: 后续结算画面或地图
        """
        if not self.appear(OPTS_INFO_D, offset=(30, 30)):
            return False
        self.combat_result_record(defeated=True)
        if self.appear(OPTS_INFO_D, offset=(30, 30), interval=2):
            if drop:
                drop.handle_add(self)
            self.device.click(OPTS_INFO_D)
            return True
        return False

    def combat_result_observe(self):
        """只观察当前结果，不点击；C/D 字母的过渡帧不作为战败证据。"""
        if self.appear(OPTS_INFO_D, offset=(30, 30)):
            self.combat_result_record(defeated=True)
            return True
        for rank, battle, exp in (
                ('S', BATTLE_STATUS_S, EXP_INFO_S),
                ('A', BATTLE_STATUS_A, EXP_INFO_A),
                ('B', BATTLE_STATUS_B, EXP_INFO_B)):
            if self.appear(battle) or self.appear(exp):
                self.combat_result_record(rank=rank)
                return True
        # 这里只把 C/D 字母当作进入结算的信号，后续 DEFEAT 才确认失败。
        return any(self.appear(button) for button in (
            BATTLE_STATUS_C, BATTLE_STATUS_D, EXP_INFO_C, EXP_INFO_D))

    def combat_appear(self):
        """检测是否进入战斗画面。

        Returns:
            bool: 是否已进入战斗准备或战斗加载状态。
        """
        if self.config.Campaign_UseFleetLock and not self.is_in_map():
            if self.is_combat_loading():
                return True

        if self.appear(BATTLE_PREPARATION, offset=(30, 20)):
            return True
        if self.appear(BATTLE_PREPARATION_WITH_OVERLAY, threshold=30) and self.handle_combat_automation_confirm():
            return True

        return False

    def map_offensive(self, skip_first_screenshot=True):
        """在地图中点击出击并等待进入战斗画面。

        Args:
            skip_first_screenshot (bool, optional): 是否跳过首次截图。默认为 True。

        Pages:
            in: in_map, MAP_OFFENSIVE
            out: combat_appear
        """
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            if self.appear_then_click(MAP_OFFENSIVE, interval=1):
                continue
            if self.handle_combat_low_emotion():
                self.interval_reset(MAP_OFFENSIVE)
                continue
            if self.handle_retirement():
                continue

            # 检测到战斗画面，退出循环
            if self.combat_appear():
                break

    def is_combat_loading(self):
        """检测是否处于战斗加载画面。

        通过底部加载条模板匹配判断，CN/EN/TW 资源相同，JP 角色较小。

        Returns:
            bool: 是否处于战斗加载状态。
        """
        image = self.image_crop((0, 620, 1280, 690), copy=False)
        # CN/EN/TW 加载条资源相同，JP 角色尺寸较小
        similarity, button = TEMPLATE_COMBAT_LOADING.match_luma_result(image)
        if similarity > lower_template_match_similarity(0.85):
            loading = (button.area[0] + 38 - LOADING_BAR.area[0]) / (LOADING_BAR.area[2] - LOADING_BAR.area[0])
            logger.attr('加载进度', f'{int(loading * 100)}%')
            return True
        if self.is_combat_executing():
            logger.warning('[战斗-加载] 检测到战斗状态但未检测到加载条')
            return True
        return False

    def is_combat_executing(self):
        """检测战斗是否正在执行中（暂停按钮可见）。

        遍历所有服务器的暂停按钮皮肤，返回匹配到的按钮。

        Returns:
            Button | bool: 匹配到的暂停按钮对象；未匹配则返回 False。
        """
        self.device.stuck_record_add(PAUSE)
        if self.config.SERVER in ['cn', 'en']:
            if PAUSE.match_luma(self.device.image, offset=(10, 10)):
                return PAUSE
        else:
            color = get_color(self.device.image, PAUSE.area)
            if color_similar(color, PAUSE.color) or color_similar(color, (238, 244, 248)):
                if np.max(self.image_crop(PAUSE_DOUBLE_CHECK, copy=False)) < 153:
                    return PAUSE
        if PAUSE_New.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_New
        if PAUSE_Iridescent_Fantasy.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_Iridescent_Fantasy
        if PAUSE_Christmas.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_Christmas
        if self.config.SERVER == 'cn' and PAUSE_WinterSale.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_WinterSale
        # PAUSE_New、PAUSE_Cyber、PAUSE_Neon 外观相似，通过颜色区分
        if PAUSE_Neon.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Neon
        if PAUSE_Cyber.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Cyber
        if PAUSE_HolyLight.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_HolyLight
        # PAUSE_Pharaoh 有随机动画，资源应避开中间区域并使用 match_luma
        if PAUSE_Pharaoh.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_Pharaoh
        # PAUSE_Star 可能被误判为 PAUSE_Nurse，需优先检测
        if PAUSE_Star.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_Star
        if PAUSE_Nurse.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_Nurse
        # PAUSE_Devil 为红色主题
        if PAUSE_Devil.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Devil
        # PAUSE_Seaside 为浅蓝色主题
        if PAUSE_Seaside.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Seaside
        if PAUSE_Ninja.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Ninja
        if PAUSE_ShadowPuppetry.match_luma(self.device.image, offset=(10, 10)):
            return PAUSE_ShadowPuppetry
        if PAUSE_MaidCafe.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_MaidCafe
        if PAUSE_Ancient.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Ancient
        if PAUSE_SpringInn.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_SpringInn
        if PAUSE_ElvenVine.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_ElvenVine
        if PAUSE_GildedReverie.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_GildedReverie
        if PAUSE_AzureCore.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_AzureCore
        if PAUSE_OldeRoyal.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_OldeRoyal
        if PAUSE_YoRHa.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_YoRHa
        if PAUSE_Ritual.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Ritual
        if PAUSE_Bullet.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Bullet
        if PAUSE_Angel.match_template_color(self.device.image, offset=(10, 10)):
            return PAUSE_Angel
        return False

    def handle_combat_quit(self, offset=(20, 20), interval=3):
        """处理战斗退出按钮（暂停菜单中的退出）。

        遍历所有服务器的退出按钮皮肤，点击匹配到的按钮。

        Args:
            offset (tuple[int, int], optional): 按钮匹配偏移量。默认为 (20, 20)。
            interval (int | float, optional): 点击间隔秒数。默认为 3。

        Returns:
            bool: 是否点击了退出按钮。
        """
        timer = self.get_interval_timer(QUIT, interval=interval)
        if not timer.reached():
            return False
        if QUIT.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT)
            timer.reset()
            return True
        if QUIT_New.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_New)
            timer.reset()
            return True
        if QUIT_Iridescent_Fantasy.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Iridescent_Fantasy)
            timer.reset()
            return True
        # PAUSE_Neon 战斗界面使用 QUIT_New
        # PAUSE_Cyber 战斗界面使用 QUIT_New
        # [TW] QUIT_New 为粗体，PAUSE_Cyber 为常规字重
        if QUIT_Cyber.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Cyber)
            timer.reset()
            return True
        if QUIT_Christmas.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Christmas)
            timer.reset()
            return True
        # PAUSE_HolyLight 战斗界面使用 QUIT_New
        if QUIT_Pharaoh.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Pharaoh)
            timer.reset()
            return True
        if QUIT_Nurse.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Nurse)
            timer.reset()
            return True
        # PAUSE_Devil 战斗界面使用 QUIT_New
        if QUIT_Seaside.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Seaside)
            timer.reset()
            return True
        if QUIT_Ninja.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Ninja)
            timer.reset()
            return True
        if QUIT_MaidCafe.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_MaidCafe)
            timer.reset()
            return True
        if QUIT_SpringInn.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_SpringInn)
            timer.reset()
            return True
        if QUIT_GildedReverie.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_GildedReverie)
            timer.reset()
            return True
        if QUIT_YoRHa.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_YoRHa)
            timer.reset()
            return True
        if QUIT_Ghost.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Ghost)
            timer.reset()
            return True
        if QUIT_Angel.match_luma(self.device.image, offset=offset):
            self.device.click(QUIT_Angel)
            timer.reset()
            return True
        return False

    def handle_combat_quit_reconfirm(self, interval=2):
        """处理战斗退出的二次确认弹窗。

        QUIT_RECONFIRM 点击间隔应短于 QUIT，以便在 QUIT 冷却期间多次重试。

        Args:
            interval (int | float, optional): 点击间隔秒数。默认为 2。

        Returns:
            bool: 是否点击了二次确认按钮。
        """
        # QUIT_RECONFIRM 间隔应短于 QUIT，以便在 QUIT 间隔内多次重试
        if self.appear_then_click(QUIT_RECONFIRM, offset=(20, 20), interval=interval):
            # 重置 QUIT 计时器，避免重复点击 QUIT 取消 QUIT_RECONFIRM
            self.interval_reset(QUIT)
            return True
        return False

    def ensure_combat_oil_loaded(self):
        """等待战斗石油数值加载稳定。"""
        self.wait_until_stable(COMBAT_OIL_LOADING)

    def handle_combat_automation_confirm(self):
        """处理战斗自动化确认弹窗。

        Returns:
            bool: 是否点击了确认按钮。
        """
        if self.appear(AUTOMATION_CONFIRM_CHECK, threshold=30, interval=1):
            self.appear_then_click(AUTOMATION_CONFIRM, offset=(20, 20))
            return True

        return False

    def combat_preparation(self, balance_hp=False, emotion_reduce=False, auto='combat_auto', fleet_index=1):
        """战斗准备阶段：设置自动化模式、处理退役和情绪、等待进入战斗。

        Args:
            balance_hp (bool, optional): 是否在战前进行血量平衡。默认为 False。
            emotion_reduce (bool, optional): 是否在战前等待情绪恢复并在进入战斗后扣减情绪。默认为 False。
            auto (str, optional): 自动战斗模式，如 'combat_auto' 或其他模式。默认为 'combat_auto'。
            fleet_index (int, optional): 舰队索引（1 或 2）。默认为 1。

        Pages:
            in: BATTLE_PREPARATION
            out: is_combat_executing（暂停按钮可见）
        """
        logger.info('[战斗-准备] 战斗准备')
        self.device.stuck_record_clear()
        self.device.click_record_clear()
        skip_first_screenshot = True
        interval_set = False

        if emotion_reduce:
            self.emotion.wait(fleet_index=fleet_index)
        if balance_hp:
            self.hp_balance()

        for _ in self.loop():

            if self.appear(BATTLE_PREPARATION, offset=(20, 20)):
                if self.handle_combat_automation_set(auto=auto == 'combat_auto'):
                    continue
            if self.handle_retirement():
                continue
            if self.handle_combat_low_emotion():
                continue
            if balance_hp and self.handle_emergency_repair_use():
                continue
            if self.combat_preparation_auto_ready(auto) and self.handle_battle_preparation():
                continue
            if self.handle_combat_automation_confirm():
                continue
            if self.handle_story_skip():
                continue
            # 提前降低截图频率
            if not interval_set:
                if self.is_combat_loading():
                    self.device.screenshot_interval_set('combat')
                    interval_set = True

            # 检测到战斗执行中，退出准备阶段
            pause = self.is_combat_executing()
            if pause:
                logger.attr('战斗UI', pause)
                if emotion_reduce:
                    self.emotion.reduce(fleet_index)
                # 如果未检测到加载画面，兜底降低截图频率
                if not interval_set:
                    self.device.screenshot_interval_set('combat')
                break

    def handle_battle_preparation(self):
        """处理首次换装或点击战斗准备按钮。

        Returns:
            bool: 是否执行了换装或点击操作，需要获取新截图。
        """
        if self.appear(BATTLE_PREPARATION, offset=(20, 20), interval=2):
            if self.equipment_config_enabled and not self.equipment_handle_before_flag:
                self.equipment_handle_before()
                return True

            self.device.click(BATTLE_PREPARATION)
            return True

        return False

    def combat_preparation_auto_ready(self, auto):
        """沉船非自律模式在准备页明确识别到 OFF 后才出击。"""
        if auto != 'combat_auto' and not self.combat_switch_to_manual_allowed:
            return self.appear(AUTOMATION_OFF) and not self.appear(AUTOMATION_ON)
        return True

    def handle_combat_automation_set(self, auto):
        """设置战斗自动化开关状态。

        检测当前自动化状态（开/关），若与目标状态不一致则点击切换。

        Args:
            auto (bool): 是否启用自动战斗。

        Returns:
            bool: 是否进行了切换操作。
        """
        if not auto and not self.combat_switch_to_manual_allowed:
            if not self.appear(AUTOMATION_OFF) and self.appear(AUTOMATION_ON, interval=2):
                logger.info('[战斗-自动化] 战前检测到自律开启，关闭自律')
                self.device.click(AUTOMATION_SWITCH)
                return True
            return False
        if not self._automation_set_timer.reached():
            return False

        if self.appear(AUTOMATION_ON):
            logger.info('[战斗-自动化] 自动战斗开启')
            if not auto:
                self.device.click(AUTOMATION_SWITCH)
                self.device.sleep(1)
                self._automation_set_timer.reset()
                return True

        if self.appear(AUTOMATION_OFF):
            logger.info('[战斗-自动化] 自动战斗关闭')
            if auto:
                self.device.click(AUTOMATION_SWITCH)
                self.device.sleep(1)
                self._automation_set_timer.reset()
                return True

        if self.handle_combat_automation_confirm():
            self._automation_set_timer.reset()
            return True

        return False

    def handle_emergency_repair_use(self):
        """处理战前使用紧急维修道具。

        检测舰队血量是否低于阈值，若满足条件且道具有效则使用紧急维修。

        Returns:
            bool: 是否使用了紧急维修道具。
        """
        if not self.config.HpControl_UseEmergencyRepair:
            return False

        if self.appear_then_click(EMERGENCY_REPAIR_CONFIRM, offset=True, interval=3):
            return True
        if self.appear(BATTLE_PREPARATION, offset=(20, 20)) and self.appear(EMERGENCY_REPAIR_AVAILABLE):
            # 进入战斗准备页面（或紧急维修后），紧急维修图标默认激活，即使没有可用道具。
            # 短暂动画后才会正常显示实际状态。
            # 使用舰队战力数值作为稳定检测器，先等待非零，再等待数值稳定。
            self.wait_until_disappear(MAIN_FLEET_POWER_ZERO, offset=(20, 20))
            stable_checker = Button(
                area=MAIN_FLEET_POWER_ZERO.area, color=(), button=MAIN_FLEET_POWER_ZERO.button, name='STABLE_CHECKER')
            self.wait_until_stable(stable_checker)
            if not self.appear(EMERGENCY_REPAIR_AVAILABLE):
                return False

            logger.info('[战斗-维修] 紧急维修可用')
            if not len(self.hp):
                return False
            if max(self.hp[:3]) <= 0.001 or max(self.hp[3:]) <= 0.001:
                logger.warning(f'[战斗-维修] 使用紧急维修时血量无效: {self.hp}')
                return False

            hp = np.array(self.hp)
            hp = hp[hp > 0.001]
            if (len(hp) and np.min(hp) < self.config.HpControl_RepairUseSingleThreshold) \
                    or max(self.hp[:3]) < self.config.HpControl_RepairUseMultiThreshold \
                    or max(self.hp[3:]) < self.config.HpControl_RepairUseMultiThreshold:
                logger.info('[战斗-维修] 使用紧急维修')
                self.device.click(EMERGENCY_REPAIR_AVAILABLE)
                self.interval_clear(EMERGENCY_REPAIR_CONFIRM)
                return True

        return False

    def handle_combat_controls(self, auto):
        """处理战斗操控；沉船两种手操模式只确认自律关闭。"""
        if auto in SCUTTLE_MANUAL_MODES:
            if self.auto_mode_checked or not self.is_combat_executing():
                return False
            if self.combat_joystick_button(offset=SCUTTLE_JOYSTICK_OFFSET) is not None:
                # 摇杆拖住时会偏离识别区，确认关闭后本场不再切换。
                self.auto_mode_checked = True
                logger.info('[战斗-自动] 已识别到手操摇杆')
                return False
            if not self.combat_switch_to_manual_allowed:
                return False
            return self.handle_combat_auto(auto)
        if self.handle_combat_auto(auto) or self.handle_combat_manual(auto):
            return True
        if (auto != 'combat_auto' and auto not in self.combat_weapon_release_disabled_modes
                and self.auto_mode_checked and self.is_combat_executing()):
            return self.handle_combat_weapon_release()
        return False

    def combat_execute(self, auto='combat_auto', submarine='do_not_use', drop=None):
        """战斗执行阶段：处理自动/手动战斗、潜艇呼叫、弹窗，等待战斗结算。

        Args:
            auto (str, optional): 战斗模式，可选 'combat_auto'、'combat_manual'、
                'stand_still_in_the_middle'、'hide_in_bottom_left'。默认为 'combat_auto'。
            submarine (str, optional): 潜艇模式，可选 'do_not_use'、'hunt_only'、'every_combat'。默认为 'do_not_use'。
            drop (DropImage, optional): 掉落记录对象，用于统计。默认为 None。

        Pages:
            in: is_combat_executing（暂停按钮可见）
            out: BATTLE_STATUS / GET_ITEMS（战斗结算画面）
        """
        logger.info('[战斗-执行] 战斗执行')
        self.submarine_call_reset()
        self.combat_auto_reset()
        self.combat_manual_reset()
        self.device.stuck_record_clear()
        self.device.click_record_clear()
        confirm_timer = Timer(10)
        confirm_timer.start()

        with self.combat_joystick_drag(auto) as drag:
            for _ in self.loop():

                if not confirm_timer.reached():
                    if self.handle_combat_automation_confirm():
                        continue

                if self.handle_combat_defeat(drop=drop):
                    break

                if self.handle_story_skip():
                    continue
                if self.handle_combat_controls(auto):
                    continue
                if self.handle_submarine_call(submarine):
                    continue
                # 处理各种弹窗
                if self.handle_popup_confirm('COMBAT_EXECUTE'):
                    continue
                if self.handle_urgent_commission():
                    continue
                if self.handle_guild_popup_cancel():
                    continue
                if self.handle_vote_popup():
                    continue
                if self.handle_mission_popup_ack():
                    continue

                # 战斗结算，退出循环
                if self.handle_battle_status(drop=drop) or self.handle_get_items(drop=drop):
                    break
                if drag is not None:
                    if self.is_combat_executing():
                        self.handle_combat_drag_right(drag)
                    else:
                        drag.up()

    def handle_battle_status(self, drop=None):
        """处理战斗结算画面（S/A/B/C/D 评价）。

        检测战斗是否仍在执行，然后按优先级匹配各评价等级的结算画面。

        Args:
            drop (DropImage, optional): 掉落记录对象，用于截图统计。默认为 None。

        Returns:
            bool: 是否点击了结算画面。
        """
        if self.is_combat_executing():
            return False
        if self.handle_combat_defeat(drop=drop):
            return True
        # 掉落记录传入专用间隔时，评价页先给截图留出时间。
        interval = self.battle_status_click_interval
        if interval == Combat.battle_status_click_interval:
            interval = self.battle_result_retry_interval
        for rank, button in (
                ('S', BATTLE_STATUS_S), ('A', BATTLE_STATUS_A), ('B', BATTLE_STATUS_B),
                ('C', BATTLE_STATUS_C), ('D', BATTLE_STATUS_D)):
            if not self.appear(button):
                continue
            # 字母 C/D 的灰色区域会误匹配转场，失败只由 DEFEAT 正向确认。
            if rank in ('S', 'A', 'B'):
                self.combat_result_record(rank=rank)
            if self.appear(button, interval=interval):
                if rank != 'S':
                    logger.warning(f'[战斗-结算] 战斗评价 {rank}')
                if drop:
                    drop.handle_add(self)
                self.device.click(button)
                return True
            return False
        return False

    def handle_get_items(self, drop=None):
        """处理战斗掉落物品画面。

        检测 GET_ITEMS_1/2/3 三种掉落画面并点击。

        Args:
            drop (DropImage, optional): 掉落记录对象，用于截图统计。默认为 None。

        Returns:
            bool: 是否点击了掉落画面。
        """
        if self.appear(GET_ITEMS_1, offset=5, interval=self.battle_status_click_interval):
            if drop:
                drop.handle_add(self)
            self.device.click(GET_ITEMS_1)
            self.interval_reset(BATTLE_STATUS_S)
            self.interval_reset(BATTLE_STATUS_A)
            self.interval_reset(BATTLE_STATUS_B)
            return True
        if self.appear(GET_ITEMS_2, offset=5, interval=self.battle_status_click_interval):
            if drop:
                drop.handle_add(self)
            self.device.click(GET_ITEMS_1)
            self.interval_reset(BATTLE_STATUS_S)
            self.interval_reset(BATTLE_STATUS_A)
            self.interval_reset(BATTLE_STATUS_B)
            return True
        if self.appear(GET_ITEMS_3, offset=5, interval=self.battle_status_click_interval):
            if drop:
                drop.handle_add(self)
            self.device.click(GET_ITEMS_1)
            self.interval_reset(BATTLE_STATUS_S)
            self.interval_reset(BATTLE_STATUS_A)
            self.interval_reset(BATTLE_STATUS_B)
            return True

        return False

    def handle_exp_info(self):
        """处理经验结算画面（S/A/B/C/D 评价）。

        Returns:
            bool: 是否识别到经验结算画面，包括等待点击间隔时。
        """
        if self.is_combat_executing():
            return False
        if self.handle_combat_defeat():
            return True
        for rank, button in (
                ('S', EXP_INFO_S), ('A', EXP_INFO_A), ('B', EXP_INFO_B),
                ('C', EXP_INFO_C), ('D', EXP_INFO_D)):
            if not self.appear(button):
                continue
            if rank in ('S', 'A', 'B'):
                self.combat_result_record(rank=rank)
            self.appear_then_click(button, interval=self.battle_result_retry_interval)
            return True
        return False

    def handle_get_ship(self, drop=None):
        """处理获得新舰船画面。

        检测 GET_SHIP 按钮并点击，若出现 NEW_SHIP 标记则记录新船获取。

        Args:
            drop (DropImage, optional): 掉落记录对象，用于截图统计。默认为 None。

        Returns:
            bool: 是否点击了获得舰船画面。
        """
        if self.appear_then_click(GET_SHIP, offset=(20, 20), interval=1):
            if self.appear(NEW_SHIP):
                logger.info('[战斗-舰船] 获得新舰船')
                if drop:
                    drop.handle_add(self)
                self.config.GET_SHIP_TRIGGERED = True
            return True

        return False

    def handle_combat_mis_click(self):
        """处理战斗中的误点击（误入军需页面或演习页面）。

        Pages:
            in: MUNITIONS_CHECK 或 EXERCISE_CHECK
            out: 返回上一页面

        Returns:
            bool: 是否处理了误点击。
        """
        if self.appear(MUNITIONS_CHECK, offset=(20, 20), interval=5):
            logger.info(f'[战斗-误点击] 误入军需页面 {MUNITIONS_CHECK} -> {BACK_ARROW}')
            self.device.click(BACK_ARROW)
            return True
        if self.appear(EXERCISE_CHECK, offset=(20, 20), interval=5):
            logger.info(f'[战斗-误点击] 误入演习页面 {EXERCISE_CHECK} -> {BACK_ARROW}')
            self.device.click(BACK_ARROW)
            return True

        return False

    def combat_status(self, drop=None, expected_end=None):
        """战斗结算阶段：处理战斗评价、经验结算、掉落物品、新船获取等，直到回到预期页面。

        Args:
            drop (DropImage, optional): 掉落记录对象，用于截图统计。默认为 None。
            expected_end (str | callable, optional): 预期结束状态，可选 'with_searching'、
                'no_searching'、'in_stage'、'in_ui'，也可传入回调函数。默认为 None。

        Pages:
            in: BATTLE_STATUS / GET_ITEMS（战斗结算画面）
            out: 根据 expected_end 返回不同页面（地图、关卡选择等）
        """
        logger.info('[战斗-结算] 战斗结算')
        logger.attr('预期结束状态', expected_end.__name__ if callable(expected_end) else expected_end)
        self.device.screenshot_interval_set()
        self.device.stuck_record_clear()
        self.device.click_record_clear()
        battle_status = False
        exp_info = False  # 用于处理游戏白屏 bug
        for _ in self.loop():

            if self.handle_combat_defeat(drop=drop):
                continue

            # 检测预期结束状态
            if isinstance(expected_end, str):
                if expected_end == 'in_stage' and self.handle_in_stage():
                    break
                if expected_end == 'with_searching' and self.handle_in_map_with_enemy_searching(drop=drop):
                    break
                if expected_end == 'no_searching' and self.handle_in_map_no_enemy_searching(drop=drop):
                    break
                if expected_end == 'in_ui' and self.appear(BACK_ARROW, offset=(30, 30)):
                    break
            if callable(expected_end):
                if expected_end():
                    break

            if self.handle_story_skip(drop=drop):
                continue
            # 处理战斗结算画面
            if self.handle_get_ship(drop=drop):
                continue
            if self.handle_get_items(drop=drop):
                continue
            if self.handle_popup_confirm('COMBAT_STATUS'):
                if battle_status and not exp_info:
                    logger.info('[战斗-舰船] 锁定新舰船')
                    self.config.GET_SHIP_TRIGGERED = True
                continue
            if not battle_status:
                if not exp_info and self.handle_battle_status(drop=drop):
                    battle_status = True
                    continue
                if self.handle_exp_info():
                    exp_info = True
                    continue
            else:
                # 战斗评价已点击后，优先检测经验结算画面
                if self.handle_exp_info():
                    exp_info = True
                    continue
                if not exp_info and self.handle_battle_status(drop=drop):
                    battle_status = True
                    continue
            # 处理各种弹窗
            if self.handle_popup_confirm('COMBAT_STATUS'):
                continue
            if self.handle_urgent_commission(drop=drop):
                continue
            if self.handle_guild_popup_cancel():
                continue
            if self.handle_vote_popup():
                continue
            if self.handle_mission_popup_ack():
                continue
            # 战斗中的额外处理器
            if self.handle_auto_search_exit(drop=drop):
                continue
            if self.handle_combat_mis_click():
                continue

            # 检测到关卡选择画面，退出循环
            if self.handle_in_stage():
                break
            if expected_end is None:
                if self.handle_in_map_with_enemy_searching(drop=drop):
                    break

    def combat(self, balance_hp=None, emotion_reduce=None, auto_mode=None, submarine_mode=None,
               save_get_items=None, expected_end=None, fleet_index=1, allow_preparation_cancel=False):
        """执行一次完整战斗流程：准备 -> 执行 -> 结算。

        参数为 None 时使用用户配置文件中的默认值。

        Args:
            balance_hp (bool, optional): 是否进行血量平衡，None 时读取配置。默认为 None。
            emotion_reduce (bool, optional): 是否管理情绪，None 时读取配置。默认为 None。
            auto_mode (str, optional): 战斗模式，可选 'combat_auto'、'combat_manual'、
                'stand_still_in_the_middle'、'hide_in_bottom_left'。默认为 None。
            submarine_mode (str, optional): 潜艇模式，可选 'do_not_use'、'hunt_only'、'every_combat'。默认为 None。
            save_get_items (DropImage | bool, optional): 是否保存掉落截图，可传入 DropImage 对象或 False 禁用。默认为 None。
            expected_end (str | callable, optional): 预期结束状态，可选字符串或回调函数。默认为 None。
            fleet_index (int, optional): 舰队索引（1 或 2）。默认为 1。
            allow_preparation_cancel (bool): 允许准备阶段明确返回 False 取消本场出战；默认关闭。
        """
        balance_hp = balance_hp if balance_hp is not None else self.config.HpControl_UseHpBalance
        emotion_reduce = emotion_reduce if emotion_reduce is not None else self.emotion.is_calculate
        self.combat_result_reset(emotion_reduce=emotion_reduce, fleet_index=fleet_index)
        if auto_mode is None:
            auto_mode = self.config.Fleet_Fleet1Mode if fleet_index == 1 else self.config.Fleet_Fleet2Mode
        if submarine_mode is None:
            submarine_mode = self.combat_submarine_mode()
        self.battle_status_click_interval = 7 if save_get_items else 2

        with self.stat.new(
                genre=self.config.campaign_name, method=self.config.DropRecord_CombatRecord
        ) as drop:
            if save_get_items is False:
                drop = None
            elif isinstance(save_get_items, DropImage):
                drop = save_get_items
            prepared = self.combat_preparation(
                balance_hp=balance_hp, emotion_reduce=emotion_reduce, auto=auto_mode, fleet_index=fleet_index)
            if allow_preparation_cancel and prepared is False:
                return False
            self.combat_execute(
                auto=auto_mode, submarine=submarine_mode, drop=drop)
            self.combat_status(
                drop=drop, expected_end=expected_end)

        logger.info('[战斗-结束] 战斗结束')
