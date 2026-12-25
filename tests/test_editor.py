"""The action editor and shortcut recorder, without showing them."""
import json
import tempfile
import unittest

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from polish_ai.actions import load_actions, usable_actions
from polish_ai.api_client import APIClient
from polish_ai.config import DEFAULT_SYSTEM_PROMPT, ConfigManager
from polish_ai.history import History
from polish_ai.ui.main_window import MainWindow
from polish_ai.ui.shortcut_edit import ShortcutEdit

app = QApplication.instance() or QApplication([])
CTRL, ALT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.AltModifier


def press(widget, key, vk, modifiers=Qt.KeyboardModifier.NoModifier):
    widget.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, modifiers, 0, vk, 0))


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.config = ConfigManager(self.dir)
        self.config.is_autostart_enabled = lambda: False  # Leaves the real startup setting alone
        self.config.set_autostart = lambda on: True
        self.window = MainWindow(self.config, APIClient(), History(self.dir))
        self.addCleanup(self.window.history_page._history.close)
        self.page = self.window.actions_page
        self.page.load()

    def saved(self):
        return load_actions(ConfigManager(self.dir).config)

    def test_add_edit_reorder_delete(self):
        self.page.add()
        self.assertEqual(len(usable_actions(self.config.config)), 6)  # Not offered until it has instructions
        self.page.name.setText("Bullets")
        self.page.prompt.setPlainText("Make a list")
        press(self.page.shortcut, Qt.Key.Key_B, ord("B"), CTRL | ALT)
        self.page.flush()
        last = self.saved()[-1]
        self.assertEqual((last.name, last.prompt, last.shortcut), ("Bullets", "Make a list", "ctrl+alt+b"))
        self.page.move_current(-1)
        self.assertEqual(self.saved()[-2].name, "Bullets")
        self.assertEqual(self.page.current().name, "Bullets")
        self.page.delete_current()
        self.assertNotIn("Bullets", [a.name for a in self.saved()])

    def test_reset_and_switching_keep_each_text_with_its_action(self):
        self.page.prompt.setPlainText("Mine")
        self.page.list.setCurrentRow(1)
        self.page.list.setCurrentRow(0)
        self.assertEqual(self.page.prompt.toPlainText(), "Mine")
        self.page.flush()
        self.assertEqual([a.prompt == "Mine" for a in self.saved()], [True] + [False] * 5)
        self.page.reset_current()
        self.assertEqual(self.saved()[0].prompt, DEFAULT_SYSTEM_PROMPT)

    def test_settings_save_by_themselves(self):
        page = self.window.settings_page
        page.load()
        page.button.setChecked(False)
        page.bar_seconds.setValue(12)
        page.connection.key.setText("new-key")
        page.connection.key.textEdited.emit("new-key")
        page.connection.model.setCurrentText("some/model")
        page.set_app("discord.exe", "friendly")
        page.flush()
        again = ConfigManager(self.dir)
        self.assertFalse(again.config["ui"]["show_floating_bubble"])
        self.assertEqual(again.config["ui"]["undo_toast_duration_seconds"], 12)
        self.assertEqual((again.config["api"]["api_key"], again.get_effective_model()), ("new-key", "some/model"))
        self.assertEqual(again.config["apps"], {"discord.exe": "friendly"})
        self.assertEqual(len(load_actions(again.config)), 6)

    def test_opening_pages_changes_nothing(self):
        before = json.dumps(self.config.config, sort_keys=True)
        for page in (self.window.history_page, self.window.settings_page, self.window.setup_page, self.page):
            page.load()
        self.window.flush()
        self.assertEqual(json.dumps(self.config.config, sort_keys=True), before)

    def test_setup_needs_a_working_connection(self):
        page = self.window.setup_page
        page.load()
        self.assertFalse(page.done.isEnabled())
        page.form.sig_checked.emit(True)
        self.assertTrue(page.done.isEnabled())
        page.form.key.textEdited.emit("other")
        page.form.flush()
        self.assertFalse(page.done.isEnabled())

    def test_history_page(self):
        page = self.window.history_page
        page._history.add("discord.exe", "action", "Polish", "helo", "Hello")
        page._history.add("discord.exe", "write", "a poem", "", "Roses")
        page.load()
        self.assertEqual((page.list.count(), page.current().result), (2, "Roses"))
        page.list.setCurrentRow(1)
        page._set_view("original")
        self.assertEqual(page.text.toPlainText(), "helo")
        page.delete_current()
        self.assertEqual([e.result for e in page._history.search()], ["Roses"])
        page.search.setText("nothing like this")
        page.refresh()
        self.assertIsNone(page.current())

    def test_recorder(self):
        edit = ShortcutEdit()
        press(edit, Qt.Key.Key_P, ord("P"))
        self.assertEqual(edit.shortcut(), "")  # A bare letter would block typing
        press(edit, Qt.Key.Key_F9, 0x78)
        self.assertEqual(edit.shortcut(), "f9")
        press(edit, Qt.Key.Key_Backspace, 0x08)
        self.assertEqual(edit.shortcut(), "")


if __name__ == "__main__":
    unittest.main()
