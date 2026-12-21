import socket
import struct
from types import SimpleNamespace
from unittest.mock import Mock

import av
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from module.api.protocol import ApiError, EmulatorOpenParams
from module.runtime import emulator_remote as play
from module.runtime import emulator_stream as stream
from module.runtime.remote_easytier import sign


def test_paired_remote_while_script_running(monkeypatch, tmp_path):
    key = bytes(range(32))
    monkeypatch.setattr(play.RemoteIdentity, 'load', lambda _: {'clients': [{'hash': key.hex()}]})
    params = EmulatorOpenParams(instance='demo', nonce='00'*16, proof='00'*32)
    runtime = Mock()
    runtime.configs.directory = tmp_path
    (tmp_path / 'remote-access.json').touch()
    with pytest.raises(ApiError) as e:
        play.open_session(runtime, params)
    assert e.value.code == 'AUTH_REQUIRED'
    runtime.manager.assert_not_called()
    params.proof = sign(key, f'play:{params.nonce}:demo')
    runtime.manager.return_value.alive = True
    runtime.configs.read.return_value = ({}, None)
    monkeypatch.setattr(stream, 'target', lambda _: ([], 'emulator-5554', None))
    monkeypatch.setattr(play, '_active', {})
    monkeypatch.setattr(play, 'threading', Mock(wraps=play.threading, Thread=Mock()))
    monkeypatch.setattr(play.Session, 'port', 55555, raising=False)
    monkeypatch.setattr(play.Session, 'bind', lambda _: [])
    result = play.open_session(runtime, params)
    assert result['payload'].endswith(':55555:')
    assert play._active['demo'].authorized()
    play.threading.Thread.return_value.start.assert_called_once()
    runtime.manager.assert_not_called()
    with pytest.raises(ApiError) as e:
        play.open_session(runtime, params)
    assert e.value.code == 'BUSY'
    play._active['demo'].close()
    assert not play._active


def test_datagrams_and_route_priority():
    key = bytes(range(32))
    session = play.Session('demo', [], 'emulator-5554', key)
    session.control = Mock()
    session.send = Mock()
    client = AESGCM(bytes.fromhex(sign(key, 'input')))
    relay = SimpleNamespace(family=socket.AF_INET), ('127.0.0.1', 9999)
    direct = SimpleNamespace(family=socket.AF_INET6), ('2606:4700:4700::1111', 9999)

    def packet(seq, event, loss=0, flags=0):
        iv = seq.to_bytes(12, 'big')
        body = struct.pack('>IBBBBBHH', event, 0, loss, 1, flags, 0, 123, 456)
        return iv + client.encrypt(iv, body, None)

    now = session.changed + 1
    first = packet(1, 1)
    assert not session.input(first[:-1], relay, now)
    assert session.input(first, relay, now)
    assert not session.input(first, relay, now)
    assert session.input(packet(2, 1), direct, now)
    session.control.apply.assert_called_once_with({0: (123, 456)}, 0)
    assert not session.input(packet(3, 2), relay, now + .2)
    assert session.route == direct
    assert session.input(packet(4, 2, loss=10), relay, now + 2)
    assert session.route == relay and session.level == 0
    assert session.input(packet(5, 2), relay, now + 7)
    assert session.level == 1
    assert session.input(packet(6, 2, flags=2), relay, now + 8)
    assert session.stop.is_set()


def test_encoder_switches_at_decodable_keyframes():
    encoder = stream.Encoder()
    for level, size in [(1, (960, 540)), (2, (1280, 720)), (0, (640, 360))]:
        frame = av.VideoFrame(1280, 720, 'yuv420p')
        w, h, key, data = next(encoder.encode(frame, level, True))
        assert (w, h) == size and key
        decoded, = av.CodecContext.create('h264', 'r').decode(av.Packet(data))
        assert (decoded.width, decoded.height) == size


def test_native_multitouch_and_release():
    ctrl = stream.NativeControls.__new__(stream.NativeControls)
    ctrl.dll = Mock()
    ctrl.source = Mock()
    ctrl.handle = 1
    stream.Controls.__init__(ctrl, None, (1280, 720))
    ctrl.apply({0: (0, 0), 1: (65535, 65535)})
    ctrl.dll.modavd_touch_down.assert_called_with(1, 0, 1, 1279, 719, 0)
    ctrl.apply({0: (65535, 0)})
    ctrl.dll.modavd_touch_move.assert_called_once_with(1, 0, 0, 1279, 0, 0)
    ctrl.apply({})
    assert ctrl.dll.modavd_touch_up.call_count == 2


def test_overlay_acl():
    cfg = play.media_config('test', 5588)
    rule, = cfg['acl']['acl_v1']['chains'][0]['rules']
    assert rule['protocol'] == 2 and rule['ports'] == ['5588']
    assert rule['source_ips'] == ['10.181.0.2/32']
    assert all(p['uri'].startswith('tcp://') for p in cfg['peer'])
    assert not cfg['flags']['p2p_only']
    assert not stream.local('192.168.0.1:5555')
