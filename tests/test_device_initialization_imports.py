import os
from pathlib import Path
import subprocess
import sys

import pytest

from module.device.platform.platform_base import EmulatorInfo


def test_simulator_metadata_stays_internal_and_requires_strings():
    info = EmulatorInfo(emulator='MuMuPlayer12', name='MuMuPlayer-12.0-1', path='D:/MuMu.exe')
    assert (info.emulator, info.name, info.path) == ('MuMuPlayer12', 'MuMuPlayer-12.0-1', 'D:/MuMu.exe')
    with pytest.raises(ValueError, match='path'):
        EmulatorInfo(path=None)


def test_importing_device_does_not_load_metadata_schema_or_popup_templates():
    code = """
import sys
sys.argv[0]='gui.py'
from module.device.device import Device
assert Device
assert 'pydantic' not in sys.modules
assert 'module.handler.assets' not in sys.modules
"""
    proc = subprocess.run(
        [sys.executable, '-B', '-c', code], cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, 'AZURPILOT_NTP_DISABLE': '1'}, text=True,
        capture_output=True, timeout=45,
    )
    assert proc.returncode == 0, proc.stderr
