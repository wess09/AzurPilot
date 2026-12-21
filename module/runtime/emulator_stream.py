"""ModAVD shared memory and scrcpy 3.3.4 for local emulators."""
import re
import secrets
import socket
import struct
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from fractions import Fraction
from pathlib import Path

from module.api.protocol import ApiError

# Long edge, frames per second, encoded bits per second.
PROFILES = [(640, 15, 600000), (960, 30, 1500000), (1280, 30, 3000000), (1280, 60, 6000000)]


def target(data):
    from module.runtime.setting import State
    emulator = data['Alas']['Emulator']
    serial = str(emulator.get('Serial', 'auto'))
    cfg = State.deploy_config
    prefix = [str(Path(cfg.root_filepath) / cfg.AdbExecutable)]
    native = None
    info = data['Alas'].get('EmulatorInfo', {})
    if info.get('Emulator') == 'SSH':
        raise ApiError('INVALID_DEVICE', '仅支持电脑本机模拟器')
    explicit = info.get('Emulator') == 'ModAVD' or emulator.get('ScreenshotMethod') == 'modavd'
    if sys.platform == 'win32' and (explicit or (info.get('Emulator', 'auto') == 'auto' and local(serial))):
        from module.device.platform.emulator_windows import EmulatorManager
        device = EmulatorManager().find_modavd(serial, name=(info.get('name') or '') if explicit else '')
        if explicit and not (device and device.running):
            raise ApiError('DEVICE_OFFLINE', '未找到运行中的 ModAVD 实例')
        if device and device.running:
            native = device
            serial = device.serial
            prefix = [device.adb_exe, '-P', str(device.server_port)]
    if serial == 'auto':
        rows = run(prefix, 'devices').splitlines()
        choices = [r.split()[0] for r in rows if r.endswith('\tdevice') and local(r.split()[0])]
        if len(choices) == 1:
            serial = choices[0]
    if not local(serial):
        raise ApiError('INVALID_DEVICE', '请为实例指定本机模拟器的 ADB 地址')
    return prefix, serial.replace('localhost:', '127.0.0.1:'), native


def local(serial):
    return re.fullmatch(r'(?:(?:127\.0\.0\.1|localhost):|emulator-)[0-9]{1,5}', serial)


def run(prefix, *args):
    return subprocess.check_output([*prefix, *args], timeout=8, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).decode().strip()


def read_exact(sock, size):
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise EOFError('scrcpy disconnected')
        buf.extend(chunk)
    return bytes(buf)


