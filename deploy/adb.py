from deploy.config import DeployConfig
from deploy.emulator import EmulatorConnect
from deploy.logger import logger
from deploy.utils import *


class AdbManager(DeployConfig):
    """ADB 服务管理与设备连接器。"""

    @cached_property
    def adb(self):
        """获取 ADB 可执行文件路径。

        Returns:
            str: ADB 可执行文件绝对路径或回退命令 'adb'。
        """
        exe = self.filepath('AdbExecutable')
        if os.path.exists(exe):
            return exe

        logger.warning(f'AdbExecutable: {exe} does not exist, use `adb` instead')
        return 'adb'

    def adb_install(self):
        """启动并初始化 ADB 服务，完成模拟器连接与环境检查。"""
        logger.hr('Start ADB service', 0)

        emulator = EmulatorConnect(adb=self.adb)
        if self.ReplaceAdb:
            logger.hr('Replace ADB', 1)
            emulator.adb_replace()
        elif self.AutoConnect:
            logger.hr('ADB Connect', 1)
            emulator.brute_force_connect()
