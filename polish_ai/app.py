from dataclasses import dataclass
from typing import Optional, Set
from PyQt6.QtCore import QObject, QPoint, QTimer, pyqtSlot, QThread, pyqtSignal
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QCursor

from polish_ai.config import ConfigManager, DEFAULT_GENERATION_PROMPT
from polish_ai.api_client import APIClient
from polish_ai import winapi
from polish_ai.text_manager import Target, TextManager
from polish_ai.global_hotkey import HotkeyManager
from polish_ai.mouse_hook import MouseHookManager
from polish_ai.actions import all_actions, get_action, prompt_for
from polish_ai.ui.diff_card import DiffCard
from polish_ai.ui.popup import Popup
from polish_ai.ui.glassy_prompt_bar import GlassyPromptBar
from polish_ai.ui.settings_window import SettingsWindow
from polish_ai.ui.tray_icon import SystemTrayIcon

@dataclass
class Request:
    """One thing the user asked for. Kept so Retry can repeat it."""
    target: Target
    text: str
    prompt: str
    working: str
    done: str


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
        self.popup = Popup(all_actions())
        self.diff_card = DiffCard()
        self.glassy_prompt_bar = GlassyPromptBar()
        self.tray_icon = SystemTrayIcon()
        self.settings_window = SettingsWindow(self.config_manager, self.api_client)

        # State tracking
        self.is_polishing = False
        self._request_id = 0
        self._request: Optional[Request] = None
        self._prompt_target: Optional[Target] = None
        self._workers: Set[AIWorker] = set()

        self._setup_connections()
        self._init_services()

    def _setup_connections(self):
        # Settings
        self.settings_window.sig_settings_saved.connect(self._on_settings_saved)

        # Tray Icon
        self.tray_icon.sig_open_settings.connect(self.show_settings)
        self.tray_icon.sig_copy_original.connect(self._copy_last_original)
        self.tray_icon.sig_toggle_bubble.connect(self._on_toggle_bubble)
        self.tray_icon.sig_toggle_shortcuts.connect(self._on_toggle_shortcuts)
        self.tray_icon.sig_quit_app.connect(self.quit_app)

        # Global Hotkeys
        self.hotkey_manager.sig_polish_requested.connect(self.trigger_polish)
        self.hotkey_manager.sig_undo_requested.connect(self._undo_by_shortcut)

        # Mouse & Keyboard Hook
        self.mouse_hook.sig_selection_detected.connect(self._on_selection_detected)
        self.mouse_hook.sig_dismiss_bubble.connect(self._on_dismiss_bubble)
        self.mouse_hook.sig_escape_pressed.connect(self._on_escape_pressed)

        # Popup and changes card
        self.popup.sig_action.connect(self.run_action)
        self.popup.sig_cancel.connect(self._cancel)
        self.popup.sig_undo.connect(self.trigger_undo)
        self.popup.sig_retry.connect(self._retry)
        self.popup.sig_changes.connect(self._show_changes)
        self.popup.sig_settings.connect(self.show_settings)
        self.popup.sig_copy.connect(self.text_manager.copy)
        self.diff_card.sig_copy.connect(self.text_manager.copy)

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
        self.diff_card.hide()
        # QCursor is correct on scaled displays, unlike the raw mouse position
        self.popup.show_button(QCursor.pos(), cfg.get("bubble_auto_hide_seconds", 6))

    @pyqtSlot(int, int)
    def _on_dismiss_bubble(self, x: int, _y: int):
        """A click elsewhere, or typing (x is -1)."""
        if self.popup.state in ("button", "menu"):
            self.popup.dismiss()
        if x != -1:
            self.diff_card.hide()

    @pyqtSlot()
    def _on_escape_pressed(self):
        if self.is_polishing:
            self._cancel()
        elif self.diff_card.isVisible():
            self.diff_card.hide()
        else:
            self.popup.dismiss()

    def _cancel(self):
        self._request_id += 1  # The late answer no longer matches, so it is ignored
        self.is_polishing = False
        self.popup.show_message("Cancelled. Your text was not changed.", 2)

    # --- One path for every AI request ---

    @pyqtSlot()
    def trigger_polish(self):
        if not self.is_polishing:
            self.popup.dismiss()
            self.popup.move_anchor(QCursor.pos())
            self.run_action("polish")

    @pyqtSlot(str)
    def run_action(self, action_id: str):
        if self.is_polishing or self.glassy_prompt_bar.isVisible():
            return
        self.diff_card.hide()
        target = self.text_manager.current_target()
        if not target.hwnd or winapi.is_own_window(target.hwnd):
            return
        if self._is_ignored(target.app):
            self.popup.show_message(f"Polish AI is off in {target.app}.", 4)
            return

        api_cfg = self.config_manager.config.get("api", {})
        base_url = api_cfg.get("base_url", "")
        if not api_cfg.get("api_key", "").strip() and "localhost" not in base_url and "127.0.0.1" not in base_url:
            self.popup.show_message("Add your AI key to get started.", 10, button="settings")
            return

        target.text = self.text_manager.read_selection(target.hwnd) or ""
        if not target.text:
            self.popup.dismiss()
            self._prompt_target = target
            pos = QCursor.pos()
            self.glassy_prompt_bar.show_prompt_bar(target.hwnd, pos.x(), pos.y())
            return

        action = get_action(action_id)
        self._start(Request(target, target.text, prompt_for(action, self.config_manager.config),
                            action.working, action.done))

    @pyqtSlot(str, int)
    def _on_prompt_submitted(self, prompt_text: str, target_hwnd: int):
        self.glassy_prompt_bar.hide()
        TextManager.activate(target_hwnd)
        self._start(Request(self._prompt_target, prompt_text, DEFAULT_GENERATION_PROMPT, "Writing", "Written"))

    def _start(self, request: Request, retry: bool = False):
        self.is_polishing = True
        self._request_id += 1
        self._request = request
        self.popup.show_working(request.working)
        model = self.config_manager.get_effective_model()
        api_cfg = self.config_manager.config.get("api", {})
        temperature = float(api_cfg.get("temperature", 0.3))
        if retry:
            temperature = min(1.0, temperature + 0.4)  # Otherwise the answer is often identical
        max_tokens = int(api_cfg.get("max_tokens", 4096))
        worker = AIWorker(
            self._request_id,
            lambda: self.api_client.polish(request.text, model, request.prompt, temperature, max_tokens))
        worker.sig_done.connect(self._on_answer)
        worker.finished.connect(lambda: self._workers.discard(worker))
        self._workers.add(worker)  # Qt crashes if a running worker is thrown away
        worker.start()

    @pyqtSlot(int, bool, str)
    def _on_answer(self, request_id: int, success: bool, result: str):
        if request_id != self._request_id or not self.is_polishing:
            return
        self.is_polishing = False
        target = self._request.target

        if not success:
            key_problem = "API Key" in result
            self.popup.show_message(result, 12, "error", button="settings" if key_problem else "retry")
            return
        if target.text and result == target.text:
            self.popup.show_message("Nothing to change.", 3, "ok")
            return
        if not self.text_manager.still_in_place(target) or not self.text_manager.paste(target, result):
            self.popup.show_message("Ready. Your selection changed, so nothing was pasted.", 30,
                                    button="Copy result", copy_text=result)
            return

        self.mouse_hook.typed_since_paste = False
        self.tray_icon.action_copy.setEnabled(bool(target.text))
        # Slow apps need a moment to read the clipboard before it is given back
        restore = self.config_manager.config.get("general", {}).get("restore_clipboard_after_paste", True)
        QTimer.singleShot(900, lambda: self.text_manager.restore_clipboard(give_back=restore))

        ui = self.config_manager.config.get("ui", {})
        if ui.get("show_undo_toast", True):
            self.popup.show_done(self._request.done, ui.get("undo_toast_duration_seconds", 7),
                                 can_compare=bool(target.text))
        else:
            self.popup.dismiss()

    @pyqtSlot()
    def _show_changes(self):
        record = self.text_manager.last_record()
        if self.diff_card.isVisible():
            self.diff_card.hide()
        elif record:
            self.diff_card.show_changes(record.original, record.result, self.popup.geometry())

    # --- Undo and retry ---

    @pyqtSlot()
    def _undo_by_shortcut(self):
        if not self.popup.isVisible():
            self.popup.move_anchor(QCursor.pos())
        self.trigger_undo()

    @pyqtSlot()
    def trigger_undo(self):
        if not self.is_polishing and self._undo():
            self.popup.show_message("Original restored.", 3, "ok")

    def _undo(self) -> bool:
        """Undoes the last change, or explains why it did not."""
        self.diff_card.hide()
        record = self.text_manager.last_record()
        outcome = self.text_manager.undo_last(self.mouse_hook.typed_since_paste)
        if outcome == "undone":
            self.mouse_hook.typed_since_paste = True  # A second Ctrl+Z would undo something of yours
            return True
        if outcome == "empty":
            self.popup.show_message("Nothing to undo.", 2)
        else:
            self.popup.show_message("You typed or moved since, so undo could remove other work.", 15,
                                    button="Copy original" if record.original else "", copy_text=record.original)
        return False

    @pyqtSlot()
    def _retry(self):
        request = self._request
        if request is None or self.is_polishing:
            return
        if self.popup.state == "done":
            if not self._undo():
                return
            # Give the app a moment to put the original back
            QTimer.singleShot(150, lambda: self._restart(request, after_undo=True))
        else:
            self._restart(request)

    def _restart(self, request: Request, after_undo: bool = False):
        if self.is_polishing:
            return
        if winapi.foreground_window() == request.target.hwnd:
            request.target.title = winapi.window_title(request.target.hwnd)
            if after_undo and request.target.text:
                self.text_manager.reselect(request.target)
        self._start(request, retry=True)

    def _copy_last_original(self):
        record = self.text_manager.last_record()
        if record and record.original:
            self.text_manager.copy(record.original)

    def show_settings(self):
        if not self.is_polishing:
            self.popup.dismiss()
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
        if not enabled and self.popup.state in ("button", "menu"):
            self.popup.dismiss()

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
