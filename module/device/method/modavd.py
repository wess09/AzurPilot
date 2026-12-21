"""ModAVD 共享内存截图，脚本触控使用独立控制后端。"""
from pathlib import Path

from module.device.platform.modavd_extras import ModAVDCapture
from module.base.decorator import cached_property
from module.device.connection import Connection
from module.device.method.retry import retry_backend
from module.exception import RequestHumanTakeover
from module.logger import logger


def _recover(device, error, trial):
    logger.warning(f'[设备-ModAVD] {error}')
    if isinstance(error, RuntimeError):
        return device.modavd_release
    return None


class ModAVD(Connection):
    @cached_property
    def modavd_capture(self):
        if not self.modavd_instance:
            raise RequestHumanTakeover('ModAVD 截图需要匹配的 ModAVD 实例，请检查模拟器路径与序列号')
        try:
            return ModAVDCapture(self.modavd_instance)
        except (OSError, AttributeError) as exc:
            raise RequestHumanTakeover(f'无法加载 ModAVDExtras，请更新 ModAVD 或改用 ADB 截图: {exc}') from exc

    def modavd_available(self):
        return (self.modavd_instance is not None
                and (Path(self.modavd_instance.path).parent / 'extras' / 'modavd_extras.dll').is_file())

    def modavd_release(self):
        self.__dict__.pop('modavd_capture', None)

    @retry_backend(recover=_recover, label='设备-ModAVD')
    def screenshot_modavd(self):
        return self.modavd_capture.screenshot()
