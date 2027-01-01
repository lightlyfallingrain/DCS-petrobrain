"""Read-only Windows input for the Gazelle collector."""

from __future__ import annotations

import ctypes
import importlib
import re
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from uuid import UUID

_MAX_SLOTS = 16
_QUERY_LIMITED_INFORMATION = 0x1000
_JOY_RETURNBUTTONS = 0x80
_SAVED_GAMES = UUID("4c5c32ff-bb9d-43b0-b5b4-2d72e54eaaa4")
_JOY_CONFIG = r"System\CurrentControlSet\Control\MediaResources\Joystick"
_JOY_OEM = (
    r"System\CurrentControlSet\Control\MediaProperties\PrivateProperties\Joystick\OEM"
)


class _JoyCaps(ctypes.Structure):
    _fields_ = [
        ("manufacturer", wintypes.WORD),
        ("product", wintypes.WORD),
        ("name", wintypes.WCHAR * 32),
        ("axes_and_buttons", wintypes.UINT * 19),
        ("registry_key", wintypes.WCHAR * 32),
        ("oem_driver", wintypes.WCHAR * 260),
    ]

    @property
    def button_count(self) -> int:
        # wNumButtons follows six X/Y/Z min and max fields in JOYCAPSW.
        return int(self.axes_and_buttons[6])


class _JoyInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("axes", wintypes.DWORD * 6),
        ("buttons", wintypes.DWORD),
        ("button_pov_reserved", wintypes.DWORD * 4),
    ]


@dataclass(frozen=True)
class Device:
    slot: int
    label: str
    button_count: int
    oem_key: str = ""
    registry_key: str = ""


def _slot_key(slot: int, registry_key: str) -> str | None:
    if re.fullmatch(r"[A-Za-z0-9._ -]{1,31}", registry_key) is None:
        return None
    winreg = importlib.import_module("winreg")
    # Modern Windows can store a per-user joystick slot assignment.
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(
                hive, rf"{_JOY_CONFIG}\{registry_key}\CurrentJoystickSettings"
            ) as config:
                oem, kind = winreg.QueryValueEx(config, f"Joystick{slot + 1}OEMName")
            if (
                kind == winreg.REG_SZ
                and isinstance(oem, str)
                and re.fullmatch(r"[A-Za-z0-9_&-]{1,96}", oem) is not None
            ):
                return oem
            return None
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return None


def _registry_oem(oem: str) -> str | None:
    winreg = importlib.import_module("winreg")
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"{_JOY_OEM}\{oem}") as key:
                name, kind = winreg.QueryValueEx(key, "OEMName")
            if kind == winreg.REG_SZ and isinstance(name, str) and name.strip():
                return name.strip().casefold()
            return None
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return None


class WindowsGazelleInput:
    def __init__(
        self, winmm: ctypes.CDLL, user32: ctypes.CDLL, kernel32: ctypes.CDLL
    ) -> None:
        self._winmm = winmm
        self._user32 = user32
        self._kernel32 = kernel32
        winmm.joyGetNumDevs.argtypes = []
        winmm.joyGetNumDevs.restype = wintypes.UINT
        winmm.joyGetDevCapsW.argtypes = [
            ctypes.c_size_t,
            ctypes.POINTER(_JoyCaps),
            wintypes.UINT,
        ]
        winmm.joyGetDevCapsW.restype = wintypes.UINT
        winmm.joyGetPosEx.argtypes = [wintypes.UINT, ctypes.POINTER(_JoyInfo)]
        winmm.joyGetPosEx.restype = wintypes.UINT
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        self._foreground: tuple[int, int] | None = None
        self._dcs_focused = False

    def focused(self) -> bool:
        window = self._user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        if not window or not self._user32.GetWindowThreadProcessId(
            window, ctypes.byref(pid)
        ):
            self._foreground = None
            return False
        identity = (int(window), int(pid.value))
        if identity != self._foreground:
            self._foreground = identity
            self._dcs_focused = self._is_dcs(pid.value)
        return self._dcs_focused

    def _is_dcs(self, pid: int) -> bool:
        process = self._kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
        if not process:
            return False
        try:
            # Paths longer than this fail closed. No process access beyond
            # executable identity is required for the focus gate.
            name = ctypes.create_unicode_buffer(2048)
            size = wintypes.DWORD(len(name))
            if not self._kernel32.QueryFullProcessImageNameW(
                process, 0, name, ctypes.byref(size)
            ):
                return False
            return PureWindowsPath(name.value).name.casefold() == "dcs.exe"
        finally:
            self._kernel32.CloseHandle(process)

    def devices(self, known_live: frozenset[int] = frozenset()) -> tuple[Device, ...]:
        devices = []
        for slot in range(min(int(self._winmm.joyGetNumDevs()), _MAX_SLOTS)):
            caps = _JoyCaps()
            if (
                self._winmm.joyGetDevCapsW(
                    slot, ctypes.byref(caps), ctypes.sizeof(caps)
                )
                != 0
            ):
                continue
            key = _slot_key(slot, caps.registry_key)
            label = _registry_oem(key) if key is not None else None
            if (
                label
                and caps.button_count
                and (slot in known_live or self._buttons(slot) is not None)
            ):
                devices.append(
                    Device(
                        slot,
                        label,
                        min(32, caps.button_count),
                        key or "",
                        caps.registry_key,
                    )
                )
        return tuple(devices)

    def buttons(self, device: Device) -> int | None:
        # A Windows slot can be reused by an unplugged device's replacement.
        # Recheck the slot identity before trusting its current button mask.
        if _slot_key(device.slot, device.registry_key) != device.oem_key:
            return None
        return self._buttons(device.slot)

    def _buttons(self, slot: int) -> int | None:
        info = _JoyInfo()
        info.size = ctypes.sizeof(info)
        info.flags = _JOY_RETURNBUTTONS
        if self._winmm.joyGetPosEx(slot, ctypes.byref(info)) != 0:
            return None
        return int(info.buttons)


def windows_gazelle_input() -> WindowsGazelleInput:
    load = getattr(ctypes, "WinDLL")  # noqa: B009  -- Windows-only at runtime
    return WindowsGazelleInput(load("winmm"), load("user32"), load("kernel32"))


def windows_saved_games() -> Path | None:
    load = getattr(ctypes, "WinDLL")  # noqa: B009  -- Windows-only at runtime
    shell = load("shell32")
    free = load("ole32").CoTaskMemFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = None
    get_path = shell.SHGetKnownFolderPath
    get_path.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.LPWSTR),
    ]
    get_path.restype = ctypes.c_long
    folder = (ctypes.c_ubyte * 16).from_buffer_copy(_SAVED_GAMES.bytes_le)
    path = wintypes.LPWSTR()
    try:
        if (
            get_path(ctypes.byref(folder), 0, None, ctypes.byref(path)) == 0
            and path.value
        ):
            return Path(path.value)
        return None
    finally:
        if path:
            free(ctypes.cast(path, ctypes.c_void_p))
