"""Reads the selected text from other apps and puts results back safely.

Rules: keys are only sent to the window the text came from, the selection is checked
again before it is replaced, and whatever was on the clipboard is given back.
"""
import re
import time
from dataclasses import dataclass
from typing import List, Optional

from polish_ai import winapi


@dataclass
class Target:
    """Where the text came from, and where the result belongs."""
    hwnd: int
    app: str
    title: str
    text: str = ""  # Empty when writing from scratch


@dataclass
class UndoRecord:
    target: Target
    original: str
    result: str


def _plain_title(title: str) -> str:
    """Ignores unread counts and unsaved marks, which change on their own."""
    return re.sub(r"^\s*(\(\d+\+?\)|[*●•])\s*", "", title).strip(" *●•")


class TextManager:
    COPY_TIMEOUT = 0.45

    def __init__(self):
        self.undo_stack: List[UndoRecord] = []
        self._saved_clipboard: Optional[winapi.Snapshot] = None
        self._our_sequence = 0

    def current_target(self) -> Target:
        hwnd = winapi.foreground_window()
        return Target(hwnd, winapi.app_name(hwnd), winapi.window_title(hwnd))

    @staticmethod
    def activate(hwnd: int):
        """Brings the window the text came from back to the front."""
        import win32gui
        if not hwnd or not win32gui.IsWindow(hwnd):
            return
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception as e:
            print(f"Could not return to the window: {e}")

    # --- Reading ---

    def read_selection(self, hwnd: int) -> Optional[str]:
        """Returns the selected text in this window, or None. The clipboard is left as it was."""
        if winapi.foreground_window() != hwnd:
            return None
        self.restore_clipboard()  # In case an earlier paste is still waiting to give it back
        saved = winapi.clipboard_snapshot()
        if saved is None:
            return None
        before = winapi.clipboard_sequence()
        if not winapi.send_ctrl("c"):
            return None

        # A copy gets lost if another app has the clipboard open at that moment, so ask twice
        start, asked_again = time.monotonic(), False
        while winapi.clipboard_sequence() == before:
            waited = time.monotonic() - start
            if waited > self.COPY_TIMEOUT:
                return None  # Nothing was copied, so the clipboard was never touched
            if waited > self.COPY_TIMEOUT / 2 and not asked_again:
                if winapi.foreground_window() != hwnd:
                    return None
                asked_again = True
                winapi.send_ctrl("c")
            time.sleep(0.01)

        # Some apps clear the clipboard first and fill it a moment later
        text, whole_line = "", False
        for _ in range(10):
            time.sleep(0.02)
            copied = winapi.clipboard_snapshot() or {}
            text = winapi.text_from(copied)
            if text:
                whole_line = winapi.is_whole_line_copy(copied)
                break
        if asked_again:
            time.sleep(0.08)  # A slow app may still answer the other request
        winapi.clipboard_write(saved)
        return text if text.strip() and not whole_line else None

    # --- Writing ---

    def still_in_place(self, target: Target) -> bool:
        """True if the result would land exactly where the request was made."""
        if winapi.foreground_window() != target.hwnd:
            return False
        if target.text:
            return self.read_selection(target.hwnd) == target.text
        return _plain_title(winapi.window_title(target.hwnd)) == _plain_title(target.title)

    def reselect(self, target: Target):
        """After an undo, some apps leave the cursor behind the text instead of selecting it.
        If this selects the wrong thing, still_in_place() notices and nothing is pasted."""
        if (len(target.text) <= 5000 and winapi.foreground_window() == target.hwnd
                and self.read_selection(target.hwnd) is None):
            winapi.select_backwards(len(target.text))

    def paste(self, target: Target, text: str) -> bool:
        """Pastes the text. Call restore_clipboard() about a second later."""
        saved = winapi.clipboard_snapshot()
        if saved is None or not winapi.clipboard_write(winapi.text_format(text)):
            return False
        self._saved_clipboard = saved
        self._our_sequence = winapi.clipboard_sequence()
        if winapi.foreground_window() != target.hwnd or not winapi.send_ctrl("v"):
            self.restore_clipboard()
            return False
        self.undo_stack.append(UndoRecord(target, target.text, text))
        del self.undo_stack[:-50]
        return True

    def restore_clipboard(self, give_back: bool = True):
        """Gives back what was on the clipboard, unless something new was copied since."""
        record = self.last_record()
        if record and winapi.foreground_window() == record.target.hwnd:
            # Notepad and others name the window after its text, so the paste may have renamed it
            record.target.title = winapi.window_title(record.target.hwnd)
        saved, self._saved_clipboard = self._saved_clipboard, None
        if give_back and saved is not None and winapi.clipboard_sequence() == self._our_sequence:
            winapi.clipboard_write(saved)

    def copy(self, text: str) -> bool:
        """A normal copy the user asked for, so it may appear in Win+V history."""
        self._saved_clipboard = None
        return winapi.clipboard_write(winapi.text_format(text), private=False)

    # --- Undo ---

    def last_record(self) -> Optional[UndoRecord]:
        return self.undo_stack[-1] if self.undo_stack else None

    def undo_last(self, typed_since: bool) -> str:
        """Returns 'undone', 'moved' (not safe to press Ctrl+Z) or 'empty'."""
        record = self.last_record()
        if record is None:
            return "empty"
        same_place = (winapi.foreground_window() == record.target.hwnd
                      and _plain_title(winapi.window_title(record.target.hwnd)) == _plain_title(record.target.title))
        self.restore_clipboard()
        if typed_since or not same_place or not winapi.send_ctrl("z"):
            return "moved"
        self.undo_stack.pop()
        return "undone"
