"""设备交互的综合管理入口。整合截图、控制、输入和应用管理功能，
内置防卡死检测（GameStuckError）和点击频率控制（GameTooManyClickError）。"""

# 此文件定义了 Device 类，是脚本与设备交互的综合管理入口。
# 负责整合截图、点击、输入功能，并由于内置了防卡死检测和点击频率控制，能有效提高脚本自动化运行的稳定性。
import collections
import re
from contextlib import contextmanager

import cv2
from lxml import etree

from module.device.env import IS_WINDOWS, IS_MACINTOSH
# 在导入 adbutils 和 uiautomator2 之前修补 pkg_resources
from module.device.pkg_resources import get_distribution

# 防止被导入优化器移除
_ = get_distribution

from module.base.timer import Timer
from module.base.utils import limit_in
from module.config.time_source import now as current_time
from module.config.utils import get_server_next_update
from module.device.app_control import AppControl
from module.device.control import Control, wait_control_interval
from module.device.input import Input
from module.device.platform import Platform
from module.device.platform.emulator_base import EmulatorBase
from module.device.screenshot import Screenshot
from module.exception import (EmulatorNotRunningError, EmulatorOpBusy, GameLoggedInElsewhereError,
                              GameNotRunningError, GameStuckError, GameTooManyClickError, RequestHumanTakeover)
from module.logger import logger


def show_function_call():
    """打印当前调用栈回溯信息，用于诊断卡死或点击异常来源。"""
    import os
    import traceback
    stack = traceback.extract_stack()
    func_list = []
    for row in stack:
        filename, line_number, function_name, _ = row
        filename = os.path.basename(filename)
        # 示例: /tasks/character/switch.py:64 character_update()
        func_list.append([filename, str(line_number), function_name])
    max_filename = max([len(row[0]) for row in func_list])
    max_linenum = max([len(row[1]) for row in func_list]) + 1

    def format_(file, line, func):
        file = file.rjust(max_filename, " ")
        line = f'L{line}'.rjust(max_linenum, " ")
        if not func.startswith('<'):
            func = f'{func}()'
        return f'{file} {line} {func}'

    func_list = [f'\n{format_(*row)}' for row in func_list]
    logger.info('函数调用:' + ''.join(func_list))


