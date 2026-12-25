from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import QLineEdit

from polish_ai.global_hotkey import pretty, shortcut_text


class ShortcutEdit(QLineEdit):
    """Click it and press the keys you want. Backspace clears it."""
    sig_changed = pyqtSignal()
    sig_recording = pyqtSignal(bool)  # Shortcuts are paused meanwhile, or they would fire instead

    def __init__(self):
        super().__init__()
        self._value = ""
        self._recording = False
        self.setReadOnly(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._show()

    def shortcut(self) -> str:
        return self._value

    def set_shortcut(self, value: str):
        self._value = value.strip().lower()
        self._show()

    def _show(self, hint: str = ""):
        self.setText("" if hint else pretty(self._value))
        self.setPlaceholderText(hint or ("Press the keys" if self._recording else "None"))

    def _set_recording(self, on: bool):
        if on != self._recording:
            self._recording = on
            self._show()
            self.sig_recording.emit(on)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._set_recording(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._set_recording(False)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._set_recording(False)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()  # Otherwise Alt combinations go to the window instead
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        key, m = event.key(), event.modifiers()
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            return
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and not m & ~Qt.KeyboardModifier.ShiftModifier:
            super().keyPressEvent(event)
            return
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and not m:
            self.set_shortcut("")
            self.sig_changed.emit()
            return
        bits = sum(bit for flag, bit in ((Qt.KeyboardModifier.AltModifier, 1), (Qt.KeyboardModifier.ControlModifier, 2),
                                         (Qt.KeyboardModifier.ShiftModifier, 4), (Qt.KeyboardModifier.MetaModifier, 8))
                   if m & flag)
        text = shortcut_text(bits, event.nativeVirtualKey())
        if text:
            self.set_shortcut(text)
            self.sig_changed.emit()
        else:
            self._show("Include Ctrl, Alt or Win")
