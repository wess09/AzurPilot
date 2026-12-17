"""平台控制基类。定义模拟器启动、停止、重启的抽象接口，
管理 EmulatorInfo 配置和实例生命周期。"""

import os
import sys
import typing as t
import subprocess

from dataclasses import dataclass

from module.base.decorator import cached_property, del_cached_property
from module.base.ssh import clear_ssh_host_key
from module.device.connection import Connection
from module.device.method.utils import get_serial_pair
from module.device.platform.emulator_base import EmulatorInstanceBase, EmulatorManagerBase, remove_duplicated_path
from module.logger import logger
from module.map.map_grids import SelectedGrids


@dataclass(slots=True, kw_only=True)
class EmulatorInfo:
    """模拟器信息配置模型。"""
    emulator: str = ''
    name: str = ''
    path: str = ''

    def __post_init__(self):
        for field in ('emulator', 'name', 'path'):
            if not isinstance(getattr(self, field), str):
                raise ValueError(f'EmulatorInfo.{field} must be a string')


def serial_to_id(serial: str):
    """根据 serial 端口推算 MuMu12 等模拟器的实例 ID。

    例如:
        "127.0.0.1:16384" -> 0
        "127.0.0.1:16416" -> 1
        端口 16414 到 16418 -> 1

    Args:
        serial (str): 设备序列号，格式如 "127.0.0.1:16384"。

    Returns:
        int: 推算出的实例 ID，若推算失败或超出范围则返回 None。
    """
    try:
        port = int(serial.split(':')[1])
    except (IndexError, ValueError):
        return None
    index, offset = divmod(port - 16384 + 16, 32)
    offset -= 16
    if 0 <= index < 32 and offset in [-2, -1, 0, 1, 2]:
        return index
    else:
        return None