class Device(Screenshot, Control, AppControl, Input):
    """
    设备交互管理类，整合截图、控制、应用管理和输入功能。

    通过多重继承组合 Screenshot、Control、AppControl、Input 四个模块，
    并通过 Platform 委托模拟器管理操作。
    """
    _screen_size_checked = False
    detect_record = set()
    click_record = collections.deque(maxlen=50)
    stuck_timer = Timer(60, count=60).start()
    stuck_timer_long = Timer(195, count=195).start()
    stuck_long_wait_list = ['BATTLE_STATUS_S', 'PAUSE', 'LOGIN_CHECK', 'TEMPLATE_MANJUU']
    _prev_fingerprint = None
    _stuck_image_timer = Timer(30, count=0)

    def __init__(self, *args, auto_start_emulator=True, initialize_runtime=True, **kwargs):
        """
        初始化设备连接。

        Args:
            auto_start_emulator: 连接不到设备时是否自动启动模拟器。
            initialize_runtime: 是否执行常规运行时初始化，包括配置修正、
                基准测试和控制预热。仅供受限的收尾操作关闭。
        """
        # 初始化模拟器管理平台
        self._platform = None
        self.click_record = collections.deque(maxlen=50)

        for trial in range(4):
            try:
                super().__init__(*args, **kwargs)
                break
            except EmulatorNotRunningError:
                if not auto_start_emulator:
                    raise
                if trial >= 3:
                    logger.error('[Device] 3 次启动尝试后设备仍离线，交由调用方恢复')
                    # 有限启动尝试耗尽不代表配置错误，保留离线异常供上层决定。
                    raise
                # 尝试启动模拟器
                if self.emulator_instance is not None:
                    try:
                        # 传 trial 让等待时间随重试次数逐级放宽（60 → 90 → …），
                        # 与调度器侧的 _try_restart_emulator 同一套阶梯
                        self.emulator_start(failures=trial)
                    except EmulatorOpBusy as e:
                        # 已有其它恢复流程在操作模拟器（通常是正在冷启动它）。
                        # 这不是本设备启动失败，而是"暂时不可用"：直接冒泡成
                        # EmulatorNotRunningError 交给调度器的恢复路径，
                        # 否则会白跑 4 次尝试并把调度器以 RequestHumanTakeover 停掉。
                        logger.warning(f'[Device] {e}')
                        raise EmulatorNotRunningError(str(e)) from e
                else:
                    logger.critical(
                        f'错误 未找到序列号为 "{self.config.Emulator_Serial}" 的模拟器，'
                        f'请设置一个正确的序列号'
                    )
                    raise RequestHumanTakeover

        # 确保 package 属性存在（部分连接模式可能不会设置它）
        # AppControl.app_is_running() 会用到此属性
        if not hasattr(self, 'package'):
            # 回退到配置值；如果是 'auto'，后续检测会更新它
            self.package = getattr(self.config, 'Emulator_PackageName', 'auto')

        if initialize_runtime:
            # 自动填充模拟器信息
            if IS_WINDOWS:
                if self.config.EmulatorInfo_Emulator == 'auto' or self.modavd_instance:
                    _ = self.emulator_instance

                emulator = self.config.EmulatorInfo_Emulator
                if emulator in (
                    *EmulatorBase.MuMuPlayerFamily, *EmulatorBase.LDPlayerFamily,
                    *EmulatorBase.NoxPlayerFamily, *EmulatorBase.BlueStacksFamily,
                    EmulatorBase.BlueStacks4HyperV, EmulatorBase.BlueStacks5HyperV, EmulatorBase.MEmuPlayer,
                ):
                    logger.info(f'[设备-模拟器] 当前使用 {emulator}，推荐试试免费开源的 ModAVD，'
                                '支持无窗口运行：https://modavd.github.io/')

            # Mac 上提升运行中模拟器的优先级
            if IS_MACINTOSH:
                try:
                    self.platform.boost_running_emulator_priority()
                except Exception as e:
                    logger.warning(f'[设备-模拟器] 提升模拟器优先级失败: {e}')

            self.screenshot_interval_set()
            self.method_check()

            # 自动选择最快的截图方式
            if not self.config.is_template_config and self.config.Emulator_ScreenshotMethod == 'auto':
                self.run_simple_screenshot_benchmark()
            # 自动选择 OCR 设备
            if not self.config.is_template_config and self.config.Optimization_OcrDevice == 'auto':
                self.run_simple_ocr_benchmark()

            # 提前初始化控制方式
            if self.config.is_actual_task:
                if self.config.Emulator_ControlMethod == 'MaaTouch':
                    self.early_maatouch_init()
                if self.config.Emulator_ControlMethod == 'minitouch':
                    self.early_minitouch_init()
        else:
            self._set_screenshot_interval_readonly()

    @classmethod
    def for_existing_device(cls, config):
        """连接已运行的设备，不启动模拟器或修改配置。

        用于调度器停止后的短暂收尾操作。连接失败会直接抛出
        ``EmulatorNotRunningError``，调用方应记录后结束，不得转为启动流程。
        """
        return cls(config=config, auto_start_emulator=False, initialize_runtime=False)

    def _set_screenshot_interval_readonly(self):
        """按现有配置设置截图间隔，但不修正或写回配置。"""
        interval = self.config.Optimization_ScreenshotInterval
        maximum = 0.2 if self.config.Emulator_ScreenshotMethod in ['nemu_ipc', 'ldopengl', 'modavd'] else 0.3
        interval = limit_in(interval, 0.001, maximum)
        if self.config.Emulator_ScreenshotMethod == 'scrcpy':
            interval = 0.1
        self._screenshot_interval.limit = interval

    @property
    def platform(self):
        """
        获取模拟器管理平台实例。

        惰性初始化，首次访问时创建 Platform 实例。
        """
        if self._platform is None:
            # 当模拟器离线时（通常是需要自动启动的场景），
            # 必须避免在此触发完整的 ADB 连接，否则 Platform 会再次抛出
            # EmulatorNotRunningError，而此时 Device.__init__ 正在处理该异常。
            #
            # 因此使用 connect=False 构造 Platform，仅执行轻量初始化
            # （config/adb_client/serial），足以发现 emulator_instance 和
            # 调用 emulator_start()；真正的 ADB 连接在 Device 初始化完成后
            # 由 Connection 完成。
            self._platform = Platform(self.config, connect=False)
        return self._platform

    @property
    def emulator_instance(self):
        """
        获取当前模拟器实例。

        Returns:
            模拟器实例对象，未找到时返回 None。
        """
        return self.platform.emulator_instance

    def emulator_start(self, deep=False, failures=0):
        """
        启动模拟器，委托给平台特定实现。

        Args:
            deep (bool): 深度重启标志（结束 MuMu 全部进程再启动）。
                仅 MuMu12 有对应实现，其它平台忽略该参数。
            failures (int): 本次之前已连续失败几次，平台据此选取启动监视的
                等待时长（越长越有耐心）；其它平台忽略。
        """
        self.modavd_release()
        return self.platform.emulator_start(deep=deep, failures=failures)

    def emulator_stop(self):
        """
        停止模拟器，委托给平台特定实现。
        """
        self.modavd_release()
        return self.platform.emulator_stop()

    def run_simple_screenshot_benchmark(self):
        """
        运行截图方式基准测试，每种方式测试 3 次，选择最快的写入配置。
        """
        logger.info('[设备-基准测试] 运行截图方式基准测试')
        # 先检查分辨率
        self.resolution_check_uiautomator2()
        # 执行基准测试
        from module.daemon.benchmark import Benchmark
        bench = Benchmark(config=self.config, device=self)
        method = bench.run_simple_screenshot_benchmark()
        # 写入配置（控制方式不做联动改写，尊重用户手动选择）
        with self.config.multi_set():
            self.config.Emulator_ScreenshotMethod = method

    def run_simple_ocr_benchmark(self):
        """
        运行 OCR 设备基准测试，优先测试 GPU。

        准确率 100% 则选择 'gpu'，否则回退到 'cpu'。
        """
        from module.runtime.setting import State

        if State.worker_cpu_ocr:
            # 低内存模式仅覆盖本轮 OCR 设备，不启动额外推理器或写回配置。
            return
        logger.info('[设备-基准测试] 运行OCR设备基准测试')
        from module.daemon.ocr_benchmark import OcrBenchmark
        bench = OcrBenchmark(config=self.config, device=self)
        device = bench.run_simple_ocr_benchmark()
        # 写入配置
        with self.config.multi_set():
            self.config.Optimization_OcrDevice = device
            # 写入配置后需要重新执行 reset_ocr_model()。
            # 因为 run_simple_ocr_benchmark() 内部会覆盖并调用 reset，
            # 必须确保最终状态与刚保存的配置一致。
            from module.ocr.al_ocr import reset_ocr_model
            reset_ocr_model()

    def method_check(self):
        """
        检查截图方式和控制方式的组合是否合法。
        """
        if self.serial == 'azurpilot_android':
            if self.config.Emulator_ScreenshotMethod != 'azurpilot_android' \
                    or self.config.Emulator_ControlMethod != 'azurpilot_android':
                raise RequestHumanTakeover('Android 虚拟屏必须同时选择 azurpilot_android 截图和控制方式')
            return
        if self.config.Emulator_ControlMethod == 'Hermit' and not self.is_vmos:
            raise RequestHumanTakeover('控制方式 Hermit 仅支持在 VMOS 虚拟机中使用')
        if self.modavd_instance:
            # 保留用户的通用后端设置，仅替换旧模拟器的专用接口。
            if self.config.Emulator_ScreenshotMethod in ('nemu_ipc', 'ldopengl'):
                method = 'modavd' if self.modavd_available() else 'ADB'
                logger.warning(f'[设备-ModAVD] 旧模拟器截图方式不可用，本次使用 {method}')
                self.config.override(Emulator_ScreenshotMethod=method)
            if self.config.Emulator_ControlMethod == 'nemu_ipc':
                logger.warning('[设备-ModAVD] MuMu 触控不可用，本次使用 MaaTouch')
                self.config.override(Emulator_ControlMethod='MaaTouch')
        # 显式选择的后端由其自身初始化；只有选了 auto 才进行截图基准测试。

    LOGGED_IN_ELSEWHERE_AREA = (400, 290, 880, 400)
    LOGGED_IN_ELSEWHERE_CJK_KEYWORDS = (
        '别处登录',
        '别处登陆',
        '別處登錄',
        '別處登入',
        '其他地方登錄',
        '其他地方登入',
        '他の端末',
        '別の端末',
        '別端末',
    )
    LOGGED_IN_ELSEWHERE_EN_KEYWORDS = (
        'logged in elsewhere',
        'logged in on another',
        'another device',
    )

    @classmethod
    def _is_logged_in_elsewhere_text(cls, text):
        """判断弹窗正文 OCR 文本是否表示账号在别处登录。"""
        if not text:
            return False
        compact = re.sub(r'\s+', '', str(text)).lower()
        if any(keyword in compact for keyword in cls.LOGGED_IN_ELSEWHERE_CJK_KEYWORDS):
            return True
        normalized_en = ' '.join(str(text).lower().split())
        return any(keyword in normalized_en for keyword in cls.LOGGED_IN_ELSEWHERE_EN_KEYWORDS)

    def _ocr_logged_in_elsewhere_text(self, image):
        """对单按钮信息弹窗正文区域执行白色文字 OCR。"""
        import module.config.server as server
        from module.ocr.ocr import Ocr

        lang_map = {
            'tw': 'tw',
            'jp': 'jp',
            'en': 'ppocr_v6',
        }
        lang = lang_map.get(server.server, 'cnocr')
        ocr = Ocr(
            self.LOGGED_IN_ELSEWHERE_AREA,
            lang=lang,
            letter=(255, 255, 255),
            threshold=128,
            name='LOGGED_IN_ELSEWHERE',
        )
        ocr.SHOW_LOG = False
        return ocr.ocr(image)

    def handle_logged_in_elsewhere(self):
        """检测「您在别处登录」弹窗；开启功能时抛出异常以关闭模拟器并等待重启。

        仅在当前画面出现单按钮信息弹窗（匹配 GET_MISSION）时才执行局部 OCR，
        常规画面不触发 OCR，不影响截图性能。

        Returns:
            bool: 未命中或功能未开启时返回 False。

        Raises:
            GameLoggedInElsewhereError: 确认当前弹窗为别处登录提示时抛出。
        """
        if not getattr(self.config, 'EmulatorManagement_LoggedInElsewhereEnable', False):
            return False
        if self.image is None or getattr(self.image, 'shape', (0, 0))[:2] != (720, 1280):
            return False

        from module.handler.assets import GET_MISSION

        timer = self.__dict__.get('_logged_in_elsewhere_ocr_timer')
        if not GET_MISSION.match(self.image, offset=(30, 30)):
            if timer is not None:
                timer.clear()
            return False

        if timer is not None and timer.started() and not timer.reached():
            return False

        try:
            text = self._ocr_logged_in_elsewhere_text(self.image)
        except Exception as e:
            logger.warning(f'[设备-别处登录] 弹窗文本 OCR 识别失败，已跳过本次检测: {e}')
            if timer is None:
                timer = Timer(1.0)
                self._logged_in_elsewhere_ocr_timer = timer
            timer.reset()
            return False

        if self._is_logged_in_elsewhere_text(text):
            if timer is not None:
                timer.clear()
            logger.warning(f'[设备-别处登录] 检测到别处登录弹窗: {text!r}')
            raise GameLoggedInElsewhereError(text)

        if timer is None:
            timer = Timer(1.0)
            self._logged_in_elsewhere_ocr_timer = timer
        timer.reset()
        return False

    def handle_night_commission(self, daily_trigger='21:00', threshold=30):
        """
        检测并处理夜间委托刷新弹窗。

        Args:
            daily_trigger: 委托刷新时间点。
            threshold: 刷新时间前后多少秒内触发检测。

        Returns:
            是否点击了委托弹窗。
        """
        update = get_server_next_update(daily_trigger=daily_trigger)
        now = current_time()
        diff = (update.timestamp() - now.timestamp()) % 86400
        if threshold < diff < 86400 - threshold:
            return False

        from module.handler.assets import GET_MISSION

        if GET_MISSION.match(self.image, offset=True):
            logger.info('[设备-委托] 夜间委托出现')
            self.click(GET_MISSION)
            return True

        return False

    def screenshot(self):
        """
        截取屏幕截图，包含卡死检测和夜间委托处理。

        Returns:
            截图图像，numpy 数组格式。
        """
        self.stuck_record_check()

        try:
            super().screenshot()
        except RequestHumanTakeover:
            if self.serial == 'azurpilot_android':
                raise
            if not self.ascreencap_available:
                logger.error('[设备-截图] 当前设备aScreenCap不可用，回退到auto')
                self.run_simple_screenshot_benchmark()
                super().screenshot()
            else:
                raise

        self.handle_logged_in_elsewhere()

        if self.handle_night_commission():
            super().screenshot()
            self.handle_logged_in_elsewhere()

        self._check_image_stuck()
        from module.statistics.resource_flow import reward_frame
        reward_frame(self.config, self.image)
        return self.image

    def dump_hierarchy(self) -> etree._Element:
        """导出当前界面 UI 控件树层次结构。

        Returns:
            界面控件树的根节点 Element 对象。
        """
        self.stuck_record_check()
        return super().dump_hierarchy()

    def release_during_wait(self):
        """等待期间释放截图资源，避免后台持续占用。"""
        # Scrcpy 服务端持续发送视频流，等待期间需要停止
        if self.config.Emulator_ScreenshotMethod == 'scrcpy':
            self._scrcpy_server_stop()
        if self.config.Emulator_ScreenshotMethod == 'nemu_ipc':
            self.nemu_ipc_release()
        self.modavd_release()

    def get_orientation(self):
        """获取屏幕方向，方向变化时触发底层控制回调。

        Returns:
            int: 屏幕方向角度（0, 90, 180, 270）。
        """
        o = super().get_orientation()

        if self.serial != 'azurpilot_android':
            self.on_orientation_change_maatouch()

        return o

    def stuck_record_add(self, button):
        """记录检测到的界面按钮或元素标识。

        Args:
            button: 按钮实例或名称标识。
        """
        self.detect_record.add(str(button))

    def stuck_record_clear(self):
        """清除卡死检测记录并重置所有防卡死定时器。"""
        self.detect_record = set()
        self.stuck_timer.reset()
        self.stuck_timer_long.reset()
        self._stuck_image_timer.clear()

    @contextmanager
    def stuck_timeout_override(self, image_stuck=None, long_wait=None):
        """临时覆盖卡死检测的超时阈值，退出上下文后自动恢复。

        用于登录等待等已知会长时间保持静态画面的场景（如后台模拟器慢启动），
        避免 _stuck_image_timer 过早触发 GameStuckError 造成重启死循环。

        Args:
            image_stuck (int | float, optional): 截图无变化判卡死的时间上限，None 表示不修改。
            long_wait (int | float, optional): 长等待判卡死的时间上限，None 表示不修改。

        Yields:
            None
        """
        overrides = []
        if image_stuck is not None:
            overrides.append((self._stuck_image_timer, self._stuck_image_timer.limit))
            self._stuck_image_timer.limit = image_stuck
        if long_wait is not None:
            overrides.append((self.stuck_timer_long, self.stuck_timer_long.limit))
            self.stuck_timer_long.limit = long_wait
        try:
            yield
        finally:
            for timer_obj, limit in overrides:
                timer_obj.limit = limit

    def _check_image_stuck(self):
        """检查截图是否长时间处于静止未变化状态。

        Raises:
            GameStuckError: 截图长时间未发生变化且游戏仍在运行。
            GameNotRunningError: 截图未发生变化且游戏进程已退出。
        """
        if self.image is None:
            return

        small = cv2.resize(self.image, (16, 16))
        fp = hash(small.tobytes())

        if self._prev_fingerprint is not None and fp == self._prev_fingerprint:
            self._stuck_image_timer.start()
            if self._stuck_image_timer.reached():
                show_function_call()
                logger.warning(f'[设备-卡死] 截图超过 {self._stuck_image_timer.limit}s 未变化')
                self.stuck_record_clear()
                if self.app_is_running():
                    raise GameStuckError('[设备-卡死] 截图未变化')
                else:
                    raise GameNotRunningError('[设备-卡死] 游戏已退出')
        else:
            self._prev_fingerprint = fp
            self._stuck_image_timer.clear()

    def stuck_record_check(self):
        """检查是否卡死（操作超时或长时间无有效截图操作）。

        Raises:
            GameStuckError: 游戏卡死。
            GameNotRunningError: 游戏已退出。
        """
        reached = self.stuck_timer.reached()
        reached_long = self.stuck_timer_long.reached()

        if not reached:
            return False
        if not reached_long:
            for button in self.stuck_long_wait_list:
                if button in self.detect_record:
                    return False

        show_function_call()
        logger.warning('[设备-卡死] 等待时间过长')
        logger.warning(f'[设备-卡死] 等待中: {self.detect_record}')
        self.stuck_record_clear()

        if self.app_is_running():
            raise GameStuckError('[设备-卡死] 等待时间过长')
        else:
            raise GameNotRunningError('[设备-卡死] 游戏已退出')

    def handle_control_check(self, button):
        """控制前置检查，重置卡死记录并检测点击频率是否异常。

        Args:
            button: 即将点击或操作的按钮对象或操作名。
        """
        wait_control_interval(self)
        self.stuck_record_clear()
        self.click_record_add(button)
        self.click_record_check()

    def click_record_add(self, button):
        """将操作记录追加到最近点击队列中。

        Args:
            button: 按钮实例或操作标识。
        """
        self.click_record.append(str(button))

    def click_record_clear(self):
        """清空最近点击记录队列。"""
        self.click_record.clear()

    def click_record_remove(self, button):
        """从点击记录中移除指定按钮的所有记录。

        Args:
            button: 要移除的按钮对象。

        Returns:
            int: 移除的记录数量。
        """
        removed = 0
        for _ in range(self.click_record.maxlen):
            try:
                self.click_record.remove(str(button))
                removed += 1
            except ValueError:
                # 队列中已无该值
                break

        return removed

    def click_record_check(self):
        """检测连续 50 次同按钮操作或双按钮交替操作。

        已确认的状态推进由调用方通过 click_record_clear() 清理。
        地图滑动由 Camera 的位移确认和有界定位保护，不按按钮次数判定。

        Raises:
            GameTooManyClickError: 点击频率异常。
        """
        if len(self.click_record) < 50:
            return
        record = list(self.click_record)[-50:]
        if any(name.startswith('MAP_SWIPE_') for name in record):
            return
        if all(name == record[0] for name in record):
            reason = f'按钮点击次数过多: {record[0]}'
        elif record[0] != record[1] and all(name == record[index % 2] for index, name in enumerate(record)):
            reason = f'两个按钮交替点击次数过多: {record[0]}, {record[1]}'
        else:
            return
        show_function_call()
        logger.warning(f'[设备-点击] {reason}')
        logger.warning(f'[设备-点击] 点击历史: {record}')
        self.click_record_clear()
        raise GameTooManyClickError(f'[设备-点击] {reason}')

    def disable_stuck_detection(self):
        """禁用卡死检测，用于半自动模式和调试场景。"""
        logger.info('[设备-检测] 禁用卡死检测')

        def empty_function(*arg, **kwargs):
            return False

        self.click_record_check = empty_function
        self.stuck_record_check = empty_function

    def app_start(self):
        """启动游戏应用。

        检查配置是否允许自动处理错误，执行账号恢复与画质设置同步后启动游戏并清空卡死记录。

        Raises:
            RequestHumanTakeover: 当未启用错误处理配置时抛出。
        """
        if not self.config.Error_HandleError:
            logger.critical('[Device] 错误 因 HandleError 已禁用，未能启动/停止应用')
            logger.critical('[Device] 请启用 Alas.Error.HandleError 或手动登录碧蓝航线')
            raise RequestHumanTakeover
        # 与推荐配置共用启动前流程：设备已连接，先恢复账号，再写配置，最后启动游戏。
        from module.api.account_service import restore_worker
        restore_worker(self.config.config_name, device=self)
        wait_for_stop = getattr(self, '_game_settings_wait_for_stop', False)
        self._game_settings_wait_for_stop = False
        if getattr(self.config, 'Emulator_GameSettings', False):
            from module.game_setting.player_prefs import apply_recommended_game_settings

            apply_recommended_game_settings(self, wait_for_stop=wait_for_stop)
        if getattr(self.config, 'Emulator_DisableChannelFloat', False):
            from module.game_setting.channel_float import disable_channel_float

            disable_channel_float(self, wait_for_stop=wait_for_stop)
        super().app_start()
        self.stuck_record_clear()
        self.click_record_clear()

    def app_stop(self):
        """停止游戏应用。

        检查配置是否允许自动处理错误，停止应用并清空卡死和点击记录。

        Raises:
            RequestHumanTakeover: 当未启用错误处理配置时抛出。
        """
        if not self.config.Error_HandleError:
            logger.critical('[Device] 错误 因 HandleError 已禁用，未能启动/停止应用')
            logger.critical('[Device] 请启用 Alas.Error.HandleError 或手动登录碧蓝航线')
            raise RequestHumanTakeover
        super().app_stop()
        if (getattr(self.config, 'Emulator_GameSettings', False)
                or getattr(self.config, 'Emulator_DisableChannelFloat', False)):
            self._game_settings_wait_for_stop = True
        self.stuck_record_clear()
        self.click_record_clear()
