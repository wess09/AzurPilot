"""ModAVDExtras shared-memory API, independent of the ADB automation stack."""
import ctypes as ct
import weakref
from pathlib import Path

import cv2
import numpy as np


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
        self.close = weakref.finalize(self, dll.modavd_close, self.handle)

    def _check(self, code):
        if code:
            raise RuntimeError(f'ModAVDExtras ({code}): {self.dll.modavd_strerror(code).decode()}')

    def capture_bgra(self):
        info = FrameInfo(ct.sizeof(FrameInfo))
        capture = self.dll.modavd_capture
        self._check(capture(self.handle, 0, self.FMT_BGRA, 0, None, 0, ct.byref(info)))
        frame = np.empty((info.height, info.width, 4), dtype=np.uint8)
        self._check(capture(self.handle, 0, self.FMT_BGRA, 0, frame.ctypes.data, frame.nbytes, ct.byref(info)))
        if frame.shape[:2] != (info.height, info.width):
            raise RuntimeError('ModAVD 采集期间分辨率变化')
        return frame

    def screenshot(self):
        return cv2.cvtColor(self.capture_bgra(), cv2.COLOR_BGRA2RGB)
