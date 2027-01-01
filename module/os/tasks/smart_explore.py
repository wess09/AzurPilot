"""默认黄币调度中的三轮智能开荒与月度行动力购买。"""

from datetime import timedelta

from module.config.utils import get_os_next_reset, get_os_reset_cycle, get_server_next_update, is_os_reset_cycle
from module.exception import GameStuckError
from module.logger import logger


SMART_EXPLORE_ROUTES = (
    (0, 44, 24, 42, 22, 21, 23, 25, 83, 43, 81, 84, 91, 93, 131, 133, 135, 134,
     141, 143, 144, 122, 125, 114, 113, 65, 61, 52, 54, 64, 53),
    (155, 156, 2, 71, 73, 3, 121),
    (41, 105, 104, 103, 101, 102, 106, 12, 11, 13, 14, 33, 31, 32, 34,
     51, 158, 159, 63, 66, 62, 111, 112, 132, 123, 142, 94, 95, 92, 82, 85,
     151, 153, 157, 152, 72, 124),
)
SMART_EXPLORE_ZONES = tuple(zone for route in SMART_EXPLORE_ROUTES for zone in route if zone >= 11)
SMART_EXPLORE_CONFIG = 'OpsiScheduling.OpsiSmartExplore.'
ACTION_POINT_PURCHASE_CONFIG = 'OpsiScheduling.OpsiScheduling.BuyActionPoint'
SMART_EXPLORE_TASK_MIN_ZONES = 30
SMART_EXPLORE_DELAY_TASKS = {
    'OpsiDaily': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiPreventActionPointOverflow': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiShop': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiAbyssal': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiObscure': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiStronghold': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiMonthBoss': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiMeowfficerFarming': SMART_EXPLORE_TASK_MIN_ZONES,
    'OpsiArchive': len(SMART_EXPLORE_ZONES),
}


def monthly_explore_complete(config):
    """只认可带本月标记的 100%，不依赖每月开荒任务开关。"""
    month = config.cross_get('OpsiExplore.OpsiExplore.MeowfficerCleanupState')
    return (config.cross_get('OpsiExplore.OpsiExplore.ExploreProgress', default='') == '已完成百分之100.00'
            and isinstance(month, dict) and is_os_reset_cycle(month.get('reset'), get_os_reset_cycle()))


def smart_explore_enabled(config):
    """仅默认黄币调度支持智能开荒，两种开荒不能同时运行；冲突时保留每月开荒。"""
    if config.cross_get('OpsiExplore.Scheduler.Enable', default=False) is True:
        return False
    return all(
        config.cross_get(key, default=False) is True for key in (
            'OpsiScheduling.Scheduler.Enable',
            'OpsiScheduling.OpsiScheduling.UseSmartSchedulingOperationCoinsPreserve',
            SMART_EXPLORE_CONFIG + 'Enable',
        ))


def _valid_zone_list(items):
    """提取合法的普通海域编号列表（排除港口与无效值）。"""
    if not isinstance(items, list):
        return []
    result = []
    for zone in items:
        if type(zone) is int and zone >= 11 and zone not in result:
            result.append(zone)
    return result


def _unresolved_smart_explore_zones(state):
    """汇总当前断点中尚未确认安全压制的普通海域（延迟待重打、重打中、已跳过）。"""
    unresolved = set()
    deferred = state.get('deferred')
    if isinstance(deferred, list):
        for group in deferred:
            unresolved.update(_valid_zone_list(group))
    unresolved.update(_valid_zone_list(state.get('final_deferred')))
    unresolved.update(_valid_zone_list(state.get('skipped')))
    retry = state.get('retry')
    if isinstance(retry, dict):
        for key in ('queue', 'locked', 'failed'):
            unresolved.update(_valid_zone_list(retry.get(key)))
    return unresolved


def _count_smart_explore_completed(state):
    """统计主路线已走过且已确认解锁安全海域的普通海域数量。"""
    indexes = state.get('next')
    if (not isinstance(indexes, list) or len(indexes) != len(SMART_EXPLORE_ROUTES)
            or any(type(index) is not int or not 0 <= index <= len(route)
                   for route, index in zip(SMART_EXPLORE_ROUTES, indexes))):
        return None
    visited = {
        zone
        for route, index in zip(SMART_EXPLORE_ROUTES, indexes)
        for zone in route[:index]
        if zone >= 11
    }
    return len(visited - _unresolved_smart_explore_zones(state))


