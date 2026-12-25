import os
import json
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

DEFAULT_CONFIG: Dict[str, Any] = {
    "api": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model_picker": "openai/gpt-4o-mini",
        "model_override": "",
        "temperature": 0.3,
        "max_tokens": 4096
    },
    "shortcuts": {
        "polish": "ctrl+alt+p",
        "undo": "ctrl+alt+z"
    },
    "ui": {
        "show_floating_bubble": True,
        "bubble_auto_hide_seconds": 6,
        "show_undo_toast": True,
        "undo_toast_duration_seconds": 7,
        "sound_feedback": False
    },
    "prompt": {
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "current_preset": "Clean & Natural (Default)"
    },
    "general": {
        "start_with_windows": False,
        "restore_clipboard_after_paste": False
    }
}

class ConfigManager:
    def __init__(self):
        # Store config in standard %APPDATA%/PolishAI/config.json
        appdata = os.environ.get("APPDATA")
        if appdata:
            self.config_dir = os.path.join(appdata, "PolishAI")
        else:
            self.config_dir = os.path.expanduser("~/.polish_ai")
            
        os.makedirs(self.config_dir, exist_ok=True)
        self.config_path = os.path.join(self.config_dir, "config.json")
        self.config: Dict[str, Any] = self.load_config()

    def load_config(self) -> Dict[str, Any]:
        if not os.path.exists(self.config_path):
            config = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save_config(config)
            return config

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Deep merge defaults in case new fields were added
            config = json.loads(json.dumps(DEFAULT_CONFIG))
            self._deep_update(config, data)
            return config
        except Exception as e:
            print(f"Error loading config: {e}. Falling back to defaults.")
            return json.loads(json.dumps(DEFAULT_CONFIG))

    def _deep_update(self, target: dict, source: dict):
        for k, v in source.items():
            if isinstance(v, dict) and k in target and isinstance(target[k], dict):
                self._deep_update(target[k], v)
            else:
                target[k] = v

    def save_config(self, new_config: Optional[Dict[str, Any]] = None):
        if new_config is not None:
            self.config = json.loads(json.dumps(new_config))
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:
            print(f"Error saving config: {e}")

    def get_effective_model(self) -> str:
        api_cfg = self.config.get("api", {})
        override = api_cfg.get("model_override", "").strip()
        if override:
            return override
        picker = api_cfg.get("model_picker", "").strip()
        return picker or "openai/gpt-4o-mini"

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

