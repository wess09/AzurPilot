"""ModAVDExtras v1 共享内存截图。触控继续使用独立的控制后端。"""
import ctypes as ct
import weakref
from pathlib import Path

import cv2
import numpy as np

from module.base.decorator import cached_property
from module.device.connection import Connection
from module.device.method.retry import retry_backend
from module.exception import RequestHumanTakeover
from module.logger import logger


class OpenParams(ct.Structure):
    _fields_ = [
        ('size', ct.c_uint32), ('adb_address', ct.c_char_p), ('console_port', ct.c_int),
        ('client_name', ct.c_char_p), ('flags', ct.c_uint32), ('timeout_ms', ct.c_int),
    ]


class FrameInfo(ct.Structure):
    _fields_ = [
        ('size', ct.c_uint32), ('width', ct.c_int32), ('height', ct.c_int32),
        ('stride', ct.c_int32), ('format', ct.c_uint32), ('frame_number', ct.c_uint32),
        ('timestamp_us', ct.c_uint64),
    ]


class ModAVDCapture:
    FMT_BGRA = 1

    def __init__(self, instance):
        path = Path(instance.path).parent / 'extras' / 'modavd_extras.dll'
        dll = self.dll = ct.CDLL(str(path))
        dll.modavd_open.argtypes = [ct.POINTER(OpenParams), ct.POINTER(ct.c_void_p)]
        dll.modavd_close.argtypes = [ct.c_void_p]
        dll.modavd_close.restype = None
        dll.modavd_capture.argtypes = [
            ct.c_void_p, ct.c_int, ct.c_uint32, ct.c_uint32, ct.c_void_p, ct.c_size_t, ct.POINTER(FrameInfo),
        ]
        dll.modavd_strerror.argtypes = [ct.c_int]
        dll.modavd_strerror.restype = ct.c_char_p

        params = OpenParams(ct.sizeof(OpenParams), instance.serial.encode(), 0, b'AzurPilot')
        self.handle = ct.c_void_p()
        self._check(dll.modavd_open(ct.byref(params), ct.byref(self.handle)))
        # 最后一个使用者退出后才关闭，避免重连时释放仍在采集的句柄。
        weakref.finalize(self, dll.modavd_close, self.handle)

    def _check(self, code):
        if code:
            raise RuntimeError(f'ModAVDExtras ({code}): {self.dll.modavd_strerror(code).decode()}')

    def screenshot(self):
        info = FrameInfo(ct.sizeof(FrameInfo))
        capture = self.dll.modavd_capture
        self._check(capture(self.handle, 0, self.FMT_BGRA, 0, None, 0, ct.byref(info)))
        frame = np.empty((info.height, info.width, 4), dtype=np.uint8)
        self._check(capture(self.handle, 0, self.FMT_BGRA, 0, frame.ctypes.data, frame.nbytes, ct.byref(info)))
        if frame.shape[:2] != (info.height, info.width):
            raise RuntimeError('ModAVD 采集期间分辨率变化')
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2RGB)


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
