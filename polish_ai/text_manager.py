import time
import ctypes
from typing import Optional, Dict, Any, List, Tuple
import win32clipboard
import win32con

user32 = ctypes.windll.user32

VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12  # Alt
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43
VK_V = 0x56
VK_Z = 0x5A
KEYEVENTF_KEYUP = 0x0002

class TextManager:
    def __init__(self):
        self.undo_stack: List[Dict[str, Any]] = []

    def get_clipboard_text(self) -> str:
        """Safely reads Unicode text from Windows clipboard."""
        for _ in range(5):
            try:
                win32clipboard.OpenClipboard()
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                    return data or ""
                return ""
            except Exception:
                time.sleep(0.02)
            finally:
                try:
                    win32clipboard.CloseClipboard()
                except Exception:
                    pass
        return ""

    def set_clipboard_text(self, text: str) -> bool:
        """Safely writes Unicode text to Windows clipboard."""
        for _ in range(5):
            try:
                win32clipboard.OpenClipboard()
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
                return True
            except Exception:
                time.sleep(0.02)
            finally:
                try:
                    win32clipboard.CloseClipboard()
                except Exception:
                    pass
        return False

    def release_all_modifiers(self):
        """Releases Alt, Ctrl, Shift, Win keys so they don't corrupt keystrokes."""
        for vk in [VK_MENU, VK_CONTROL, VK_SHIFT, VK_LWIN, VK_RWIN]:
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)

    @staticmethod
    def get_foreground_window() -> int:
        import win32gui
        try:
            return int(win32gui.GetForegroundWindow())
        except Exception:
            return 0

    @staticmethod
    def activate_target_window(hwnd: int):
        """Restores and brings target application window to front without activating menu mode."""
        import win32gui
        import win32con
        if not hwnd or hwnd <= 0 or not win32gui.IsWindow(hwnd):
            return
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            else:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

            # SwitchToThisWindow brings window to front without poisoning with Alt/VK_MENU
            user32.SwitchToThisWindow(hwnd, True)
            try:
                win32gui.BringWindowToTop(hwnd)
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
        except Exception as e:
            print(f"Error activating window {hwnd}: {e}")

    def simulate_copy(self):
        """Simulates Ctrl+C keystroke."""
        self.release_all_modifiers()
        time.sleep(0.02)
        try:
            import keyboard
            keyboard.send("ctrl+c")
        except Exception:
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(VK_C, 0, 0, 0)
            time.sleep(0.03)
            user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

    def simulate_paste(self):
        """Simulates Ctrl+V keystroke using SendInput."""
        self.release_all_modifiers()
        time.sleep(0.02)
        try:
            import keyboard
            keyboard.send("ctrl+v")
        except Exception:
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(VK_V, 0, 0, 0)
            time.sleep(0.04)
            user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

    def simulate_undo(self):
        """Simulates Ctrl+Z keystroke using SendInput."""
        self.release_all_modifiers()
        time.sleep(0.02)
        try:
            import keyboard
            keyboard.send("ctrl+z")
        except Exception:
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(VK_Z, 0, 0, 0)
            time.sleep(0.03)
            user32.keybd_event(VK_Z, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

    def capture_selected_text(self) -> Tuple[Optional[str], str]:
        """
        Grabs currently selected text by sending Ctrl+C.
        Returns (selected_text, backup_clipboard_text).
        If no text was selected, returns (None, backup_clipboard_text).
        """
        backup = self.get_clipboard_text()
        
        # Empty clipboard or place sentinel to ensure we detect fresh copy
        sentinel = f"__POLISH_AI_EMPTY_{time.time()}__"
        self.set_clipboard_text(sentinel)

        time.sleep(0.02)
        self.simulate_copy()

        # Poll for new content
        start = time.time()
        selected = None
        while time.time() - start < 0.28:
            curr = self.get_clipboard_text()
            if curr != sentinel:
                selected = curr
                break
            time.sleep(0.02)

        if not selected or selected == sentinel:
            # Nothing was selected, restore backup
            self.set_clipboard_text(backup)
            return None, backup

        return selected, backup

    def replace_selection_with_text(self, new_text: str, backup_to_restore: Optional[str] = None):
        """Copies new_text to clipboard and sends Ctrl+V."""
        self.set_clipboard_text(new_text)
        time.sleep(0.03)
        self.simulate_paste()

        if backup_to_restore is not None:
            # Wait a moment for target app to consume paste before restoring
            time.sleep(0.2)
            self.set_clipboard_text(backup_to_restore)

    def record_polish(self, original_text: str, polished_text: str):
        """Pushes a record onto the undo stack."""
        self.undo_stack.append({
            "original": original_text,
            "polished": polished_text,
            "timestamp": time.time()
        })
        # Keep maximum 50 history entries
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)

    def undo_last(self, restore_method: str = "ctrl_z") -> Optional[str]:
        """
        Reverts the last polish.
        Returns the restored original text, or None if stack is empty.
        """
        if not self.undo_stack:
            return None

        last_item = self.undo_stack.pop()
        original = last_item["original"]

        # Put original text into clipboard so the user definitely has it
        self.set_clipboard_text(original)

        if restore_method == "ctrl_z":
            time.sleep(0.03)
            self.simulate_undo()
        else:
            time.sleep(0.03)
            self.simulate_paste()

        return original

    def get_last_record(self) -> Optional[Dict[str, Any]]:
        if self.undo_stack:
            return self.undo_stack[-1]
        return None