def get_skipped_explore_zones(config, reset=None):
    """读取当前大世界周期内智能开荒或传统每月开荒最终跳过的普通海域集合。"""
    if reset is None:
        reset = get_os_reset_cycle()
    skipped = set()
    month = config.cross_get('OpsiExplore.OpsiExplore.MeowfficerCleanupState')
    if isinstance(month, dict) and is_os_reset_cycle(month.get('reset'), reset):
        skipped.update(_valid_zone_list(month.get('skipped')))
    smart = config.cross_get('OpsiScheduling.Storage.Storage.SmartExplore')
    if isinstance(smart, dict) and is_os_reset_cycle(smart.get('reset'), reset):
        skipped.update(_valid_zone_list(smart.get('skipped')))
    return skipped


def step_explore_retry_queue(retry, zone, outcome):
    """推进单步开荒重打队列，当本轮有新打通海域时继续复查此前未解锁的海域。

    Args:
        retry (dict): 当前重打状态，含 queue / locked / failed / progressed。
        zone (int): 本步刚处理完的海域编号。
        outcome (str): 'cleared' | 'locked' | 'uncleared'。

    Returns:
        tuple[dict | None, list[int] | None]:
            - 若仍有待重打海域，返回 (更新后的 retry 字典, None)。
            - 若本轮重打已无可推进海域，返回 (None, 仍未完成的遗留海域列表)。
    """
    queue = _valid_zone_list(retry.get('queue'))
    if queue and queue[0] == zone:
        queue = queue[1:]
    elif zone in queue:
        queue.remove(zone)
    locked = _valid_zone_list(retry.get('locked'))
    failed = _valid_zone_list(retry.get('failed'))
    progressed = bool(retry.get('progressed', False))

    if outcome == 'cleared':
        progressed = True
    elif outcome == 'locked':
        if zone not in locked and zone not in failed:
            locked.append(zone)
    else:
        if zone not in failed:
            failed.append(zone)

    if queue:
        return dict(retry, queue=queue, locked=locked, failed=failed, progressed=progressed), None
    if locked and progressed:
        # 本轮有海域新打通，可能已解锁相邻海域，继续复查仍锁定的海域
        return dict(retry, queue=locked, locked=[], failed=failed, progressed=False), None
    leftover = failed + [item for item in locked if item not in failed]
    return None, leftover


def explore_normal_zone_with_port_retry(runner, zone, clear_callback):
    """进入并清理单个开荒普通海域；若自律后仍未解锁安全海域，前往最近碧蓝港口重进重试一次。

    Args:
        runner (OSMap): 大世界地图运行器。
        zone (int): 普通海域编号。
        clear_callback (callable): 进入海域后执行的清理函数。

    Returns:
        str:
            - 'cleared': 海域已为安全海域，或清理（含港口重进重试）后已确认解锁安全海域。
            - 'locked': 海域未解锁无法进入，已取消全球地图固定面板。
            - 'uncleared': 初次清理及前往最近港口重进自律后，仍未解锁安全海域。
    """
    from module.os.globe_operation import OSExploreError

    def check_zone_safe():
        runner.os_map_goto_globe()
        runner.globe_update()
        runner.globe_focus_to(runner.name_to_zone(zone))
        has_safe = runner.zone_has_safe()
        runner.ensure_no_zone_pinned()
        return has_safe

    try:
        entered = runner.globe_goto(zone, stop_if_safe=True, force_enter=True)
    except OSExploreError as exc:
        logger.warning(f'[大世界-开荒] 海域 {zone} 尚未解锁，先跳过当前海域: {exc}')
        runner.ensure_no_zone_pinned()
        return 'locked'

    if not entered:
        return 'cleared'

    clear_callback()
    if check_zone_safe():
        return 'cleared'

    target_zone = runner.name_to_zone(zone)
    current_zone = getattr(runner, 'zone', None)
    if current_zone is None or current_zone == target_zone:
        had_zone = hasattr(runner, 'zone')
        if not had_zone:
            runner.zone = target_zone
        try:
            port = runner.zone_nearest_azur_port(target_zone)
        finally:
            if not had_zone and getattr(runner, 'zone', None) is target_zone:
                delattr(runner, 'zone')
        logger.warning(f'[大世界-开荒] 海域 {zone} 自律结束后仍未解锁安全海域，前往最近港口 {port} 后重新进入重试')
        runner.globe_goto(port, types=('SAFE', 'DANGEROUS'), refresh=False)
    else:
        logger.warning(
            f'[大世界-开荒] 海域 {zone} 自律结束后仍未解锁安全海域，当前已在 {current_zone}，直接重新进入重试'
        )

    try:
        entered_retry = runner.globe_goto(zone, stop_if_safe=True, force_enter=True)
    except OSExploreError as exc:
        logger.warning(f'[大世界-开荒] 海域 {zone} 从港口返回时无法进入，先延迟该海域: {exc}')
        runner.ensure_no_zone_pinned()
        return 'locked'

    if not entered_retry:
        return 'cleared'

    clear_callback()
    if check_zone_safe():
        logger.info(f'[大世界-开荒] 海域 {zone} 经港口重进重试后已解锁安全海域')
        return 'cleared'

    logger.warning(f'[大世界-开荒] 海域 {zone} 经港口重进重试后仍未解锁安全海域，先延迟该海域')
    return 'uncleared'