class PlatformBase(Connection, EmulatorManagerBase):
    """
    平台基类，平台可以是不同操作系统或云手机服务。
    每个 `Platform` 子类必须实现以下 API:
    - all_emulators()
    - all_emulator_instances()
    - emulator_start()
    - emulator_stop()
    """

    def __init__(self, config, *, connect: bool = True):
        """
        Args:
            config: AzurLaneConfig 实例或配置名称
            connect: 是否立即建立 ADB 连接
        """
        if connect:
            super().__init__(config)
        else:
            from module.device.connection_attr import ConnectionAttr
            ConnectionAttr.__init__(self, config)

    def emulator_start(self, deep=False, failures=0):
        """
        启动模拟器，直到启动完成。
        - 需要支持重试。
        - 禁止使用无聊的 sleep 来等待启动。

        Args:
            deep (bool): 深度重启标志。仅 MuMu12（PlatformWindows）有对应的
                实现，其它平台忽略该参数——保留它是为了让调用方无需按平台
                分支传参。
            failures (int): 本次之前已连续失败几次。同样只有 MuMu12 使用，
                其它平台忽略。
        """
        emulator = getattr(self.config, 'EmulatorInfo_Emulator', '')
        if emulator == 'SSH':
            self.run_remote_ssh_command(
                getattr(self.config, 'EmulatorInfo_RemoteStartCommand', '')
            )
        else:
            logger.info(f'[设备-平台] 当前平台 {sys.platform} 不支持启动模拟器 ({emulator})，跳过')
            return False

    def emulator_stop(self):
        """
        停止模拟器。
        """
        emulator = getattr(self.config, 'EmulatorInfo_Emulator', '')
        if emulator == 'SSH':
            self.run_remote_ssh_command(
                getattr(self.config, 'EmulatorInfo_RemoteStopCommand', '')
            )
        else:
            logger.info(f'[设备-平台] 当前平台 {sys.platform} 不支持停止模拟器 ({emulator})，跳过')
            return False

    def run_remote_ssh_command(self, command=None):
        """
        通过远程 SSH 执行命令。

        Args:
            command: 要执行的远程命令
        """
        if not getattr(self.config, 'EmulatorInfo_EnableRemoteSSH', False):
            logger.info('[设备-SSH] 远程SSH未启用 (EnableRemoteSSH=False)，跳过')
            return

        host = self.config.EmulatorInfo_RemoteSSHHost
        port = self.config.EmulatorInfo_RemoteSSHPort
        user = self.config.EmulatorInfo_RemoteSSHUser
        key = getattr(self.config, 'EmulatorInfo_RemoteSSHPublicKey', '')

        if not command:
            logger.warning('[设备-SSH] 未提供SSH命令，跳过')
            return

        if not host:
            logger.warning(f'[设备-SSH] RemoteSSHHost为空，跳过远程SSH命令: {command}')
            return

        logger.hr('远程SSH命令', level=1)
        target = f'{user}@{host}' if user else host
        clear_ssh_host_key(host, port)
        # -n: 将 stdin 重定向到 /dev/null
        # -T: 禁用伪终端分配
        # BatchMode: 避免在密码提示时挂起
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
                    user_env = os.environ.get('USERNAME')
                    subprocess.run(['icacls', key_file, '/reset'], capture_output=True)
                    subprocess.run(['icacls', key_file, '/inheritance:r'], capture_output=True)
                    subprocess.run(['icacls', key_file, '/grant:r', f'{user_env}:F'], capture_output=True)
                else:
                    os.chmod(key_file, 0o600)

                cmd += ['-i', key_file]
                logger.info(f'[设备-SSH] 使用提供的私钥进行认证')
            except Exception as e:
                logger.error(f'[设备-SSH] 创建或保护临时密钥文件失败: {e}')

        cmd += [target, command]
        logger.info(f'[设备-SSH] 执行远程命令: {" ".join(cmd)}')

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )

            # 缓存 stderr 输出，仅在失败时显示
            stderr_content = []

            import threading

            def collect_stderr():
                for line in process.stderr:
                    stderr_content.append(line.strip())

            def collect_stdout():
                for line in process.stdout:
                    logger.info(f'[设备-SSH] 远程输出: {line.strip()}')

            stderr_thread = threading.Thread(target=collect_stderr)
            stdout_thread = threading.Thread(target=collect_stdout)
            stderr_thread.start()
            stdout_thread.start()

            try:
                # 主线程等待进程退出
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                logger.error('[设备-SSH] 远程SSH命令30秒超时')
            finally:
                stderr_thread.join(timeout=5)
                stdout_thread.join(timeout=5)

            if process.returncode == 0:
                logger.info('[设备-SSH] 远程命令执行成功')
            else:
                logger.error(f'[设备-SSH] 远程命令失败，返回码 {process.returncode}')
                for line in stderr_content:
                    logger.error(f'[设备-SSH] 远程错误: {line}')
        except Exception as e:
            logger.error(f'[设备-SSH] 执行远程SSH命令失败: {e}')
        finally:
            if key_file and os.path.exists(key_file):
                try:
                    os.remove(key_file)
                except Exception as e:
                    logger.error(f'[设备-SSH] 移除临时密钥文件失败: {e}')

    @cached_property
    def emulator_info(self) -> EmulatorInfo:
        """
        从配置中解析模拟器信息。

        Returns:
            EmulatorInfo: 模拟器信息
        """
        emulator = self.config.EmulatorInfo_Emulator
        if emulator == 'auto':
            emulator = ''

        return EmulatorInfo(
            emulator=emulator,
            name=self._emulator_field('name'),
            path=self._emulator_field('path'),
        )

    @cached_property
    def emulator_instance(self) -> t.Optional[EmulatorInstanceBase]:
        """
        查找并返回当前配置对应的模拟器实例。

        Returns:
            EmulatorInstanceBase: 模拟器实例，未找到则返回 None
        """
        data = self.emulator_info
        old_info = dict(
            emulator=data.emulator,
            path=data.path,
            name=data.name,
        )
        # 将 emulator-5554 重定向到 127.0.0.1:5555
        serial = self.serial
        port_serial, _ = get_serial_pair(self.serial)
        if port_serial is not None:
            serial = port_serial

        instance = self.modavd_instance or self.find_emulator_instance(
            serial=serial,
            name=data.name,
            path=data.path,
            emulator=data.emulator,
        )

        # 写入完整的模拟器数据
        if instance is not None:
            new_info = dict(
                emulator=instance.type,
                path=instance.path,
                name=instance.name,
            )
            if new_info != old_info:
                with self.config.multi_set():
                    self.config.EmulatorInfo_Emulator = instance.type
                    self.config.EmulatorInfo_name = instance.name
                    self.config.EmulatorInfo_path = instance.path
                del_cached_property(self, 'emulator_info')

        return instance

    def find_emulator_instance(
            self,
            serial: str,
            name: str = None,
            path: str = None,
            emulator: str = None
    ) -> t.Optional[EmulatorInstanceBase]:
        """
        通过序列号、名称、路径和类型查找模拟器实例。

        Args:
            serial: 序列号，如 "127.0.0.1:5555"
            name: 实例名称，如 "Nougat64"
            path: 模拟器安装路径，如 "C:/Program Files/BlueStacks_nxt/HD-Player.exe"
            emulator: 模拟器类型，定义在 Emulator 类中，如 "BlueStacks5"

        Returns:
            EmulatorInstanceBase: 模拟器实例，未找到则返回 None
        """
        logger.hr('查找模拟器实例', level=2)
        if emulator == 'SSH':
            instance = EmulatorInstanceBase(
                serial=serial,
                name=name or '',
                path=path or '',
            )
            # 为 SSH 实例临时修改 type 属性
            instance.__dict__['type'] = 'SSH'
            logger.hr('模拟器实例', level=2)
            logger.info(f'[设备-平台] 找到模拟器实例 (SSH): {instance}')
            return instance

        instances = SelectedGrids(self.all_emulator_instances)
        for instance in instances:
            logger.info(instance)
        search_args = dict(serial=serial)

        # 按序列号搜索
        select = instances.select(**search_args)
        if select.count == 0:
            logger.warning(f'[设备-平台] 未找到模拟器实例 {search_args}，序列号无效')

            # MuMu12 serial 漂移修复（从原位置的死代码移到此处）
            # MuMu12 运行时 serial 为 127.0.0.1:16384，停止后 .nemu 配置中可能为 127.0.0.1:7555
            # 此时通过 serial 推算 instance_id，再按 id 匹配实例
            instance_id = serial_to_id(serial)
            if instance_id is not None:
                select_by_id = instances.select(MuMuPlayer12_id=instance_id)
                if select_by_id.count >= 1:
                    instance = select_by_id[0]
                    logger.hr('模拟器实例', level=2)
                    logger.info(f'[设备-模拟器] 找到模拟器实例 (MuMu12 ID匹配，'
                                f'配置序列号 {serial} → 实例 {instance}): {instance}')
                    # 更新实例的 serial 为配置中的值，确保后续启停命令使用正确的端口
                    instance.serial = serial
                    return instance

            # Fallback: 当枚举列表中找不到实例时，尝试从配置中已知的信息直接构造实例
            # 典型场景：电脑重启后，MuMu12 进程未运行，注册表/MuiCache 条目可能被清理，
            # 导致 all_emulator_instances 中不包含 MuMu12 实例。
            # 但配置中已保存了 EmulatorInfo_Emulator/name/path（来自上次成功运行），
            # 利用这些信息可以直接构造实例并启动模拟器。
            if emulator and path and name and serial:
                logger.info(f'[设备-模拟器] 尝试从配置构造回退实例: '
                            f'emulator={emulator}, name={name}, path={path}, serial={serial}')
                if os.path.exists(path):
                    fallback = EmulatorInstanceBase(
                        serial=serial,
                        name=name,
                        path=path,
                    )
                    # 验证构造的实例类型是否与配置一致
                    # 注意：基类 EmulatorInstanceBase 的 type 依赖 EmulatorBase，
                    # 可能无法识别具体类型（返回空字符串），因此对空类型做兼容
                    fallback_type = fallback.type
                    if fallback_type == emulator or not fallback_type:
                        # 类型匹配或基类无法识别类型时，信任配置中的类型
                        fallback.__dict__['type'] = emulator
                        logger.hr('模拟器实例', level=2)
                        logger.info(f'[设备-平台] 找到模拟器实例 (配置回退): {fallback}')
                        return fallback
                    else:
                        logger.warning(f'[设备-模拟器] 回退实例类型不匹配: '
                                      f'预期 {emulator}, 实际 {fallback_type}')
                else:
                    logger.warning(f'[设备-平台] 回退路径不存在: {path}')

            return None
        if select.count == 1:
            instance = select[0]
            logger.hr('模拟器实例', level=2)
            logger.info(f'[设备-平台] 找到模拟器实例: {instance}')
            return instance

        # 在多个同序列号实例中，优先按模拟器类型搜索（用户最容易配置的选项，更可靠）
        if emulator:
            search_args['type'] = emulator
            select = instances.select(**search_args)
            if select.count == 0:
                logger.warning(f'[设备-平台] 未找到模拟器实例 {search_args}，类型无效')
                search_args.pop('type')
            elif select.count == 1:
                instance = select[0]
                logger.hr('模拟器实例', level=2)
                logger.info(f'[设备-平台] 找到模拟器实例: {instance}')
                return instance

        # 多个同序列号实例，按名称搜索
        if name:
            search_args['name'] = name
            select = instances.select(**search_args)
            if select.count == 0:
                logger.warning(f'[设备-平台] 未找到模拟器实例 {search_args}，名称无效')
                search_args.pop('name')
            elif select.count == 1:
                instance = select[0]
                logger.hr('模拟器实例', level=2)
                logger.info(f'[设备-平台] 找到模拟器实例: {instance}')
                return instance

        # 多个同序列号和名称的实例，按路径搜索
        if path:
            search_args['path'] = path
            select = instances.select(**search_args)
            if select.count == 0:
                logger.warning(f'[设备-平台] 未找到模拟器实例 {search_args}，路径无效')
                search_args.pop('path')
            elif select.count == 1:
                instance = select[0]
                logger.hr('模拟器实例', level=2)
                logger.info(f'[设备-平台] 找到模拟器实例: {instance}')
                return instance

        # 仍然有多个实例，从正在运行的模拟器中查找
        running = remove_duplicated_path(list(self.iter_running_emulator()))
        logger.info('[设备-平台] 运行中的模拟器')
        for exe in running:
            logger.info(exe)
        if len(running) == 1:
            logger.info('[设备-平台] 只有一个运行中的模拟器')
            # 等同于按路径搜索
            search_args['path'] = running[0]
            select = instances.select(**search_args)
            if select.count == 0:
                logger.warning(f'[设备-平台] 未找到模拟器实例 {search_args}，路径无效')
                search_args.pop('path')
            elif select.count == 1:
                instance = select[0]
                logger.hr('模拟器实例', level=2)
                logger.info(f'[设备-平台] 找到模拟器实例: {instance}')
                return instance

        # 仍然有多个实例
        logger.warning(f'[设备-平台] 找到多个模拟器实例 {search_args}')
        return None
