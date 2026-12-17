"""ModAVD 的实例匹配、脚本端口和启停范围。"""
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import pytest

from module.device.env import IS_WINDOWS

pytestmark = pytest.mark.skipif(not IS_WINDOWS, reason='Windows 模拟器平台')
if IS_WINDOWS:
    from module.device.platform.emulator_windows import Emulator, EmulatorManager, modavd_manager
    from module.device.platform.platform_windows import PlatformWindows


@pytest.fixture
def manager():
    # 自定义端口，且实例编号不连续，不能靠默认端口或数组下标猜测。
    data = dict(adb_exe='sdk/adb.exe', script_adb_server_port=24049, instances=[
        dict(index=0, name='mas_0', running=False, serial='emulator-24000', adb_address='127.0.0.1:24001'),
        dict(index=3, name='mas_3', title='碧蓝航线', running=True, serial='emulator-24030', adb_address='127.0.0.1:24031'),
    ])
    with patch('module.device.platform.emulator_windows.run_modavd', return_value=data):
        yield EmulatorManager()


def test_modavd_path_and_serial_aliases(manager, tmp_path):
    root = tmp_path / 'ModAVD Test'
    manager_path = modavd_manager(root)
    target = manager.find_modavd('emulator-24030', root / 'tools' / 'modavd.exe')
    assert target == manager.find_modavd('127.0.0.1:24031', manager_path)
    assert target == manager.find_modavd('auto', root)
    assert (target.name, target.index, target.type) == ('mas_3', 3, 'ModAVD')
    assert manager.find_modavd('auto', root, 'mas_0').index == 0
    assert manager.find_modavd('127.0.0.1:24030', root) is None
    manager.all_emulator_instances = [target]
    assert manager.all_emulator_serials == []


def test_modavd_gui_inputs(manager, tmp_path):
    target = manager.find_modavd('127.0.0.1:24031', tmp_path)
    assert manager.find_modavd('auto', tmp_path, '碧蓝航线') == target
    assert manager.find_modavd('localhost:24031', tmp_path) == target
    assert modavd_manager(f'"{tmp_path}/ModAVD.exe"') == target.path
    with patch('module.device.platform.emulator_windows.modavd_instances', return_value=[target, target]):
        with pytest.raises(RuntimeError, match='多个'):
            manager.find_modavd('auto', tmp_path, '碧蓝航线')


@pytest.mark.parametrize('kind, serial, path, screenshot', [
    ('auto', 'auto', '', 'modavd'),
    ('MuMuPlayer12', '127.0.0.1:24031', 'C:/MuMu/MuMuNxMain.exe', 'modavd'),
    ('ModAVD', '127.0.0.1:24031', 'C:/MuMu/MuMuNxMain.exe', 'nemu_ipc'),
    ('ModAVD', 'auto', 'C:/MuMu/MuMuNxMain.exe', 'nemu_ipc'),
])
def test_modavd_binding_before_default_adb(manager, tmp_path, kind, serial, path, screenshot):
    manager.all_emulators = [Emulator(modavd_manager(tmp_path))]
    device = PlatformWindows.__new__(PlatformWindows)
    device.config = SimpleNamespace(
        EmulatorInfo_Emulator=kind, EmulatorInfo_path=path, EmulatorInfo_name='MuMuPlayer-12.0-1' if path else '',
        Emulator_ScreenshotMethod=screenshot,
    )
    with patch('module.device.platform.emulator_windows.EmulatorManager', return_value=manager):
        assert device._bind_modavd(serial)
    assert device.modavd_instance.path == modavd_manager(tmp_path)
    assert device.serial == '127.0.0.1:24031'
    assert device.adb_prefix == ['sdk/adb.exe', '-P', '24049']


def test_modavd_private_adb_and_targeted_restart(manager, tmp_path):
    instance = manager.find_modavd('auto', tmp_path)
    platform = PlatformWindows.__new__(PlatformWindows)
    platform.modavd_instance = platform.emulator_instance = instance
    platform.config = SimpleNamespace()
    platform.adb_connect = Mock(return_value=True)
    platform._wait_device_appear = Mock(return_value=True)
    assert platform.adb_prefix == ['sdk/adb.exe', '-P', '24049']
    with patch('module.device.platform.platform_windows.run_modavd') as run:
        assert platform.emulator_start(deep=True)
        assert run.call_args_list == [
            call(instance.path, 'stop', 'mas_3', timeout=120),
            call(instance.path, 'start', 'mas_3', '--headless', timeout=330),
        ]
        platform._wait_device_appear.assert_called_once_with(instance.serial)
        run.reset_mock()
        run.side_effect = RuntimeError('busy')
        assert not platform.emulator_stop()
        run.assert_called_once_with(instance.path, 'stop', 'mas_3', timeout=120)