def _smart_explore_pending(config, min_zones=SMART_EXPLORE_TASK_MIN_ZONES):
    """本月压制普通海域达到任务门槛后，不再等待开荒。"""
    if not smart_explore_enabled(config) or monthly_explore_complete(config):
        return False
    reset = get_os_reset_cycle()
    count = config.cross_get('OpsiScheduling.Storage.Storage.SuppressedZones')
    if (isinstance(count, dict) and is_os_reset_cycle(count.get('reset'), reset)
            and type(count.get('count')) is int and min_zones <= count['count'] <= 72):
        return False
    state = config.cross_get('OpsiScheduling.Storage.Storage.SmartExplore')
    if not isinstance(state, dict) or not is_os_reset_cycle(state.get('reset'), reset):
        return True
    if state.get('phase') in ('cleanup', 'done'):
        return False
    completed = _count_smart_explore_completed(state)
    if completed is None:
        return True
    return completed < min_zones


def task_zone_locked_until(config, task):
    """商店和防溢出的锁定延期只在当天有效；每日委托仍逐条跳过。"""
    if task == 'OpsiDaily':
        return None
    until = get_server_next_update('00:00')
    if config.cross_get(f'{task}.Storage.Storage.ZoneLockedUntil') == until.isoformat():
        return until
    return None


def delay_task_for_locked_zone(config):
    """只延期当前任务，保留开荒和其他任务的运行时间。"""
    task = config.task.command
    until = get_server_next_update('00:00')
    with config.multi_set():
        config.cross_set(f'{task}.Storage.Storage.ZoneLockedUntil', until.isoformat())
        config.task_delay(target=until)
    logger.warning(f'任务 `{task}` 遇到海域未解锁: 未完成开荒，请使用每月开荒，延期到 {until}')
    config.task_stop()


def delay_task_for_smart_explore(config):
    """任务初始化前记录仅当天有效的让位，保持原定运行时间和用户优先级。"""
    task = config.task.command
    if task in SMART_EXPLORE_DELAY_TASKS:
        until = task_zone_locked_until(config, task)
        if until is not None:
            config.task_delay(target=until)
            config.task_stop()
            return True
    min_zones = SMART_EXPLORE_DELAY_TASKS.get(task)
    if min_zones is None or not _smart_explore_pending(config, min_zones):
        return False
    until = get_server_next_update('00:00')
    config.cross_set(f'{task}.Storage.Storage.SmartExploreDelay', until.isoformat())
    logger.info(f'{task} 等待压制海域达到 {min_zones} 个，当天临时排在智能调度之后，{until} 恢复原优先级')
    config.task_stop()
    return True


