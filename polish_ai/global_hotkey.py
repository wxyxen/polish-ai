"""System-wide shortcuts, using the Windows feature made for them."""
import ctypes
from ctypes import wintypes
from typing import Dict, List, Optional, Tuple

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
    sig_polish_requested = pyqtSignal()
    sig_undo_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._actions: Dict[int, pyqtSignal] = {}
        self._next_id = 1
        self._filter = _Filter(self._on_hotkey)
        QCoreApplication.instance().installNativeEventFilter(self._filter)

    def register_shortcuts(self, polish_shortcut: str, undo_shortcut: str) -> List[str]:
        """Registers both. Returns a plain-English line for each one that failed."""
        self.unregister_all()
        problems = []
        for text, signal in ((polish_shortcut, self.sig_polish_requested), (undo_shortcut, self.sig_undo_requested)):
            text = text.strip()
            if not text:
                continue
            parsed = parse_shortcut(text)
            if parsed is None:
                problems.append(f"{text.upper()} is not a usable shortcut.")
                continue
            hotkey_id = self._next_id
            self._next_id += 1
            if user32.RegisterHotKey(None, hotkey_id, parsed[0] | _NO_REPEAT, parsed[1]):
                self._actions[hotkey_id] = signal
            else:
                problems.append(f"{text.upper()} is already used by another app.")
        return problems

    def _on_hotkey(self, hotkey_id: int) -> bool:
        signal = self._actions.get(hotkey_id)
        if signal is None:
            return False
        signal.emit()
        return True

    def unregister_all(self):
        for hotkey_id in self._actions:
            user32.UnregisterHotKey(None, hotkey_id)
        self._actions.clear()
