import base64
import os
import json
import shutil
import time
from typing import Dict, Any, Optional

DEFAULT_SYSTEM_PROMPT = """You are an expert writing assistant and text polisher.
Your job is to polish the user's provided text to make it clear, natural, well-punctuated, and grammatically flawless.

CRITICAL RULES:
1. Return ONLY the polished text. Do NOT add any conversational preamble, explanation, notes, quotes, or markdown wrappers unless the original had them.
2. Preserve the author's original meaning, voice, and intent. Do not fabricate new facts or delete critical ideas.
3. Preserve formatting, casing, line breaks, code blocks, bullet points, or markdown where present.
4. If the text is already well-written, make only minimal necessary adjustments or return it as-is.
5. Match the language of the source text (if text is Spanish, polish in Spanish; if Turkish, polish in Turkish; if English, polish in English; etc.)."""

TONE_PRESETS: Dict[str, str] = {
    "Clean & Natural (Default)": DEFAULT_SYSTEM_PROMPT,
    "Professional & Executive": """You are an executive communications editor.
Polish the user's text for a formal business context. Make it articulate, authoritative, respectful, and crystal clear.
Rules:
1. Return ONLY the polished text with no preamble or commentary.
2. Maintain professional, polished business vocabulary without sounding robotic.
3. Preserve original intent, language, and core points.""",
    "Casual & Friendly": """You are a conversational writing assistant.
Polish the user's text to make it sound warm, approachable, natural, and engaging—ideal for Slack, chat, or friendly emails.
Rules:
1. Return ONLY the polished text with no preamble or commentary.
2. Keep it human, relaxed, and easy to read.
3. Maintain original intent, language, and core points.""",
    "Concise & Direct": """You are a ruthless editor specializing in brevity and clarity.
Trim all unnecessary words, filler, redundancies, and passive voice. Make the text punchy, direct, and immediate.
Rules:
1. Return ONLY the concise polished text with no preamble or commentary.
2. Keep every essential idea; cut only fluff and verbose phrasing.
3. Maintain original language and key facts.""",
    "Fix Grammar & Typos Only": """You are a precision proofreader.
Fix all spelling errors, grammatical mistakes, typos, and improper punctuation. Do NOT rephrase or alter the author's writing style or word choice unless required to fix a grammatical error.
Rules:
1. Return ONLY the corrected text with no preamble or commentary.
2. Keep the exact phrasing and style of the author wherever valid.
3. Maintain original language and formatting."""
}

DEFAULT_GENERATION_PROMPT = """You are an expert AI writing assistant and author.
The user wants you to generate, draft, or compose text based on their instructions.

CRITICAL RULES:
1. Output ONLY the requested content or writing. Do NOT include conversational filler, preamble (e.g. "Here is...", "Sure!"), commentary, or wrap in quotes.
2. If the user asks for an email, return only the email body (and subject if appropriate). If they ask for a reply, bullet list, or paragraph, return only that.
3. Match the language, tone, and formatting requested or implied.
4. Keep the output clean, natural, and directly ready to be inserted into the user's active document or chat."""

CONFIG_VERSION = 4
BUILT_IN = "built-in"  # Used as the address when Polish AI runs the model itself; see local_ai.py
DEFAULT_MODEL = "openai/gpt-4o-mini"

# Apps where Polish AI never sends keystrokes. In a terminal, Ctrl+C stops the
# running command and pasted lines are executed; password managers are private.
SENSITIVE_APPS = [
    "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe",
    "openconsole.exe", "wezterm-gui.exe", "alacritty.exe", "mintty.exe", "putty.exe",
    "1password.exe", "bitwarden.exe", "keepass.exe", "keepassxc.exe",
]

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": CONFIG_VERSION,
    "api": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model": DEFAULT_MODEL,
        "temperature": 0.3,
        "max_tokens": 4096,
        "local_model": "",  # A .gguf file
        "local_keep_seconds": 120,  # How long it stays in memory after use; -1 is until you quit
        "local_early_start": True
    },
    "shortcuts": {
        "polish": "ctrl+alt+p",
        "undo": "ctrl+alt+z"
    },
    "ui": {
        "show_floating_bubble": True,
        "bubble_auto_hide_seconds": 6,
        "show_undo_toast": True,
        "undo_toast_duration_seconds": 7
    },
    "actions": [],  # Only your changes; see actions.py
    "privacy": {
        "skip_sensitive_apps": True,
        "save_history": True
    },
    "apps": {},  # "discord.exe": "off", or the id of the action to use first there
    "general": {
        "start_with_windows": False,
        "restore_clipboard_after_paste": True,
        "translate_to": "English"
    }
}

