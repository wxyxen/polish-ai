from typing import Optional, Set
from PyQt6.QtCore import QObject, QTimer, pyqtSlot, QThread, pyqtSignal
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QCursor

from polish_ai.config import ConfigManager, DEFAULT_GENERATION_PROMPT
from polish_ai.api_client import APIClient
from polish_ai import winapi
from polish_ai.text_manager import Target, TextManager
from polish_ai.global_hotkey import HotkeyManager
from polish_ai.mouse_hook import MouseHookManager
from polish_ai.ui.floating_bubble import FloatingBubble
from polish_ai.ui.undo_toast import UndoToast
from polish_ai.ui.glassy_prompt_bar import GlassyPromptBar
from polish_ai.ui.settings_window import SettingsWindow
from polish_ai.ui.tray_icon import SystemTrayIcon

GREEN, AMBER, RED, INDIGO = "#10B981", "#EAB308", "#F87171", "#818CF8"


class AIWorker(QThread):
    """Runs one AI request in the background."""
    sig_done = pyqtSignal(int, bool, str)  # request number, success, result or error

    def __init__(self, request_id: int, call):
        super().__init__()
        self.request_id = request_id
        self._call = call

    def run(self):
        try:
            success, result = self._call()
        except Exception as e:
            success, result = False, f"Unexpected error: {str(e)[:150]}"
        self.sig_done.emit(self.request_id, success, result)


