import sys
import time
from typing import Optional
from PyQt6.QtCore import QObject, QTimer, QPoint, pyqtSlot, QThread, pyqtSignal
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QCursor

from polish_ai.config import ConfigManager, DEFAULT_GENERATION_PROMPT
from polish_ai.api_client import APIClient
from polish_ai.text_manager import TextManager
from polish_ai.global_hotkey import HotkeyManager
from polish_ai.mouse_hook import MouseHookManager
from polish_ai.ui.floating_bubble import FloatingBubble
from polish_ai.ui.undo_toast import UndoToast
from polish_ai.ui.glassy_prompt_bar import GlassyPromptBar
from polish_ai.ui.settings_window import SettingsWindow
from polish_ai.ui.tray_icon import SystemTrayIcon

class PolishWorker(QThread):
    sig_success = pyqtSignal(str, str, str)  # (original, polished, backup_clip)
    sig_failure = pyqtSignal(str)

    def __init__(
        self,
        api_client: APIClient,
        model: str,
        prompt: str,
        temp: float,
        selected_text: str,
        backup_clip: str
    ):
        super().__init__()
        self.api_client = api_client
        self.model = model
        self.prompt = prompt
        self.temp = temp
        self.selected_text = selected_text
        self.backup_clip = backup_clip

    def run(self):
        success, result = self.api_client.polish(
            text=self.selected_text,
            model=self.model,
            system_prompt=self.prompt,
            temperature=self.temp
        )

        if not success:
            self.sig_failure.emit(result)
        else:
            self.sig_success.emit(self.selected_text, result, self.backup_clip)


