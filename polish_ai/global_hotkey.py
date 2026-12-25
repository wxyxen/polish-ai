"""System-wide shortcuts, using the Windows feature made for them."""
import ctypes
from ctypes import wintypes
from typing import Dict, Iterable, List, Optional, Tuple

from PyQt6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, pyqtSignal

from polish_ai.winapi import user32

_MODS = {"alt": 1, "ctrl": 2, "control": 2, "shift": 4, "win": 8, "windows": 8}
_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "insert": 0x2D, "delete": 0x2E, "home": 0x24,
         "end": 0x23, "page up": 0x21, "page down": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27}
_NO_REPEAT = 0x4000
_WM_HOTKEY = 0x0312


def parse_shortcut(text: str) -> Optional[Tuple[int, int]]:
    """'ctrl+alt+p' -> (modifiers, key). None if it isn't a usable shortcut."""
    mods, key = 0, None
    for part in (p.strip().lower() for p in text.split("+")):
        if part in _MODS:
            mods |= _MODS[part]
            continue
        if key is not None:
            return None
        if len(part) == 1 and part.isascii() and part.isalnum():
            key = ord(part.upper())
        elif part in _KEYS:
            key = _KEYS[part]
        elif part[:1] == "f" and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            key = 0x6F + int(part[1:])
        else:
            return None
    is_function_key = key is not None and 0x70 <= key <= 0x87
    if key is None or not (mods & ~4 or is_function_key):
        return None  # A bare letter, or Shift+letter, would block normal typing
    return mods, key


def shortcut_text(mods: int, vk: int) -> str:
    """(3, 0x50) -> 'ctrl+alt+p'. Empty if that key can't be used."""
    names = [name for name, bit in (("ctrl", 2), ("alt", 1), ("shift", 4), ("win", 8)) if mods & bit]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        names.append(chr(vk).lower())
    elif 0x70 <= vk <= 0x87:
        names.append(f"f{vk - 0x6F}")
    else:
        names.append(next((name for name, code in _KEYS.items() if code == vk), "?"))
    text = "+".join(names)
    return text if parse_shortcut(text) else ""


def pretty(shortcut: str) -> str:
    return " + ".join(part.strip().capitalize() for part in shortcut.split("+")) if shortcut else ""


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_dispatcher_MSG" or bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_HOTKEY:
                return self._callback(msg.wParam), 0
        return False, 0


class HotkeyManager(QObject):
    sig_pressed = pyqtSignal(str)  # The name it was registered under

    def __init__(self):
        super().__init__()
        self._names: Dict[int, str] = {}
        self._next_id = 1
        self._filter = _Filter(self._on_hotkey)
        QCoreApplication.instance().installNativeEventFilter(self._filter)

    def register(self, shortcuts: Iterable[Tuple[str, str]]) -> List[str]:
        """Takes (name, shortcut) pairs and replaces all earlier ones.
        Returns a plain-English line for each one that failed."""
        self.unregister_all()
        problems, taken = [], set()
        for name, text in shortcuts:
            if not text.strip():
                continue
            parsed = parse_shortcut(text)
            if parsed is None:
                problems.append(f"{pretty(text)} is not a usable shortcut.")
            elif parsed in taken:
                problems.append(f"{pretty(text)} is set twice in Polish AI.")
            else:
                hotkey_id = self._next_id
                self._next_id += 1
                if user32.RegisterHotKey(None, hotkey_id, parsed[0] | _NO_REPEAT, parsed[1]):
                    self._names[hotkey_id] = name
                    taken.add(parsed)
                else:
                    problems.append(f"{pretty(text)} is already used by another app.")
        return problems

    def _on_hotkey(self, hotkey_id: int) -> bool:
        name = self._names.get(hotkey_id)
        if name is None:
            return False
        self.sig_pressed.emit(name)
        return True

    def unregister_all(self):
        for hotkey_id in self._names:
            user32.UnregisterHotKey(None, hotkey_id)
        self._names.clear()