def apply_smart_explore_task_delay(config, pending, waiting):
    """仅调整已让位任务的运行队列；次日及开荒完成后自动恢复原队列。"""
    candidates = [task for task in pending if task.command in SMART_EXPLORE_DELAY_TASKS
                  and config.cross_get(f'{task.command}.Storage.Storage.SmartExploreDelay')]
    if not candidates:
        return pending, waiting
    until = get_server_next_update('00:00')
    delayed = [task for task in candidates
               if config.cross_get(f'{task.command}.Storage.Storage.SmartExploreDelay') == until.isoformat()
               and _smart_explore_pending(config, SMART_EXPLORE_DELAY_TASKS[task.command])]
    if not delayed:
        return pending, waiting

    for index, task in enumerate(pending):
        if task.command == 'OpsiScheduling':
            # 已低于智能调度的任务保持原位，其他任务之间的顺序也保持不变。
            moved = [item for item in pending[:index] if item in delayed]
            return ([item for item in pending[:index] if item not in moved]
                    + [task] + moved + pending[index + 1:], waiting)

    scheduling = next((task for task in waiting if task.command == 'OpsiScheduling'), None)
    if scheduling is not None:
        # 冷却期间只在队列中等待，不把原计划时间改到次日以后。
        for task in delayed:
            task.next_run = min(scheduling.next_run + timedelta(seconds=1), until)
        return [task for task in pending if task not in delayed], waiting + delayed
    return pending, waiting


def _get_round_deferred_groups(state):
    """读取三轮各自的待重打海域列表。"""
    raw = state.get('deferred')
    return [
        _valid_zone_list(raw[index]) if isinstance(raw, list) and index < len(raw) else []
        for index in range(len(SMART_EXPLORE_ROUTES))
    ]


def _clean_smart_explore_state(state):
    """规范化智能开荒断点字典；无延迟或跳过记录时不写入额外键以保持向后兼容。"""
    cleaned = dict(state, next=list(state['next']))
    deferred = _get_round_deferred_groups(cleaned)
    if any(deferred):
        cleaned['deferred'] = deferred
    else:
        cleaned.pop('deferred', None)

    final_deferred = _valid_zone_list(cleaned.get('final_deferred'))
    if final_deferred:
        cleaned['final_deferred'] = final_deferred
    else:
        cleaned.pop('final_deferred', None)

    retry = cleaned.get('retry')
    if isinstance(retry, dict) and _valid_zone_list(retry.get('queue')):
        stage = retry.get('stage')
        if stage not in (0, 1, 'final'):
            stage = 'final'
        cleaned['retry'] = dict(
            stage=stage,
            queue=_valid_zone_list(retry.get('queue')),
            locked=_valid_zone_list(retry.get('locked')),
            failed=_valid_zone_list(retry.get('failed')),
            progressed=bool(retry.get('progressed', False)),
        )
    else:
        cleaned.pop('retry', None)

    skipped = _valid_zone_list(cleaned.get('skipped'))
    if skipped:
        cleaned['skipped'] = skipped
    else:
        cleaned.pop('skipped', None)
    return cleaned