class GenerateWorker(QThread):
    sig_success = pyqtSignal(str, int)  # (generated_text, target_hwnd)
    sig_failure = pyqtSignal(str)

    def __init__(
        self,
        api_client: APIClient,
        model: str,
        prompt: str,
        user_instruction: str,
        temp: float,
        target_hwnd: int
    ):
        super().__init__()
        self.api_client = api_client
        self.model = model
        self.prompt = prompt
        self.user_instruction = user_instruction
        self.temp = temp
        self.target_hwnd = target_hwnd

    def run(self):
        success, result = self.api_client.polish(
            text=self.user_instruction,
            model=self.model,
            system_prompt=self.prompt,
            temperature=self.temp
        )

        if not success:
            self.sig_failure.emit(result)
        else:
            self.sig_success.emit(result, self.target_hwnd)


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
        self._polish_worker: Optional[PolishWorker] = None
        self._generate_worker: Optional[GenerateWorker] = None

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
        self.mouse_hook.is_over_app_widget = self._is_point_in_active_widgets
        self.mouse_hook.sig_selection_detected.connect(self._on_selection_detected)
        self.mouse_hook.sig_dismiss_bubble.connect(self._on_dismiss_bubble)
        self.mouse_hook.sig_escape_pressed.connect(self._on_escape_pressed)

        # Floating Bubble click
        self.floating_bubble.sig_polish_clicked.connect(self.trigger_polish)

        # Undo Toast click
        self.undo_toast.sig_undo_clicked.connect(self.trigger_undo)
        self.undo_toast.sig_copy_original_clicked.connect(self._on_copy_original)

        # Glassy Prompt Bar events
        self.glassy_prompt_bar.sig_prompt_submitted.connect(self._on_prompt_submitted)
        self.glassy_prompt_bar.sig_cancelled.connect(self._on_prompt_cancelled)

    def _init_services(self):
        cfg = self.config_manager.config
        sc = cfg.get("shortcuts", {})
        polish_key = sc.get("polish", "ctrl+alt+p")
        undo_key = sc.get("undo", "ctrl+alt+z")

        # Register shortcuts
        self.hotkey_manager.register_shortcuts(polish_key, undo_key)
        self.tray_icon.update_shortcut_labels(polish_key, undo_key)

        # Start mouse hook
        self.mouse_hook.start()
        show_bubble = cfg.get("ui", {}).get("show_floating_bubble", True)
        self.mouse_hook.set_enabled(show_bubble)
        self.tray_icon.action_bubble.setChecked(show_bubble)

        # Show Tray Icon
        self.tray_icon.show()

    def _is_point_in_active_widgets(self, x: int, y: int) -> bool:
        """Returns True if (x, y) falls inside our visible floating windows."""
        pt = QPoint(x, y)
        if self.floating_bubble.isVisible() and self.floating_bubble.geometry().contains(pt):
            return True
        if self.undo_toast.isVisible() and self.undo_toast.geometry().contains(pt):
            return True
        if self.glassy_prompt_bar.isVisible() and self.glassy_prompt_bar.geometry().contains(pt):
            return True
        return False

    @pyqtSlot(int, int)
    def _on_selection_detected(self, x: int, y: int):
        if self.is_polishing or self.glassy_prompt_bar.isVisible():
            return

        cfg = self.config_manager.config
        if not cfg.get("ui", {}).get("show_floating_bubble", True):
            return

        self._last_cursor_pos = (x, y)
        auto_hide_sec = cfg.get("ui", {}).get("bubble_auto_hide_seconds", 6)
        self.floating_bubble.show_at(x, y, auto_hide_seconds=auto_hide_sec)

    @pyqtSlot(int, int)
    def _on_dismiss_bubble(self, x: int, y: int):
        if self.is_polishing:
            return
        if self.floating_bubble.isVisible():
            if x != -1 and y != -1 and self.floating_bubble.geometry().contains(QPoint(x, y)):
                return
            self.floating_bubble.hide_bubble()

    @pyqtSlot()
    def _on_escape_pressed(self):
        if not self.is_polishing:
            self.floating_bubble.hide_bubble()
            self.undo_toast.hide_toast()
            if self.glassy_prompt_bar.isVisible():
                self.glassy_prompt_bar.hide()

    @pyqtSlot()
    def trigger_polish(self):
        if self.is_polishing or self.glassy_prompt_bar.isVisible():
            return

        pos = QCursor.pos()
        self._last_cursor_pos = (pos.x(), pos.y())

        # Check API key before proceeding
        cfg = self.config_manager.config
        api_key = cfg.get("api", {}).get("api_key", "").strip()
        base_url = cfg.get("api", {}).get("base_url", "").strip()

        if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
            self.floating_bubble.show_at(self._last_cursor_pos[0], self._last_cursor_pos[1])
            self.floating_bubble.set_error("Set API Key!")
            self.show_settings()
            return

        # Record active window HWND before attempting capture
        target_hwnd = self.text_manager.get_foreground_window()
        if not target_hwnd or target_hwnd <= 0:
            import win32gui
            target_hwnd = int(win32gui.GetForegroundWindow() or 0)

        # Step 1: Attempt to capture selected text
        selected_text, backup_clip = self.text_manager.capture_selected_text()

        # NEW FEATURE: If NO text is selected, display the Glassy Prompt Bar!
        if not selected_text or not selected_text.strip():
            self.floating_bubble.hide_bubble()
            self.glassy_prompt_bar.show_prompt_bar(target_hwnd, pos.x(), pos.y())
            return

        # Text IS selected -> Proceed with instant in-place polishing
        if not self.floating_bubble.isVisible():
            self.floating_bubble.show_at(self._last_cursor_pos[0], self._last_cursor_pos[1])
        self.floating_bubble.set_loading(True, "Polishing...")

        self.is_polishing = True

        model = self.config_manager.get_effective_model()
        system_prompt = cfg.get("prompt", {}).get("system_prompt", "")
        temperature = float(cfg.get("api", {}).get("temperature", 0.3))

        # Launch QThread worker
        self._polish_worker = PolishWorker(
            api_client=self.api_client,
            model=model,
            prompt=system_prompt,
            temp=temperature,
            selected_text=selected_text,
            backup_clip=backup_clip
        )
        self._polish_worker.sig_success.connect(self._on_polish_success)
        self._polish_worker.sig_failure.connect(self._on_polish_failure)
        self._polish_worker.start()

    def _on_polish_success(self, original_text: str, polished_text: str, backup_clip: str):
        self.is_polishing = False
        cfg = self.config_manager.config

        # Record undo
        self.text_manager.record_polish(original_text, polished_text)

        # Replace text
        restore_clip = backup_clip if cfg.get("general", {}).get("restore_clipboard_after_paste", False) else None
        self.text_manager.replace_selection_with_text(polished_text, restore_clip)

        # Hide bubble
        self.floating_bubble.set_success("✓ Done!")

        # Show Undo Toast
        if cfg.get("ui", {}).get("show_undo_toast", True):
            undo_key = cfg.get("shortcuts", {}).get("undo", "ctrl+alt+z")
            toast_duration = cfg.get("ui", {}).get("undo_toast_duration_seconds", 7)
            self.undo_toast.show_toast(
                self._last_cursor_pos[0],
                self._last_cursor_pos[1],
                undo_shortcut=undo_key,
                duration_seconds=toast_duration
            )

    def _on_polish_failure(self, error_message: str):
        self.is_polishing = False
        self.floating_bubble.set_error(error_message[:24])

    @pyqtSlot(str, int)
    def _on_prompt_submitted(self, prompt_text: str, target_hwnd: int):
        """User submitted an instruction via the Glassy Prompt Bar."""
        # 1. Hide the prompt bar immediately so target application regains focus
        self.glassy_prompt_bar.hide()

        # 2. Restore focus to the target window
        self.text_manager.activate_target_window(target_hwnd)

        # 3. Show subtle progress feedback near cursor
        self.undo_toast.show_toast(
            self._last_cursor_pos[0],
            self._last_cursor_pos[1],
            undo_shortcut="",
            duration_seconds=30
        )
        self.undo_toast.lbl_status.setText("✨ Generating text...")
        self.undo_toast.lbl_status.setStyleSheet("color: #818CF8; font-weight: 600; font-size: 13px; border: none; background: transparent;")
        self.undo_toast.btn_undo.setEnabled(False)
        self.undo_toast.btn_copy.setEnabled(False)

        cfg = self.config_manager.config
        model = self.config_manager.get_effective_model()
        temp = float(cfg.get("api", {}).get("temperature", 0.4))

        self._generate_worker = GenerateWorker(
            api_client=self.api_client,
            model=model,
            prompt=DEFAULT_GENERATION_PROMPT,
            user_instruction=prompt_text,
            temp=temp,
            target_hwnd=target_hwnd
        )
        self._generate_worker.sig_success.connect(self._on_generation_success)
        self._generate_worker.sig_failure.connect(self._on_generation_failure)
        self._generate_worker.start()

    def _on_generation_success(self, generated_text: str, target_hwnd: int):
        cfg = self.config_manager.config

        # 1. Put generated text into clipboard immediately
        self.text_manager.set_clipboard_text(generated_text)

        # 2. Record in undo stack
        self.text_manager.record_polish("", generated_text)

        # 3. Ensure target application is active
        self.text_manager.activate_target_window(target_hwnd)

        # 4. Paste generated text into target app after 120ms to allow caret to be ready
        QTimer.singleShot(120, lambda: self._do_paste_generated(generated_text))

    def _do_paste_generated(self, generated_text: str):
        # Send Ctrl+V into active text field
        self.text_manager.simulate_paste()

        # Update Undo Toast
        cfg = self.config_manager.config
        if cfg.get("ui", {}).get("show_undo_toast", True):
            undo_key = cfg.get("shortcuts", {}).get("undo", "ctrl+alt+z")
            toast_duration = cfg.get("ui", {}).get("undo_toast_duration_seconds", 7)
            self.undo_toast.show_toast(
                self._last_cursor_pos[0],
                self._last_cursor_pos[1],
                undo_shortcut=undo_key,
                duration_seconds=toast_duration
            )
            self.undo_toast.lbl_status.setText("✓ Generated")
            self.undo_toast.lbl_status.setStyleSheet("color: #10B981; font-weight: 600; font-size: 13px; border: none; background: transparent;")
            self.undo_toast.btn_undo.setEnabled(True)
            self.undo_toast.btn_copy.setEnabled(True)
        else:
            self.undo_toast.hide_toast()

    def _on_generation_failure(self, error_message: str):
        self.undo_toast.show_toast(
            self._last_cursor_pos[0],
            self._last_cursor_pos[1],
            undo_shortcut="",
            duration_seconds=4
        )
        self.undo_toast.lbl_status.setText(f"⚠️ {error_message[:30]}")
        self.undo_toast.lbl_status.setStyleSheet("color: #EF4444; font-weight: 600; font-size: 13px; border: none; background: transparent;")
        self.undo_toast.btn_undo.setEnabled(False)
        self.undo_toast.btn_copy.setEnabled(False)

    @pyqtSlot()
    def _on_prompt_cancelled(self):
        pass

    @pyqtSlot()
    def trigger_undo(self):
        restored = self.text_manager.undo_last(restore_method="ctrl_z")
        if restored:
            self.tray_icon.showMessage(
                "Polish AI",
                "Restored previous text.",
                SystemTrayIcon.MessageIcon.Information,
                2000
            )
            # In-app toast feedback
            if self.config_manager.config.get("ui", {}).get("show_undo_toast", True):
                self.undo_toast.show_toast(
                    self._last_cursor_pos[0],
                    self._last_cursor_pos[1],
                    undo_shortcut="",
                    duration_seconds=3
                )
                self.undo_toast.lbl_status.setText("✓ Restored Original")
                self.undo_toast.lbl_status.setStyleSheet("color: #EAB308; font-weight: 600; font-size: 13px; border: none; background: transparent;")
                self.undo_toast.btn_undo.setEnabled(False)

    def _on_copy_original(self):
        last_rec = self.text_manager.get_last_record()
        if last_rec:
            self.text_manager.set_clipboard_text(last_rec["original"])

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

        self.hotkey_manager.register_shortcuts(polish_key, undo_key)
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
            cfg = self.config_manager.config
            sc = cfg.get("shortcuts", {})
            self.hotkey_manager.register_shortcuts(
                sc.get("polish", "ctrl+alt+p"),
                sc.get("undo", "ctrl+alt+z")
            )
        else:
            self.hotkey_manager.unregister_all()

    def quit_app(self):
        self.hotkey_manager.unregister_all()
        self.mouse_hook.stop()
        self.tray_icon.hide()
        self.q_app.quit()