@contextmanager
def capture(prefix, serial):
    adb = [*prefix, '-s', serial]
    if ':' in serial:
        run(prefix, 'connect', serial)
    sid = f'{secrets.randbits(31):08x}'
    jar = '/data/local/tmp/ap-remote-3.3.4.jar'
    run(adb, 'push', str(Path(__file__).resolve().parents[2] / 'bin/scrcpy/scrcpy-server-v3.3.4.jar'), jar)
    with ExitStack() as stack:
        port = int(run(adb, 'forward', 'tcp:0', f'localabstract:scrcpy_{sid}'))
        stack.callback(run, adb, 'forward', '--remove', f'tcp:{port}')
        # send_frame_meta=true: each access unit has a 64-bit timestamp and a 32-bit length.
        proc = subprocess.Popen([*adb, 'shell', f'CLASSPATH={jar}', 'app_process', '/',
                                 'com.genymobile.scrcpy.Server', '3.3.4', f'scid={sid}', 'audio=false',
                                 'tunnel_forward=true', 'max_size=1280', 'video_bit_rate=10000000',
                                 'max_fps=60', 'clipboard_autosync=false', 'cleanup=false',
                                 'video_codec_options=i-frame-interval=1'], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        stack.callback(proc.wait, timeout=3)
        stack.callback(proc.terminate)
        endpoint = ('127.0.0.1', port)
        deadline = time.monotonic() + 6
        while True:
            video = socket.create_connection(endpoint, timeout=2)
            try:
                if video.recv(1) == b'\0':
                    break
            except OSError:
                pass
            video.close()
            if proc.poll() is not None or time.monotonic() >= deadline:
                raise TimeoutError('scrcpy startup')
            time.sleep(.08)
        stack.callback(video.close)
        control = stack.enter_context(socket.create_connection(endpoint, timeout=2))
        control.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        read_exact(video, 64)
        codec, w, h = struct.unpack('>III', read_exact(video, 12))
        if codec != 0x68323634:
            raise ValueError('expected h264')
        size = w, h
        video.settimeout(None)
        yield video, control, size


def frames(video):
    import av
    decoder = av.CodecContext.create('h264', 'r')
    decoder.thread_count = 1
    config = b''
    while True:
        pts, size = struct.unpack('>qI', read_exact(video, 12))
        if not 0 < size <= 4 << 20:
            raise ValueError('invalid scrcpy frame')
        data = read_exact(video, size)
        if pts < 0:
            config = data
            continue
        yield from decoder.decode(av.Packet(config + data))
        config = b''


class Encoder:
    """Change stream resolution without changing the emulator or its input space."""
    profile = None
    last = 0
    number = 0

    def encode(self, frame, level, refresh):
        import av
        edge, fps, rate = PROFILES[level]
        now = time.monotonic()
        if not refresh and now - self.last < .90 / fps:
            return
        scale = min(1, edge / max(frame.width, frame.height))
        w, h = [max(2, int(x * scale / 2) * 2) for x in (frame.width, frame.height)]
        if self.profile != (w, h, level):
            codec = av.CodecContext.create('libx264', 'w')
            codec.width, codec.height, codec.pix_fmt = w, h, 'yuv420p'
            codec.time_base = Fraction(1, fps)
            codec.framerate = Fraction(fps)
            codec.bit_rate = rate
            codec.options = {'preset': 'ultrafast', 'tune': 'zerolatency',
                             'x264-params': f'keyint={fps}:repeat-headers=1:vbv-maxrate={rate//1000}:vbv-bufsize={rate//2000}'}
            codec.open()
            self.codec, self.profile = codec, (w, h, level)
            refresh = True
        self.number += 1
        self.last = now
        picture = frame.reformat(width=w, height=h, format='yuv420p')
        picture.pts, picture.time_base = self.number, self.codec.time_base
        picture.pict_type = av.video.frame.PictureType.I if refresh else av.video.frame.PictureType.NONE
        for packet in self.codec.encode(picture):
            yield w, h, packet.is_keyframe, bytes(packet)


class Controls:
    def __init__(self, sock, size):
        self.sock, self.size = sock, size
        self.points = {}

    def touch(self, pointer, action, x, y):
        w, h = self.size
        self.sock.sendall(struct.pack('>BBqiiHHHii', 2, action, pointer, x*(w-1)//65535, y*(h-1)//65535,
                                      w, h, 0 if action == 1 else 65535, 0, 0))

    def key(self, key):
        for action in (0, 1):
            self.sock.sendall(struct.pack('>BBiii', 0, action, key, 0, 0))

    def apply(self, points, key=0):
        for pointer in self.points.keys() - points.keys():
            self.touch(pointer, 1, *self.points[pointer])
        for pointer, pos in points.items():
            if self.points.get(pointer) != pos:
                self.touch(pointer, 2 if pointer in self.points else 0, *pos)
        self.points = points
        if key in (3, 4, 187):
            self.key(key)


class NativeControls(Controls):
    def __init__(self, instance):
        import ctypes as ct
        from module.device.platform.modavd_extras import ModAVDCapture
        self.source = source = ModAVDCapture(instance)
        self.dll, self.handle = dll, handle = source.dll, source.handle
        try:
            dll.modavd_capabilities.argtypes = [ct.c_void_p]
            caps = dll.modavd_capabilities(handle)
            self.adb = [instance.adb_exe, '-P', str(instance.server_port), '-s', instance.serial]
            self.native_keys = bool(caps & 4)
            if dll.modavd_api_version() < 2 or caps & 3 != 3:
                raise RuntimeError('ModAVDExtras requires capture and touch')
            dll.modavd_touch_down.argtypes = [ct.c_void_p] + [ct.c_int] * 5
            dll.modavd_touch_move.argtypes = dll.modavd_touch_down.argtypes
            dll.modavd_touch_up.argtypes = [ct.c_void_p, ct.c_int, ct.c_int]
            if self.native_keys:
                dll.modavd_key.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
            h, w = source.capture_bgra().shape[:2]
            super().__init__(None, (w, h))
        except Exception:
            source.close()
            raise

    def touch(self, pointer, action, x, y):
        if action == 1:
            self.source._check(self.dll.modavd_touch_up(self.handle, 0, pointer))
            return
        w, h = self.size
        call = self.dll.modavd_touch_down if action == 0 else self.dll.modavd_touch_move
        self.source._check(call(self.handle, 0, pointer, x*(w-1)//65535, y*(h-1)//65535, 0))

    def key(self, key):
        if not self.native_keys:
            run(self.adb, 'shell', 'input', 'keyevent', str(key))
            return
        for down in (1, 0):
            self.source._check(self.dll.modavd_key(self.handle, 0, key, down))

    def frames(self, session):
        import av
        while not session.stop.is_set():
            start = time.monotonic()
            if session.route:
                yield av.VideoFrame.from_ndarray(self.source.capture_bgra(), format='bgra')
            interval = 1 / PROFILES[session.level][1]
            session.stop.wait(max(0, start + interval - time.monotonic()))
