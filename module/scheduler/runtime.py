"""卡片程序的调度宿主：与现有任务执行、恢复和安全检查点连接。"""
import copy
import errno
import sqlite3
from datetime import timedelta

from module.config.time_source import now
from module.persistence.database import is_busy
from module.scheduler.context import snapshot
from module.scheduler.engine import Engine, ProgramError
from module.scheduler.models import ProgramDocument
from module.scheduler.state_channel import publish
from module.scheduler.store import ProgramStore
from module.scheduler.validation import validate


class SchedulerRuntime:
    def __init__(self, script, directory=None):
        self.script, self.store = script, ProgramStore(directory)
        self.mode, self.generation = 'native', None
        self.engine, self.invocation = None, None
        self.requests, self.recovery_requested = [], False
        self.yield_reason = ''
        self.refresh_at = {}
        self.fault = ''
        self.fault_retry_at = None
        self.fault_retries = 0
        self.overlay = {}
        self.last_saved = None
        from module.scheduler.oil_control import NativeOilControl
        self.oil_control = NativeOilControl(self)

    def __deepcopy__(self, memo):
        """共享运行时宿主：持有脚本实例与调度存储，深拷贝复用同一实例。"""
        return self

    def attach(self, config):
        object.__setattr__(config, '_scheduler_runtime', self)
        object.__setattr__(config, '_scheduler_overrides', self.overlay)
        for key, value in self.overlay.items():
            object.__setattr__(config, key, value)

    def load_program(self):
        if not self.store.exists(self.script.config_name):
            if self.mode != 'native':
                raise ProgramError('正在使用的调度文档已丢失')
            return False
        current = self.store.get(self.script.config_name)
        if current['generation'] == self.generation:
            return False
        # 在所有读取和校验完成后再确认 generation，存储暂时不可用时还能重试。
        mode = current['mode']
        try:
            engine = None
            if mode != 'native':
                document = ProgramDocument.model_validate(current['active'])
                all_tasks = snapshot(self.script.config.data, {}, now())['tasks']
                result = validate(document, {t['name'] for t in all_tasks}, mode)
                if not result['valid']:
                    raise ProgramError(result['diagnostics'][0]['message'])
                persisted = self.store.persistent(self.script.config_name)
                interrupted = persisted.pop('inFlight', None)
                if interrupted:
                    outcome = {'task': interrupted, 'status': 'interrupted', 'reason': '程序重启，重新从入口判断'}
                    persisted.setdefault('records', {})['lastResult'] = outcome
                    persisted['records'].setdefault('results', {})[interrupted] = outcome
                engine = Engine(document, persisted)
        except (ProgramError, ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
            if not self.is_transient_fault(exc):
                # 无效版本应保持隔离，直到用户保存新版本；不要每轮重新校验。
                self.mode, self.generation, self.engine = mode, current['generation'], None
                self.overlay, self.invocation = {}, None
            raise
        self.mode, self.generation, self.engine = mode, current['generation'], engine
        self.overlay, self.invocation, self.last_saved = {}, None, None
        self.clear_fault()
        from module.scheduler.oil_control import NativeOilControl
        self.oil_control = NativeOilControl(self)
        self.attach(self.script.config)
        self.emit()
        return True

    def program_changed(self):
        """原调度的长等待也需要响应旁路方案的应用操作。"""
        try:
            return self.store.exists(self.script.config_name) and self.store.get(self.script.config_name)['generation'] != self.generation
        except (ValueError, TimeoutError, sqlite3.Error) as exc:
            from module.logger import logger
            logger.warning(f'读取调度方案失败，将在下次轮询重试：{exc}')
            return False

    def context(self, config=None):
        config = config or self.script.config
        context = snapshot(config.data, self.store.observations(self.script.config_name), now())
        context['requests'] = copy.deepcopy(self.requests)
        # 复用原队列实现，保留固定优先级与囤积等待的语义。
        config.get_next_task()
        business = {t['name'] for t in context['tasks']}
        # 系统恢复不能占住业务候选的首位；它由独立恢复通道派发。
        candidate = next((t for t in config.pending_task if t.command in business), None)
        context['nativeTask'] = next((t for t in context['tasks'] if candidate and t['name'] == candidate.command), None)
        waiting = next((t for t in config.waiting_task if t.command in business), None)
        future = waiting.next_run + config.hoarding if waiting else now() + timedelta(minutes=5)
        context['nativeDeadline'] = future.isoformat(sep=' ')
        from module.scheduler.context import original_order
        from module.config.config import AzurLaneConfig
        context['nativeOrder'] = [t['name'] for t in original_order(config.data, context['tasks'])]
        context['nativeDueBefore'] = (now() - config.hoarding if AzurLaneConfig.is_hoarding_task else now()).isoformat(sep=' ')
        if self.mode == 'enhance':
            pending = {t.command for t in config.pending_task}
            context['tasks'] = [t for t in context['tasks'] if t['name'] in pending]
        return context

    def emit(self):
        state = self.engine.state.model_dump() if self.engine else {'status': 'idle', 'trace': []}
        if self.fault:
            state.update(status='error', reason=self.fault)
        state.update(mode=self.mode, generation=self.generation)
        publish(state)

    def save(self, in_flight=None):
        if self.engine:
            data = self.engine.persistent()
            if in_flight:
                data['inFlight'] = in_flight
            if data != self.last_saved:
                self.store.save_persistent(self.script.config_name, data)
                self.last_saved = copy.deepcopy(data)
        self.emit()

    def wait(self, deadline):
        # 只在调度等待层轮询，游戏识别循环不使用固定休眠。
        return self.script.wait_until(min(deadline, now() + timedelta(seconds=4)))

    @staticmethod
    def is_transient_fault(error):
        if isinstance(error, sqlite3.OperationalError):
            return is_busy(error)
        return (isinstance(error, (TimeoutError, BlockingIOError))
                or isinstance(error, OSError) and (
                    error.errno in {errno.EAGAIN, errno.EBUSY, errno.EINTR, errno.ETIMEDOUT}
                    or getattr(error, 'winerror', None) in {32, 33}))

    def set_fault(self, reason, error):
        from module.logger import logger
        self.fault = reason
        if self.is_transient_fault(error):
            self.fault_retries += 1
            delay = min(300, 10 * (2 ** min(self.fault_retries - 1, 5)))
            self.fault_retry_at = now() + timedelta(seconds=delay)
            self.fault = f'{reason}；{delay} 秒后自动重试'
            logger.warning(self.fault)
        else:
            self.fault_retry_at = None
            logger.error(reason)
        self.emit()

    def clear_fault(self):
        self.fault = ''
        self.fault_retry_at = None
        self.fault_retries = 0

    def resume_dispatch(self):
        if self.fault:
            self.clear_fault()
            self.emit()

    def next_task(self):
        while True:
            try:
                if self.fault_retry_at is not None and now() < self.fault_retry_at:
                    # 暂停卡片派发，不阻塞已排队的游戏恢复，也不因轮询唤醒跳过退避。
                    if self.mode != 'native' and self.recovery_requested:
                        self.recovery_requested = False
                        return 'Restart'
                    self.wait(self.fault_retry_at)
                    continue
                self.load_program()
                self.attach(self.script.config)
                if self.mode != 'native' and self.recovery_requested:
                    self.recovery_requested = False
                    return 'Restart'
                if self.fault and self.fault_retry_at is None:
                    self.emit()
                    self.wait(now() + timedelta(seconds=5))
                    continue
                if self.mode == 'native':
                    task = self.oil_control.select()
                    self.resume_dispatch()
                    return task
                if self.engine is None:
                    raise ProgramError('调度方案未加载，请检查并重新保存')
                self.script.config.load()
                context = self.context()
                if self.mode == 'enhance' and self.engine.state.status == 'ended':
                    previous = self.engine
                    self.engine = Engine(previous.document, previous.persistent())
                    self.engine.variables = copy.deepcopy(previous.variables)
                effect = self.engine.advance(context)
                self.emit()
                if effect.kind == 'execute':
                    from module.config.config import AzurLaneConfig
                    AzurLaneConfig.is_hoarding_task = False
                    # 先提交运行标记，存储失败时不消费请求、不发布业务覆盖值。
                    self.save(effect.payload['task'])
                    self.invocation = copy.deepcopy(effect.payload)
                    self.yield_reason = ''
                    self.overlay = copy.deepcopy(effect.payload['overrides'])
                    if self.mode == 'takeover':
                        self.overlay['TaskBalancer_Enable'] = False
                    self.attach(self.script.config)
                    self.requests = [r for r in self.requests if r['task'] != effect.payload['task']]
                    self.resume_dispatch()
                    return effect.payload['task']
                if effect.kind == 'refresh':
                    names = effect.payload['resources']
                    success = self.refresh(names)
                    self.engine.resume(success)
                    self.resume_dispatch()
                    continue
                if effect.kind == 'wait':
                    from module.scheduler.engine import parse_time
                    deadline = parse_time(effect.payload['deadline'])
                    if now() >= deadline:
                        self.engine.resume()
                        # 有暂态故障时须等下一轮实际成功保存，再清除重试状态。
                        continue
                    self.save()
                    self.resume_dispatch()
                    if self.wait(deadline) is False and effect.payload.get('recheckOnConfigChange'):
                        self.engine.resume()
                elif effect.kind == 'error':
                    raise ProgramError(effect.payload['reason'])
                else:
                    self.save()
                    self.resume_dispatch()
                    self.wait(now() + timedelta(seconds=5))
            except (ProgramError, ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
                self.set_fault(f'卡片程序已停止派发：{exc}', exc)
                if self.fault_retry_at is None:
                    self.wait(now() + timedelta(seconds=5))

    def refresh(self, names):
        groups = ({'Oil', 'Coin'}, {'ActionPoint', 'YellowCoin', 'PurpleCoin'})
        expanded = set(names)
        for group in groups:
            if expanded & group:
                expanded |= group
        names = sorted(expanded)
        fresh = [n for n in names if n not in self.refresh_at or (now() - self.refresh_at[n]).total_seconds() >= 60]
        if not fresh:
            return False
        for n in fresh:
            self.refresh_at[n] = now()
        self.refresh_names, self.refresh_result = fresh, False
        previous = (getattr(self.script, '_watchdog_active', False), getattr(self.script, '_watchdog_task_start', 0),
                    getattr(self.script, '_watchdog_task_name', ''))
        import time
        self.script._watchdog_active = True
        self.script._watchdog_task_start = time.monotonic()
        self.script._watchdog_task_name = 'SchedulerRefresh'
        try:
            success = self.script.run('scheduler_refresh')
            return success is True and self.refresh_result and len(fresh) == len(names)
        finally:
            self.script._watchdog_active, self.script._watchdog_task_start, self.script._watchdog_task_name = previous

    def task_finished(self, task, success):
        if self.mode == 'native':
            self.oil_control.task_finished(task, success)
            return
        if not self.invocation or task != self.invocation['task']:
            return
        if self.yield_reason:
            status, reason = 'yielded', self.yield_reason
        elif success is True:
            status, reason = 'completed', ''
        elif success == 'scheduled_restart':
            status, reason = 'yielded', '定时重启模拟器'
        elif success == 'logged_in_elsewhere':
            status, reason = 'yielded', '账号在别处登录，已关闭模拟器等待重启'
        elif success == 'recoverable':
            status, reason = 'recoverable', ''
        else:
            status, reason = 'failed', ''
        self.engine.resume({'task': task, 'status': status, 'reason': reason, 'finishedAt': now().isoformat(sep=' ')})
        self.overlay, self.invocation = {}, None
        self.attach(self.script.config)
        self.script.config.bind(self.script.config.task)
        try:
            self.save()
        except (OSError, sqlite3.Error) as exc:
            if not self.is_transient_fault(exc):
                raise
            self.set_fault(f'卡片运行结果暂无法保存：{exc}', exc)

    def should_yield(self, config):
        if not self.invocation:
            return False
        try:
            current = self.store.get(self.script.config_name)
            if current['generation'] != self.generation:
                self.yield_reason = '调度方案已更新'
                return True
            guard = self.invocation.get('guard')
            if self.invocation.get('followOriginal'):
                config.load()
                candidate = self.context(config)['nativeTask']
                if candidate and candidate['name'] != self.invocation['task']:
                    self.yield_reason = '原计划已有其他优先任务'
                    return True
            if guard:
                config.load()
                if not self.engine.guard(guard, self.context(config)):
                    self.yield_reason = '继续条件不满足或资源需要刷新'
                    return True
        except (ProgramError, ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
            self.yield_reason = f'继续条件不可用：{exc}'
            self.set_fault(self.yield_reason, exc)
            return True
        return False

    def request(self, task):
        if task == 'Restart':
            self.recovery_requested = True
        elif not any(r['task'] == task for r in self.requests):
            self.requests.append({'task': task, 'requestedAt': now().isoformat(sep=' ')})
        return True
