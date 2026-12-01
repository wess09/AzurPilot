"""
大世界每月开荒模块。

执行大世界海域的全面探索，自动遍历并清理未完成的海域区域。
探索期间会延迟其他大世界任务（隐秘、深渊、要塞等）以避免冲突。
记录探索失败的海域 ID，支持从上次中断的位置继续探索。

Classes:
    OpsiExplore: 每月开荒处理器，继承 OSMap。
"""

from module.config.utils import DEFAULT_TIME, get_os_next_reset, get_os_reset_cycle, is_os_reset_cycle
from module.exception import GameStuckError, ScriptError
from module.logger import logger
from module.os.map import OSMap
from module.os.tasks.smart_explore import (
    _valid_zone_list,
    explore_normal_zone_with_port_retry,
    step_explore_retry_queue,
)


def _clean_explore_state(state):
    """规范化传统每月开荒状态；不写入 order 键以避免触发旧版补扫状态迁移重定向。"""
    cleaned = dict(reset=state['reset'], phase=state.get('phase', 'explore'))
    deferred = _valid_zone_list(state.get('deferred'))
    if deferred:
        cleaned['deferred'] = deferred
    retry = state.get('retry')
    if isinstance(retry, dict) and _valid_zone_list(retry.get('queue')):
        cleaned['retry'] = dict(
            stage='final',
            queue=_valid_zone_list(retry.get('queue')),
            locked=_valid_zone_list(retry.get('locked')),
            failed=_valid_zone_list(retry.get('failed')),
            progressed=bool(retry.get('progressed', False)),
        )
    skipped = _valid_zone_list(state.get('skipped'))
    if skipped:
        cleaned['skipped'] = skipped
    return cleaned


def _unresolved_explore_zones(state):
    """汇总传统每月开荒当前尚未确认安全压制的普通海域集合。"""
    unresolved = set(_valid_zone_list(state.get('deferred')))
    unresolved.update(_valid_zone_list(state.get('skipped')))
    retry = state.get('retry')
    if isinstance(retry, dict):
        for key in ('queue', 'locked', 'failed'):
            unresolved.update(_valid_zone_list(retry.get(key)))
    return unresolved


