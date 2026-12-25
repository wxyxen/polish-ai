import json
import os
import tempfile
import unittest
from unittest import mock

from polish_ai import text_manager as tm
from polish_ai import winapi
from polish_ai.api_client import APIClient
from polish_ai.config import DEFAULT_SYSTEM_PROMPT, ConfigManager
from polish_ai.global_hotkey import parse_shortcut
from polish_ai.ui.diff_card import compare


class ConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "config.json")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_old_settings_carry_over_and_key_is_encrypted(self):
        self.write(json.dumps({
            "api": {"api_key": "secret-key", "model_override": "my/model"},
            "shortcuts": {"polish": "ctrl+shift+q"},
            "prompt": {"system_prompt": "My own wording", "current_preset": "Casual & Friendly"},
        }))
        m = ConfigManager(self.dir)
        self.assertEqual(m.config["api"]["api_key"], "secret-key")
        self.assertEqual(m.get_effective_model(), "my/model")
        self.assertEqual(m.config["shortcuts"]["polish"], "ctrl+shift+q")
        self.assertEqual(m.config["prompt"]["custom_prompts"], {"Casual & Friendly": "My own wording"})
        self.assertNotIn("secret-key", self.read())
        self.assertTrue(os.path.exists(os.path.join(self.dir, "config.v1-backup.json")))
        self.assertEqual(ConfigManager(self.dir).config["api"]["api_key"], "secret-key")

    def test_default_prompt_is_not_treated_as_custom(self):
        self.write(json.dumps({"prompt": {"system_prompt": DEFAULT_SYSTEM_PROMPT,
                                          "current_preset": "Clean & Natural (Default)"}}))
        self.assertEqual(ConfigManager(self.dir).config["prompt"]["custom_prompts"], {})

    def test_damaged_file_restores_last_good_copy(self):
        m = ConfigManager(self.dir)
        m.config["api"]["api_key"] = "secret-key"
        m.save_config()
        self.write('{"api": {"ap')
        m = ConfigManager(self.dir)
        self.assertEqual(m.config["api"]["api_key"], "secret-key")
        self.assertIn("damaged", m.notice)
        self.assertTrue(any(n.startswith("config.damaged-") for n in os.listdir(self.dir)))


class AnswerTests(unittest.TestCase):
    def ask(self, content, finish="stop", text="hello"):
        client = APIClient("http://localhost:1")
        reply = mock.Mock(status_code=200)
        reply.json.return_value = {"choices": [{"finish_reason": finish, "message": {"content": content}}]}
        with mock.patch.object(client._session, "post", return_value=reply):
            return client.polish(text, "m", "p")

    def test_cut_off_answer_is_rejected(self):
        ok, message = self.ask("Half of the te", finish="length")
        self.assertFalse(ok)
        self.assertIn("cut off", message)

    def test_empty_answer_is_rejected(self):
        self.assertFalse(self.ask(None)[0])
        self.assertFalse(self.ask("  ")[0])

    def test_outer_line_breaks_are_kept(self):
        self.assertEqual(self.ask("Hello.", text="  hello\n"), (True, "  Hello.\n"))

    def test_wrappers_are_removed_only_if_added(self):
        self.assertEqual(self.ask('"Hello."')[1], "Hello.")
        self.assertEqual(self.ask('"Hello."', text='"hello"')[1], '"Hello."')
        self.assertEqual(self.ask("```\nx\n```")[1], "x")
        self.assertEqual(self.ask("```\nx\n```", text="```\ny\n```")[1], "```\nx\n```")


class ShortcutTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_shortcut("ctrl+alt+p"), (3, ord("P")))
        self.assertEqual(parse_shortcut("F9"), (0, 0x78))
        for bad in ("p", "shift+p", "ctrl+alt", "ctrl+a+b", "ctrl+banana", ""):
            self.assertIsNone(parse_shortcut(bad), bad)


class SafetyTests(unittest.TestCase):
    """The rules that keep text out of the wrong window. No real keys are sent."""

    def setUp(self):
        self.window, self.title, self.keys = 1, "Chat", []
        for name, fake in {
            "foreground_window": lambda: self.window,
            "window_title": lambda h: self.title,
            "send_ctrl": lambda k: self.keys.append(k) or True,
            "clipboard_snapshot": lambda: {},
            "clipboard_write": lambda *a, **k: True,
        }.items():
            p = mock.patch.object(winapi, name, fake)
            p.start()
            self.addCleanup(p.stop)
        self.m = tm.TextManager()

    def target(self, text=""):
        return tm.Target(1, "chat.exe", "Chat", text)

    def test_other_window_gets_no_keys(self):
        self.window = 2
        self.assertFalse(self.m.still_in_place(self.target("a")))
        self.assertFalse(self.m.paste(self.target("a"), "b"))
        self.assertEqual(self.keys, [])

    def test_changed_selection_is_noticed(self):
        with mock.patch.object(self.m, "read_selection", return_value="other"):
            self.assertFalse(self.m.still_in_place(self.target("a")))

    def test_other_chat_in_same_window_is_noticed_but_unread_count_is_ignored(self):
        self.title = "(3) Chat"
        self.assertTrue(self.m.still_in_place(self.target()))
        self.title = "Someone else"
        self.assertFalse(self.m.still_in_place(self.target()))

    def test_undo(self):
        self.assertEqual(self.m.undo_last(False), "empty")
        self.m.paste(self.target("a"), "b")
        self.assertEqual(self.m.undo_last(True), "moved")
        self.window = 2
        self.assertEqual(self.m.undo_last(False), "moved")
        self.window = 1
        self.assertEqual(self.m.undo_last(False), "undone")
        self.assertEqual(self.keys, ["v", "z"])


class CompareTests(unittest.TestCase):
    def test_words(self):
        self.assertEqual(compare("i wants it.", "I want it."),
                         [("removed", "i wants"), ("added", "I want"), ("same", " it.")])
        self.assertEqual(compare("same", "same"), [("same", "same")])

    def test_nothing_is_lost(self):
        a, b = "One two  three.\nIt's  four\u2014five!", "One too three.\n\nIts four, five."
        pieces = compare(a, b)
        self.assertEqual("".join(t for k, t in pieces if k != "added"), a)
        self.assertEqual("".join(t for k, t in pieces if k != "removed"), b)


if __name__ == "__main__":
    unittest.main()
