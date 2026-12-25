from PyQt6.QtCore import QObject, pyqtSignal
import keyboard
from typing import Optional

class HotkeyManager(QObject):
    sig_polish_requested = pyqtSignal()
    sig_undo_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._polish_hotkey_hook = None
        self._undo_hotkey_hook = None
        self._current_polish = ""
        self._current_undo = ""

    def register_shortcuts(self, polish_shortcut: str, undo_shortcut: str):
        self.unregister_all()

        polish_shortcut = polish_shortcut.strip().lower()
        undo_shortcut = undo_shortcut.strip().lower()

        if polish_shortcut:
            try:
                self._polish_hotkey_hook = keyboard.add_hotkey(
                    polish_shortcut,
                    self._on_polish,
                    suppress=False
                )
                self._current_polish = polish_shortcut
            except Exception as e:
                print(f"[HotkeyManager] Failed to register polish shortcut '{polish_shortcut}': {e}")

        if undo_shortcut:
            try:
                self._undo_hotkey_hook = keyboard.add_hotkey(
                    undo_shortcut,
                    self._on_undo,
                    suppress=False
                )
                self._current_undo = undo_shortcut
            except Exception as e:
                print(f"[HotkeyManager] Failed to register undo shortcut '{undo_shortcut}': {e}")

    def _on_polish(self):
        self.sig_polish_requested.emit()

    def _on_undo(self):
        self.sig_undo_requested.emit()

    def unregister_all(self):
        if self._polish_hotkey_hook is not None:
            try:
                keyboard.remove_hotkey(self._polish_hotkey_hook)
            except Exception:
                pass
            self._polish_hotkey_hook = None

        if self._undo_hotkey_hook is not None:
            try:
                keyboard.remove_hotkey(self._undo_hotkey_hook)
            except Exception:
                pass
            self._undo_hotkey_hook = None