class OpsiExplore(OSMap):
    # 探索失败或跳过的区域 ID 列表
    _os_explore_failed_zone = []

    def _get_explore_state(self):
        reset = get_os_reset_cycle()
        state = self.config.OpsiExplore_MeowfficerCleanupState
        if not isinstance(state, dict) or not is_os_reset_cycle(state.get('reset'), reset):
            state = {'reset': reset, 'phase': 'explore'}
            self.config.OpsiExplore_MeowfficerCleanupState = state
            return dict(state)
        return _clean_explore_state(dict(state, reset=reset))

    def _save_explore_state(self, state):
        reset = get_os_reset_cycle()
        if not is_os_reset_cycle(state['reset'], reset):
            raise GameStuckError('开荒期间跨月，停止保存旧月份进度')
        cleaned = _clean_explore_state(dict(state, reset=reset))
        self.config.OpsiExplore_MeowfficerCleanupState = cleaned
        return cleaned

    def _os_explore_end(self, skipped=None):
        """保存开荒完成状态，并唤起已启用的独立补扫任务。"""
        reset = get_os_reset_cycle()
        state = self.config.OpsiExplore_MeowfficerCleanupState
        if isinstance(state, dict) and not is_os_reset_cycle(state.get('reset'), reset):
            raise GameStuckError('开荒期间跨月，停止本轮收尾，下次重新开荒')
        skipped_list = _valid_zone_list(list(skipped) if skipped else [])
        if skipped_list:
            logger.warning(f'[大世界-每月开荒] 本月开荒结束，已跳过仍无法完成或未解锁的海域: {skipped_list}')
        else:
            logger.info('每月开荒已完成，延迟到下次重置')
        done_state = {'reset': reset, 'phase': 'done'}
        if skipped_list:
            done_state['skipped'] = skipped_list
        with self.config.multi_set():
            self.config.OpsiExplore_LastZone = 0
            self.config.OpsiExplore_MeowfficerCleanupState = done_state
            self.config.OpsiExplore_ExploreProgress = '已完成百分之100.00'
            self.config.OpsiExplore_SpecialRadar = False
            self.config.task_delay(target=get_os_next_reset())
            self.config.task_call('OpsiExploreCleanup', force_call=False)
            self.config.task_call('OpsiDaily', force_call=False)
            self.config.task_call('OpsiShop', force_call=False)
        self.config.task_stop()

    def _os_explore_task_delay(self):
        """在大世界探索期间延迟其他大世界任务。"""
        logger.info('每月开荒运行中，延迟其他大世界任务')
        with self.config.multi_set():
            next_run = self.config.Scheduler_NextRun
            delay_tasks = ['OpsiObscure', 'OpsiAbyssal', 'OpsiArchive', 'OpsiStronghold', 'OpsiMeowfficerFarming',
                         'OpsiMonthBoss', 'OpsiShop', 'OpsiScheduling']
            can_hazard1_leveling = (
                self.config.OpsiExplore_AllowHazard1Leveling and
                self.name_to_zone(self.config.OpsiExplore_LastZone).zone_id not in [0, 44, 24]
            )
            if not can_hazard1_leveling:
                delay_tasks.append('OpsiHazard1Leveling')
            for task in delay_tasks:
                keys = f'{task}.Scheduler.NextRun'
                current = self.config.cross_get(keys=keys, default=DEFAULT_TIME)
                if current < next_run:
                    logger.info(f'[大世界-探索] 延迟任务 `{task}` 到 {next_run}')
                    self.config.cross_set(keys=keys, value=next_run)

    def _os_explore(self):
        """月初探索所有危险海域区域。

        按配置顺序逐一前往各海域，已完成安全海域的区域会自动跳过；
        自律后仍未解锁安全海域的区域会前往最近碧蓝港口重进重试一次，仍失败或未解锁则延迟到末尾重打；
        最终仍无法完成的海域在本月跳过。

        Pages:
            in: page_os, 大世界地图
            out: page_os, 大世界地图
        """
        logger.hr('大世界-每月开荒', level=1)
        full_order = [int(f.strip(' \t\r\n')) for f in self.config.OS_EXPLORE_FILTER.split('>')]
        total_zones = len(full_order)
        state = self._get_explore_state()

        # 转换用户输入
        try:
            last_zone = self.name_to_zone(self.config.OpsiExplore_LastZone).zone_id
        except ScriptError:
            logger.warning(f'[大世界-探索] 无效的 OpsiExplore_LastZone={self.config.OpsiExplore_LastZone}, 重新探索')
            last_zone = 0

        def update_progress(visited_zones, current_state):
            if total_zones <= 0:
                return
            unresolved = _unresolved_explore_zones(current_state)
            cleared_count = sum(1 for item in visited_zones if item not in unresolved)
            percentage = cleared_count / total_zones * 100
            self.config.OpsiExplore_ExploreProgress = f'已完成百分之{percentage:.2f}'

        # 从上次探索的区域继续
        if last_zone in full_order:
            index = full_order.index(last_zone)
            visited_zones = list(full_order[:index + 1])
            order = full_order[index + 1:]
            state = self._save_explore_state(dict(state, phase='explore'))
            update_progress(visited_zones, state)
            logger.info(f'上次区域: {self.name_to_zone(last_zone)}, 下一个区域: {order[:1]}')
        elif last_zone == 0:
            visited_zones = []
            order = full_order
            state = self._save_explore_state({'reset': state['reset'], 'phase': 'explore'})
            self.config.OpsiExplore_ExploreProgress = '已完成百分之0.00'
            logger.info(f'首次运行，下一个区域: {order[:1]}')
        else:
            raise ScriptError(f'Invalid last_zone: {last_zone}')

        self._os_explore_failed_zone = []

        def run_single_zone(zone):
            ran_clear = [False]

            def clear_zone():
                ran_clear[0] = True
                logger.hr(f'大世界-每月开荒{zone}', level=1)
                if not self.config.OpsiExplore_SpecialRadar:
                    # 特殊雷达提供 90 个调谐样本，没有特殊雷达时使用仓库中的调谐样本强化舰队
                    self.tuning_sample_use()
                self.fleet_set(self.config.OpsiFleet_Fleet)
                self.os_order_execute(
                    recon_scan=not self.config.OpsiExplore_SpecialRadar,
                    submarine_call=self.config.OpsiFleet_Submarine,
                )
                self._os_explore_task_delay()
                finished_combat = self.run_auto_search(question=False, rescan='full')
                if finished_combat == 0:
                    if 'is_exploration_container' in self._solved_map_event:
                        logger.info('区域已由探索容器清除')
                    else:
                        logger.warning('区域本轮自律未完成任何战斗')
                self.handle_after_auto_search()

            outcome = explore_normal_zone_with_port_retry(self, zone, clear_zone)
            return outcome, ran_clear[0]

        # 1. 主顺序遍历
        for zone in order:
            outcome, ran_clear = run_single_zone(zone)
            deferred = _valid_zone_list(state.get('deferred'))
            if outcome in ('locked', 'uncleared') and zone not in deferred:
                deferred.append(zone)
            visited_zones.append(zone)
            with self.config.multi_set():
                state = self._save_explore_state(dict(state, deferred=deferred))
                self.config.OpsiExplore_LastZone = zone
                update_progress(visited_zones, state)
            if ran_clear:
                self.config.check_task_switch()

        # 2. 末尾多轮重打延迟与未解锁海域
        deferred = _valid_zone_list(state.get('deferred'))
        if not isinstance(state.get('retry'), dict) and deferred:
            logger.hr(f'大世界-每月开荒重打未完成海域 {deferred}', level=1)
            retry_init = dict(stage='final', queue=deferred, locked=[], failed=[], progressed=False)
            state = self._save_explore_state(dict(state, deferred=[], retry=retry_init))

        while isinstance(state.get('retry'), dict):
            retry = state['retry']
            zone = retry['queue'][0]
            outcome, ran_clear = run_single_zone(zone)
            next_retry, leftover = step_explore_retry_queue(retry, zone, outcome)
            if next_retry is not None:
                with self.config.multi_set():
                    state = self._save_explore_state(dict(state, retry=next_retry))
                    update_progress(full_order, state)
                if ran_clear:
                    self.config.check_task_switch()
            else:
                skipped = _valid_zone_list(state.get('skipped'))
                for item in leftover or []:
                    if item not in skipped:
                        skipped.append(item)
                self._os_explore_failed_zone = list(skipped)
                state = self._save_explore_state(dict(state, retry=None, skipped=skipped))
                break

        self._os_explore_end(skipped=_valid_zone_list(state.get('skipped')))

    def os_explore(self):
        """执行大世界每月开荒任务主流程。"""
        state = self.config.OpsiExplore_MeowfficerCleanupState
        reset = get_os_reset_cycle()
        if isinstance(state, dict) and not is_os_reset_cycle(state.get('reset'), reset):
            with self.config.multi_set():
                self.config.OpsiExplore_LastZone = 0
                self.config.OpsiExplore_ExploreProgress = '已完成百分之0.00'
                self.config.OpsiExplore_MeowfficerCleanupState = None
            state = None
        if not isinstance(state, dict):
            self.config.OpsiExplore_MeowfficerCleanupState = {'reset': reset, 'phase': 'explore'}
        self._os_explore()
