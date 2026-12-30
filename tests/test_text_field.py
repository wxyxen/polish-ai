"""The pen appears only where you can type. Nothing becomes visible; no real mouse or keys."""
import os
import tempfile
import unittest
from unittest import mock

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from polish_ai import winapi
from polish_ai.app import PolishAIApp
from polish_ai.text_field import TextFieldChecker, is_editable

qt = QApplication.instance() or QApplication([])


def info(framework="Chrome", kind=50026, aria="", has_value=False, read_only=None):
    return {"framework": framework, "type": kind, "aria": aria, "has_value": has_value, "read_only": read_only}


class RuleTests(unittest.TestCase):
    def test_browser(self):
        # As reported by Edge 159
        self.assertIs(is_editable(info(aria="expanded=false;multiline=true")), True)
        self.assertIs(is_editable(info(kind=50030, aria="readonly=true;expanded=false")), False)
        self.assertIs(is_editable(info(kind=50004, aria="readonly=true;expanded=false")), False)
        self.assertIsNone(is_editable(info(kind=50033)))  # Not ready yet
        self.assertIs(is_editable(info(kind=50004)), True)  # Address bar

    def test_other_programs(self):
        self.assertIs(is_editable(info("Win32", 50004, "", True, False)), True)
        self.assertIs(is_editable(info("Win32", 50030, "", True, True)), False)
        self.assertIsNone(is_editable(info("", 50030)))


class PenTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.app_name = "chrome.exe"
        patches = [mock.patch.dict(os.environ, POLISH_AI_HOME=self.home.name),
                   mock.patch("polish_ai.app.MouseHookManager.start"),
                   mock.patch("polish_ai.app.HotkeyManager.register", return_value=[]),
                   mock.patch("polish_ai.app.SystemTrayIcon.show"),
                   mock.patch("polish_ai.app.SystemTrayIcon.showMessage"),
                   mock.patch("polish_ai.app.Popup.show_button"),
                   mock.patch.object(TextFieldChecker, "ask"),
                   mock.patch.object(winapi, "is_own_window", return_value=False),
                   mock.patch.object(winapi, "app_name", side_effect=lambda hwnd: self.app_name)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.app = PolishAIApp(qt)
        self.shown = self.app.popup.show_button
        self.addCleanup(self.home.cleanup)
        self.addCleanup(self.app.history.close)
        self.addCleanup(self.app.hotkey_manager.unregister_all)

    def select(self):
        self.app._on_selection_detected(-90, 0)
        return self.app._check_id

    def test_shown_only_when_editable_or_unknown(self):
        for answer, times in ((True, 1), (None, 1), (False, 0)):
            self.shown.reset_mock()
            number = self.select()
            self.shown.assert_not_called()
            self.app._on_text_field_answer(number, answer)
            QTest.qWait(700)  # The no-answer timer must not show it again
            self.assertEqual(self.shown.call_count, times, answer)

    def test_no_answer_shows_it(self):
        self.select()
        QTest.qWait(700)
        self.assertEqual(self.shown.call_count, 1)

    def test_click_or_typing_meanwhile(self):
        for x in (5, -1):
            number = self.select()
            self.app._on_dismiss_bubble(x, 5)
            self.app._on_text_field_answer(number, True)
            QTest.qWait(700)
            self.shown.assert_not_called()

    def test_late_answer_for_an_earlier_selection(self):
        first, second = self.select(), self.select()
        self.app._on_text_field_answer(first, True)
        self.shown.assert_not_called()
        self.app._on_text_field_answer(second, False)
        self.shown.assert_not_called()

    def test_code_editors_are_not_asked(self):
        self.app_name = "code.exe"
        self.select()
        self.app.text_field.ask.assert_not_called()
        self.assertEqual(self.shown.call_count, 1)


if __name__ == "__main__":
    unittest.main()
