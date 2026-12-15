from deploy.Windows.emulator import EmulatorManager
from deploy.Windows.logger import Progress, logger


class AdbManager(EmulatorManager):
    """Windows 下 ADB 服务初始化与设备连接管理器。"""

    def adb_install(self):
        """启动并初始化 ADB 服务，完成模拟器连接与环境检查。"""
        logger.hr('Start ADB service', 0)

        if self.ReplaceAdb:
            logger.hr('Replace ADB', 1)
            self.adb_replace()
            Progress.AdbReplace()
        if self.AutoConnect:
            logger.hr('ADB Connect', 1)
            self.brute_force_connect()
            Progress.AdbConnect()
