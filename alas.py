import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta
from functools import partial
from types import SimpleNamespace

from module.base.blas_threads import configure_blas_threads

configure_blas_threads()


import inflection
from cached_property import cached_property

import module.config.server as server_config
from module.base.decorator import del_cached_property
from module.base.runtime_params import (
    WATCHDOG_CHECK_INTERVAL,
    WATCHDOG_TASK_TIMEOUT_DEFAULT,
    DAILY_SUMMARY_CHECK_INTERVAL,
    EMULATOR_RESTART_INTERVAL_HOURS_DEFAULT,
    RESTART_EMULATOR_OP_TIMEOUT,
)
from module.base.ssh import clear_ssh_host_key
from module.config.config import AzurLaneConfig, TaskEnd
from module.config.deep import deep_get, deep_set
from module.config.time_source import now as current_time
from module.config.utils import (
    DEFAULT_CONFIG_NAME,
    ensure_time,
    filepath_i18n,
    filepath_config,
    get_server_last_update,
    get_server_next_update,
    parse_config_name,
    read_file,
    read_run_param,
)
from module.exception import *
from module.logger import logger
from module.notify import handle_notify, notify_webui


# 缓存 i18n 任务名查找
_i18n_task_names = None


def _get_task_display_name(task_command):
    """从 i18n 获取任务的本地化显示名，找不到则返回英文名。

    Args:
        task_command (str): 任务命令名称。

    Returns:
        str: 任务的本地化显示名称或原名称。
    """
    global _i18n_task_names
    if _i18n_task_names is None:
        _i18n_task_names = {}
        try:
            # 优先使用 deploy.yaml 中配置的语言，否则默认 zh-CN
            deploy_cfg = read_file('./config/deploy.yaml')
            lang = 'zh-CN'
            if isinstance(deploy_cfg, dict):
                lang = deploy_cfg.get('Language', 'zh-CN')
        except Exception:
            lang = 'zh-CN'

        try:
            i18n_file = filepath_i18n(lang)
            if os.path.exists(i18n_file):
                with open(i18n_file, encoding='utf-8') as f:
                    data = json.load(f)
                _i18n_task_names = {
                    k: v.get('name', k)
                    for k, v in data.get('Task', {}).items()
                }
        except Exception:
            pass
    return _i18n_task_names.get(task_command, task_command)


