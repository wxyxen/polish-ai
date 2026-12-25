import json
import os
import tempfile
import time
import unittest
from unittest import mock

from polish_ai import text_manager as tm
from polish_ai.actions import (
    load_actions, new_action, prompt_for, prompt_for_command, store_actions, usable_actions)
from polish_ai import winapi
from polish_ai.api_client import APIClient
from polish_ai.config import DEFAULT_SYSTEM_PROMPT, ConfigManager
from polish_ai.global_hotkey import parse_shortcut, shortcut_text
from polish_ai.history import History
from polish_ai.ui.command_bar import choices_for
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
            "privacy": {"ignored_apps": ["cmd.exe", "Game.exe"]},
            "prompt": {"system_prompt": "My own wording", "current_preset": "Casual & Friendly"},
        }))
        m = ConfigManager(self.dir)
        self.assertEqual(m.config["api"]["api_key"], "secret-key")
        self.assertEqual(m.get_effective_model(), "my/model")
        self.assertEqual(m.config["shortcuts"]["polish"], "ctrl+shift+q")
        actions = {a.id: a for a in load_actions(m.config)}
        self.assertEqual(actions["polish"].prompt, "My own wording")  # What Polish did before, it still does
        self.assertEqual(actions["friendly"].prompt, "My own wording")
        self.assertNotIn("prompt", m.config)
        self.assertEqual(m.config["apps"], {"game.exe": "off"})
        self.assertTrue(m.is_off_in("Game.exe") and m.is_off_in("cmd.exe"))
        self.assertFalse(m.is_off_in("notepad.exe"))
        self.assertNotIn("secret-key", self.read())
        self.assertTrue(os.path.exists(os.path.join(self.dir, "config.v1-backup.json")))
        self.assertEqual(ConfigManager(self.dir).config["api"]["api_key"], "secret-key")

    def test_stage_two_settings_carry_over(self):
        m = ConfigManager(self.dir)
        m.config["api"]["api_key"] = "secret-key"
        m.save_config()
        data = json.loads(self.read())
        del data["actions"]
        data.update(version=2, prompt={"system_prompt": DEFAULT_SYSTEM_PROMPT, "current_preset": "Clean & Natural (Default)",
                                       "custom_prompts": {"Concise & Direct": "Very short"}})
        self.write(json.dumps(data))
        m = ConfigManager(self.dir)
        self.assertEqual(m.config["api"]["api_key"], "secret-key")
        actions = {a.id: a for a in load_actions(m.config)}
        self.assertEqual(actions["shorten"].prompt, "Very short")
        self.assertEqual(actions["polish"].prompt, DEFAULT_SYSTEM_PROMPT)
        self.assertNotIn("prompt", m.config["actions"][0])  # Unchanged wording isn't stored
        self.assertTrue(os.path.exists(os.path.join(self.dir, "config.v2-backup.json")))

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
        for text in ("ctrl+alt+p", "ctrl+shift+f5", "win+space", "f9"):
            self.assertEqual(shortcut_text(*parse_shortcut(text)), text)
        self.assertEqual(shortcut_text(0, ord("P")), "")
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


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.h = History(self.dir)
        self.addCleanup(lambda: self.h.close())

    def test_search_delete_clear(self):
        self.h.add("discord.exe", "action", "Polish", "helo wrld", "Hello world")
        self.h.add("winword.exe", "command", "make it 100% formal", "hey", "Good day")
        self.assertEqual([e.result for e in self.h.search()], ["Good day", "Hello world"])
        self.assertEqual([e.app for e in self.h.search("world HELO")], ["discord.exe"])
        self.assertEqual(len(self.h.search("100%")), 1)
        self.assertEqual(self.h.search("1%0"), [])
        self.assertEqual(self.h.recent_commands(), ["make it 100% formal"])
        self.h.delete(self.h.search("formal")[0].id)
        self.assertEqual(len(self.h.search()), 1)
        self.h.clear()
        self.assertEqual(self.h.search(), [])
        with open(self.h.path, "rb") as f:
            self.assertNotIn(b"Hello world", f.read())  # Really gone, not just hidden

    def test_old_entries_disappear(self):
        for days in (31, 29):
            with mock.patch("polish_ai.history.time.time", return_value=time.time() - days * 86400):
                self.h.add("a.exe", "action", "Polish", "x", f"{days} days")
        self.h.purge()
        self.assertEqual([e.result for e in self.h.search()], ["29 days"])

    def test_damaged_file_does_not_stop_the_app(self):
        self.h.close()
        with open(self.h.path, "wb") as f:
            f.write(b"not a database" * 100)
        self.h = History(self.dir)
        self.assertIn("damaged", self.h.notice)
        self.h.add("a.exe", "action", "Polish", "x", "y")
        self.assertEqual(len(self.h.search()), 1)


class ActionTests(unittest.TestCase):
    def test_changes_survive_saving(self):
        config = {}
        actions = load_actions(config)
        self.assertEqual(actions[0].id, "polish")
        mine = new_action()
        mine.name, mine.prompt, mine.shortcut = "Bullets", "Make a list", "ctrl+alt+b"
        actions[1].hidden = True
        actions[2].name = "To Spanish"
        store_actions(config, [mine] + actions[::-1])
        again = load_actions(json.loads(json.dumps(config)))
        self.assertEqual([a.id for a in again], [mine.id] + [a.id for a in actions[::-1]])
        self.assertEqual((again[0].name, again[0].prompt, again[0].shortcut), ("Bullets", "Make a list", "ctrl+alt+b"))
        self.assertNotIn("Shorten", [a.name for a in usable_actions(config)])
        self.assertIn("To Spanish", [a.name for a in usable_actions(config)])

    def test_unfinished_actions_are_not_offered_and_one_always_remains(self):
        config = {}
        actions = load_actions(config) + [new_action()]
        store_actions(config, actions)
        self.assertEqual(len(usable_actions(config)), 6)
        for a in actions:
            a.hidden = True
        store_actions(config, actions)
        self.assertEqual([a.id for a in usable_actions(config)], ["polish"])

    def test_default_for_an_app_comes_first(self):
        config = {"apps": {"discord.exe": "friendly", "gone.exe": "custom-deleted"}}
        self.assertEqual([a.id for a in usable_actions(config, "Discord.exe")][:3], ["friendly", "polish", "shorten"])
        self.assertEqual(usable_actions(config, "gone.exe")[0].id, "polish")
        self.assertEqual(usable_actions(config, "notepad.exe")[0].id, "polish")

    def test_language_and_odd_characters(self):
        translate = next(a for a in load_actions({}) if a.id == "translate")
        self.assertIn("into Turkish.", prompt_for(translate, {"general": {"translate_to": "Turkish"}}))
        self.assertIn("use {braces} and 100%", prompt_for_command("use {braces} and 100%"))


class CommandBarTests(unittest.TestCase):
    def first(self, typed):
        c = choices_for(typed, load_actions({}))[0]
        return c.action.id if c.action else c.label

    def test_what_enter_does(self):
        for typed, expected in {
            "": "polish", "  ": "polish", "sho": "shorten", "Translate": "translate",
            "translate to english": "translate to english", "s": "s", "\u0130": "\u0130", "fr\u0131": "friendly", "make it rhyme": "make it rhyme",
        }.items():
            self.assertEqual(self.first(typed), expected, typed)

    def test_typed_text_is_always_available(self):
        self.assertIn("shorten", [c.label for c in choices_for("shorten", load_actions({}))])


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