class PolishAIApp(QObject):
    def __init__(self, q_app: QApplication):
        super().__init__()
        self.q_app = q_app

        # Managers & Clients
        self.config_manager = ConfigManager()
        cfg = self.config_manager.config
        
        self.api_client = APIClient(
            base_url=cfg.get("api", {}).get("base_url", "https://openrouter.ai/api/v1"),
            api_key=cfg.get("api", {}).get("api_key", "")
        )
        self.text_manager = TextManager()
        self.hotkey_manager = HotkeyManager()
        self.mouse_hook = MouseHookManager()

        # UI Components
        self.floating_bubble = FloatingBubble()
        self.undo_toast = UndoToast()
        self.glassy_prompt_bar = GlassyPromptBar()
        self.tray_icon = SystemTrayIcon()
        self.settings_window = SettingsWindow(self.config_manager, self.api_client)

        # State tracking
        self.is_polishing = False
        self._last_cursor_pos = (500, 500)
        self._request_id = 0
        self._request_target: Optional[Target] = None
        self._prompt_target: Optional[Target] = None
        self._workers: Set[AIWorker] = set()

        self._setup_connections()
        self._init_services()

    def _setup_connections(self):
        # Settings
        self.settings_window.sig_settings_saved.connect(self._on_settings_saved)

        # Tray Icon
        self.tray_icon.sig_open_settings.connect(self.show_settings)
        self.tray_icon.sig_trigger_polish.connect(self.trigger_polish)
        self.tray_icon.sig_trigger_undo.connect(self.trigger_undo)
        self.tray_icon.sig_toggle_bubble.connect(self._on_toggle_bubble)
        self.tray_icon.sig_toggle_shortcuts.connect(self._on_toggle_shortcuts)
        self.tray_icon.sig_quit_app.connect(self.quit_app)

        # Global Hotkeys
        self.hotkey_manager.sig_polish_requested.connect(self.trigger_polish)
        self.hotkey_manager.sig_undo_requested.connect(self.trigger_undo)

        # Mouse & Keyboard Hook
        self.mouse_hook.sig_selection_detected.connect(self._on_selection_detected)
        self.mouse_hook.sig_dismiss_bubble.connect(self._on_dismiss_bubble)
        self.mouse_hook.sig_escape_pressed.connect(self._on_escape_pressed)

        # Floating Bubble click
        self.floating_bubble.sig_polish_clicked.connect(self.trigger_polish)

        # Undo Toast click
        self.undo_toast.sig_undo_clicked.connect(self.trigger_undo)
        self.undo_toast.sig_copy_clicked.connect(self.text_manager.copy)

        # Glassy Prompt Bar events
        self.glassy_prompt_bar.sig_prompt_submitted.connect(self._on_prompt_submitted)

    def _init_services(self):
        cfg = self.config_manager.config
        sc = cfg.get("shortcuts", {})
        polish_key = sc.get("polish", "ctrl+alt+p")
        undo_key = sc.get("undo", "ctrl+alt+z")

        self._register_shortcuts()
        self.tray_icon.update_shortcut_labels(polish_key, undo_key)

        # Start mouse hook
        self.mouse_hook.start()
        show_bubble = cfg.get("ui", {}).get("show_floating_bubble", True)
        self.mouse_hook.set_enabled(show_bubble)
        self.tray_icon.action_bubble.setChecked(show_bubble)

        # Show Tray Icon
        self.tray_icon.show()
        if self.config_manager.notice:
            self._warn(self.config_manager.notice)

    def _warn(self, text: str):
        self.tray_icon.showMessage("Polish AI", text, SystemTrayIcon.MessageIcon.Warning, 8000)

    def _register_shortcuts(self):
        sc = self.config_manager.config.get("shortcuts", {})
        problems = self.hotkey_manager.register_shortcuts(
            sc.get("polish", "ctrl+alt+p"), sc.get("undo", "ctrl+alt+z"))
        if problems:
            text = " ".join(problems) + " Choose another in Settings."
            QTimer.singleShot(0, lambda: self._warn(text))

    # --- Highlight button ---

    def _is_ignored(self, app: str) -> bool:
        ignored = self.config_manager.config.get("privacy", {}).get("ignored_apps", [])
        return app.lower() in (name.lower() for name in ignored)

    @pyqtSlot(int, int)
    def _on_selection_detected(self, _x: int, _y: int):
        cfg = self.config_manager.config.get("ui", {})
        if self.is_polishing or self.glassy_prompt_bar.isVisible() or not cfg.get("show_floating_bubble", True):
            return
        hwnd = winapi.foreground_window()
        if winapi.is_own_window(hwnd) or self._is_ignored(winapi.app_name(hwnd)):
            return
        self._remember_cursor()
        self.floating_bubble.show_at(*self._last_cursor_pos, auto_hide_seconds=cfg.get("bubble_auto_hide_seconds", 6))

    def _remember_cursor(self):
        pos = QCursor.pos()  # Correct on scaled displays, unlike the raw mouse position
        self._last_cursor_pos = (pos.x(), pos.y())

    @pyqtSlot(int, int)
    def _on_dismiss_bubble(self, _x: int, _y: int):
        if not self.is_polishing:
            self.floating_bubble.hide_bubble()

    @pyqtSlot()
    def _on_escape_pressed(self):
        if self.is_polishing:
            self._request_id += 1  # The late answer no longer matches, so it is ignored
            self.is_polishing = False
            self.floating_bubble.hide_bubble()
            self._message("Cancelled. Your text was not changed.", duration=2)
            return
        self.floating_bubble.hide_bubble()
        self.undo_toast.hide_toast()
        self.glassy_prompt_bar.hide()

    def _message(self, text: str, color: str = "#F4F4F5", duration: int = 7, **buttons):
        self.undo_toast.show_message(*self._last_cursor_pos, text, color, duration_seconds=duration, **buttons)

    # --- One path for every AI request ---

    @pyqtSlot()
    def trigger_polish(self):
        if self.is_polishing or self.glassy_prompt_bar.isVisible():
            return
        self._remember_cursor()
        target = self.text_manager.current_target()
        if not target.hwnd or winapi.is_own_window(target.hwnd):
            return
        if self._is_ignored(target.app):
            self._message(f"Polish AI is off in {target.app}.", duration=4)
            return

        api_cfg = self.config_manager.config.get("api", {})
        base_url = api_cfg.get("base_url", "")
        if not api_cfg.get("api_key", "").strip() and "localhost" not in base_url and "127.0.0.1" not in base_url:
            self.show_settings()
            return

        target.text = self.text_manager.read_selection(target.hwnd) or ""
        if not target.text:
            self.floating_bubble.hide_bubble()
            self._prompt_target = target
            self.glassy_prompt_bar.show_prompt_bar(target.hwnd, *self._last_cursor_pos)
            return

        if not self.floating_bubble.isVisible():
            self.floating_bubble.show_at(*self._last_cursor_pos)
        self.undo_toast.hide_toast()
        self.floating_bubble.set_loading(True, "Polishing...")
        prompt = self.config_manager.config.get("prompt", {}).get("system_prompt", "")
        self._start_request(target, target.text, prompt)

    @pyqtSlot(str, int)
    def _on_prompt_submitted(self, prompt_text: str, target_hwnd: int):
        self.glassy_prompt_bar.hide()
        TextManager.activate(target_hwnd)
        self._message("Writing...", INDIGO, duration=90)
        self._start_request(self._prompt_target, prompt_text, DEFAULT_GENERATION_PROMPT)

    def _start_request(self, target: Target, text: str, prompt: str):
        self.is_polishing = True
        self._request_id += 1
        self._request_target = target
        model = self.config_manager.get_effective_model()
        api_cfg = self.config_manager.config.get("api", {})
        temperature = float(api_cfg.get("temperature", 0.3))
        max_tokens = int(api_cfg.get("max_tokens", 4096))
        worker = AIWorker(
            self._request_id,
            lambda: self.api_client.polish(text, model, prompt, temperature, max_tokens))
        worker.sig_done.connect(self._on_answer)
        worker.finished.connect(lambda: self._workers.discard(worker))
        self._workers.add(worker)  # Qt crashes if a running worker is thrown away
        worker.start()

    @pyqtSlot(int, bool, str)
    def _on_answer(self, request_id: int, success: bool, result: str):
        if request_id != self._request_id or not self.is_polishing:
            return
        self.is_polishing = False
        self.floating_bubble.hide_bubble()
        target = self._request_target

        if not success:
            self._message(result, RED, duration=10)
            return
        if target.text and result == target.text:
            self._message("Already looks good. Nothing to change.", GREEN, duration=3)
            return
        if not self.text_manager.still_in_place(target) or not self.text_manager.paste(target, result):
            self._message("Ready, but you moved away, so nothing was pasted.", AMBER, duration=30,
                          copy_label="Copy result", copy_text=result)
            return

        self.mouse_hook.typed_since_paste = False
        # Slow apps need a moment to read the clipboard before it is given back
        restore = self.config_manager.config.get("general", {}).get("restore_clipboard_after_paste", True)
        QTimer.singleShot(900, lambda: self.text_manager.restore_clipboard(give_back=restore))

        cfg = self.config_manager.config
        if cfg.get("ui", {}).get("show_undo_toast", True):
            undo_key = cfg.get("shortcuts", {}).get("undo", "ctrl+alt+z").upper()
            self._message(
                "Polished" if target.text else "Written", GREEN,
                duration=cfg.get("ui", {}).get("undo_toast_duration_seconds", 7),
                undo_label=f"Undo ({undo_key})",
                copy_label="Copy original" if target.text else "", copy_text=target.text)
        else:
            self.undo_toast.hide_toast()

    @pyqtSlot()
    def trigger_undo(self):
        self._remember_cursor()
        record = self.text_manager.last_record()
        outcome = self.text_manager.undo_last(self.mouse_hook.typed_since_paste)
        if outcome == "undone":
            self.mouse_hook.typed_since_paste = True  # A second Ctrl+Z would undo something of yours
            self._message("Original restored", AMBER, duration=3)
        elif outcome == "moved":
            text = "You typed or moved since, so undo could remove other work."
            if record.original:
                self._message(text, AMBER, 15, copy_label="Copy original", copy_text=record.original)
            else:
                self._message(text, AMBER, 6)
        else:
            self._message("Nothing to undo.", duration=2)

    def show_settings(self):
        self.floating_bubble.hide_bubble()
        self.glassy_prompt_bar.hide()
        self.settings_window.load_values_from_config()
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def _on_settings_saved(self, new_config: dict):
        # Update config and API client with new values
        self.config_manager.config = new_config
        api_cfg = new_config.get("api", {})
        self.api_client.update(
            base_url=api_cfg.get("base_url", "https://openrouter.ai/api/v1"),
            api_key=api_cfg.get("api_key", "")
        )

        sc = new_config.get("shortcuts", {})
        polish_key = sc.get("polish", "ctrl+alt+p")
        undo_key = sc.get("undo", "ctrl+alt+z")

        self._register_shortcuts()
        self.tray_icon.update_shortcut_labels(polish_key, undo_key)

        show_bubble = new_config.get("ui", {}).get("show_floating_bubble", True)
        self.mouse_hook.set_enabled(show_bubble)
        self.tray_icon.action_bubble.setChecked(show_bubble)

        self.tray_icon.showMessage(
            "Polish AI",
            "Settings saved and applied!",
            SystemTrayIcon.MessageIcon.Information,
            2000
        )

    def _on_toggle_bubble(self, enabled: bool):
        cfg = self.config_manager.config
        cfg.setdefault("ui", {})["show_floating_bubble"] = enabled
        self.config_manager.save_config(cfg)
        self.mouse_hook.set_enabled(enabled)
        if not enabled:
            self.floating_bubble.hide_bubble()

    def _on_toggle_shortcuts(self, enabled: bool):
        if enabled:
            self._register_shortcuts()
        else:
            self.hotkey_manager.unregister_all()

    def quit_app(self):
        self.hotkey_manager.unregister_all()
        self.mouse_hook.stop()
        self.tray_icon.hide()
        self.q_app.quit()