class AzurLaneAutoScript:
    """碧蓝航线自动化脚本调度器核心类。

    负责任务调度、异常捕获与恢复、运行监护及设备管理。
    """
    stop_event: threading.Event = None

    def __init__(self, config_name=DEFAULT_CONFIG_NAME):
        """初始化调度器实例。

        Args:
            config_name (str, optional): 配置实例名称。默认为 DEFAULT_CONFIG_NAME。
        """
        logger.hr('Start', level=0)
        self.config_name = config_name
        # 跳过启动后的第一次 Restart 任务
        self.is_first_task = True
        # 任务失败计数器，key 为任务名，value 为连续失败次数
        self.failure_record = {}
        # 按任务累计已完成的模拟器重启；成功的 Restart 不代表原任务故障已解决。
        self.task_restart_record = {}
        self.task_restart_delays = {}
        self.android_restart_streak = 0
        self.android_restart_retry_at = None
        # 连续卡死/ADB 离线计数，用于判断是否需要重启模拟器
        self.consecutive_game_stuck = 0
        self.consecutive_game_not_running = 0
        self.consecutive_adb_offline = 0
        # 未预期异常连续计数，先重启游戏，连续多次才重启模拟器
        self.consecutive_unexpected_error = 0
        # ScriptError 连续计数，达到阈值后退出（代码 bug 重试无意义）
        self.script_error_count = 0
        # 上次计划重启模拟器的时间戳
        self.last_emulator_restart_time = time.monotonic()
        # 渠道服悬浮球会话标志：调度器启动/游戏重启后仅处理一次
        self._channel_float_done = False
        # 运行监护状态
        self._watchdog_stop = threading.Event()
        self._watchdog_active = False  # 仅在任务执行期间激活
        self._watchdog_thread = None
        self._watchdog_task_start = 0.0  # 当前任务开始时间（monotonic）
        self._watchdog_task_name = ''    # 当前任务名
        # 强制定时重启（运行监护主动停止模拟器）的计划中断状态：
        # 用于区分主动定时重启引起的设备断连与真实模拟器异常。
        self._scheduled_restart_lock = threading.Lock()
        self._scheduled_restart_in_progress = False
        self._scheduled_restart_pending = None
        self._scheduled_restart_done = None
        # 别处登录冷却截止时间（本地 datetime）；非 None 时在调度循环顶部等待到期后重启模拟器
        self._logged_in_elsewhere_until = None
        # 任务预热实测耗时（秒）；None 表示尚无实测，用配置 WarmupMinutes 兜底。
        # 「冷启动（模拟器曾关闭）」与「仅启动游戏（模拟器保持运行）」耗时差异大，分别记录。
        self._warmup_measured_cold_seconds = None       # 模拟器曾关闭（冷启动）
        self._warmup_measured_game_only_seconds = None  # 模拟器保持运行，仅启动游戏
        # 日报关闭时不创建线程同步原语、服务或数据库；所有对象均在启用后按需创建。
        self._daily_summary_enabled = False
        self._daily_summary_service = None
        self._daily_summary_stop = None
        self._daily_summary_thread = None
        self._daily_summary_settings_mtime = None
        self._daily_summary_settings = None

    def _get_daily_summary_service(self):
        """惰性获取实例级日报服务，避免普通运行引入额外 I/O。

        Returns:
            DailySummaryService: 日报服务实例。
        """
        if getattr(self, '_daily_summary_service', None) is None:
            from module.statistics.daily_summary import DailySummaryService

            self._daily_summary_service = DailySummaryService(self.config_name)
        return self._daily_summary_service

    @staticmethod
    def _daily_summary_settings_from_config(config):
        """从主线程已加载的配置创建日报专用只读快照。

        Args:
            config: 主配置对象。

        Returns:
            SimpleNamespace: 日报配置快照。
        """
        return SimpleNamespace(
            DailySummary_Enable=bool(
                getattr(config, 'DailySummary_Enable', False)
            ),
            DailySummary_TriggerTime=getattr(
                config, 'DailySummary_TriggerTime', '20:00'
            ),
            Emulator_PackageName=getattr(
                config, 'Emulator_PackageName', 'auto'
            ),
            Emulator_ServerName=getattr(
                config, 'Emulator_ServerName', 'disabled'
            ),
            Error_LlmApiKey=getattr(config, 'Error_LlmApiKey', ''),
            Error_LlmApiBase=getattr(config, 'Error_LlmApiBase', ''),
            Error_LlmModel=getattr(config, 'Error_LlmModel', ''),
            Error_OnePushConfig=getattr(config, 'Error_OnePushConfig', ''),
        )

    @staticmethod
    def _daily_summary_settings_from_data(data):
        """仅从配置文件数据创建日报快照，不访问调度器配置对象。

        Args:
            data (dict): 配置字典数据。

        Returns:
            SimpleNamespace: 日报配置快照。
        """
        alas = data.get('Alas') if isinstance(data, dict) else None
        if not isinstance(alas, dict):
            alas = {}

        def read(group, key, default):
            values = alas.get(group)
            return values.get(key, default) if isinstance(values, dict) else default

        return SimpleNamespace(
            DailySummary_Enable=bool(read('DailySummary', 'Enable', False)),
            DailySummary_TriggerTime=read('DailySummary', 'TriggerTime', '20:00'),
            Emulator_PackageName=read('Emulator', 'PackageName', 'auto'),
            Emulator_ServerName=read('Emulator', 'ServerName', 'disabled'),
            Error_LlmApiKey=read('Error', 'LlmApiKey', ''),
            Error_LlmApiBase=read('Error', 'LlmApiBase', ''),
            Error_LlmModel=read('Error', 'LlmModel', ''),
            Error_OnePushConfig=read('Error', 'OnePushConfig', ''),
        )

    def _check_daily_summary(self, config=None):
        """检查日报，不连接设备，也不影响调度器主流程。

        Args:
            config (SimpleNamespace, optional): 日报配置快照。默认为 None。
        """
        try:
            if config is None:
                config = self._get_daily_summary_settings()
            if not bool(getattr(config, 'DailySummary_Enable', False)):
                return
            current_server = (
                server_config.server if 'device' in self.__dict__ else None
            )
            self._get_daily_summary_service().check_due(
                config,
                current_server=current_server,
                now=current_time(),
            )
        except Exception as error:
            logger.warning(f'[日报] 调度检查失败，已忽略: {type(error).__name__}')

    def _get_daily_summary_settings(self):
        """读取最新日报设置，不重载正在执行任务的完整配置对象。

        Returns:
            SimpleNamespace: 日报配置快照。
        """
        try:
            config_path = filepath_config(self.config_name)
            modified_at = os.stat(config_path).st_mtime_ns
        except OSError:
            return self._daily_summary_settings or self._daily_summary_settings_from_data({})

        if (
            self._daily_summary_settings is not None
            and self._daily_summary_settings_mtime == modified_at
        ):
            return self._daily_summary_settings

        try:
            with open(config_path, encoding='utf-8') as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError):
            logger.warning('[日报] 读取最新配置失败，继续使用日报配置快照')
            return self._daily_summary_settings or self._daily_summary_settings_from_data({})

        self._daily_summary_settings = self._daily_summary_settings_from_data(data)
        self._daily_summary_settings_mtime = modified_at
        return self._daily_summary_settings

    def _daily_summary_interval(self):
        """日报定时线程的检查间隔（秒）。

        通过 __dict__ 读取 config，避免在守护线程里意外触发配置懒加载；
        配置尚未加载时使用兜底默认值。
        """
        config = self.__dict__.get('config')
        if config is None:
            return DAILY_SUMMARY_CHECK_INTERVAL
        return read_run_param(
            config, 'Watchdog_DailySummaryCheckInterval', DAILY_SUMMARY_CHECK_INTERVAL)

    def _daily_summary_loop(self):
        """独立检查日报时间，避免长任务或服务器等待错过触发时刻。"""
        stop_event = self._daily_summary_stop
        if stop_event is None:
            return
        try:
            while not stop_event.is_set():
                config = self._get_daily_summary_settings()
                if not bool(getattr(config, 'DailySummary_Enable', False)):
                    self._daily_summary_enabled = False
                    logger.info('[日报] 功能已关闭，停止独立定时检查')
                    return
                self._check_daily_summary(config)
                stop_event.wait(self._daily_summary_interval())
        finally:
            if self._daily_summary_thread is threading.current_thread():
                self._daily_summary_stop = None
                self._daily_summary_thread = None

    def _start_daily_summary_scheduler(self, config=None):
        """启动不依赖游戏任务的日报定时检查线程。

        Args:
            config (AzurLaneConfig, optional): 配置对象。默认为 None。

        Returns:
            bool: 启动成功或已在运行返回 True，否则返回 False。
        """
        # 只使用调用方已经持有的配置；绝不通过 self.config 触发懒加载。
        if config is None or not bool(
            getattr(config, 'DailySummary_Enable', False)
        ):
            return False
        if (
            self._daily_summary_thread is not None
            and self._daily_summary_thread.is_alive()
        ):
            return True
        settings = self._daily_summary_settings_from_config(config)
        try:
            settings_mtime = os.stat(
                filepath_config(self.config_name)
            ).st_mtime_ns
        except OSError:
            settings_mtime = None

        # 在线程启动前由主线程完成服务初始化，避免定时线程和任务线程同时创建服务。
        try:
            self._get_daily_summary_service()
        except Exception as error:
            logger.warning(f'[日报] 初始化失败，未启动定时检查: {type(error).__name__}')
            return False

        stop_event = threading.Event()
        thread = threading.Thread(
            target=self._daily_summary_loop,
            daemon=True,
            name=f'daily-summary-scheduler-{self.config_name}',
        )
        self._daily_summary_settings = settings
        self._daily_summary_settings_mtime = settings_mtime
        self._daily_summary_stop = stop_event
        self._daily_summary_thread = thread
        self._daily_summary_enabled = True
        try:
            thread.start()
        except Exception as error:
            self._daily_summary_enabled = False
            self._daily_summary_stop = None
            self._daily_summary_thread = None
            logger.warning(f'[日报] 定时检查启动失败: {type(error).__name__}')
            return False
        logger.info('[日报] 独立定时检查已启动')
        return True

    def _stop_daily_summary_scheduler(self):
        """停止日报定时检查线程。

        Returns:
            bool: 成功停止返回 True，未运行或无需停止返回 False。
        """
        stop_event = self._daily_summary_stop
        thread = self._daily_summary_thread
        if stop_event is None and thread is None:
            return False
        if stop_event is not None:
            stop_event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)
        self._daily_summary_enabled = False
        self._daily_summary_stop = None
        self._daily_summary_thread = None
        logger.info('[日报] 独立定时检查已停止')
        return True

    def _record_daily_summary_task_start(self, task: str):
        """为启用日报的实例记录任务开始，不向调度器传播存储错误。

        Args:
            task (str): 任务名称。

        Returns:
            Any: 任务运行记录 ID，失败或未启用时返回 None。
        """
        if not self._daily_summary_enabled:
            return None
        try:
            return self._get_daily_summary_service().store.record_task_start(
                self.config_name, task, current_time()
            )
        except Exception as error:
            logger.warning(f'[日报] 记录任务开始失败，已忽略: {type(error).__name__}')
            return None

    def _record_daily_summary_task_finish(
        self, run_id, success, started_at: datetime
    ):
        """记录任务结果；日报存储异常不能改变既有错误恢复逻辑。

        Args:
            run_id: 任务运行记录 ID。
            success (bool | str): 任务执行结果。
            started_at (datetime): 任务开始时间。
        """
        if run_id is None:
            return
        try:
            if success is True:
                status = 'success'
            elif success == 'recoverable':
                status = 'recoverable'
            elif success == 'scheduled_restart':
                status = 'scheduled_restart'
            elif success == 'logged_in_elsewhere':
                status = 'logged_in_elsewhere'
            else:
                status = 'failed'
            finished_at = current_time()
            duration = max(0.0, (finished_at - started_at).total_seconds())
            self._get_daily_summary_service().store.record_task_finish(
                self.config_name, run_id, finished_at, status, duration
            )
        except Exception as error:
            logger.warning(f'[日报] 记录任务结果失败，已忽略: {type(error).__name__}')

    def _deep_restart_enabled(self):
        """判断本次模拟器重启是否改用「深度重启」。

        配置 EmulatorManagement.DeepRestartAfterFailures：模拟器连续重启失败
        达到该次数后，此后每次重启都改为深度重启——结束 MuMu 全部进程
        （含后台服务与虚拟机）再重新启动。

        这是设备较差、反复重启都起不来时的最后一招逃生口，实测并不能省内存，
        所以默认 0（禁用），需要的人自己开。

        只在 MuMu12 上生效：其它模拟器没有这套进程模型，会忽略该标志。

        Returns:
            bool: True 表示本次使用深度重启。
        """
        try:
            threshold = int(self.config.EmulatorManagement_DeepRestartAfterFailures)
        except (TypeError, ValueError, AttributeError):
            return False
        if threshold <= 0:
            return False
        return self.consecutive_adb_offline >= threshold

    def _try_restart_emulator(self, planned=False, *, notify_offline=False):
        """
        尝试重启模拟器。永不放弃，一直重试。

        不再受 Error_AdbOfflineRestart 开关限制，
        超过阈值时仅增加等待间隔，不停止重试。
        优先使用已缓存的 device 对象，否则根据平台回退创建新实例。

        Args:
            notify_offline (bool): 本次由模拟器离线触发，推送尝试开始及结果。
            planned (bool): True 表示计划中的定时重启，不计入离线失败次数、
                不打印离线告警，也不触发失败退避或深度重启。

        Returns:
            bool: 重启成功返回 True，本次重启失败返回 False（调度器会继续尝试）。
        """
        if self._uses_android_virtual_display():
            # 本机 Android 虚拟屏不是可启停的模拟器；等游戏恢复，不计作重启成功。
            logger.info('[AzurPilot] Android 虚拟屏不支持重启模拟器，跳过')
            return False
        if not planned:
            self.consecutive_adb_offline += 1
            limit = int(self.config.Error_AdbOfflineThreshold)
            logger.warning(f'[AzurPilot] EmulatorNotRunningError: 连续次数 {self.consecutive_adb_offline}/{limit}')

            # 超过阈值时不放弃，仅增加等待间隔后继续重试
            if self.consecutive_adb_offline > limit:
                wait_seconds = min(300, 30 * (self.consecutive_adb_offline - limit + 1))
                logger.warning(
                    f'[AzurPilot] 已超过重启阈值 {limit}，'
                    f'等待 {wait_seconds} 秒后继续重试（永不放弃）'
                )
                time.sleep(wait_seconds)

        logger.hr('[AzurPilot] 正在重启模拟器', level=1)
        if notify_offline:
            self._notify_recoverable(
                title=f'AzurPilot <{self.config_name}> 警告',
                content=f'<{self.config_name}> 模拟器离线 - 正在尝试重启模拟器',
                webui_title=f'{self.config_name} 出了点小问题喵~',
                webui_content='模拟器离线喵 正在重启模拟器喵',
            )
        online_confirmed = False
        try:
            # 优先使用已缓存的设备对象
            device = self.__dict__.get('device', None)
            if device is None:
                # connect=False 避免在模拟器离线时先建立 ADB 连接。
                from module.device.platform import Platform
                device = Platform(self.config, connect=False)

            # 连续失败够多次就改用深度重启（结束 MuMu 全部进程）
            deep = False if planned else self._deep_restart_enabled()
            if deep:
                logger.warning(
                    f'[AzurPilot] 连续重启失败 {self.consecutive_adb_offline} 次，'
                    f'本次改用深度重启（结束 MuMu 全部进程）'
                )

            logger.info('[AzurPilot] 正在停止模拟器...')
            self._emulator_op_with_timeout(
                device.emulator_stop,
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='模拟器停止',
            )
            time.sleep(5)
            logger.info('[AzurPilot] 正在启动模拟器...')
            started = self._emulator_op_with_timeout(
                # consecutive_adb_offline 在函数开头已 +1，减 1 得到"本次之前
                # 已经连续失败过几次"；平台据此选取启动监视的等待时长，
                # 连续失败越多等得越久（60 → 90 → 120 → 180 → 300 秒），
                # 重启成功后该计数归零、等待时间随之回到 60 秒
                partial(
                    device.emulator_start,
                    deep=deep,
                    failures=0 if planned else max(0, self.consecutive_adb_offline - 1),
                ),
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='模拟器启动',
            )
            if started is False:
                logger.warning('[AzurPilot] 模拟器启动失败，将在后续恢复时重试')
                return False
            logger.info('[AzurPilot] 模拟器重启完成')

            # 清除 device 缓存，下次访问时重新建立连接
            if 'device' in self.__dict__:
                self.device.release_resource()
                del_cached_property(self, 'device')
            # 新的模拟器会话不沿用重启前的离线或游戏退出计数。
            self.consecutive_adb_offline = 0
            self.consecutive_game_not_running = 0
            # 仅在平台明确确认启动后推送成功，部分平台只尝试执行启停命令。
            online_confirmed = started
            return True
        except EmulatorOpBusy as e:
            # 上一轮的重启操作还在后台跑（很可能正在冷启动模拟器）。
            # 此时既不能停也不能再启——那会把正在进行的启动打断，正是
            # "模拟器窗口一直卡在加载、永远起不来"的成因。放弃本轮即可，
            # 后台那次操作结束后，下一轮调度自然会接手。
            logger.warning(f'[AzurPilot] 上一轮模拟器重启仍在进行，放弃本轮重启：{e}')
            online_confirmed = None
            return False
        except Exception as e:
            logger.exception_context(
                title='重启模拟器失败',
                exc=e,
                impact='模拟器仍可能处于离线状态，调度器将继续尝试。',
                action='检查模拟器进程权限、ADB 服务和模拟器管理配置。',
            )
            return False
        finally:
            if notify_offline:
                if online_confirmed is True:
                    title = '提示'
                    result = '模拟器重启成功，已重新上线'
                elif online_confirmed is False:
                    title = '警告'
                    result = '本次模拟器重启失败，调度器将继续尝试恢复'
                else:
                    title = '警告'
                    result = '本次重启未能确认模拟器上线，调度器将继续尝试恢复'
                self._notify_recoverable(
                    title=f'AzurPilot <{self.config_name}> {title}',
                    content=f'<{self.config_name}> {result}',
                    webui_title=f'<{self.config_name}> {title}',
                    webui_content=result,
                )

    def _emulator_op_with_timeout(self, func, *, timeout, operation_name):
        """带硬超时执行模拟器启停操作，防止恢复流程本身卡死。

        emulator_stop / emulator_start 底层调用 subprocess（taskkill /
        ldconsole / MuMuManager 等），正常情况下秒级完成。但若模拟器进程
        僵死或子进程管理卡住，调用可能长时间不返回。此方法在独立 daemon
        线程中执行操作，超时后抛出 TimeoutError，由外层 try/except 捕获
        并返回 False，调度器会退避重试。

        并发保护由 PlatformWindows 的启停互斥锁负责（emulator_op_exclusive）：
        超时被放弃的 worker 线程仍在真实地关闭/启动模拟器，锁由它一直持有
        到操作真正结束，因此后续任何启停请求都会抛 EmulatorOpBusy 被跳过，
        不会出现"一个线程刚发出启动命令、另一个线程随即 shutdown"的踩踏。

        Args:
            func: 无参数的可调用对象。
            timeout (int | float): 超时秒数。
            operation_name (str): 操作名称，用于日志。

        Raises:
            EmulatorOpBusy: 已有启停操作在进行（由平台层抛出），本次被跳过。
            TimeoutError: 操作超时。
            Exception: 操作本身抛出的异常会被原样向上抛出。
        """
        result = [None]
        exception = [None]

        def worker():
            try:
                result[0] = func()
            except BaseException as e:
                exception[0] = e

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        thread.join(timeout=timeout)

        if thread.is_alive():
            logger.critical(
                f'[AzurPilot] {operation_name} 超过 {timeout}s 未完成，'
                f'放弃等待（操作线程仍在后台运行并持有模拟器启停锁，'
                f'下一轮恢复会主动跳过，直到它结束）'
            )
            raise TimeoutError(
                f'{operation_name} 超过 {timeout}s 未完成'
            )

        if exception[0] is not None:
            raise exception[0]
        return result[0]

    def _start_watchdog(self):
        """启动运行监护线程。

        以下任一条件满足时启动：
        1. Error.WatchdogEnable 为 True（任务超时检测）
        2. EmulatorManagement.ScheduledEmulatorRestart 和 ForceScheduledRestart
           都为 True（强制定时重启）

        启动后各检测由对应子开关单独控制。
        """
        # 检查是否需要启动运行监护
        try:
            master_enable = bool(self.config.Error_WatchdogEnable)
        except Exception:
            master_enable = False
        try:
            force_restart = (
                bool(self.config.EmulatorManagement_ScheduledEmulatorRestart)
                and bool(self.config.EmulatorManagement_ForceScheduledRestart)
            )
        except Exception:
            force_restart = False

        if not master_enable and not force_restart:
            logger.info('[AzurPilot][监护] 无需启动运行监护（总开关和强制定时重启均未开启）')
            return

        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            logger.warning('[AzurPilot][监护] 运行监护已在运行，跳过启动')
            return
        self._watchdog_stop.clear()
        self._watchdog_thread = threading.Thread(
            target=self._watchdog_loop, daemon=True, name='alas-watchdog'
        )
        self._watchdog_thread.start()
        logger.info(
            f'[AzurPilot][监护] 运行监护已启动'
            f'（任务超时: {master_enable}, 强制定时重启: {force_restart}）'
        )

    def _stop_watchdog(self):
        """停止运行监护线程。"""
        self._watchdog_stop.set()
        if self._watchdog_thread is not None:
            self._watchdog_thread.join(timeout=5)
            self._watchdog_thread = None
        logger.info('[AzurPilot][监护] 运行监护已停止')

    def _watchdog_interval(self):
        """运行监护检查间隔（秒）。

        与 _daily_summary_interval 相同，通过 __dict__ 读取 config，
        不触发懒加载；未加载时回退兜底默认值。
        """
        config = self.__dict__.get('config')
        if config is None:
            return WATCHDOG_CHECK_INTERVAL
        return read_run_param(config, 'Watchdog_CheckInterval', WATCHDOG_CHECK_INTERVAL)

    def _watchdog_loop(self):
        """运行监护主循环：检测任务运行时间超时和强制定时重启。

        运行监护在 _start_watchdog 判断是否启动（任一检测开启即启动）。
        各检测由对应开关单独控制：

        1. 任务运行时间超时：Error.WatchdogEnable + Error.WatchdogTaskEnable
           单个任务运行超过配置的 WatchdogTaskTimeout 分钟
           → 任务逻辑死循环（如 story_skip 不断点击但剧情无法跳过）
           此时日志仍在更新，但任务无法自然退出
        2. 强制定时重启：EmulatorManagement.ScheduledEmulatorRestart +
           EmulatorManagement.ForceScheduledRestart
           到达重启间隔且当前为非敏感任务，强制重启模拟器

        恢复方式：强制杀死模拟器进程，使主线程的下次 I/O 调用失败并抛出
        异常，触发正常的异常恢复流程。
        """
        while True:
            if self._watchdog_stop.wait(self._watchdog_interval()):
                break
            if not self._watchdog_active:
                continue

            # 检查 1：强制定时重启（非敏感任务时强制中断）
            # 需要 ScheduledEmulatorRestart 和 ForceScheduledRestart 都为 True
            try:
                scheduled = bool(self.config.EmulatorManagement_ScheduledEmulatorRestart)
                force = bool(self.config.EmulatorManagement_ForceScheduledRestart)
            except Exception:
                scheduled = False
                force = False
            if scheduled and force and self._watchdog_task_name:
                # 检查当前任务是否为敏感任务
                task_name_camelize = inflection.camelize(self._watchdog_task_name)
                try:
                    sensitive = self.config.cross_get(
                        keys=f'{task_name_camelize}.Scheduler.Sensitive', default=False
                    )
                except Exception:
                    sensitive = False
                if not sensitive:
                    # 检查是否到了重启间隔
                    try:
                        interval = int(self.config.EmulatorManagement_RestartIntervalHours)
                    except Exception:
                        interval = EMULATOR_RESTART_INTERVAL_HOURS_DEFAULT
                    elapsed_hours = (time.monotonic() - self.last_emulator_restart_time) / 3600
                    if elapsed_hours >= interval:
                        logger.info(
                            f'[AzurPilot][监护] 模拟器已运行 {elapsed_hours:.1f} 小时'
                            f'（超过 {interval} 小时），开启强制定时重启，'
                            f'当前任务 `{self._watchdog_task_name}` 为非敏感任务，'
                            f'停止模拟器进程以中断任务并执行定时重启'
                        )
                        self._watchdog_recover(
                            elapsed_hours * 3600,
                            reason='force_scheduled_restart',
                            task_name=self._watchdog_task_name,
                        )
                        continue

            # 检查 2：任务运行时间超时（逻辑死循环）
            # 需要 WatchdogEnable 和 WatchdogTaskEnable 都为 True
            # 即使日志在更新，如果任务运行时间过长，说明陷入了无法
            # 自然退出的循环（如 GameTooManyClickError 被 click_record_clear
            # 绕过、地图寻路死循环等），需强制中断
            try:
                task_enable = bool(self.config.Error_WatchdogTaskEnable)
            except Exception:
                task_enable = False
            if task_enable and self._watchdog_task_start > 0:
                # 从配置读取超时阈值（分钟），0 表示禁用
                try:
                    timeout_min = int(self.config.Error_WatchdogTaskTimeout)
                except Exception:
                    timeout_min = WATCHDOG_TASK_TIMEOUT_DEFAULT
                if timeout_min > 0:
                    elapsed_task = time.monotonic() - self._watchdog_task_start
                    if elapsed_task > timeout_min * 60:
                        self._watchdog_recover(
                            elapsed_task,
                            reason='task_timeout',
                            task_name=self._watchdog_task_name,
                        )

    def _get_scheduled_restart_lock(self):
        lock = self.__dict__.get('_scheduled_restart_lock')
        if lock is None:
            lock = threading.Lock()
            self._scheduled_restart_lock = lock
        return lock

    @staticmethod
    def _is_scheduled_restart_exception(exc):
        """判断异常是否属于强制定时重启停止模拟器引起的预期中断。

        仅匹配设备断连/游戏进程消失及底层设备重试耗尽引发的中断；
        不得借计划中断标记吞掉 ScriptError、业务识别异常或未知脚本错误。
        """
        if isinstance(exc, (EmulatorNotRunningError, GameNotRunningError)):
            return True
        if isinstance(exc, RequestHumanTakeover) and not isinstance(
            exc, (MindCalculatorScanError, FleetManagementError, HardNotSatisfied)
        ):
            return True
        return False

    def _begin_scheduled_restart(self, task_name=''):
        """登记运行监护发起的强制定时重启，用于主线程识别计划中断。"""
        with self._get_scheduled_restart_lock():
            self._scheduled_restart_in_progress = True
            self._scheduled_restart_pending = {
                'task': task_name,
                'started_at': time.monotonic(),
            }
            done = threading.Event()
            self._scheduled_restart_done = done

    def _end_scheduled_restart(self, *, cancel=False):
        """结束运行监护停止模拟器阶段；未实际停止时可撤销待处理标记。"""
        with self._get_scheduled_restart_lock():
            self._scheduled_restart_in_progress = False
            if cancel:
                self._scheduled_restart_pending = None
            done = self.__dict__.get('_scheduled_restart_done')
            if done is not None:
                done.set()

    def _wait_scheduled_restart_stop(self):
        """等待运行监护的模拟器停止操作收尾，避免与主线程重启争抢启停互斥锁。"""
        done = self.__dict__.get('_scheduled_restart_done')
        if done is not None and not done.is_set():
            done.wait(timeout=RESTART_EMULATOR_OP_TIMEOUT)

    def _consume_scheduled_restart(self, exc=None):
        """原子消费待处理的定时重启计划中断标记。"""
        if self.__dict__.get('_scheduled_restart_pending') is None:
            return None
        if exc is not None and not self._is_scheduled_restart_exception(exc):
            return None
        with self._get_scheduled_restart_lock():
            pending = self.__dict__.get('_scheduled_restart_pending')
            if pending is None:
                return None
            self._scheduled_restart_pending = None
            return pending

    def _handle_scheduled_restart_interrupt(self, command, exc=None):
        """按计划中断处理强制定时重启：不保存错误日志、不计数报错、不发错误推送。"""
        self._wait_scheduled_restart_stop()
        task_name = inflection.camelize(inflection.underscore(command)) if command else 'Alas'
        logger.hr('[AzurPilot] 计划的模拟器重启', level=1)
        logger.info(
            f'[AzurPilot] 任务 `{task_name}` 因强制定时重启模拟器中断，'
            f'按正常定时重启流程重启模拟器并安排 Restart'
        )
        if self._try_restart_emulator(planned=True):
            self.last_emulator_restart_time = time.monotonic()
        else:
            logger.warning('[AzurPilot] 计划的模拟器重启失败，交由后续调度继续处理')
        self.config.task_call('Restart')
        return 'scheduled_restart'

    def _get_logged_in_elsewhere_wait_minutes(self):
        """读取别处登录后的等待分钟数，非法值回退默认值 30。"""
        try:
            minutes = int(self.config.EmulatorManagement_LoggedInElsewhereWaitMinutes)
        except (TypeError, ValueError, AttributeError):
            return 30
        if minutes < 1:
            return 1
        return min(minutes, 1440)

    def _stop_emulator_for_logged_in_elsewhere(self):
        """别处登录后立即关闭模拟器并释放当前设备连接。"""
        logger.info('[AzurPilot] 正在关闭模拟器（别处登录冷却期间不重新登录）...')
        try:
            device = self.__dict__.get('device', None)
            if device is None:
                from module.device.platform import Platform
                device = Platform(self.config, connect=False)
            self._emulator_op_with_timeout(
                device.emulator_stop,
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='模拟器停止',
            )
            logger.info('[AzurPilot] 模拟器已关闭')
            stopped = True
        except EmulatorOpBusy as e:
            logger.warning(f'[AzurPilot] 上一轮模拟器启停仍在进行，跳过本次停止：{e}')
            stopped = False
        except Exception as e:
            logger.exception_context(
                title='别处登录关闭模拟器失败',
                exc=e,
                impact='仍将进入冷却等待，到期后再尝试重启模拟器。',
                action='检查模拟器进程权限与模拟器管理配置。',
            )
            stopped = False
        finally:
            if 'device' in self.__dict__:
                try:
                    self.device.release_resource()
                except Exception:
                    pass
                del_cached_property(self, 'device')
        return stopped

    def _start_emulator_after_logged_in_elsewhere(self):
        """别处登录等待结束后重新启动模拟器并重置设备会话。"""
        logger.info('[AzurPilot] 正在重新启动模拟器...')
        try:
            device = self.__dict__.get('device', None)
            if device is None:
                from module.device.platform import Platform
                device = Platform(self.config, connect=False)
            self._emulator_op_with_timeout(
                partial(device.emulator_start, deep=False, failures=0),
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='模拟器启动',
            )
            logger.info('[AzurPilot] 模拟器重启完成')
            if 'device' in self.__dict__:
                try:
                    self.device.release_resource()
                except Exception:
                    pass
                del_cached_property(self, 'device')
            self.consecutive_adb_offline = 0
            self.consecutive_game_not_running = 0
            self.last_emulator_restart_time = time.monotonic()
            return True
        except EmulatorOpBusy as e:
            logger.warning(f'[AzurPilot] 上一轮模拟器重启仍在进行，放弃本轮启动：{e}')
            return False
        except Exception as e:
            logger.exception_context(
                title='别处登录冷却结束后启动模拟器失败',
                exc=e,
                impact='已安排 Restart 任务，后续调度将继续尝试恢复。',
                action='检查模拟器进程权限、ADB 服务和模拟器管理配置。',
            )
            return False

    def _handle_logged_in_elsewhere_interrupt(self, command, exc=None):
        """处理账号在别处登录中断：关闭模拟器、记录等待截止时间，不计入报错。"""
        task_name = inflection.camelize(inflection.underscore(command)) if command else 'Alas'
        wait_minutes = self._get_logged_in_elsewhere_wait_minutes()
        now_local = current_time()
        resume_local = now_local + timedelta(minutes=wait_minutes)
        logger.hr('[AzurPilot] 检测到账号在别处登录', level=1)
        logger.warning(
            f'[AzurPilot] 任务 `{task_name}` 检测到「您在别处登录」弹窗，'
            f'将关闭模拟器并等待 {wait_minutes} 分钟（预计 {resume_local.strftime("%Y-%m-%d %H:%M:%S")} 后重启模拟器进入游戏）'
        )
        self._stop_emulator_for_logged_in_elsewhere()
        self._logged_in_elsewhere_until = resume_local
        return 'logged_in_elsewhere'

    def _wait_logged_in_elsewhere_cooldown(self):
        """在调度循环顶部执行别处登录冷却等待，到期后重启模拟器并安排 Restart。"""
        target = self.__dict__.get('_logged_in_elsewhere_until')
        if target is None:
            return False
        while current_time() < target:
            waited = self.wait_until(target)
            if not waited:
                del_cached_property(self, 'config')
                if not getattr(self.config, 'EmulatorManagement_LoggedInElsewhereEnable', False):
                    logger.info('[AzurPilot] 别处登录等待期间该功能已关闭，提前结束等待并重启模拟器')
                    break
        self._logged_in_elsewhere_until = None
        logger.hr('[AzurPilot] 别处登录等待结束，重启模拟器进入游戏', level=1)
        self._start_emulator_after_logged_in_elsewhere()
        self.is_first_task = False
        self.config.task_call('Restart')
        del_cached_property(self, 'config')
        return True

    def _watchdog_recover(self, elapsed, reason='task_timeout', task_name=''):
        """运行监护恢复动作：强制杀死模拟器进程以中断任务。

        异常处理关闭时，任务超时只停止当前 worker，保留模拟器现场。
        强制定时重启不受异常处理开关限制，并标记为计划中断，不产生错误日志
        也不计入故障次数。
        任务陷入逻辑死循环（如 story_skip 不断点击但剧情无法跳过），
        日志仍在更新但任务无法自然退出。杀死模拟器进程会同时杀死
        atx-agent，使主线程的下次 I/O 调用因连接断开而失败并抛出异常，
        触发正常的异常恢复流程
        （EmulatorNotRunningError → _try_restart_emulator + task_call('Restart')）。

        emulator_stop() 本身也可能卡住（如 psutil 遍历缓慢或 subprocess
        不返回），因此用 _emulator_op_with_timeout 包装，超时后放弃本轮
        恢复，等待下一个阈值周期重试。

        Args:
            elapsed (float): 已经过的秒数。
            reason (str): 触发原因（'task_timeout' 或 'force_scheduled_restart'）。
            task_name (str): 当前任务名。
        """
        is_scheduled = reason == 'force_scheduled_restart'
        if not is_scheduled and not self.config.Error_HandleError:
            logger.critical(
                f'[AzurPilot][监护] 任务 `{task_name}` 运行超时，异常处理已关闭，'
                f'停止当前 AzurPilot 进程，保留模拟器现场'
            )
            # 监护在线程中执行，sys.exit() 无法结束阻塞中的任务主线程。
            os._exit(1)
            return

        if reason == 'task_timeout':
            try:
                timeout_min = int(self.config.Error_WatchdogTaskTimeout)
            except Exception:
                timeout_min = WATCHDOG_TASK_TIMEOUT_DEFAULT
            logger.critical(
                f'[AzurPilot][监护] 任务 `{task_name}` 已运行 {int(elapsed)} 秒'
                f'（超过 {timeout_min} 分钟），判定逻辑死循环，'
                f'强制杀死模拟器进程以中断任务'
            )
        elif is_scheduled:
            logger.info(
                f'[AzurPilot][监护] 任务 `{task_name}` 执行期间触发强制定时重启，'
                f'正在停止模拟器进程以中断任务'
            )
            # 更新重启时间戳，避免恢复后立即重复触发；在停止前先登记计划中断，
            # 防止主线程在 shutdown_player 尚未返回时先命中断连而被误判为报错。
            self.last_emulator_restart_time = time.monotonic()
            self._begin_scheduled_restart(task_name)
        else:
            logger.critical(
                f'[AzurPilot][监护] 检测到异常（reason={reason}），'
                f'强制杀死模拟器进程以中断任务'
            )

        cancel_scheduled = False
        try:
            from module.device.platform import Platform
            platform = Platform(self.config, connect=False)
            self._emulator_op_with_timeout(
                platform.emulator_stop,
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='[监护] 定时重启停止模拟器' if is_scheduled else '[监护] 强制停止模拟器',
            )
            if is_scheduled:
                logger.info(
                    '[AzurPilot][监护] 已停止模拟器，等待主线程按定时重启流程完成恢复'
                )
            else:
                logger.info(
                    '[AzurPilot][监护] 已强制停止模拟器，主线程的下次 I/O 调用将失败并触发恢复'
                )
        except EmulatorOpBusy as e:
            cancel_scheduled = True
            logger.warning(
                f'[AzurPilot][监护] 上一轮模拟器重启仍在进行，本次不再插手：{e}'
            )
        except TimeoutError:
            # 停止线程仍在后台运行并可能随时停掉模拟器，保留计划中断标记。
            logger.warning(
                '[AzurPilot][监护] 强制停止模拟器超时，等待下个周期重试'
            )
        except Exception as e:
            cancel_scheduled = True
            logger.warning(f'[AzurPilot][监护] 强制停止模拟器失败: {e}')
        finally:
            if is_scheduled:
                self._end_scheduled_restart(cancel=cancel_scheduled)

    def _start_emulator_after_long_wait(self):
        """
        长时间等待关闭模拟器后，显式启动模拟器。

        这是省资源功能的正常恢复路径，不受 ADB 离线重启开关和次数限制。

        Returns:
            bool: 启动成功返回 True，失败返回 False。
        """
        logger.hr('[AzurPilot] 长时间等待后启动模拟器', level=1)
        try:
            from module.device.platform import Platform

            platform = Platform(self.config, connect=False)
            if platform.emulator_instance is None:
                logger.warning('[AzurPilot] 未找到模拟器实例，无法在长时间等待后启动模拟器')
                return False

            if self._emulator_op_with_timeout(
                platform.emulator_start,
                timeout=RESTART_EMULATOR_OP_TIMEOUT,
                operation_name='长时间等待后启动模拟器',
            ):
                logger.info('[AzurPilot] 长时间等待后模拟器启动完成')
                if 'device' in self.__dict__:
                    self.device.release_resource()
                    del_cached_property(self, 'device')
                return True

            logger.warning('[AzurPilot] 长时间等待后启动模拟器失败，继续调度恢复流程')
            return False
        except EmulatorOpBusy as e:
            # 与 _try_restart_emulator 同理：已有启停操作在跑时不要插队，
            # 否则会打断对方正在进行的冷启动
            logger.warning(f'[AzurPilot] 已有模拟器启停操作在进行，跳过本次启动：{e}')
            return False
        except Exception as e:
            logger.warning(f'[AzurPilot] 长时间等待后启动模拟器失败，继续调度恢复流程: {e}')
            return False

    def _warmup_lead_seconds(self, cold):
        """按场景计算任务预热提前量（秒）。

        有实测记录时用「上次实测 + 2 分钟」，否则回退配置 Optimization.WarmupMinutes。
        预留 2 分钟余量，使游戏就绪后仅空转约 2 分钟：既不会延误任务，也不过度提前空转。

        Args:
            cold (bool): True 为冷启动场景（模拟器曾关闭），False 为仅启动游戏。

        Returns:
            int: 提前量（秒）。
        """
        measured = (
            self._warmup_measured_cold_seconds if cold
            else self._warmup_measured_game_only_seconds
        )
        if measured:
            return measured + 120
        minutes = int(getattr(self.config, 'Optimization_WarmupMinutes', 15) or 15)
        return max(minutes, 1) * 60

    @staticmethod
    def _warmup_duration_text(seconds):
        """把秒数格式化为人类可读的耗时文本，如 '3 分 15 秒'。

        Args:
            seconds (int | float): 耗时秒数。

        Returns:
            str: 格式化后的耗时文本。
        """
        seconds = max(0, int(seconds))
        h, m = divmod(seconds, 3600)
        m, s = divmod(m, 60)
        if h:
            return f'{h} 小时 {m} 分 {s} 秒'
        if m:
            return f'{m} 分 {s} 秒'
        return f'{s} 秒'

    def _warmup_prestart(self, *, cold):
        """同步执行任务预热：启动资源 → 建立设备连接 → 启动并登录到主界面。

        整段收敛异常、绝不外抛：失败（返回 False）由调用方走与现状一致的
        task_call('Restart') 兜底恢复，避免落入 loop() 全局兜底触发的
        「全模拟器重启 + 指数退避」，把刚启动/登录一半的模拟器再杀一遍。

        Args:
            cold (bool): True 为冷启动场景（模拟器此前已关闭，需先启动模拟器）；
                调用前其 device 缓存应已被删除，此方法负责重建并等待 ADB 就绪。

        Returns:
            bool: 预热成功（资源已启动并登录到主界面）返回 True，失败返回 False。
        """
        from module.device.device import Device
        from module.handler.login import LoginHandler

        start = current_time()
        try:
            if cold:
                if not self._start_emulator_after_long_wait():
                    return False
            # 构建 device：优先复用已缓存的实例（cached_property 已缓存时不再执行
            # getter）；冷启动场景 device 已被删除，须直接构造 Device 并写回缓存，
            # 供 loop() 与后续任务复用。切勿在此触发 self.device 属性——其 getter
            # 在初始化失败时会 exit(1) 杀死调度器，而这里应返回 False 走 Restart 兜底。
            if 'device' in self.__dict__:
                device = self.device
                device.config = self.config  # 防旧缓存持有重载前的 config
            else:
                device = Device(config=self.config)
                self.__dict__['device'] = device
            # 与 Restart 任务一致的耐性启动与登录流程（含重试、观察、登录宽容时间）
            LoginHandler(self.config, device=device).app_restart()
            seconds = (current_time() - start).total_seconds()
            attr = (
                '_warmup_measured_cold_seconds' if cold
                else '_warmup_measured_game_only_seconds'
            )
            setattr(self, attr, seconds)
            logger.hr('[预热] 提前启动完成（模拟器/游戏 + 登录成功）', level=2)
            logger.info(
                f'[预热] 本次启动耗时 {self._warmup_duration_text(seconds)}，'
                f'下次该场景将提前 {self._warmup_duration_text(seconds + 120)} 启动'
            )
            return True
        except Exception as e:
            logger.warning(f'[预热] 任务预热失败，回退到 Restart 恢复: {e}')
            return False

    @cached_property
    def config(self):
        try:
            config = AzurLaneConfig(config_name=self.config_name)
            runtime = self.__dict__.get('_program_runtime')
            if runtime is not None:
                # 维护恢复发生在选任务之前，重载后的配置也必须接入系统通道。
                runtime.attach(config)
            return config
        except RequestHumanTakeover:
            logger.error_context(
                title='配置初始化需要人工介入',
                reason='配置加载或配置校验未通过，自动修复无法继续。',
                impact='调度器无法启动。',
                action='检查配置文件和最近一次错误堆栈，修正配置后重新启动。',
                level=50,
            )
            exit(1)
        except Exception as e:
            logger.exception_context(
                title='配置初始化失败', exc=e,
                impact='调度器无法启动。',
                action='检查 config 目录中的配置格式、参数名称和文件权限。',
                level=50,
            )
            exit(1)

    @cached_property
    def device(self):
        try:
            from module.device.device import Device
            # 调度器统一管理模拟器恢复，避免设备初始化再嵌套一轮启动重试。
            device = Device(config=self.config, auto_start_emulator=False)
            return device
        except EmulatorNotRunningError as e:
            if self.__dict__.get('_scheduled_restart_pending') is not None:
                raise
            if self.config.Error_HandleError:
                # loop() 会在 run() 之前初始化设备，同样必须遵守敏感任务保护。
                self._check_sensitive_exit(self.config.task.command, e)
                raise
            logger.error_context(
                title='设备离线且自动恢复已关闭',
                reason='初始化设备时无法建立连接，Error.HandleError 已禁用。',
                impact='调度器停止运行，不会启动或重启模拟器。',
                action='手动恢复设备连接后重新启动，或启用错误处理。',
                exc=e,
                level=50,
            )
            exit(1)
        except RequestHumanTakeover as exc:
            logger.error_context(
                title='设备初始化需要人工介入',
                reason=str(exc) or '设备连接或设备参数校验未通过，自动修复无法继续。',
                impact='调度器无法控制模拟器。',
                action='确认模拟器已启动、ADB 可用且分辨率为 1280x720，然后重新启动。',
                level=50,
            )
            exit(1)
        except Exception as e:
            logger.exception_context(
                title='设备初始化失败', exc=e,
                impact='调度器无法控制模拟器。',
                action='检查模拟器、ADB 连接和当前截图/控制方案配置。',
                level=50,
            )
            exit(1)

    @cached_property
    def checker(self):
        try:
            from module.server_checker import ServerChecker
            checker = ServerChecker(server=self.config.Emulator_ServerName)
            return checker
        except Exception as e:
            logger.exception_context(
                title='服务器状态检查器初始化失败', exc=e,
                impact='无法判断服务器维护状态，调度器无法继续。',
                action='检查网络连接、服务器配置和相关依赖后重新启动。',
                level=50,
            )
            exit(1)

    def _is_strict_restart(self, command):
        """统一任务异常和调度结果的敏感任务停机条件。

        Args:
            command (str): 任务命令名称。

        Returns:
            bool: 是否属于严格重启模式下的敏感任务。
        """
        task_name = inflection.camelize(command)
        return self.config.Error_StrictRestart and self.config.cross_get(
            keys=f'{task_name}.Scheduler.Sensitive', default=False
        )

    def _notify_recoverable(self, title, content, webui_title, webui_content):
        """
        推送可自动恢复的错误（OnePush 手机渠道 + 本地启动器双通道）。

        游戏未运行、模拟器离线、卡死这类错误调度器会自行重启恢复，但每次
        发生都推送会在无人值守时形成轰炸。低推送量模式下整体跳过，只在日志
        中留痕；需要人工介入的错误不经过本方法，不受该模式影响。

        Args:
            title (str): OnePush 推送标题。
            content (str): OnePush 推送正文。
            webui_title (str): 本地启动器通知标题。
            webui_content (str): 本地启动器通知正文。

        Returns:
            bool: True 表示已推送，False 表示被低推送量模式跳过。
        """
        if self.config.Error_LowPushMode:
            logger.info(f'[AzurPilot] 低推送量模式：跳过可恢复错误的推送 - {title}')
            return False
        handle_notify(
            self.config.Error_OnePushConfig,
            title=title,
            content=content,
        )
        notify_webui(
            self.config_name,
            title=webui_title,
            content=webui_content,
        )
        return True

    def _check_sensitive_exit(self, command, error):
        """
        严格重启模式下，敏感任务出错时直接退出。

        敏感任务出错时不做任何重启或恢复，完全停止 Alas 运行。

        Args:
            command (str): 任务方法名（下划线形式，如 opsi_cross_month）。
            error (Exception): 触发的异常对象。

        Returns:
            bool: True 表示已退出（不会返回），False 表示非敏感任务，继续原有逻辑。
        """
        task_name = inflection.camelize(command)
        if not self._is_strict_restart(command):
            return False

        logger.error_context(
            title=f'敏感任务失败，禁止自动重启（{task_name}）',
            reason=f'任务抛出了 {type(error).__name__}，且该任务被配置为重启敏感任务。',
            impact='为避免状态或数据损坏，AzurPilot 将停止运行。',
            action='查看错误现场并手动确认游戏状态；修复配置或根因后再启动。',
            exc=error,
            level=50,
        )
        handle_notify(
            self.config.Error_OnePushConfig,
            title=f"AzurPilot <{self.config_name}> 敏感任务出错",
            content=f"<{self.config_name}> 敏感任务 `{task_name}` 出错，AzurPilot 已停止运行\n{error}",
        )
        notify_webui(
            self.config_name,
            title=f"敏感任务 {task_name} 出错喵！AzurPilot 已停止喵！",
            content=f"因为 {task_name} 是敏感任务，出错后不会重启喵~\n{error}",
        )
        exit(1)

    def handle_channel_float(self):
        """处理渠道服（4399）启动悬浮球（每个会话仅一次）。

        调度器启动或游戏重启后的首个主界面回合中检测并处理悬浮球；
        处理后本会话不再重复检查，直至调度器重启或游戏再次重启。
        """
        from module.handler.channel_float import ChannelFloatHandler

        if ChannelFloatHandler(self.config, self.device).run():
            self._channel_float_done = True

    def _check_error_recovery(self, command, error):
        """异常处理关闭时保留错误现场并退出，禁止进入自动恢复分支。"""
        if self.config.Error_HandleError:
            return

        logger.exception_context(
            title='异常处理已关闭，停止运行', exc=error,
            impact='当前 AzurPilot 进程将退出，不会自动重启游戏或模拟器。',
            action='查看错误日志和截图，手动处理后重新启动任务；如需自动恢复，请启用异常处理。',
            level=50,
        )
        try:
            self.save_error_log()
        except Exception as save_error:
            logger.warning(f'[AzurPilot] 保存错误日志失败: {save_error}')
        if command is not None:
            self._check_sensitive_exit(command, error)
        exit(1)

    def run(self, command, skip_first_screenshot=False):
        """任务调用边界同时隔离资源归因，恢复和清油调用各自拥有独立记录。"""
        from module.statistics.resource_flow import task_session
        from module.campaign.recovery import campaign_recovery_scope
        recovery = self.__dict__.get('_campaign_recovery')
        if recovery is not None and inflection.underscore(command) not in (
                'restart', inflection.underscore(recovery.runner.config.task.command)):
            logger.info('[战役续接] 已切换到其他任务，丢弃原关卡续接凭据')
            self._campaign_recovery = None
        try:
            with task_session(self.config_name, inflection.camelize(inflection.underscore(command))), \
                    campaign_recovery_scope(self):
                return self._run(command, skip_first_screenshot)
        finally:
            # 任务边界落库，避免切任务或异常退出时丢掉最后一批观测。
            try:
                from module.persistence.write_queue import write_queue
                write_queue.flush(timeout=5)
            except Exception as error:
                logger.warning('[存储队列] 任务边界刷新失败：%s', type(error).__name__)

    def _run(self, command, skip_first_screenshot=False):
        """
        执行指定任务命令，捕获异常并决定后续行为。

        根据异常类型自动判断：重启游戏、重启模拟器、请求人工介入或直接终止。
        关闭 Error.HandleError 时，需要自动恢复的错误改为保存现场并退出。
        严格重启模式下，敏感任务出错时直接停止，不做任何重启。

        普通任务执行前会进行一次截图（除非 skip_first_screenshot=True）。Restart 在启动游戏前不截图，
        避免 Android 虚拟屏尚无首帧时因截图失败而阻断 app_restart()。

        Args:
            command (str): 任务方法名（驼峰转下划线后的形式）。
            skip_first_screenshot (bool): 是否跳过执行前的首次截图。

        Returns:
            bool | str:
                True — 任务成功完成。
                False — 不可恢复的失败，计入连续失败限制。
                'recoverable' — 可恢复的失败，不计入连续失败限制。
                'scheduled_restart' — 定时重启模拟器引起的计划中断，不算成功也不计入故障。
                'logged_in_elsewhere' — 检测到别处登录弹窗，已关闭模拟器等待冷却后重启。
                'fleet_rotation_blocked' — 换船失败，保留记录与游戏现场，不自动重试。
        """
        from module.runtime.preview import set_task
        command = inflection.underscore(command)
        self._storage_statistics_failed = False
        self._os_zone_locked_failed = False
        self._war_archives_entrance_failed = False
        set_task(inflection.camelize(command))
        # 会话按任务隔离；换船入口恢复持久扫描计时，不因任务重开而重扫。
        rotation_context = self.__dict__.setdefault('_fleet_rotation_context', {})
        if rotation_context.get('task') != inflection.camelize(command):
            rotation_context.clear()
            rotation_context['task'] = inflection.camelize(command)
        try:
            # 外部任务仍在同一 run/loop 边界内，但不能先操作 AL 的截图或输入。
            if command == 'phone_maa':
                return self.phone_maa()
            # Restart 的职责就是把游戏从“未运行/未出首帧”恢复起来。
            # Android 虚拟屏在没有实际内容提交前不会产生可读帧；若这里先截图，
            # screencap 会 no-frame，导致永远执行不到 restart() -> app_restart()。
            if not skip_first_screenshot and command != 'restart':
                self.device.screenshot()
            # 游戏重启后悬浮球会再次显示，重置会话标志
            if command == 'restart':
                logger.info('[AzurPilot] 游戏重启，重置渠道服悬浮球处理状态')
                self._channel_float_done = False
            # Restart 只重置标志，留待重启后的首个主界面回合处理悬浮球。
            elif not self._channel_float_done:
                recovery = self.__dict__.get('_campaign_recovery')
                if recovery is not None and recovery.ready \
                        and command == inflection.underscore(recovery.runner.config.task.command):
                    logger.info('[战役续接] 先接管保留关卡，渠道悬浮球检查留待主界面任务')
                else:
                    self.handle_channel_float()
            recovery = self.__dict__.get('_campaign_recovery')
            if recovery is not None and command != 'restart':
                self._campaign_recovery = None
                if recovery.ready and recovery.matches(self.config):
                    self._resuming_campaign_recovery = recovery
                    try:
                        recovery.resume(self.config, self.device)
                    finally:
                        self._resuming_campaign_recovery = None
                    return True
                logger.warning('[战役续接] 重启未完成、凭据过期或配置已改变，回退原任务流程')
            self.__getattribute__(command)()
            return True
        except StorageStatisticsError as e:
            logger.error(str(e))
            self._storage_statistics_failed = True
            return False
        except OSZoneLockedError:
            logger.warning(f'[AzurPilot] 任务 `{command}` 遇到海域未解锁: 未完成开荒，请使用每月开荒')
            self._os_zone_locked_failed = True
            self.config.task_delay(server_update=True)
            return False
        except WarArchivesEntranceNotFoundError as e:
            logger.warning(f'[作战档案] 未能定位活动 {e}，延后 30 分钟，不重启')
            self.config.task_delay(minute=30)
            self._war_archives_entrance_failed = True
            return False
        except FleetRotationBlocked as e:
            logger.error(f'[智能换船] 本次未完成：{e}。保留现有编队和待恢复记录，不重试或重启游戏；请检查后再运行。')
            return 'fleet_rotation_blocked'
        except (MindCalculatorScanError, FleetManagementError) as e:
            logger.error_context(
                title=('舰队管理未完成' if isinstance(e, FleetManagementError) else
                       '共享船坞扫描未完成'),
                reason=str(e), exc=e,
                impact=('本次舰队任务结束，不重启模拟器或重复换船；已操作但未核验的舰队参考记录会失效。'
                        if isinstance(e, FleetManagementError) else
                        '本次扫描结束，保留上次完整舰船清单，不重启模拟器。'),
                action=('查看错误截图和游戏提示，核对当前编队后再启动任务。'
                        if isinstance(e, FleetManagementError) else
                        '查看错误截图和具体原因，确认船坞布局及控制方式后重新启动扫描。'),
                level=50,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)
            return False
        except TaskEnd:
            return True
        except GameLoggedInElsewhereError as e:
            return self._handle_logged_in_elsewhere_interrupt(command, e)
        except GameNotRunningError as e:
            if self._consume_scheduled_restart(e) is not None:
                return self._handle_scheduled_restart_interrupt(command, e)
            self._check_error_recovery(command, e)
            # 游戏未运行先重启游戏；反复退出说明仅重启游戏未能恢复环境。
            logger.error_context(
                title='游戏进程未运行',
                reason='任务执行前未检测到碧蓝航线游戏进程。',
                impact='当前任务跳过，调度器将自动安排 Restart 任务。',
                action='通常无需处理；若反复发生，请检查游戏包名、模拟器状态和登录流程。',
                exc=e,
                level=30,
                # 预期恢复路径仅保留异常摘要，避免堆栈淹没后续重启日志。
                with_traceback=False,
            )
            self._check_sensitive_exit(command, e)
            if self.config.Error_GameStuckRestart:
                self.consecutive_game_not_running += 1
                limit = int(self.config.Error_GameStuckThreshold)
                logger.warning(
                    f'[AzurPilot] GameNotRunningError: '
                    f'{self.consecutive_game_not_running}/{limit}'
                )
                if self.consecutive_game_not_running >= limit:
                    logger.warning('[AzurPilot] 游戏反复退出，正在重启模拟器恢复运行环境...')
                    # 游戏尚未恢复运行，不能据此认定当前业务任务故障。
                    if self._try_restart_emulator():
                        self.consecutive_game_not_running = 0
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 游戏未运行 - 将自动重启游戏",
                webui_title=f" <{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> 游戏未运行喵 将自动重启游戏喵~",
            )
            self.config.task_call('Restart')
            return 'recoverable'
        except (GameStuckError, GameTooManyClickError) as e:
            self._check_error_recovery(command, e)
            # 游戏卡住或点击过多，尝试重启游戏；连续卡死则重启模拟器
            logger.error_context(
                title='游戏状态无法推进',
                reason='截图状态在限定时间内没有变化，或同一按钮被连续点击过多。',
                impact='当前任务已中断，将尝试重启游戏；重复发生时会重启模拟器。',
                action='确认模拟器没有被手动操作，检查截图方案、游戏分辨率和资源版本。',
                exc=e,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)

            if self.config.Error_GameStuckRestart:
                self.consecutive_game_stuck += 1
                limit = int(self.config.Error_GameStuckThreshold)
                logger.warning(f'[AzurPilot] GameStuckError: {self.consecutive_game_stuck}/{limit}')
                if self.consecutive_game_stuck >= limit:
                    logger.warning('[AzurPilot] 游戏卡住次数过多，正在重启模拟器...')
                    if self._restart_emulator_for_task(command):
                        self.consecutive_game_stuck = 0
                        self.config.task_call('Restart')
                        return 'recoverable'

            logger.warning(f'[AzurPilot] 游戏卡住，{self.device.package} 将在10秒后重启')
            logger.warning('[AzurPilot] 如果您正在手动操作，请停止 AzurPilot')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 游戏卡住 - 将自动重启游戏",
                webui_title=f"<{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> 游戏卡住 将自动重启游戏喵~",
            )
            self.config.task_call('Restart')
            self.device.sleep(10)
            return 'recoverable'
        except GameBugError as e:
            self._check_error_recovery(command, e)
            # 游戏客户端 bug，重启游戏修复
            logger.error_context(
                title='游戏客户端发生异常',
                reason='检测到碧蓝航线客户端的异常状态。',
                impact='当前任务已中断，正在重启游戏尝试恢复。',
                action='等待自动重启；若反复出现，请更新游戏和 AzurPilot，并保留错误现场。',
                exc=e,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)
            logger.warning('[AzurPilot] 碧蓝航线游戏客户端发生错误，AzurPilot 无法处理')
            logger.warning(f'[AzurPilot] 正在重启 {self.device.package} 以修复问题')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 游戏客户端错误 - 将自动重启游戏",
                webui_title=f"<{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> 游戏客户端错误 将自动重启游戏喵~",
            )
            self.config.task_call('Restart')
            self.device.sleep(10)
            return 'recoverable'
        except GamePageUnknownError as e:
            self._check_error_recovery(command, e)
            logger.info('[AzurPilot] 游戏服务器可能正在维护或网络连接中断，正在检查服务器状态')
            self.checker.check_now()
            if self.checker.is_available():
                # 服务器可用但页面未知，尝试重启游戏恢复
                logger.error_context(
                    title='无法识别游戏页面',
                    reason='服务器可用，但当前截图不符合任何已知游戏页面。',
                    impact='当前任务中断，将尝试重启游戏恢复。',
                    action='确认游戏版本、服务器和分辨率；若更新后出现，请更新 AzurPilot 资源。',
                    exc=e,
                )
                self.save_error_log()
                self._check_sensitive_exit(command, e)
                logger.warning('[AzurPilot] 无法识别游戏页面，尝试重启游戏恢复')
                self._notify_recoverable(
                    title=f"AzurPilot <{self.config_name}> 警告",
                    content=f"<{self.config_name}> 无法识别页面 - 将自动重启游戏",
                    webui_title=f"<{self.config_name}> 发出了警告喵！",
                    webui_content=f"<{self.config_name}> 无法识别页面 将自动重启游戏喵~",
                )
                self.config.task_call('Restart')
                return 'recoverable'
            else:
                self.checker.wait_until_available()
                return False
        except ScriptError as e:
            self._check_error_recovery(command, e)
            # 代码 bug，先重试3次再退出
            self.script_error_count += 1
            logger.exception_context(
                title=f'任务脚本执行失败（第 {self.script_error_count}/3 次）', exc=e,
                impact='当前任务无法继续，将尝试重启恢复。',
                action='根据堆栈定位脚本错误；如果是新版本回归，请提交错误日志和截图。',
                level=50,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)

            if self.script_error_count >= 3:
                logger.error_context(
                    title='ScriptError 重试次数已达上限',
                    reason=f'脚本错误已连续发生 {self.script_error_count} 次，可能是代码 bug。',
                    impact='重试无意义，AzurPilot 将退出。',
                    action='查看错误现场中的 log.txt 和截图，修复代码后重新启动。',
                    level=50,
                )
                handle_notify(
                    self.config.Error_OnePushConfig,
                    title=f"AzurPilot <{self.config_name}> 崩溃",
                    content=f"<{self.config_name}> ScriptError (连续 {self.script_error_count} 次)",
                )
                notify_webui(
                    self.config_name,
                    title=f"出大问题了喵！{self.config_name}崩溃了喵！",
                    content=f"因为 ScriptError 连续 {self.script_error_count} 次喵！",
                )
                exit(1)

            logger.warning(f'[AzurPilot] ScriptError 第 {self.script_error_count}/3 次，尝试重启恢复')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> ScriptError - 将尝试重启恢复 ({self.script_error_count}/3)",
                webui_title=f"<{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> ScriptError 将尝试重启恢复喵~",
            )
            self.config.task_call('Restart')
            return 'recoverable'
        except EmulatorNotRunningError as e:
            if self._consume_scheduled_restart(e) is not None:
                return self._handle_scheduled_restart_interrupt(command, e)
            self._check_error_recovery(command, e)
            # 模拟器离线或死机，尝试自动重启，永不退出
            logger.error_context(
                title='模拟器连接中断',
                reason='任务执行期间无法访问模拟器或 ADB 设备。',
                impact='当前任务中断，系统将尝试重启模拟器。',
                action='确认模拟器进程和 ADB 服务正常；连续失败时检查端口、代理和模拟器保活设置。',
                exc=e,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)
            # 始终尝试重启模拟器，即使失败也不退出
            self._try_restart_emulator(notify_offline=True)
            self.config.task_call('Restart')
            return 'recoverable'
        except RequestHumanTakeover as e:
            if self._consume_scheduled_restart(e) is not None:
                return self._handle_scheduled_restart_interrupt(command, e)
            self._check_error_recovery(command, e)
            # 几乎所有报错都应通过重启模拟器/游戏解决，不再直接终止
            logger.error_context(
                title='任务需要人工介入（将尝试自动恢复）',
                reason='当前状态无法由自动化流程安全判断或修复。',
                impact='调度器将尝试重启模拟器恢复，而非直接终止。',
                action='查看错误现场和堆栈；若自动恢复失败，再手动处理。',
                level=50,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)
            # 尝试通过重启模拟器恢复
            logger.warning('[AzurPilot] RequestHumanTakeover: 尝试通过重启模拟器恢复')
            self._restart_emulator_for_task(command)
            self.config.task_call('Restart')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 需要人工介入 - 正在尝试自动重启恢复",
                webui_title=f"{self.config_name} 出了点小问题喵~",
                webui_content=f"遇到需要人工介入的问题喵 正在尝试自动重启恢复喵",
            )
            return 'recoverable'
        except AutoSearchSetError as e:
            self._check_error_recovery(command, e)
            # 自动搜索设置失败，尝试重启游戏恢复
            logger.error_context(
                title='自动搜索设置失败',
                reason='无法将游戏切换到所需的自动搜索状态。',
                impact='当前任务中断，将尝试重启游戏恢复。',
                action='检查编队、关卡限制和游戏页面；确认后手动设置自动搜索并重新启动。',
                exc=e,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)
            logger.warning('[AzurPilot] 自动搜索设置失败，尝试重启游戏恢复')
            self.config.task_call('Restart')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 自动搜索设置失败 - 将自动重启游戏",
                webui_title=f"<{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> 自动搜索设置失败 将自动重启游戏喵~",
            )
            return 'recoverable'
        except Exception as e:
            self._check_error_recovery(command, e)
            # 未预期异常，先重启游戏，连续多次失败才重启模拟器
            logger.exception_context(
                title=f'任务执行发生未处理异常（{command}）', exc=e,
                impact='当前任务无法确认执行结果，调度器将尝试重启恢复。',
                action='查看错误现场中的 log.txt、截图和完整堆栈，确认是否需要更新资源或提交问题。',
                level=50,
            )
            self.save_error_log()
            self._check_sensitive_exit(command, e)

            self.consecutive_unexpected_error += 1
            limit = int(self.config.Error_GameStuckThreshold)
            if self.consecutive_unexpected_error >= limit:
                # 连续多次未预期异常，说明重启游戏无法解决，重启模拟器
                logger.warning(
                    f'[AzurPilot] 未处理异常连续 {self.consecutive_unexpected_error}/{limit} 次，'
                    f'重启模拟器恢复'
                )
                self._restart_emulator_for_task(command)
                self.consecutive_unexpected_error = 0
            else:
                # 首次或前几次异常，先尝试重启游戏（较轻的恢复）
                logger.warning(
                    f'[AzurPilot] 未处理异常 {self.consecutive_unexpected_error}/{limit} 次，'
                    f'先尝试重启游戏恢复'
                )
            self.config.task_call('Restart')
            self._notify_recoverable(
                title=f"AzurPilot <{self.config_name}> 警告",
                content=f"<{self.config_name}> 发生异常 - 正在尝试自动重启恢复",
                webui_title=f"<{self.config_name}> 发出了警告喵！",
                webui_content=f"<{self.config_name}> 发生异常 正在尝试自动重启恢复喵~",
            )
            return 'recoverable'
        finally:
            set_task(None)

    def cleanup_error_logs(self, folder_path):
        """
        按过期天数清理错误现场目录。

        过期条目按「错误日志 - 过期错误日志处理方式」归置：直接删除、
        拷贝备份（``bak/<时间戳>/``）或压缩备份
        （``bak/<日期范围>_<实例名>.<压缩后缀>``，格式由「压缩格式」决定）。
        ``bak`` 目录不参与扫描，不会被重复处理。清理是尽力而为的：
        单个条目失败只记警告，不让清理本身的异常盖掉正在处理的错误。

        Args:
            folder_path (str): 错误日志根目录，即 ``./log/error/<实例名>``。

        Returns:
            int: 处理的现场目录数量。
        """
        from module.base import archive

        days = archive.read_days(
            self.config, 'Error_SaveErrorRetentionDays', default=0)
        if days <= 0 or not os.path.isdir(folder_path):
            return 0

        now = time.time()
        deadline = days * 86400
        expired = []
        try:
            names = os.listdir(folder_path)
        except OSError as e:
            logger.warning(f'[AzurPilot] 读取错误日志目录失败 {folder_path}: {e}，本次跳过清理')
            return 0
        for name in names:
            if name == 'bak':
                continue
            folder = os.path.join(folder_path, name)
            if not os.path.isdir(folder):
                continue
            try:
                older = now - os.path.getmtime(folder) >= deadline
            except OSError:
                continue
            if older:
                expired.append(folder)

        if not expired:
            return 0

        method = archive.read_method(
            self.config, 'Error_SaveErrorBackUpMethod', default='zip')
        zip_method = archive.read_zip_method(
            self.config, 'Error_SaveErrorZipMethod', default='zip')
        handled = archive.expire(
            expired, os.path.join(folder_path, 'bak'), method, zip_method,
            self.config_name)

        if handled:
            logger.info(
                f'[AzurPilot] 已处理 {handled} 个超过 {days} 天的错误日志'
                f'（{method}），备份目录 log/error/{self.config_name}/bak')
        return handled

    def _log_source_watermark(self, cached=False):
        """来源标记始终启用；导入或线程启动失败均不影响原流程。"""
        try:
            from module.base.log_watermark import start_log_watermark
            start_log_watermark(cached=cached)
        except Exception:
            logger.debug('[来源水印] 无法启动，已跳过')

    def save_error_log(self):
        """
        保存错误现场：最近截图和日志文件到 ./log/error/<config-name>/<timestamp>/。

        同时触发 LLM 错误分析（如果启用）。
        """
        import pathlib
        from module.base.utils import save_image
        from module.handler.sensitive_info import (handle_sensitive_image,
                                                   handle_sensitive_logs)

        initial_log_file = getattr(logger, 'log_file', None)
        # LLM 错误分析放在最前面，避免后续截图保存时二次崩溃导致分析未执行
        try:
            if hasattr(self, 'config') and getattr(self.config, 'Error_LlmAnalysis', False):
                from module.llm import analyze_exception
                import sys
                _, exc_value, _ = sys.exc_info()
                if exc_value is not None:
                    analyze_exception(self.config, exc_value)
        except Exception as e:
            logger.exception_context(
                title='LLM 错误分析失败',
                exc=e,
                impact='不影响任务恢复，但本次错误不会生成 LLM 分析结果。',
                action='检查 LLM API 配置、网络和配额；直接根据错误现场排查。',
                level=30,
            )

        if getattr(self.config, 'Error_SaveError', False):
            config_folder = pathlib.Path(f"./log/error/{self.config_name}")
            folder = config_folder.joinpath(str(int(time.time() * 1000)))
            folder.mkdir(parents=True, exist_ok=True)
            self._log_source_watermark(cached=True)
            logger.warning(f'[AzurPilot] 保存错误日志: {folder}')

            try:
                # 只在已经初始化了设备时才尝试保存截图，避免按需初始化时二次崩溃
                if 'device' in self.__dict__:
                    for data in self.device.screenshot_deque:
                        image_time = datetime.strftime(data['time'], '%Y-%m-%d_%H-%M-%S-%f')
                        image = handle_sensitive_image(data['image'])
                        save_image(image, f'{folder}/{image_time}.png')
            except Exception as e:
                logger.error(f"[AzurPilot] 保存错误截图失败: {e}")

            try:
                active_log_file = logger.log_file
                with open(active_log_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                if initial_log_file and initial_log_file != active_log_file:
                    # 保存期间轮转时，触发归档的异常可能仍在前一个文件。
                    try:
                        with open(initial_log_file, 'r', encoding='utf-8') as f:
                            lines = f.readlines() + lines
                    except (OSError, UnicodeError) as e:
                        logger.warning(f'[AzurPilot] 无法读取轮转前的日志，继续保存当前日志: {e}')
                start = 0
                for index, line in enumerate(lines):
                    line = line.strip(' \r\t\n')
                    if re.match('^═{15,}$', line):
                        start = max(0, index - 2)
                lines = handle_sensitive_logs(lines[start:])
                with open(f'{folder}/log.txt', 'w', encoding='utf-8') as f:
                    f.writelines(lines)
            except Exception as e:
                logger.error(f"[AzurPilot] 保存错误日志失败: {e}")
                
            self.cleanup_error_logs(config_folder)

    def phone_maa(self):
        """在现有调度任务内交接 Android 设备，保留独立的业务结果与安全恢复状态。"""
        from module.device.method.azurpilot_android import AzurPilotAndroid
        from module.phone_maa.phone_maa import PhoneMaa

        task = PhoneMaa(self.config, AzurPilotAndroid(), self.stop_event)
        result = task.run()
        self._phone_maa_blocked = not task.safe_to_resume
        if result is False or self._phone_maa_blocked:
            message = task.error or '交接未确认释放；请检查 Android 桥和 Maa 授权，手动恢复后再运行。'
            try:
                handle_notify(self.config.Error_OnePushConfig, title='PhoneMaa 需要检查', content=message)
                notify_webui(self.config_name, title='PhoneMaa 需要检查', content=message)
            except Exception:
                # 通知失效不能触发 AL 通用恢复，更不能改变交接占用门禁。
                logger.warning('PhoneMaa 通知失败；交接状态与任务结果保持不变')
        return result

    def restart(self):
        """执行游戏客户端重启任务。"""
        from module.handler.login import LoginHandler
        if self.delay_due_restart():
            return
        login = LoginHandler(self.config, device=self.device)
        recovery = self.__dict__.get('_campaign_recovery')
        if recovery is not None and (recovery.ready or not recovery.matches(
                self.config, task=recovery.runner.config.task.command)):
            logger.info('[战役续接] 重启来源或原任务配置已改变，丢弃续接凭据')
            self._campaign_recovery = None
            recovery = None
        if recovery is not None and recovery.restart_attempts >= recovery.MAX_ATTEMPTS:
            logger.warning('[战役续接] 关联 Restart 次数已达上限，停止续接并回退原重启流程')
            self._campaign_recovery = None
            recovery = None
        if recovery is not None:
            recovery.restart_attempts += 1
            recovery.bind_device(self.device)
            login.campaign_recovery_check = recovery.runner.campaign.auto_search_recovery_state
        login.app_restart()
        if recovery is not None:
            recovery.ready = True
            logger.info('[战役续接] 异常 Restart 已完成，等待原任务接管')
        self.delay_next_restart()

    def restart_random_delay_minutes(self):
        """获取每日重启的随机延后分钟数。

        Returns:
            int: 随机延后的分钟数。
        """
        random_delay = getattr(self.config, 'Restart_RandomDelay', 0)
        if isinstance(random_delay, list) and len(random_delay) == 2:
            random_delay = tuple(random_delay)
        try:
            delay = int(ensure_time(random_delay, n=1, precision=0))
        except (TypeError, ValueError):
            logger.warning(f'[AzurPilot] 无效的重启随机延后设置: {random_delay}, 使用 0 分钟')
            delay = 0

        return max(delay, 0)

    def delay_due_restart(self):
        """把已排在服务器刷新整点的每日重启改排到随机延后时间。

        Returns:
            bool: 触发了随机延后返回 True，无需延后返回 False。
        """
        current = self.config.Scheduler_NextRun
        if not isinstance(current, datetime):
            return False

        last_update = get_server_last_update(self.config.Scheduler_ServerUpdate).replace(microsecond=0)
        if current.replace(microsecond=0) != last_update:
            return False

        delay = self.restart_random_delay_minutes()
        if delay <= 0:
            return False

        next_run = last_update + timedelta(minutes=delay)
        if next_run <= current_time().replace(microsecond=0):
            logger.info(f'[AzurPilot] 每日重启随机延后 {delay} 分钟已到达，继续重启')
            return False

        logger.info(f'[AzurPilot] 每日重启命中服务器刷新时间，随机延后 {delay} 分钟至 {next_run}')
        self.config.task_delay(target=next_run)
        return True

    def delay_next_restart(self):
        """将下一次每日重启延后到服务器刷新后的随机时间。"""
        delay = self.restart_random_delay_minutes()
        next_run = get_server_next_update(self.config.Scheduler_ServerUpdate) + timedelta(minutes=delay)
        if delay:
            logger.info(f'[AzurPilot] 每日重启随机延后 {delay} 分钟')
        self.config.task_delay(target=next_run)

    def start(self):
        from module.handler.login import LoginHandler
        LoginHandler(self.config, device=self.device).app_start()

    def goto_main(self):
        from module.handler.login import LoginHandler
        from module.ui.ui import UI
        if self.device.app_is_running():
            logger.info('[AzurPilot] 应用已在运行，前往主页面')
            UI(self.config, device=self.device).ui_goto_main()
        else:
            logger.info('[AzurPilot] 应用未运行，启动应用并前往主页面')
            LoginHandler(self.config, device=self.device).app_start()
            UI(self.config, device=self.device).ui_goto_main()

    def research(self):
        from module.research.research import RewardResearch
        RewardResearch(config=self.config, device=self.device).run()

    def commission(self):
        from module.commission.commission import RewardCommission
        RewardCommission(config=self.config, device=self.device).run()

    def tactical(self):
        from module.tactical.tactical_class import RewardTacticalClass
        RewardTacticalClass(config=self.config, device=self.device).run()

    def dorm(self):
        from module.dorm.dorm import RewardDorm
        RewardDorm(config=self.config, device=self.device).run()

    def meowfficer(self):
        from module.meowfficer.meowfficer import RewardMeowfficer
        RewardMeowfficer(config=self.config, device=self.device).run()

    def guild(self):
        from module.guild.guild_reward import RewardGuild
        RewardGuild(config=self.config, device=self.device).run()

    def reward(self):
        from module.reward.reward import Reward
        Reward(config=self.config, device=self.device).run()

    def awaken(self):
        from module.awaken.awaken import Awaken
        Awaken(config=self.config, device=self.device).run()

    def secretary(self):
        from module.secretary.secretary import Secretary
        Secretary(config=self.config, device=self.device).run()

    def shop_frequent(self):
        from module.shop.shop_reward import RewardShop
        RewardShop(config=self.config, device=self.device).run_frequent()

    def shop_once(self):
        from module.shop.shop_reward import RewardShop
        RewardShop(config=self.config, device=self.device).run_once()

    def event_shop(self):
        from module.shop_event.shop_event import EventShop
        EventShop(config=self.config, device=self.device).run()

    def shipyard(self):
        from module.shipyard.shipyard_reward import RewardShipyard
        RewardShipyard(config=self.config, device=self.device).run()

    def gacha(self):
        from module.gacha.gacha_reward import RewardGacha
        RewardGacha(config=self.config, device=self.device).run()

    def freebies(self):
        from module.freebies.freebies import Freebies
        Freebies(config=self.config, device=self.device).run()

    def minigame(self):
        from module.minigame.minigame import Minigame
        Minigame(config=self.config, device=self.device).run()

    def private_quarters(self):
        from module.private_quarters.private_quarters import PrivateQuarters
        PrivateQuarters(config=self.config, device=self.device).run()

    def island(self):
        from module.island.island import Island
        Island(config=self.config, device=self.device).run()

    def island_mine_forest(self):
        from module.island.island_mine_forest import IslandMineForest
        IslandMineForest(config=self.config, device=self.device).run()

    def island_farm(self):
        from module.island.island_farm import IslandFarm
        IslandFarm(config=self.config, device=self.device).run()

    def island_rancher(self):
        from module.island.island_rancher import IslandRancher
        IslandRancher(config=self.config, device=self.device).run()

    def island_fishery(self):
        from module.island.island_fishery import IslandFishery
        IslandFishery(config=self.config, device=self.device).run()

    def island_grill(self):
        from module.island.island_grill import IslandGrill
        IslandGrill(config=self.config, device=self.device).run()

    def island_teahouse(self):
        from module.island.island_teahouse import IslandTeahouse
        IslandTeahouse(config=self.config, device=self.device).run()

    def island_restaurant(self):
        from module.island.island_restaurant import IslandRestaurant
        IslandRestaurant(config=self.config, device=self.device).run()

    def island_juu_coffee(self):
        from module.island.island_juu_coffee import IslandJuuCoffee
        IslandJuuCoffee(config=self.config, device=self.device).run()

    def island_juu_eatery(self):
        from module.island.island_juu_eatery import IslandJuuEatery
        IslandJuuEatery(config=self.config, device=self.device).run()

    def island_daily_gather(self):
        from module.island.island_daily_gather import IslandDailyGather
        IslandDailyGather(config=self.config, device=self.device).run()

    def island_manufacture(self):
        from module.island.island_manufacture import IslandManufacture
        IslandManufacture(config=self.config, device=self.device).run()

    def island_air_drop(self):
        from module.island.island_air_drop import IslandAirDrop
        IslandAirDrop(config=self.config, device=self.device).run()

    def island_plan(self):
        from module.island.island_plan import IslandPlan
        IslandPlan(config=self.config, device=self.device).run()

    def island_cargo_preparation(self):
        from module.island.island_cargo_preparation import IslandCargoPreparation
        IslandCargoPreparation(config=self.config, device=self.device).run()

    def island_business(self):
        from module.island.island_business import IslandBusiness
        IslandBusiness(config=self.config, device=self.device).run()

    def island_daily_order(self):
        from module.island.island_daily_order import IslandDailyOrder
        IslandDailyOrder(config=self.config, device=self.device).run()

    def island_daily_interact(self):
        from module.island.island_daily_interact import IslandDailyInteract
        IslandDailyInteract(config=self.config, device=self.device).run()

    def island_pearl_sell(self):
        from module.island.island_pearl_sell import IslandPearlSell
        IslandPearlSell(config=self.config, device=self.device).run()

    def daily(self):
        from module.daily.daily import Daily
        Daily(config=self.config, device=self.device).run()

    def limit_challenge(self):
        from module.limit_challenge.limit_challenge import LimitChallenge
        LimitChallenge(config=self.config, device=self.device).run()

    def hard(self):
        from module.hard.hard import CampaignHard
        CampaignHard(config=self.config, device=self.device).run()

    def operation_handover(self):
        from module.handover.handover import OperationHandover
        OperationHandover(config=self.config, device=self.device).run()

    def exercise(self):
        from module.exercise.exercise import Exercise
        Exercise(config=self.config, device=self.device).run()

    def sos(self):
        from module.sos.sos import CampaignSos
        CampaignSos(config=self.config, device=self.device).run()

    def war_archives(self):
        from module.war_archives.war_archives import CampaignWarArchives
        CampaignWarArchives(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def raid_daily(self):
        from module.raid.daily import RaidDaily
        RaidDaily(config=self.config, device=self.device).run()

    def event_a(self):
        from module.event.campaign_abcd import CampaignABCD
        CampaignABCD(config=self.config, device=self.device).run()

    def event_b(self):
        from module.event.campaign_abcd import CampaignABCD
        CampaignABCD(config=self.config, device=self.device).run()

    def event_c(self):
        from module.event.campaign_abcd import CampaignABCD
        CampaignABCD(config=self.config, device=self.device).run()

    def event_d(self):
        from module.event.campaign_abcd import CampaignABCD
        CampaignABCD(config=self.config, device=self.device).run()

    def event_sp(self):
        from module.event.campaign_sp import CampaignSP
        CampaignSP(config=self.config, device=self.device).run()

    def maritime_escort(self):
        from module.event.maritime_escort import MaritimeEscort
        MaritimeEscort(config=self.config, device=self.device).run()

    def opsi_ash_beacon(self):
        from module.os_ash.meta import OpsiAshBeacon
        OpsiAshBeacon(config=self.config, device=self.device).run()

    def opsi_explore(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_explore()

    def opsi_explore_cleanup(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_explore_cleanup()

    def opsi_shop(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_shop()

    def opsi_voucher(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_voucher()

    def opsi_daily(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_daily()

    def opsi_obscure(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_obscure()

    def opsi_month_boss(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_month_boss()

    def opsi_abyssal(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_abyssal()

    def opsi_archive(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_archive()

    def opsi_stronghold(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_stronghold()

    def opsi_meowfficer_farming(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_meowfficer_farming()

    def opsi_hazard1_leveling(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_hazard1_leveling()

    def opsi_scheduling(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_scheduling()

    def opsi_prevent_action_point_overflow(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_prevent_action_point_overflow()

    def opsi_cross_month(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_cross_month()

    def opsi_daily_delay(self):
        from module.campaign.os_run import OSCampaignRun
        OSCampaignRun(config=self.config, device=self.device).opsi_daily_delay()

    def _run_campaign(self):
        """主线与普通活动槽位的战役调用；断点由公共 CampaignRun 保存。"""
        from module.campaign.run import CampaignRun
        runner = CampaignRun(config=self.config, device=self.device)
        runner._fleet_rotation_context = self.__dict__.setdefault('_fleet_rotation_context', {})
        runner.run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def main(self):
        self._run_campaign()

    def main2(self):
        self._run_campaign()

    def main3(self):
        self._run_campaign()

    def event(self):
        self._run_campaign()

    def event2(self):
        self._run_campaign()

    def event3(self):
        self._run_campaign()

    def raid(self):
        from module.raid.run import RaidRun
        RaidRun(config=self.config, device=self.device).run()

    def raid_scuttle(self):
        from module.raid.scuttle import RaidScuttleRun
        RaidScuttleRun(config=self.config, device=self.device).run()

    def hospital(self):
        from module.event_hospital.hospital import Hospital
        Hospital(config=self.config, device=self.device).run()

    def hospital_event(self):
        from module.event_hospital.hospital_event import HospitalEvent
        HospitalEvent(config=self.config, device=self.device).run()

    def coalition(self):
        from module.coalition.coalition import Coalition
        Coalition(config=self.config, device=self.device).run()

    def coalition_sp(self):
        from module.coalition.coalition_sp import CoalitionSP
        CoalitionSP(config=self.config, device=self.device).run()

    def coalition_scuttle(self):
        from module.coalition.coalition_scuttle import CoalitionScuttleRun
        CoalitionScuttleRun(config=self.config, device=self.device).run()

    def c72_mystery_farming(self):
        from module.campaign.run import CampaignRun
        CampaignRun(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def c122_medium_leveling(self):
        from module.campaign.run import CampaignRun
        CampaignRun(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def c124_large_leveling(self):
        from module.campaign.run import CampaignRun
        CampaignRun(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def gems_farming(self):
        from module.campaign.gems_farming import GemsFarming
        GemsFarming(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def three_oil_low_cost(self):
        from module.campaign.gems_farming import GemsFarming
        GemsFarming(config=self.config, device=self.device).run(
            name=self.config.Campaign_Name, folder=self.config.Campaign_Event, mode=self.config.Campaign_Mode)

    def ambush11(self):
        from module.campaign.ambush_1_1 import Ambush11
        Ambush11(config=self.config, device=self.device).run()

    def daemon(self):
        from module.daemon.daemon import AzurLaneDaemon
        AzurLaneDaemon(config=self.config, device=self.device, task="Daemon").run()

    def opsi_daemon(self):
        from module.daemon.os_daemon import AzurLaneDaemon
        AzurLaneDaemon(config=self.config, device=self.device, task="OpsiDaemon").run()

    def event_story(self):
        from module.eventstory.eventstory import EventStory
        EventStory(config=self.config, device=self.device, task="EventStory").run()

    def box_disassemble(self):
        from module.storage.box_disassemble import StorageBox
        StorageBox(config=self.config, device=self.device, task="BoxDisassemble").run()

    def storage_statistics(self):
        from module.storage.statistics import StorageStatistics
        StorageStatistics(config=self.config, device=self.device, task='StorageStatistics').run()

    def auto_equip(self):
        from module.auto_equip.auto_equip import AutoEquip
        AutoEquip(config=self.config, device=self.device, task="AutoEquip").run()

    def azur_lane_uncensored(self):
        from module.daemon.uncensored import AzurLaneUncensored
        AzurLaneUncensored(config=self.config, device=self.device, task="AzurLaneUncensored").run()

    def benchmark(self):
        from module.daemon.benchmark import run_benchmark
        run_benchmark(config=self.config)

    def ocr_benchmark(self):
        from module.daemon.ocr_benchmark import run_ocr_benchmark
        run_ocr_benchmark(config=self.config)

    def meowfficer_score(self):
        from module.meowfficer.score_task import run_meowfficer_score
        run_meowfficer_score(config=self.config, device=self.device)

    def island_production_planner(self):
        from module.island_planner.planner import IslandProductionPlanner
        IslandProductionPlanner(config=self.config, device=self.device, task="IslandProductionPlanner").run()

    def fleet_scan(self):
        from module.retire.fleet_management import FleetManagement
        FleetManagement(config=self.config, device=self.device, task="FleetScan").run()

    def dock_scan(self):
        from module.retire.dock_scan import DockScan
        DockScan(config=self.config, device=self.device, task="DockScan").run()

    def game_manager(self):
        from module.daemon.game_manager import GameManager
        GameManager(config=self.config, device=self.device, task="GameManager").run()

    def emulator_manager(self):
        """执行模拟器管理器任务（支持通过 SSH 执行远程启动/关闭命令）。"""
        import subprocess
        # 优先使用 EmulatorInfo 中的 SSH 配置
        if getattr(self.config, 'EmulatorInfo_EnableRemoteSSH', False):
            host = getattr(self.config, 'EmulatorInfo_RemoteSSHHost', '')
            port = getattr(self.config, 'EmulatorInfo_RemoteSSHPort', 22)
            user = getattr(self.config, 'EmulatorInfo_RemoteSSHUser', '')
            command = getattr(self.config, 'EmulatorInfo_RemoteStartCommand', '')
            key = getattr(self.config, 'EmulatorInfo_RemoteSSHPublicKey', '')
        else:
            # 回退到 EmulatorManager 配置
            enable = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.EnableRemoteSSH', False)
            if not enable:
                logger.warning('[AzurPilot-SSH] 模拟器管理器设置中未启用远程SSH')
                return

            host = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteSSHHost', '')
            port = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteSSHPort', 22)
            user = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteSSHUser', '')
            command = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteStartCommand', '')
            if not command:
                command = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteCommand', '')
            key = deep_get(self.config.data, 'EmulatorManager.EmulatorManager.RemoteSSHPublicKey', '')

        if not host or not command:
            logger.warning(f'[AzurPilot-SSH] 远程SSH主机 ({host}) 或远程启动命令 ({command}) 为空，跳过远程SSH命令')
            return

        logger.hr('远程SSH命令', level=1)
        target = f'{user}@{host}' if user else host
        clear_ssh_host_key(host, port)
        # -n: 禁用标准输入  -T: 禁用伪终端分配  BatchMode: 避免密码提示导致挂起
        cmd = [
            'ssh', '-n', '-T', '-p', str(port),
            '-o', 'StrictHostKeyChecking=no',
            '-o', f'UserKnownHostsFile={os.devnull}',
            '-o', f'GlobalKnownHostsFile={os.devnull}',
            '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
        ]
        
        key_file = None
        if key and len(key) > 50:
            import tempfile
            try:
                fd, key_file = tempfile.mkstemp()
                with os.fdopen(fd, 'w') as f:
                    f.write(key.strip() + '\n')
                
                if os.name == 'nt':
                    import subprocess
                    user_env = os.environ.get('USERNAME')
                    subprocess.run(['icacls', key_file, '/reset'], capture_output=True)
                    subprocess.run(['icacls', key_file, '/inheritance:r'], capture_output=True)
                    subprocess.run(['icacls', key_file, '/grant:r', f'{user_env}:F'], capture_output=True)
                else:
                    os.chmod(key_file, 0o600)

                cmd += ['-i', key_file]
                logger.info(f'[AzurPilot-SSH] 使用提供的私钥进行认证')
            except Exception as e:
                logger.error(f'[AzurPilot-SSH] 创建或保护临时密钥文件失败: {e}')

        cmd += [target, command]
        logger.info(f'[AzurPilot-SSH] 执行远程命令: {" ".join(cmd)}')

        try:
            process = subprocess.Popen(
                cmd, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE, 
                text=True, 
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )

            # 缓存 stderr 输出，仅在失败时打印
            stderr_content = []
            import threading
            
            def collect_stderr():
                """收集子进程的标准错误输出。"""
                for line in process.stderr:
                    stderr_content.append(line.strip())
            
            def collect_stdout():
                """收集并输出子进程的标准输出。"""
                for line in process.stdout:
                    logger.info(f'[AzurPilot-SSH] 远程输出: {line.strip()}')

            stderr_thread = threading.Thread(target=collect_stderr)
            stdout_thread = threading.Thread(target=collect_stdout)
            stderr_thread.start()
            stdout_thread.start()

            try:
                # 主线程等待进程退出
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                logger.error('[AzurPilot-SSH] 远程SSH命令超时（30秒）')
                return
            finally:
                stderr_thread.join(timeout=5)
                stdout_thread.join(timeout=5)

            if process.returncode == 0:
                logger.info('[AzurPilot-SSH] 远程命令执行成功')
            else:
                logger.error(f'[AzurPilot-SSH] 远程命令失败，返回码 {process.returncode}')
                for line in stderr_content:
                    logger.error(f'[AzurPilot-SSH] 远程错误: {line}')
        except Exception as e:
            logger.error(f'[AzurPilot-SSH] 执行远程SSH命令失败: {e}')
        finally:
            if key_file and os.path.exists(key_file):
                try:
                    os.remove(key_file)
                except:
                    pass

    def wait_until(self, future):
        """
        阻塞等待直到指定时间到达。

        等待期间每 5 秒检查一次配置文件变更和停止事件。

        Args:
            future (datetime): 目标等待时间。

        Returns:
            bool: 正常等到返回 True，检测到配置变更返回 False。
        """
        future = future + timedelta(seconds=1)
        self.config.start_watching()
        while 1:
            if current_time() > future:
                return True
            if self.stop_event is not None:
                if self.stop_event.is_set():
                    logger.info('[AzurPilot] 检测到更新事件')
                    logger.info(f'[{self.config_name}] 已退出。原因: 更新 | Reason: Update')
                    exit(0)

            time.sleep(5)

            runtime = self.__dict__.get('_program_runtime')
            if runtime and runtime.program_changed():
                return False
            if self.config.should_reload():
                return False

    def scheduler_refresh(self):
        """在任务边界只读取卡片要求的资源，异常复用已有恢复入口。"""
        from module.scheduler.resources import refresh_resources
        runtime = self.__dict__['_program_runtime']
        runtime.refresh_result = refresh_resources(self.config, self.device, runtime.refresh_names)

    def oil_control(self):
        """原调度在已有任务边界观察石油，必要时进入后宅购粮。"""
        self.__dict__['_program_runtime'].oil_control.run_action()

    def _restart_emulator_for_task(self, task):
        """任务再次需要模拟器恢复时检查上限，重启完成后才累计一次。"""
        task = inflection.camelize(inflection.underscore(task))
        if task in ('GotoMain', 'SchedulerRefresh', 'OilControl'):
            # 等待导航和资源检查没有独立任务排期，保持原有系统恢复流程。
            return self._try_restart_emulator()
        if self._record_task_restart(task, False):
            return False
        restarted = self._try_restart_emulator()
        if restarted and task != 'Restart' and int(self.config.Error_TaskRestartLimit) > 0:
            self.task_restart_record[task] = self.task_restart_record.get(task, 0) + 1
        return restarted

    def _uses_android_virtual_display(self):
        return (getattr(self.config, 'Emulator_Serial', None) == 'azurpilot_android'
                and getattr(self.config, 'Emulator_ScreenshotMethod', None) == 'azurpilot_android')

    def _record_android_restart_result(self, task, success):
        if task != 'Restart' or not self._uses_android_virtual_display():
            return
        if success is True:
            self.android_restart_streak = 0
            self.android_restart_retry_at = None
        elif success == 'recoverable' or (success is False and self.config.Error_HandleError):
            self.android_restart_streak += 1
            seconds = min(300, 30 * (2 ** min(self.android_restart_streak - 1, 4)))
            self.android_restart_retry_at = current_time() + timedelta(seconds=seconds)
            logger.warning(f'[AzurPilot] Android 游戏恢复连续失败 {self.android_restart_streak} 次，'
                           f'{seconds} 秒后再试')

    def _wait_for_android_restart_retry(self):
        deadline = self.android_restart_retry_at
        if deadline is None:
            return False
        if not self._uses_android_virtual_display() or current_time() >= deadline:
            self.android_restart_retry_at = None
            return False
        self.wait_until(deadline)
        return True

    def _record_task_restart(self, task, success):
        """任务在已用完模拟器重启次数后仍需恢复时，延后并发送错误推送。"""
        if task == 'Restart':
            # 恢复入口不能进入故障冷却，否则游戏未运行时会拖累整个任务队列。
            self.task_restart_record.pop(task, None)
            self.task_restart_delays.pop(task, None)
            return False
        if success is True:
            self.task_restart_record.pop(task, None)
            return False
        limit = int(self.config.Error_TaskRestartLimit)
        if limit <= 0:
            self.task_restart_record.pop(task, None)
            # 关掉限制后，本限制产生的进程内冷却也不该继续拦截该任务。
            self.task_restart_delays.pop(task, None)
            return False
        count = self.task_restart_record.get(task, 0)
        if count < limit:
            return False

        # 使用服务器每日零点，避免带有多个日内触发点的任务当天再次运行。
        next_run = get_server_next_update('00:00')
        if next_run <= current_time():
            next_run += timedelta(days=1)
        self.config.task_delay(target=next_run, task=task)
        self.task_restart_delays[task] = next_run
        self.task_restart_record.pop(task, None)
        self.failure_record.pop(task, None)
        display = _get_task_display_name(task)
        content = (
            f'<{self.config_name}> 任务 {display}（{task}）重启模拟器 {count} 次后仍未成功，'
            f'已延后至 {next_run:%Y-%m-%d %H:%M:%S}。请检查错误日志和截图。'
        )
        logger.warning(f'[AzurPilot] {content}')
        # 达到上限需要人工关注，即使开启低推送量模式也发送通知。
        try:
            handle_notify(self.config.Error_OnePushConfig,
                          title=f'AzurPilot <{self.config_name}> 任务恢复次数已达上限', content=content)
        except Exception as exc:
            logger.warning(f'[AzurPilot] 任务延后错误推送失败：{exc}')
        try:
            notify_webui(self.config_name, title='任务已延后至次日', content=content)
        except Exception as exc:
            logger.warning(f'[AzurPilot] 任务延后 WebUI 通知失败：{exc}')
        return True

    def _release_restart_cooldown(self, task):
        """关闭连续重启限制后解除该任务的故障冷却。

        只有当持久化排期仍等于故障冷却截止时间时才把它提前到当前时间，
        用户后来另设的排期保持不动；任务是否启用不变，禁用任务不会被重新
        打开。这里直接写 Scheduler.NextRun 而不走 task_call()，避免在接管
        模式下把任务塞进接管队列或重复入队。
        """
        deadline = self.task_restart_delays.pop(task, None)
        if deadline is None:
            return False
        next_run = self.config.cross_get(keys=[task, 'Scheduler', 'NextRun'], default=None)
        if next_run != deadline:
            return False
        self.config.cross_set(f'{task}.Scheduler.NextRun', current_time().replace(microsecond=0))
        logger.info(f'[配置] 已解除任务 `{task}` 的连续重启冷却')
        return True

    def _release_restart_cooldowns(self):
        """关闭连续重启限制后清空所有任务的故障冷却记录。"""
        for task in list(self.task_restart_delays):
            self._release_restart_cooldown(task)

    def get_next_task(self):
        """在已有任务就绪后应用清油优先级，覆盖预热和正常等待路径。"""
        from module.config.config import name_to_function
        while True:
            task = self._get_next_task()
            runtime = self.__dict__['_program_runtime']
            if runtime.mode == 'native' and runtime.oil_control.running_task is None:
                selected = runtime.oil_control.select(task)
                if selected is None:
                    continue
                if selected != task:
                    self.config.task = name_to_function(selected)
                    self.config.bind(self.config.task)
                return selected
            return task

    def _get_next_task(self):
        """
        获取下一个待执行的任务。

        如果任务尚未到执行时间，根据 Optimization_WhenTaskQueueEmpty 设置
        选择等待策略（关闭游戏 / 前往主页 / 停留原地），然后阻塞等待。

        Returns:
            str: 下一个任务的方法名（如 'Restart'、'Commission'）。
        """
        from module.scheduler.runtime import SchedulerRuntime
        from module.config.config import name_to_function
        runtime = self.__dict__.get('_program_runtime')
        if runtime is None:
            runtime = self.__dict__['_program_runtime'] = SchedulerRuntime(self)
        while 1:
            selected = runtime.next_task()
            if selected is not None:
                self.config.task = name_to_function(selected)
                self.config.bind(self.config.task)
                return selected
            task = self.config.get_next()
            self.config.task = task
            self.config.bind(task)

            from module.base.resource import release_resources
            if self.config.task.command != 'Alas':
                release_resources(next_task=task.command)

            if task.next_run > current_time():
                logger.info(f'[AzurPilot] 等待直到 {task.next_run} 执行任务 `{task.command}`')
                self.is_first_task = False
                method = self.config.Optimization_WhenTaskQueueEmpty
                wait_duration = task.next_run - current_time()
                warmup_enable = bool(getattr(self.config, 'Optimization_WarmupEnable', True))

                # 任务预热可用性：仅对非 Restart 任务预热（Restart 任务自身会启动
                # 模拟器/游戏并登录，无需也不应预热），且剩余等待须超过对应场景
                # 提前量，确保预热点（next_run - 提前量）落在未来、尚可等待。
                def can_warmup(cold):
                    """返回当前是否应当执行某场景（cold / 仅游戏）的任务预热。"""
                    if not warmup_enable or task.command == 'Restart':
                        return False
                    lead = self._warmup_lead_seconds(cold)
                    return task.next_run - current_time() > timedelta(seconds=lead)

                if (
                    self.config.Optimization_CloseEmulatorDuringLongWait
                    and wait_duration > timedelta(hours=3)
                    and 'device' in self.__dict__ and self.device.emulator_instance is not None  # 远程设备（无线 ADB / SSH）没有本地模拟器实例可管理，跳过关闭流程，走常规等待逻辑
                ):
                    logger.info(
                        f'下一个任务 `{task.command}` 将在 {wait_duration} 后运行，'
                        '等待期间关闭模拟器'
                        + ('，并启用任务预热提前启动' if can_warmup(True) else '')
                    )
                    release_resources()
                    self.device.release_during_wait()
                    stopped = False
                    try:
                        stopped = bool(self.device.emulator_stop())
                        if stopped:
                            logger.info('[AzurPilot] 等待期间已关闭模拟器')
                        else:
                            logger.warning('[AzurPilot] 等待期间关闭模拟器失败，继续等待')
                    except Exception as e:
                        logger.warning(f'[AzurPilot] 等待期间关闭模拟器失败，继续等待: {e}')
                    if 'device' in self.__dict__:
                        self.device.release_resource()
                        del_cached_property(self, 'device')
                    if stopped and can_warmup(True):
                        # 预热路径：等到预热点，提前启动模拟器并登录到主界面，再
                        # 补足剩余等待后直接执行该任务（跳过 Restart 冷启动）。
                        # 预热成功后的剩余等待恒小于提前量，配置热重载导致 re-entry
                        # 时不会二次关闭/二次预热，无需额外防抖状态。关闭模拟器后、
                        # 到达预热点前绝不触碰 self.device，以免 Device.__init__
                        # 自动把模拟器提前拉起、破坏省资源等待。
                        if not self.wait_until(task.next_run - timedelta(
                                seconds=self._warmup_lead_seconds(True))):
                            del_cached_property(self, 'config')
                            continue
                        if self._warmup_prestart(cold=True):
                            if not self.wait_until(task.next_run):
                                del_cached_property(self, 'config')
                                continue
                            break
                        # 预热失败：与现状一致，交由 Restart 有耐心地恢复
                        self.config.task_call('Restart')
                        del_cached_property(self, 'config')
                        continue
                    # 原逻辑（未启用预热 / Restart 任务 / 关闭模拟器失败）
                    if not self.wait_until(task.next_run):
                        del_cached_property(self, 'config')
                        continue
                    self._start_emulator_after_long_wait()
                    if task.command != 'Restart':
                        self.config.task_call('Restart')
                        del_cached_property(self, 'config')
                        continue
                elif method == 'close_game':
                    if can_warmup(cold=False):
                        # 预热路径：关闭游戏 → 等到预热点提前启动登录 → 直接执行任务
                        logger.info('[AzurPilot] 等待期间关闭游戏，并在任务开始前预热启动')
                        self.device.app_stop()
                        release_resources()
                        self.device.release_during_wait()
                        if not self.wait_until(task.next_run - timedelta(
                                seconds=self._warmup_lead_seconds(False))):
                            del_cached_property(self, 'config')
                            continue
                        if self._warmup_prestart(cold=False):
                            if not self.wait_until(task.next_run):
                                del_cached_property(self, 'config')
                                continue
                            break
                        self.config.task_call('Restart')
                        del_cached_property(self, 'config')
                        continue
                    elif warmup_enable and task.command != 'Restart':
                        # 预热开启但剩余等待不足提前量：关掉再提前启动得不偿失。
                        # 游戏仍在运行时保留运行，原地等待后直接执行任务；若游戏已被
                        # 此前的预热流程关闭（如配置热重载打断预热后重入本分支），
                        # 则保持关闭等待，结束后交由 Restart 重新拉起，避免带着已
                        # 关闭的游戏直接执行任务。
                        if self.device.app_is_running_bounded():
                            remaining = task.next_run - current_time()
                            logger.info(
                                f'[AzurPilot] 预热开启但剩余等待 {remaining} 不超过提前量，'
                                '跳过关闭游戏，原地等待'
                            )
                            release_resources()
                            self.device.release_during_wait()
                            if not self.wait_until(task.next_run):
                                del_cached_property(self, 'config')
                                continue
                        else:
                            logger.info(
                                '[AzurPilot] 预热开启但游戏未运行，保持关闭等待，'
                                '结束后交由 Restart 恢复'
                            )
                            release_resources()
                            self.device.release_during_wait()
                            if not self.wait_until(task.next_run):
                                del_cached_property(self, 'config')
                                continue
                            self.config.task_call('Restart')
                            del_cached_property(self, 'config')
                            continue
                    else:
                        # 原 close_game 逻辑（未启用预热 / Restart 任务）
                        logger.info('[AzurPilot] 等待期间关闭游戏')
                        self.device.app_stop()
                        release_resources()
                        self.device.release_during_wait()
                        if not self.wait_until(task.next_run):
                            del_cached_property(self, 'config')
                            continue
                        if task.command != 'Restart':
                            self.config.task_call('Restart')
                            del_cached_property(self, 'config')
                            continue
                elif method == 'goto_main':
                    logger.info('[AzurPilot] 等待期间前往主页面')
                    self.run('goto_main')
                    release_resources()
                    self.device.release_during_wait()
                    if not self.wait_until(task.next_run):
                        del_cached_property(self, 'config')
                        continue
                elif method == 'stay_there':
                    release_resources()
                    self.device.release_during_wait()
                    if not self.wait_until(task.next_run):
                        del_cached_property(self, 'config')
                        continue
                else:
                    logger.warning(f'[AzurPilot] 无效的 Optimization_WhenTaskQueueEmpty: {method}, 回退到 stay_there')
                    release_resources()
                    self.device.release_during_wait()
                    if not self.wait_until(task.next_run):
                        del_cached_property(self, 'config')
                        continue
            break

        AzurLaneConfig.is_hoarding_task = False
        return task.command

    def loop(self):
        """调度器主事件循环。

        负责任务提取、运行监护生命周期管理、日常维护检查、异常恢复与重试逻辑。
        """
        logger.set_file_logger(self.config_name)
        logger.info(f'[AzurPilot] 启动调度器循环: {self.config_name}')

        from module.config.utils import is_oobe_needed

        # 调度器本身需要先加载配置；日报关闭时不创建任何附加线程或服务。
        config = self.config
        self._log_source_watermark()
        if config.DailySummary_Enable:
            self._start_daily_summary_scheduler(config)

        # 启动运行监护：守护线程在任务执行期间监测日志心跳，若主线程长时间
        # 无日志输出（如卡死在 u2 HTTP 调用或 ADB shell 中），则强制杀死
        # 模拟器进程以解除阻塞，使主线程的下次 I/O 失败并触发异常恢复。
        self._start_watchdog()

        if is_oobe_needed():
            logger.error_context(
                title='未检测到配置文件',
                reason='项目尚未完成首次配置，或 config 目录中的配置文件缺失。',
                impact='调度器无法启动。',
                action='运行 `uv run python gui.py` 打开 WebUI，完成初次设置后再启动调度器。',
                level=50,
            )
            exit(1)

        # 每日自动备份：备份数据库与用户配置，超过保留天数的历史备份自动清理。
        # 备份失败不阻断调度器启动，仅记录告警。
        try:
            from module.base.backup import backup
            today = datetime.now().strftime('%Y-%m-%d')
            if getattr(self, 'last_backup_date', None) != today:
                backup(
                    enable=self.config.Backup_Enable,
                    keep_days=self.config.Backup_KeepDays,
                )
                self.last_backup_date = today
        except Exception as e:
            logger.warning(f'每日自动备份失败，已跳过本次备份：{e}')

        # 本地调试服务：仅在显式设置环境变量 ALAS_DEBUG_SERVER=1 时启动，
        # 监听 127.0.0.1，用于向统计库注入测试数据并验证推送链路。
        # 默认不启动，避免无意中开放本地端口。
        if os.environ.get('ALAS_DEBUG_SERVER') == '1':
            try:
                from module.debug.commission_debug import CommissionDebugHandler
                from module.debug.web_debug_server import start_debug_server

                start_debug_server(CommissionDebugHandler(self))
            except Exception as e:
                logger.warning(f'调试服务启动失败：{e}')

        # 全局异常连续失败计数（仅用于日志展示和退避策略，不再触发退出）
        consecutive_global_failures = 0
        RESTART_DELAY = 20
        LONG_WAIT = 300

        while 1:
            task = None
            try:
                # 检查来自GUI的更新事件
                if self.stop_event is not None:
                    if self.stop_event.is_set():
                        logger.info('[AzurPilot] 检测到更新事件')
                        logger.info(f"[AzurPilot] [{self.config_name}] 已退出。原因: 更新 | Reason: Update")
                        self._stop_daily_summary_scheduler()
                        break
                # 若上次任务因检测到「您在别处登录」而关闭模拟器，
                # 在调度循环顶部（运行监护未激活状态）等待冷却结束，到期后重启模拟器并安排 Restart。
                if self._wait_logged_in_elsewhere_cooldown():
                    continue
                if self._wait_for_android_restart_retry():
                    continue
                # 检查游戏服务器维护
                self.checker.wait_until_available()
                if self.checker.is_recovered():
                    # 服务器恢复后强制刷新配置，修复阻塞期间配置未更新的问题
                    del_cached_property(self, 'config')
                    logger.info('[AzurPilot] 服务器或网络已恢复。重启游戏客户端')
                    self.config.task_call('Restart')
                # 若运行监护已触发强制定时重启但上一任务恰好在断连前自然结束，
                # 在选择下一个任务前直接完成重启，避免下一任务命中设备离线报错。
                pending_scheduled = self._consume_scheduled_restart()
                if pending_scheduled is not None:
                    self._handle_scheduled_restart_interrupt(pending_scheduled.get('task') or 'Alas')
                    self.is_first_task = False
                    del_cached_property(self, 'config')
                    continue
                # 检查计划的模拟器重启（在任务之间，不会中断正在运行的任务）
                if self.config.EmulatorManagement_ScheduledEmulatorRestart:
                    elapsed_hours = (time.monotonic() - self.last_emulator_restart_time) / 3600
                    interval = self.config.EmulatorManagement_RestartIntervalHours
                    if elapsed_hours >= interval:
                        logger.hr('[AzurPilot] 计划的模拟器重启', level=1)
                        logger.info(f'[AzurPilot] 模拟器已运行 {elapsed_hours:.1f} 小时, '
                                    f'计划重启间隔为 {interval} 小时')
                        if self._try_restart_emulator(planned=True):
                            self.last_emulator_restart_time = time.monotonic()
                            self.is_first_task = False
                            self.config.task_call('Restart')
                            del_cached_property(self, 'config')
                            continue
                        else:
                            logger.warning('[AzurPilot] 计划的模拟器重启失败，继续正常运行')

                # 用户关掉连续重启限制后，旧的故障冷却不应再拦下任务。被冷却的
                # 任务在截止时间之前不会被 get_next_task() 选中，所以必须在取
                # 任务之前统一清理，不能等到它自己排到队首。
                if self.task_restart_delays and int(self.config.Error_TaskRestartLimit) <= 0:
                    self._release_restart_cooldowns()

                # 获取任务
                task = self.get_next_task()
                if task == 'Restart':
                    # 即使存在旧的冷却记录，也必须放行重启；敏感任务检查仍由恢复入口执行。
                    self.task_restart_delays.pop(task, None)
                deadline = self.task_restart_delays.get(task)
                if deadline is not None:
                    if deadline > current_time():
                        # 自定义调度卡片或任务调用也不能绕过本轮故障冷却。
                        self.config.task_delay(target=deadline, task=task)
                        runtime = self.__dict__.get('_program_runtime')
                        if runtime is not None:
                            runtime.task_finished(task, False)
                        self.wait_until(min(deadline, current_time() + timedelta(seconds=4)))
                        continue
                    self.task_restart_delays.pop(task, None)
                # PhoneMaa 不初始化识图/输入设备；先通过既有 Android 桥校验授权。
                if task != 'PhoneMaa':
                    _ = self.device
                    self.device.config = self.config
                # 跳过第一次重启
                runtime = self.__dict__.get('_program_runtime')
                if self.is_first_task and task == 'Restart' and (runtime is None or runtime.mode == 'native'):
                    logger.info('[AzurPilot] 调度器启动时跳过任务 `Restart`')
                    self.delay_next_restart()
                    del_cached_property(self, 'config')
                    continue

                # 运行
                logger.info(f'[AzurPilot] 调度器: 开始任务 `{task}`')
                if task != 'PhoneMaa':
                    self.device.stuck_record_clear()
                    self.device.click_record_clear()
                logger.hr(task, level=0)
                # PhoneMaa 自带有界截止时间；AL 监护不能在交接期间重建输入/截图资源。
                self._watchdog_active = task != 'PhoneMaa'
                self._watchdog_task_start = time.monotonic()
                self._watchdog_task_name = task
                task_started_at = current_time()
                daily_summary_run_id = None
                if self._daily_summary_enabled:
                    daily_summary_run_id = self._record_daily_summary_task_start(task)
                success = None
                try:
                    success = self.run(inflection.underscore(task))
                finally:
                    self._watchdog_active = False
                    self._watchdog_task_start = 0.0
                    self._watchdog_task_name = ''
                    self._record_daily_summary_task_finish(
                        daily_summary_run_id, success, task_started_at
                    )
                    runtime = self.__dict__.get('_program_runtime')
                    if runtime is not None:
                        runtime.task_finished(task, success)
                self._record_android_restart_result(task, success)
                logger.info(f'[AzurPilot] 调度器: 结束任务 `{task}`')
                self.is_first_task = False

                # 每任务推送通知（须在 config_generated 刷新前读取）
                # 定时重启或别处登录引起的计划中断既不算成功也不算故障，不发错误/失败推送。
                if success is not None and success not in ('scheduled_restart', 'logged_in_elsewhere'):
                    try:
                        if (getattr(self.config, 'Scheduler_PushNotification', False)
                                and not (task == 'PhoneMaa' and (success is False or self._phone_maa_blocked))):
                            if success == True:
                                status = '成功'
                            elif success == 'recoverable':
                                status = '成功（有可恢复错误需关注）'
                            else:
                                status = '失败'
                            task_display = _get_task_display_name(task)
                            handle_notify(
                                self.config.Error_OnePushConfig,
                                title=f"[AzurPilot] <{self.config_name}> {task_display} {status}",
                                content=f"<{self.config_name}> 任务 {task_display} —— {status}",
                            )
                    except Exception:
                        logger.warning('[AzurPilot] 每任务推送通知异常，已跳过')

                if success == 'fleet_rotation_blocked':
                    # 不写 NextRun 或开关，不进入失败重试和空队列回港逻辑。
                    self._stop_daily_summary_scheduler()
                    return False

                # 仓库识别不确定已由任务设置失败间隔；重启无法修复模板或数字。
                if success is False and getattr(self, '_storage_statistics_failed', False):
                    logger.info('[AzurPilot] 仓库统计已延后，继续其他任务，保留上次完整快照')
                    del_cached_property(self, 'config')
                    continue

                # 海域未解锁已由任务延期到次日服务器更新；未完成开荒无需重启模拟器。
                if success is False and getattr(self, '_os_zone_locked_failed', False):
                    logger.info('[AzurPilot] 任务因海域未解锁已延期，继续其他任务')
                    del_cached_property(self, 'config')
                    continue

                if success is False and getattr(self, '_war_archives_entrance_failed', False):
                    # 缺少档案入口不会因重启而解决；只延期本任务，不累计重启次数。
                    del_cached_property(self, 'config')
                    continue

                # 检查失败
                # 任务失败次数统计：可恢复错误与定时重启中断不计入失败次数。
                # 开启异常处理时，非敏感任务连续失败后重启模拟器+游戏恢复；
                # 敏感任务（StrictRestart=True 且 Sensitive=True）失败后立即退出。
                failed = deep_get(self.failure_record, keys=task, default=0)
                if success == True:
                    failed = 0  # 成功，重置计数
                elif success == 'scheduled_restart':
                    # 定时重启模拟器引起的计划中断，不增加失败计数，也不视为成功
                    logger.info(f'[AzurPilot] 任务 `{task}` 因定时重启模拟器中断，不计入失败限制')
                elif success == 'logged_in_elsewhere':
                    # 别处登录中断已关闭模拟器并进入冷却，不增加失败计数，也不视为成功
                    logger.info(f'[AzurPilot] 任务 `{task}` 因别处登录中断，不计入失败限制')
                elif success == 'recoverable':
                    # 可恢复错误（如 GameStuckError），不增加失败计数
                    # 但也不重置，保持之前的计数
                    logger.info(f'[AzurPilot] 任务 `{task}` 遇到可恢复错误，不计入失败限制')
                else:
                    failed = failed + 1  # 不可恢复错误，增加计数
                deep_set(self.failure_record, keys=task, value=failed)

                # 已结算本轮业务结果，但未知 drain / 失权时不得进入 AL 的恢复重试。
                # 保留全局失败和 TaskRestartLimit 口径；这里只停止当前 worker。
                if task == 'PhoneMaa' and self._phone_maa_blocked:
                    self._stop_daily_summary_scheduler()
                    return False

                strict_restart = failed >= 1 and self._is_strict_restart(task)
                if strict_restart:
                    # 仅敏感任务失败后立即退出，避免状态或数据损坏
                    logger.error_context(
                        title=f'敏感任务失败，禁止自动重启（{task}）',
                        reason=f'该任务是重启敏感任务，已连续失败 {failed} 次。',
                        impact='为避免状态或数据损坏，AzurPilot 将停止运行。',
                        action='查看错误现场并手动确认游戏状态；如需自动恢复，请关闭对应任务的 StrictRestart。',
                        level=50,
                    )
                    handle_notify(
                        self.config.Error_OnePushConfig,
                        title=f"AzurPilot <{self.config_name}> crashed",
                        content=f"<{self.config_name}> RequestHumanTakeover\nTask `{task}` failed {failed} or more times.",
                    )
                    notify_webui(
                        self.config_name,
                        title=f"诶呀！{self.config_name}出现了问题喵！",
                        content=f"因为 {task} 任务失败次数过多喵！",
                    )
                    exit(1)

                if success not in (True, 'scheduled_restart', 'logged_in_elsewhere') and not self.config.Error_HandleError:
                    self._stop_daily_summary_scheduler()
                    return False

                # 只在任务需要再次重启模拟器时检查上限，给上一次重启后的任务重试机会。
                # 游戏未运行、设备离线以及仅重启游戏都不应触发业务任务冷却。
                if task == 'Restart' or success is True or int(self.config.Error_TaskRestartLimit) <= 0:
                    self._record_task_restart(task, success)

                if failed >= 3:
                    # 非敏感任务连续失败：不退出，强制重启模拟器+游戏后继续调度
                    logger.warning(
                        f'[AzurPilot] 任务 `{task}` 已连续失败 {failed} 次，'
                        f'非敏感任务不退出，强制重启模拟器+游戏后继续调度。'
                    )
                    handle_notify(
                        self.config.Error_OnePushConfig,
                        title=f"AzurPilot <{self.config_name}> 警告",
                        content=f"<{self.config_name}> 任务 `{task}` 连续失败 {failed} 次，将强制重启恢复",
                    )
                    notify_webui(
                        self.config_name,
                        title=f"{self.config_name} 出了点小问题喵~",
                        content=f"任务 `{task}` 失败次数过多喵 正在强制重启恢复喵",
                    )
                    try:
                        self._restart_emulator_for_task(task)
                    except Exception as restart_emu_e:
                        logger.warning(f'[AzurPilot] 模拟器重启失败，将继续调度: {restart_emu_e}')
                    self.config.task_call('Restart')
                    # 重置该任务的失败计数，避免下次循环立即再次触发
                    deep_set(self.failure_record, keys=task, value=0)

                if success == True:
                    del_cached_property(self, 'config')
                    # Restart 成功只说明恢复步骤完成；普通任务成功才说明故障已恢复。
                    # 所有任务级连续错误在同一边界清零，避免重启掩盖重复故障，
                    # 也避免零散的 ScriptError 累计到退出阈值。
                    if task != 'Restart':
                        consecutive_global_failures = 0
                        self.consecutive_game_stuck = 0
                        self.consecutive_game_not_running = 0
                        self.consecutive_adb_offline = 0
                        self.consecutive_unexpected_error = 0
                        self.script_error_count = 0
                    continue
                elif success == 'scheduled_restart':
                    # 定时重启模拟器已完成重启并安排 Restart，刷新配置后直接进入下一轮
                    del_cached_property(self, 'config')
                    continue
                elif success == 'logged_in_elsewhere':
                    # 别处登录已关闭模拟器并记录冷却截止时间，下一轮循环顶部将执行等待与重启
                    del_cached_property(self, 'config')
                    continue
                elif success == 'recoverable' or self.config.Error_HandleError:
                    # 可恢复错误或启用了错误处理，刷新配置后继续循环
                    del_cached_property(self, 'config')
                    self.checker.check_now()
                    continue
                else:
                    self._stop_daily_summary_scheduler()
                    return False

            # 捕获全局异常并执行重启
            # 开启异常处理时，未处理异常通过指数退避重试恢复；关闭时保存现场并退出。
            # 唯一例外是 ScriptError（开发者代码错误），其在 run() 中已限制连续 3 次后退出。
            # 敏感任务失败由 _check_sensitive_exit 处理，仍会主动退出。
            except Exception as e:
                if isinstance(e, GameLoggedInElsewhereError):
                    self.is_first_task = False
                    self._handle_logged_in_elsewhere_interrupt(task or 'Alas', e)
                    del_cached_property(self, 'config')
                    continue
                if self._consume_scheduled_restart(e) is not None:
                    self.is_first_task = False
                    self._handle_scheduled_restart_interrupt(task or 'Alas', e)
                    del_cached_property(self, 'config')
                    continue
                self._check_error_recovery(task, e)
                self._record_android_restart_result(task, 'recoverable')
                consecutive_global_failures += 1
                self.is_first_task = False
                import traceback
                logger.exception_context(
                    title='调度器循环发生未处理异常',
                    exc=e,
                    impact='本轮任务中断，调度器将尝试执行 Restart 后继续运行。',
                    action='关注下方堆栈；若连续发生，请检查设备连接、配置和最近更新的资源。',
                )

                if task is not None:
                    # 任务初始化和收尾异常也须遵守敏感任务保护，先检查再执行恢复。
                    self._check_sensitive_exit(task, e)

                # 即使没有达到重启或失败上限，也第一时间自动请求分析崩溃原因
                try:
                    if hasattr(self, 'config') and getattr(self.config, 'Error_LlmAnalysis', False):
                        from module.llm import analyze_exception
                        analyze_exception(self.config, e)
                except Exception as ex:
                    logger.error(f'[AzurPilot] LLM错误分析失败: {ex}')

                logger.warning(
                    f">>> 这是第 {consecutive_global_failures} 次连续全局失败，"
                    f"调度器永不放弃，将持续重试恢复。"
                )

                # 不再因连续失败次数达到上限而退出，改为持续重试
                if consecutive_global_failures == 1:
                    try:
                        self.save_error_log()
                    except Exception as save_e:
                        logger.warning(f'[AzurPilot] 保存错误日志失败: {save_e}')

                # 尝试重启模拟器
                logger.warning("[AzurPilot] 尝试通过重启模拟器 + 强制执行 RESTART 任务来恢复...")
                try:
                    if isinstance(e, EmulatorNotRunningError):
                        self._try_restart_emulator(notify_offline=True)
                    elif task is None or isinstance(e, GameNotRunningError):
                        self._try_restart_emulator()
                    else:
                        self._restart_emulator_for_task(task)
                except Exception as restart_emu_e:
                    logger.warning(f'[AzurPilot] 模拟器重启失败，将继续尝试: {restart_emu_e}')

                try:
                    # 注入 Restart 任务
                    self.config.task_call('Restart')
                    # 重新加载配置
                    del_cached_property(self, 'config')
                    logger.info("[AzurPilot] 已为下一个循环安排了 `Restart` 任务。")
                except Exception as restart_e:
                    logger.exception_context(
                        title='无法安排 Restart 恢复任务',
                        exc=restart_e,
                        impact='调度器将继续重试，但本轮循环可能再次失败。',
                        action='检查配置是否可读、Restart 任务是否启用，以及设备是否仍在线。',
                    )

                # 冷却只拦住业务任务；系统 Restart 已安排，运行环境仍能继续恢复。
                if task is not None and task in self.task_restart_delays:
                    del_cached_property(self, 'config')
                    continue

                # 指数退避：失败次数越多，等待时间越长，但上限 300 秒
                wait_seconds = min(LONG_WAIT, RESTART_DELAY * (2 ** min(consecutive_global_failures - 1, 4)))
                logger.info(
                    f"调度器将在 {wait_seconds} 秒后从头重试（第 {consecutive_global_failures} 次重试，"
                    f"永不放弃）。"
                )
                # 退避等待期间暂停运行监护，避免误触发（此为主动 sleep）
                self._watchdog_active = False
                time.sleep(wait_seconds)

if __name__ == '__main__':
    if '--tui' in sys.argv:
        # 终端界面已合并到启动器，保留提示避免旧命令出现 ImportError。
        print(
            '终端界面已合并到启动器，请运行：uv run python gui.py --tui [实例名]',
            file=sys.stderr,
        )
        sys.exit(2)

    try:
        config_name = parse_config_name(sys.argv[1:])
    except ValueError as error:
        logger.error(f'[AzurPilot] 无法启动调度器：{error}')
        logger.info(
            f'[AzurPilot] 用法：python alas.py [实例名]，省略实例名时使用 {DEFAULT_CONFIG_NAME}'
        )
        exit(2)

    alas = AzurLaneAutoScript(config_name=config_name)
    # 迁移成功后才能启动业务，失败保留旧源并退出。
    from module.persistence.database import initialize
    initialize()

    alas.loop()
