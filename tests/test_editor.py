"""The action editor and shortcut recorder, without showing them."""
import tempfile
import unittest

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from polish_ai.actions import load_actions, usable_actions
from polish_ai.api_client import APIClient
from polish_ai.config import DEFAULT_SYSTEM_PROMPT, ConfigManager
from polish_ai.ui.pages.actions_page import ActionsPage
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
        self.page = ActionsPage(self.config, APIClient())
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
