"""WinMM slot and foreground boundaries with native calls replaced."""

from __future__ import annotations

from contextlib import nullcontext
from ctypes import wintypes
from types import SimpleNamespace
from unittest.mock import Mock

from collector import gazelle_windows


def test_native_slot_reads_named_device_and_rejects_replacement(monkeypatch) -> None:
    slot_oem = ["VID_1234&PID_5678"]

    def reg_query(_key, name):
        if name == "Joystick1OEMName":
            return slot_oem[0], 1
        assert name == "OEMName"
        return "Test Stick", 1

    registry = SimpleNamespace(
        HKEY_CURRENT_USER=1,
        HKEY_LOCAL_MACHINE=2,
        REG_SZ=1,
        OpenKey=lambda hive, key: nullcontext((hive, key)),
        QueryValueEx=reg_query,
    )
    monkeypatch.setattr(
        gazelle_windows.importlib, "import_module", lambda name: registry
    )

    def caps(slot, output, _size):
        if slot != 0:
            return 2
        output._obj.registry_key = "DINPUT.DLL"
        output._obj.axes_and_buttons[6] = 32
        return 0

    def position(slot, output):
        assert slot == 0
        assert output._obj.flags == 0x80
        output._obj.buttons = 1 << 31
        return 0

    winmm = SimpleNamespace(
        joyGetNumDevs=Mock(return_value=100),
        joyGetDevCapsW=Mock(side_effect=caps),
        joyGetPosEx=Mock(side_effect=position),
    )
    user32 = SimpleNamespace(
        GetForegroundWindow=Mock(), GetWindowThreadProcessId=Mock()
    )
    kernel32 = SimpleNamespace(
        OpenProcess=Mock(), QueryFullProcessImageNameW=Mock(), CloseHandle=Mock()
    )
    source = gazelle_windows.WindowsGazelleInput(winmm, user32, kernel32)
    (device,) = source.devices()
    assert device.label == "test stick" and device.button_count == 32
    assert winmm.joyGetDevCapsW.call_count == 16
    assert source.buttons(device) == 1 << 31

    slot_oem[0] = "VID_ABCD&PID_EF00"
    assert source.buttons(device) is None
    assert winmm.joyGetPosEx.call_count == 2


def test_foreground_uses_process_image_and_closes_query_handle() -> None:
    focused = [91, 77]

    def process_id(_window, output):
        output._obj.value = focused[1]
        return 1

    def image(process, _flags, output, size):
        assert isinstance(size._obj, wintypes.DWORD)
        output.value = "C:/Games/DCS.exe" if process == 77 else "C:/test/DCS-helper.exe"
        return 1

    winmm = SimpleNamespace(
        joyGetNumDevs=Mock(), joyGetDevCapsW=Mock(), joyGetPosEx=Mock()
    )
    user32 = SimpleNamespace(
        GetForegroundWindow=Mock(side_effect=lambda: focused[0]),
        GetWindowThreadProcessId=Mock(side_effect=process_id),
    )
    kernel32 = SimpleNamespace(
        OpenProcess=Mock(side_effect=lambda _access, _inherit, pid: pid),
        QueryFullProcessImageNameW=Mock(side_effect=image),
        CloseHandle=Mock(),
    )
    source = gazelle_windows.WindowsGazelleInput(winmm, user32, kernel32)
    assert source.focused()
    assert source.focused()
    kernel32.OpenProcess.assert_called_once_with(0x1000, False, 77)
    kernel32.CloseHandle.assert_called_once_with(77)
    focused[:] = [92, 78]
    assert not source.focused()
    assert kernel32.CloseHandle.call_count == 2
    focused[0] = 0
    assert not source.focused()
