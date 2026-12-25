import time
import math
from typing import Optional, Callable
from PyQt6.QtCore import QObject, pyqtSignal
from pynput import mouse, keyboard as pynput_keyboard

from polish_ai import winapi

class MouseHookManager(QObject):
    sig_selection_detected = pyqtSignal(int, int)  # From the mouse back to where the drag began
    sig_dismiss_bubble = pyqtSignal(int, int)      # x, y
    sig_escape_pressed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._mouse_listener: Optional[mouse.Listener] = None
        self._keyboard_listener: Optional[pynput_keyboard.Listener] = None
        
        self._press_pos = (0, 0)
        self._press_time = 0.0
        self._last_release_time = 0.0
        self._enabled = True
        self._press_on_text = False
        self._press_on_own = False
        self.typed_since_paste = False  # Then Ctrl+Z would undo the typing, not the polish

        # Returns True if (x, y), in real screen pixels, is on one of our own windows
        self.is_over_app_widget: Callable[[int, int], bool] = winapi.is_own_point

    def start(self):
        if self._mouse_listener is None:
            self._mouse_listener = mouse.Listener(
                on_click=self._on_mouse_click
            )
            self._mouse_listener.daemon = True
            self._mouse_listener.start()

        if self._keyboard_listener is None:
            self._keyboard_listener = pynput_keyboard.Listener(
                on_press=self._on_key_press
            )
            self._keyboard_listener.daemon = True
            self._keyboard_listener.start()

    def stop(self):
        if self._mouse_listener is not None:
            try:
                self._mouse_listener.stop()
            except Exception:
                pass
            self._mouse_listener = None

        if self._keyboard_listener is not None:
            try:
                self._keyboard_listener.stop()
            except Exception:
                pass
            self._keyboard_listener = None

    def set_enabled(self, enabled: bool):
        self._enabled = enabled

    def _on_mouse_click(self, x: int, y: int, button: mouse.Button, pressed: bool):
        if not self._enabled:
            return

        if button != mouse.Button.left:
            return

        now = time.time()

        if pressed:
            self._press_pos = (x, y)
            self._press_time = now
            self._press_on_text = winapi.cursor_may_be_text()
            # If mouse pressed outside our widget, signal potential dismiss
            self._press_on_own = self.is_over_app_widget(x, y)
            if not self._press_on_own:
                self.sig_dismiss_bubble.emit(x, y)
        else:
            # Mouse released
            dx = x - self._press_pos[0]
            dy = y - self._press_pos[1]
            dist = math.hypot(dx, dy)
            duration = now - self._press_time

            # If click was directly on our widget, or it was being dragged, do nothing
            if self._press_on_own or self.is_over_app_widget(x, y):
                return

            # Dragging a window, file or slider starts with a non-text cursor
            if not self._press_on_text:
                self._last_release_time = now
                return

            # Case 1: Drag selection (user dragged mouse across text)
            if dist >= 16 and 0.04 < duration < 4.0:
                self.sig_selection_detected.emit(-dx, -dy)
                self._last_release_time = now
                return

            # Case 2: Double click (user double-clicked to select a word)
            time_since_last_release = now - self._last_release_time
            if dist < 6 and time_since_last_release < 0.38:
                self.sig_selection_detected.emit(0, 0)
                self._last_release_time = now
                return

            self._last_release_time = now

    def _on_key_press(self, key, injected=False):
        if injected:
            return  # Our own Ctrl+C and Ctrl+V
        try:
            if key == pynput_keyboard.Key.esc:
                self.sig_escape_pressed.emit()
                return
            is_char = isinstance(key, pynput_keyboard.KeyCode)
            if self._edits_text(key, is_char):
                self.typed_since_paste = True
            if is_char and self._enabled:
                self.sig_dismiss_bubble.emit(-1, -1)
        except Exception as e:
            print(f"[MouseHookManager] key error: {e}")

    @staticmethod
    def _edits_text(key, is_char: bool) -> bool:
        def held(vk):
            return bool(winapi.user32.GetAsyncKeyState(vk) & 0x8000)

        ctrl, left_alt, alt_gr = held(0x11), held(0xA4), held(0xA5)
        if left_alt:
            return False
        if ctrl and not alt_gr:
            return is_char and getattr(key, "vk", None) in (0x56, 0x58, 0x59, 0x5A)  # V X Y Z
        keys = pynput_keyboard.Key
        return is_char or key in (keys.space, keys.enter, keys.backspace, keys.delete, keys.tab)
