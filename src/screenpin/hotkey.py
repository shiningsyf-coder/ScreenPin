from __future__ import annotations

import ctypes
from collections.abc import Callable
from ctypes import wintypes
from typing import ClassVar

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008


class _MSG(ctypes.Structure):
    _fields_: ClassVar[list[tuple[str, object]]] = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


def _parse_hotkey(hotkey: str) -> tuple[int, int]:
    modifier_map = {
        "alt": MOD_ALT,
        "ctrl": MOD_CONTROL,
        "control": MOD_CONTROL,
        "shift": MOD_SHIFT,
        "win": MOD_WIN,
        "windows": MOD_WIN,
        "meta": MOD_WIN,
    }
    key_map = {
        "space": 0x20,
        "tab": 0x09,
        "enter": 0x0D,
        "esc": 0x1B,
        "escape": 0x1B,
    }
    for index in range(1, 13):
        key_map[f"f{index}"] = 0x6F + index

    modifiers = 0
    virtual_key = 0

    for raw_token in hotkey.split("+"):
        token = raw_token.strip().lower()
        if not token:
            continue
        if token in modifier_map:
            modifiers |= modifier_map[token]
            continue
        if token in key_map:
            virtual_key = key_map[token]
            continue
        if len(token) == 1 and token.isalpha():
            virtual_key = ord(token.upper())
            continue
        if len(token) == 1 and token.isdigit():
            virtual_key = ord(token)
            continue
        raise ValueError(f"不支持的快捷键: {token}")

    if virtual_key == 0:
        raise ValueError("快捷键缺少主按键")

    return modifiers, virtual_key


class HotkeyManager:
    """Windows global hotkey manager."""

    def __init__(self) -> None:
        self._hotkey: str | None = None
        self._callback: Callable[[], None] | None = None
        self._native_filter: _NativeHotkeyFilter | None = None
        self.hotkey_id = 1

    def register(self, hotkey: str, callback: Callable[[], None]) -> bool:
        self.unregister()
        self._hotkey = hotkey
        self._callback = callback

        try:
            modifiers, virtual_key = _parse_hotkey(hotkey)
        except ValueError:
            return False

        app = QCoreApplication.instance()
        if app is None:
            return False

        if self._native_filter is None:
            self._native_filter = _NativeHotkeyFilter(self)
            app.installNativeEventFilter(self._native_filter)

        user32 = ctypes.windll.user32
        return bool(user32.RegisterHotKey(None, self.hotkey_id, modifiers, virtual_key))

    def unregister(self) -> None:
        try:
            ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
        except Exception:
            pass
        self._hotkey = None
        self._callback = None

    def trigger_for_debug(self) -> None:
        self.handle_trigger()

    def handle_trigger(self) -> None:
        if self._callback is not None:
            self._callback()


class _NativeHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, manager: HotkeyManager) -> None:
        super().__init__()
        self._manager = manager

    def nativeEventFilter(self, _event_type, message):
        msg = _MSG.from_address(int(message))
        if msg.message == WM_HOTKEY and msg.wParam == self._manager.hotkey_id:
            self._manager.handle_trigger()
            return True, 0
        return False, 0