def is_local(url: str) -> bool:
    return "localhost" in url or "127.0.0.1" in url


def _copy(value):
    return json.loads(json.dumps(value))


def encrypt_secret(text: str) -> str:
    """Encrypts with Windows DPAPI: only this Windows account can read it back."""
    import win32crypt
    blob = win32crypt.CryptProtectData(text.encode("utf-8"), "Polish AI", None, None, None, 0)
    return base64.b64encode(blob).decode("ascii")


def decrypt_secret(blob: str) -> str:
    import win32crypt
    return win32crypt.CryptUnprotectData(base64.b64decode(blob), None, None, None, 0)[1].decode("utf-8")


class ConfigManager:
    """Loads and saves settings.

    In memory, api.api_key is plain text. On disk only api.api_key_encrypted exists.
    """

    def __init__(self, config_dir: Optional[str] = None):
        appdata = os.environ.get("APPDATA")
        self.config_dir = (
            config_dir
            or os.environ.get("POLISH_AI_HOME")
            or (os.path.join(appdata, "PolishAI") if appdata else os.path.expanduser("~/.polish_ai"))
        )
        os.makedirs(self.config_dir, exist_ok=True)
        self.config_path = os.path.join(self.config_dir, "config.json")
        self.last_good_path = os.path.join(self.config_dir, "config.last-good.json")
        self.notice = ""  # Something the user should be told after loading
        self.config: Dict[str, Any] = self.load_config()

    def load_config(self) -> Dict[str, Any]:
        data = None
        if os.path.exists(self.config_path):
            try:
                data = self._read(self.config_path)
            except OSError as e:
                # Locked or unreadable, not damaged: never replace it with defaults.
                raise RuntimeError(f"Could not open the settings file: {e}") from e
            except ValueError:
                damaged = os.path.join(self.config_dir, f"config.damaged-{int(time.time())}.json")
                os.replace(self.config_path, damaged)
                self.notice = "Your settings file was damaged, so default settings are in use."
                try:
                    data = self._read(self.last_good_path)
                    self.notice = "Your settings file was damaged. The last good copy was restored."
                except (OSError, ValueError):
                    pass

        config = _copy(DEFAULT_CONFIG)
        if data is None:
            self.save_config(config)
            return config

        needs_migration = data.get("version", 1) < CONFIG_VERSION
        if needs_migration:
            backup = os.path.join(self.config_dir, f"config.v{data.get('version', 1)}-backup.json")
            if not os.path.exists(backup) and os.path.exists(self.config_path):
                shutil.copy2(self.config_path, backup)
            if data.get("version", 1) < 2:
                self._migrate_v1(data)
            if data.get("version", 1) < 3:
                self._migrate_v2(data)
            self._migrate_v3(data)

        self._deep_update(config, data)
        blob = config["api"].get("api_key_encrypted", "")
        if blob and not config["api"].get("api_key"):
            try:
                config["api"]["api_key"] = decrypt_secret(blob)
            except Exception:
                self.notice = "Your AI key could not be unlocked. Please paste it again in Settings."
        if needs_migration:
            self.save_config(config)
        return config

    @staticmethod
    def _read(path: str) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("settings file is not an object")
        return data

    @staticmethod
    def _migrate_v1(data: dict):
        # Version 1 overwrote the clipboard by default; version 2 always gives it back.
        data.setdefault("general", {})["restore_clipboard_after_paste"] = True
        prompt = data.get("prompt", {})
        name, text = prompt.get("current_preset", ""), prompt.get("system_prompt", "")
        if name and text and text.strip() != TONE_PRESETS.get(name, "").strip():
            prompt.setdefault("custom_prompts", {})[name] = text

    @staticmethod
    def _migrate_v2(data: dict):
        """Tone presets became actions. Wording you wrote moves to the matching action."""
        prompt = data.pop("prompt", {})
        wording = {}
        for tone, action_id in (("Professional & Executive", "professional"), ("Casual & Friendly", "friendly"),
                                ("Concise & Direct", "shorten"), ("Fix Grammar & Typos Only", "grammar")):
            text = prompt.get("custom_prompts", {}).get(tone, "")
            if text.strip():
                wording[action_id] = text
        # Whatever Polish did until now, it keeps doing
        active = prompt.get("system_prompt", "")
        if active.strip() and active.strip() != DEFAULT_SYSTEM_PROMPT.strip():
            wording["polish"] = active
        order = ("polish", "shorten", "translate", "grammar", "professional", "friendly")
        data.setdefault("actions", [{"id": i, **({"prompt": wording[i]} if i in wording else {})} for i in order])

    @staticmethod
    def _migrate_v3(data: dict):
        """Two model boxes became one, and the ignore list became one list of apps."""
        data["version"] = CONFIG_VERSION
        api = data.setdefault("api", {})
        picked, override = api.pop("model_picker", ""), api.pop("model_override", "")
        if override.strip() or picked.strip():
            api["model"] = override.strip() or picked.strip()
        ignored = data.setdefault("privacy", {}).pop("ignored_apps", [])
        apps = data.setdefault("apps", {})
        for name in ignored:
            if name.lower() not in SENSITIVE_APPS:
                apps[name.lower()] = "off"

    def _deep_update(self, target: dict, source: dict):
        for k, v in source.items():
            if isinstance(v, dict) and isinstance(target.get(k), dict):
                self._deep_update(target[k], v)
            else:
                target[k] = v

    def save_config(self, new_config: Optional[Dict[str, Any]] = None) -> bool:
        if new_config is not None:
            self.config = _copy(new_config)
        try:
            on_disk = _copy(self.config)
            key = on_disk["api"].pop("api_key", "")
            if key:
                on_disk["api"]["api_key_encrypted"] = encrypt_secret(key)
            self._write(self.config_path, on_disk)
            self._write(self.last_good_path, on_disk)
            return True
        except Exception as e:
            print(f"Error saving config: {e}")
            return False

    @staticmethod
    def _write(path: str, data: dict):
        """Writes a temporary file, then swaps it in, so a crash can't leave half a file."""
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def get_effective_model(self) -> str:
        return self.config.get("api", {}).get("model", "").strip() or DEFAULT_MODEL

    def has_connection(self) -> bool:
        """False until there is an AI key. An AI running on this PC needs none."""
        api = self.config.get("api", {})
        if api.get("base_url") == BUILT_IN:
            from polish_ai.local_ai import engine_path
            return os.path.isfile(engine_path(self.config_dir)) and os.path.isfile(api.get("local_model", ""))
        return bool(api.get("api_key", "").strip()) or is_local(api.get("base_url", ""))

    def is_off_in(self, app: str) -> bool:
        app = app.lower()
        if app in SENSITIVE_APPS and self.config.get("privacy", {}).get("skip_sensitive_apps", True):
            return True
        return self.config.get("apps", {}).get(app) == "off"

    @staticmethod
    def is_autostart_enabled() -> bool:
        import winreg
        try:
            key = winreg.HKEY_CURRENT_USER
            sub_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(key, sub_key, 0, winreg.KEY_READ) as reg_key:
                val, _ = winreg.QueryValueEx(reg_key, "PolishAI")
                return bool(val)
        except FileNotFoundError:
            return False
        except Exception:
            return False

    @staticmethod
    def set_autostart(enabled: bool) -> bool:
        import sys
        import winreg
        key = winreg.HKEY_CURRENT_USER
        sub_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "PolishAI"
        try:
            with winreg.OpenKey(key, sub_key, 0, winreg.KEY_SET_VALUE) as reg_key:
                if enabled:
                    script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
                    pyw_dir = os.path.dirname(sys.executable)
                    pyw_exe = os.path.join(pyw_dir, "pythonw.exe")
                    if not os.path.exists(pyw_exe):
                        pyw_exe = sys.executable
                    cmd = f'"{pyw_exe}" "{script_path}"'
                    if getattr(sys, "frozen", False):  # The installed version is one program
                        cmd = f'"{sys.executable}"'
                    winreg.SetValueEx(reg_key, app_name, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(reg_key, app_name)
                    except FileNotFoundError:
                        pass
            return True
        except Exception as e:
            print(f"Error setting autostart: {e}")
            return False