class SmartExploreMixin:
    def _get_smart_explore_state(self):
        """以大世界重置周期隔离三轮断点，保留其他智能调度状态。"""
        state = self._get_smart_scheduling_state_value('SmartExplore')
        reset = get_os_reset_cycle()
        if not isinstance(state, dict) or not is_os_reset_cycle(state.get('reset'), reset):
            state = dict(reset=reset, next=[0, 0, 0], second_started=False, second_decided=False,
                         phase='explore', attempts=0)
            self._save_smart_explore_state(state)
        return _clean_smart_explore_state(dict(state, reset=reset))

    def _save_smart_explore_state(self, state):
        reset = get_os_reset_cycle()
        if not is_os_reset_cycle(state['reset'], reset):
            raise GameStuckError('智能开荒期间跨月，停止保存旧月份进度')
        cleaned = _clean_smart_explore_state(dict(state, reset=reset))
        self._set_smart_scheduling_state_value('SmartExplore', cleaned)
        completed = _count_smart_explore_completed(cleaned)
        if completed is None:
            completed = 0
        if (completed >= SMART_EXPLORE_TASK_MIN_ZONES
                and not is_os_reset_cycle(
                    self.config.cross_get('OpsiScheduling.Storage.Storage.SuppressedZones.reset'), reset)):
            self.config.cross_set('OpsiScheduling.Storage.Storage.SuppressedZones',
                                  dict(reset=reset, count=completed))
        phase = {'explore': '开荒', 'cleanup': '事件补扫', 'done': '已完成'}[cleaned['phase']]
        skipped = _valid_zone_list(cleaned.get('skipped'))
        if skipped:
            progress = f'已开荒 {completed}/{len(SMART_EXPLORE_ZONES)}（跳过 {len(skipped)}），阶段：{phase}'
        else:
            progress = f'已开荒 {completed}/{len(SMART_EXPLORE_ZONES)}，阶段：{phase}'
        self.config.cross_set(SMART_EXPLORE_CONFIG + 'Progress', progress)

    def _smart_explore_first_round_complete(self):
        state = self._get_smart_scheduling_state_value('SmartExplore')
        if not isinstance(state, dict) or not is_os_reset_cycle(state.get('reset'), get_os_reset_cycle()):
            return False
        if state['next'][0] < len(SMART_EXPLORE_ROUTES[0]):
            return False
        if state.get('phase') in ('cleanup', 'done'):
            return True
        completed = _count_smart_explore_completed(state)
        return completed is not None and completed >= 25

    @staticmethod
    def _has_round_deferred(state, round_index):
        return bool(_get_round_deferred_groups(state)[round_index])

    @staticmethod
    def _has_any_deferred(state):
        return bool(_valid_zone_list(state.get('final_deferred'))) or any(_get_round_deferred_groups(state))

    def _try_scheduling_action_point_purchase(self):
        """本月仅执行一轮港口行动力购买；流程正常返回即标记完成，中断后可续购。

        普通月度开荒 100% 或智能开荒第一轮完成后才允许购买。
        这里购买港口行动力箱，不调用耗油的每日行动力购买。
        """
        if self.is_running_prevent_action_point_overflow_task():
            return False
        if not self._config_enabled(ACTION_POINT_PURCHASE_CONFIG):
            return False
        if not (monthly_explore_complete(self.config) or self._smart_explore_first_round_complete()):
            return False
        reset = get_os_reset_cycle()
        state = self._get_smart_scheduling_state_value('ActionPointPurchase')
        if isinstance(state, dict) and is_os_reset_cycle(state.get('reset'), reset) and state.get('phase') == 'done':
            return False
        # 旧版的全商店复扫误报会留下 attempts >= 3，不能继续用它阻止本月续购。
        # 实际导航或购买异常仍由上层统一恢复；只在正常退出港口后记为完成。
        state = dict(reset=reset, phase='buying')
        self._set_smart_scheduling_state_value('ActionPointPurchase', state)
        self._close_scheduling_action_point()
        logger.hr('智能调度：本月一次性购买港口全部行动力', level=1)
        self.handle_first_auto_search(run=False)
        self._run_with_opsi_task_context(
            'OpsiShop', self.perform_port_shop_purchase, action_point_only=True,
        )
        if reset != get_os_reset_cycle():
            raise GameStuckError('购买行动力期间跨月，停止旧月份流程')
        self._set_smart_scheduling_state_value('ActionPointPurchase', dict(state, phase='done'))
        return True

    def _run_smart_explore_zone(self, zone):
        """已安全或未解锁的海域不会触发清理，也无需等待侦察冷却。"""
        wait_for_scan = False

        def clear():
            nonlocal wait_for_scan
            wait_for_scan = self._run_with_opsi_task_context('OpsiExplore', self._clear_smart_explore_zone)

        outcome = explore_normal_zone_with_port_retry(self, zone, clear)
        return outcome, wait_for_scan

    def _finish_smart_explore_step(self, state, wait_for_scan):
        # 调度器即使没有其他待执行任务也必须退出，先保存路线或重打队列。
        self._save_smart_explore_state(dict(state, attempts=0, return_to_port=True))
        if wait_for_scan:
            self.config.task_delay(minute=27, task='OpsiScheduling')
            self.config.task_stop()

    def _run_smart_explore_node(self, state, round_index):
        """每次清理一个普通海域或访问一个解锁港口，成功确认或延迟跳过后保存断点。

        Pages:
            in: IN_MAP 或 IN_GLOBE
            out: IN_GLOBE 或 IN_MAP
        """
        from module.os.globe_operation import OSExploreError

        route = SMART_EXPLORE_ROUTES[round_index]
        zone = route[state['next'][round_index]]
        # 旧版中断次数会跨重启锁住路线；续跑保留断点，异常仍交给原有恢复流程。
        state = dict(state, attempts=0)
        self._save_smart_explore_state(state)
        self._close_scheduling_action_point()
        self.handle_first_auto_search(run=False)
        deferred = _get_round_deferred_groups(state)
        wait_for_scan = False
        with self.config.temporary(OS_ACTION_POINT_PRESERVE=0):
            if zone < 11:
                try:
                    self.globe_goto(zone)
                    self.port_enter()
                    self.port_quit()
                except OSExploreError as exc:
                    raise GameStuckError(f'智能开荒港口 {zone} 未解锁，保留路线断点') from exc
            else:
                outcome, wait_for_scan = self._run_smart_explore_zone(zone)
                if outcome in ('locked', 'uncleared') and zone not in deferred[round_index]:
                    deferred[round_index].append(zone)
        state['next'][round_index] += 1
        self._finish_smart_explore_step(dict(state, deferred=deferred), wait_for_scan)

    def _start_and_run_smart_explore_retry(self, state, stage):
        """初始化单轮或三轮收尾重打队列并立即执行首步。"""
        deferred = _get_round_deferred_groups(state)
        final_deferred = _valid_zone_list(state.get('final_deferred'))
        if stage == 'final':
            queue = []
            for item in final_deferred + deferred[0] + deferred[1] + deferred[2]:
                if item not in queue:
                    queue.append(item)
            deferred = [[], [], []]
            final_deferred = []
            logger.hr(f'智能开荒：最终重打未完成海域 {queue}', level=1)
        else:
            queue = list(deferred[stage])
            deferred[stage] = []
            logger.hr(f'智能开荒：第 {stage + 1} 轮重打未完成海域 {queue}', level=1)
        retry = dict(stage=stage, queue=queue, locked=[], failed=[], progressed=False)
        state = dict(state, deferred=deferred, final_deferred=final_deferred, retry=retry, attempts=0)
        self._save_smart_explore_state(state)
        self._run_smart_explore_retry_step(state)

    def _run_smart_explore_retry_step(self, state):
        """执行重打队列中的首个普通海域，必要时多轮复查新解锁海域。"""
        retry = state['retry']
        zone = retry['queue'][0]
        state = dict(state, attempts=0)
        self._save_smart_explore_state(state)
        self._close_scheduling_action_point()
        self.handle_first_auto_search(run=False)
        with self.config.temporary(OS_ACTION_POINT_PRESERVE=0):
            outcome, wait_for_scan = self._run_smart_explore_zone(zone)
        next_retry, leftover = step_explore_retry_queue(retry, zone, outcome)
        if next_retry is not None:
            self._finish_smart_explore_step(dict(state, retry=next_retry), wait_for_scan)
            return
        stage = retry.get('stage')
        if stage == 'final':
            skipped = _valid_zone_list(state.get('skipped'))
            for item in leftover or []:
                if item not in skipped:
                    skipped.append(item)
            if leftover:
                logger.warning(f'[大世界-智能开荒] 最终重打结束，以下普通海域仍无法完成或未解锁，本月跳过: {leftover}')
            state = dict(state, retry=None, skipped=skipped)
        else:
            final_deferred = _valid_zone_list(state.get('final_deferred'))
            for item in leftover or []:
                if item not in final_deferred:
                    final_deferred.append(item)
            if leftover:
                logger.warning(
                    f'[大世界-智能开荒] 第 {stage + 1} 轮重打结束，海域 {leftover} 仍未完成，留待三轮结束后最终重打')
            state = dict(state, retry=None, final_deferred=final_deferred)
        self._finish_smart_explore_step(state, wait_for_scan)

    def _clear_smart_explore_zone(self):
        """复用月度开荒的样本、扫描、清敌、全图事件扫描及战后恢复。"""
        if not self.config.OpsiExplore_SpecialRadar:
            self.tuning_sample_use()
        self.fleet_set(self.config.OpsiFleet_Fleet)
        self.os_order_execute(recon_scan=not self.config.OpsiExplore_SpecialRadar,
                              submarine_call=self.config.OpsiFleet_Submarine)
        self.run_auto_search(question=False, rescan='full')
        self.handle_after_auto_search()
        return not self.config.OpsiExplore_SpecialRadar and not self._config_enabled(SMART_EXPLORE_CONFIG + 'ForceRun')

    def _run_smart_explore_cleanup(self):
        """所有普通海域完成后复用独立补扫断点，完成后回归正常补币。"""
        from module.os.tasks.explore_cleanup import OpsiExploreCleanup

        self.handle_first_auto_search(run=False)

        def cleanup():
            OpsiExploreCleanup.reset_monthly_state(self.config)
            state = self.config.OpsiExploreCleanup_State
            if not isinstance(state, dict):
                reset = get_os_reset_cycle()
                skipped = get_skipped_explore_zones(self.config, reset)
                order = [zone for zone in SMART_EXPLORE_ZONES if zone not in skipped]
                if skipped:
                    logger.info(f'[大世界-事件补扫] 跳过本月未打通的普通海域: {sorted(skipped)}')
                self.config.OpsiExploreCleanup_State = dict(
                    reset=reset, phase='cleanup',
                    order=order, next=0, attempts=0,
                )
            if self.config.OpsiExploreCleanup_State.get('phase') != 'done':
                self._run_explore_cleanup(max_zones=1)
            return self.config.OpsiExploreCleanup_State.get('phase') == 'done'

        return self._run_with_opsi_task_context('OpsiExploreCleanup', cleanup)

    def _return_smart_explore_to_port(self):
        """智能开荒收尾先回 NY 港区海域，再交接后续任务。

        Pages:
            in: IN_MAP 或 IN_GLOBE，可覆盖本轮决策的行动力面板
            out: IN_MAP，NY 港区
        """
        self._close_scheduling_action_point()
        logger.info('[大世界-智能开荒] 返回 NY 港区，继续后续任务')
        self.globe_goto(0)

    def _run_smart_explore_once(self, yellow_coins, total_ap, current_ap):
        """仅默认黄币调度执行智能开荒；补币逐图达标后回港交接。"""
        if not smart_explore_enabled(self.config) or self.is_running_prevent_action_point_overflow_task():
            return False
        previous = self._get_smart_scheduling_state_value('SmartExplore')
        current = isinstance(previous, dict) and is_os_reset_cycle(previous.get('reset'), get_os_reset_cycle())
        if current and previous.get('phase') == 'done':
            return False
        # 本月已完成普通开荒时，不必再启动三轮；智能开荒自己的待补扫断点仍须继续。
        pending_cleanup = current and previous.get('phase') == 'cleanup'
        if monthly_explore_complete(self.config) and not pending_cleanup:
            progress = '本月每月开荒已完成 100%，无需智能开荒'
            if self.config.cross_get(SMART_EXPLORE_CONFIG + 'Progress') != progress:
                logger.info(progress)
                self.config.cross_set(SMART_EXPLORE_CONFIG + 'Progress', progress)
            return False
        state = self._get_smart_explore_state()
        if state['phase'] == 'done':
            return False
        preserve = self._get_smart_scheduling_operation_coins_preserve()
        if isinstance(state.get('retry'), dict):
            self._run_smart_explore_retry_step(state)
            return True
        if state['next'][0] < len(SMART_EXPLORE_ROUTES[0]):
            self._run_smart_explore_node(state, 0)
            return True
        if self._has_round_deferred(state, 0):
            self._start_and_run_smart_explore_retry(state, 0)
            return True
        if state['next'][1] < len(SMART_EXPLORE_ROUTES[1]) or self._has_round_deferred(state, 1):
            if not state.get('second_decided', False):
                # 第一轮结束后的 1360 判定只做一次；不购买则第二轮保留给补黄币。
                buy_enabled = self._config_enabled(ACTION_POINT_PURCHASE_CONFIG)
                if total_ap <= 1360 and buy_enabled and self._try_scheduling_action_point_purchase():
                    total_ap, current_ap = self._get_scheduling_action_point()
                    yellow_coins = self.get_yellow_coins()
                state = dict(state, second_started=total_ap > 1360 or buy_enabled, second_decided=True)
                self._save_smart_explore_state(state)
            if state['second_started']:
                if state['next'][1] < len(SMART_EXPLORE_ROUTES[1]):
                    self._run_smart_explore_node(state, 1)
                    return True
                if self._has_round_deferred(state, 1):
                    self._start_and_run_smart_explore_retry(state, 1)
                    return True
        if (_count_smart_explore_completed(state) or 0) < SMART_EXPLORE_TASK_MIN_ZONES:
            for round_index in (1, 2):
                if state['next'][round_index] < len(SMART_EXPLORE_ROUTES[round_index]):
                    self._run_smart_explore_node(state, round_index)
                    return True
                if round_index == 1 and self._has_round_deferred(state, 1):
                    self._start_and_run_smart_explore_retry(state, 1)
                    return True
        if all(index >= len(route) for index, route in zip(state['next'], SMART_EXPLORE_ROUTES)):
            if self._has_any_deferred(state):
                self._start_and_run_smart_explore_retry(state, 'final')
                return True
            if state['phase'] != 'cleanup':
                state = dict(state, phase='cleanup')
                self._save_smart_explore_state(state)
            if not monthly_explore_complete(self.config):
                skipped = _valid_zone_list(state.get('skipped'))
                month_state = dict(reset=state['reset'], phase='done')
                if skipped:
                    month_state['skipped'] = skipped
                # 保存补扫阶段后中断也可继续补写 100%，不把第一轮当作全图完成。
                with self.config.multi_set():
                    self.config.cross_set('OpsiExplore.OpsiExplore.ExploreProgress', '已完成百分之100.00')
                    self.config.cross_set('OpsiExplore.OpsiExplore.MeowfficerCleanupState', month_state)
                    self.config.cross_set('OpsiExplore.OpsiExplore.LastZone', 0)
                    # 5000 油记录仪在下月失效，不能沿用本月的免扫描状态。
                    self.config.cross_set('OpsiExplore.OpsiExplore.SpecialRadar', False)
                    self.config.task_delay(target=get_os_next_reset(), task='OpsiExplore')
            if self._config_enabled(SMART_EXPLORE_CONFIG + 'EventCleanup'):
                if not self._run_smart_explore_cleanup():
                    return True
            self._return_smart_explore_to_port()
            self._save_smart_explore_state(dict(state, phase='done', return_to_port=False))
            return True
        active = self._is_coin_replenish_active()
        if yellow_coins < preserve or active:
            target, _, _ = self._get_coin_replenish_target(yellow_coins, preserve)
            if yellow_coins < target:
                for round_index in (1, 2):
                    if state['next'][round_index] < len(SMART_EXPLORE_ROUTES[round_index]):
                        self._run_smart_explore_node(state, round_index)
                        return True
                    if round_index == 1 and self._has_round_deferred(state, 1):
                        self._start_and_run_smart_explore_retry(state, 1)
                        return True
        # 旧断点没有回港标记时也先回港；后续练级轮次不重复回港。
        if state.get('return_to_port', True) or active:
            self._return_smart_explore_to_port()
            self._save_smart_explore_state(dict(state, return_to_port=False))
            self._clear_coin_replenish_target()
            # 交回主循环检查任务切换，避免留在总览直接开始侵蚀一。
            return True
        if total_ap <= self._get_effective_cl1_ap_preserve():
            if self._try_scheduling_action_point_purchase():
                return True
            self._delay_smart_scheduling_for_ap_limit(total_ap, self._get_effective_cl1_ap_preserve())
            return True
        self._execute_hazard1_leveling(yellow_coins, total_ap, current_ap)
        return True
