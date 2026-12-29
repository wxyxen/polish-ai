"""Which mouse pointers count as selecting text. Uses the pointers of Windows and of the browsers on this PC."""
import glob
import unittest
from unittest import mock

import win32api
import win32con
import win32gui

from polish_ai import winapi
from polish_ai.mouse_hook import MouseHookManager, mouse

BROWSERS = (r"C:\Program Files*\Google\Chrome\Application\*\chrome.dll",
            r"C:\Program Files*\Microsoft\Edge\Application\*\msedge.dll")


class CursorTests(unittest.TestCase):
    def test_text_cursors(self):
        files = glob.glob(r"C:\Windows\Cursors\beam_*.cur")
        cursors = [win32gui.LoadImage(0, f, win32con.IMAGE_CURSOR, 0, 0, win32con.LR_LOADFROMFILE) for f in files]
        for cursor in cursors + [win32gui.LoadCursor(0, win32con.IDC_IBEAM)]:
            self.assertTrue(winapi.looks_like_text_cursor(cursor))

    def test_other_windows_cursors(self):
        # The up-down arrow is as thin as a text cursor, so that one is only known by name
        for cursor in winapi._NON_TEXT_CURSORS - {win32gui.LoadCursor(0, win32con.IDC_SIZENS)}:
            self.assertFalse(winapi.looks_like_text_cursor(cursor))

    def test_browser_hands_and_magnifiers(self):
        """Browsers bring no text cursor of their own, so none of theirs may count as one."""
        libraries = [f for pattern in BROWSERS for f in glob.glob(pattern)]
        if not libraries:
            self.skipTest("no browser here")
        for path in libraries:
            library = win32api.LoadLibraryEx(path, 0, 2)  # Only its pictures, nothing runs
            names = win32api.EnumResourceNames(library, win32con.RT_GROUP_CURSOR)
            self.assertTrue(names)
            for name in names:
                cursor = win32gui.LoadImage(library, name, win32con.IMAGE_CURSOR, 0, 0, 0)
                self.assertFalse(winapi.looks_like_text_cursor(cursor), f"{path} {name}")
            win32api.FreeLibrary(library)

    def test_drag_only_counts_on_text(self):
        for on_text in (True, False):
            hook, seen = MouseHookManager(), []
            hook.is_over_app_widget = lambda x, y: False
            hook.sig_selection_detected.connect(lambda *a: seen.append(a))
            with mock.patch.object(winapi, "cursor_may_be_text", return_value=on_text), \
                    mock.patch("polish_ai.mouse_hook.time.time", side_effect=[10.0, 10.5]):
                hook._on_mouse_click(0, 0, mouse.Button.left, True)
                hook._on_mouse_click(90, 0, mouse.Button.left, False)
            self.assertEqual(len(seen), int(on_text))


if __name__ == "__main__":
    unittest.main()
