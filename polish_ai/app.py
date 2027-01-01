import time
from dataclasses import dataclass
from typing import List, Optional, Set
from PyQt6.QtCore import QObject, QPoint, QRect, QTimer, pyqtSlot
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QCursor, QGuiApplication

from polish_ai.config import BUILT_IN, ConfigManager, DEFAULT_GENERATION_PROMPT
from polish_ai.api_client import APIClient
from polish_ai.local_ai import LocalAI
from polish_ai import winapi
from polish_ai.text_manager import Target, TextManager
from polish_ai.global_hotkey import HotkeyManager
from polish_ai.mouse_hook import MouseHookManager
from polish_ai.actions import load_actions, prompt_for, prompt_for_command, usable_actions
from polish_ai.text_field import SKIP_APPS, TextFieldChecker
from polish_ai.worker import AIWorker
from polish_ai.ui.diff_card import DiffCard
from polish_ai.ui.popup import Popup, text_around
from polish_ai.ui.command_bar import CommandBar
from polish_ai.history import History
from polish_ai.ui.main_window import MainWindow
from polish_ai.ui.pages.history_page import app_label
from polish_ai.ui.tray_icon import SystemTrayIcon

@dataclass
class Request:
    """One thing the user asked for. Kept so Retry can repeat it."""
    target: Target
    text: str
    prompt: str
    working: str
    done: str
    kind: str   # action, command or write; how it is listed in History
    label: str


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
        self.local_ai = self.api_client.local = LocalAI(self.config_manager.config_dir)
        self._idle_timer = QTimer(self, interval=5000)
        self._idle_timer.timeout.connect(self._rest_local_ai)
        self._idle_timer.start()
        self.text_manager = TextManager()
        self.hotkey_manager = HotkeyManager()
        self.mouse_hook = MouseHookManager()
        self.text_field = TextFieldChecker()

        # UI Components
        self.popup = Popup(usable_actions(cfg))
        self.diff_card = DiffCard()
        self.command_bar = CommandBar()
        self.tray_icon = SystemTrayIcon()
        self.history = History(self.config_manager.config_dir)
        self.window = MainWindow(self.config_manager, self.api_client, self.history)
        self.command_bar.set_recent(self.history.recent_commands())

        # State tracking
        self.is_polishing = False
        self._request_id = 0
        self._recording = False
        self._pause_timer = QTimer(self, singleShot=True, interval=3600 * 1000)
        self._pause_timer.timeout.connect(lambda: self.set_paused(False))
        self._request: Optional[Request] = None
        self._text_area: Optional[QRect] = None  # Around the text last highlighted with the mouse
        self._text_window = 0
        self._bar_target: Optional[Target] = None
        self._check_id = 0
        self._waiting_pen: Optional[tuple] = None  # Shown once we know the text can be edited
        self._check_timer = QTimer(self, singleShot=True, interval=600)
        self._check_timer.timeout.connect(self._show_pen)  # No answer: better a pen too many than none
        self._workers: Set[AIWorker] = set()

        self._setup_connections()
        self._init_services()

    def _setup_connections(self):
        # Main window
        self.window.sig_changed.connect(self.apply_settings)
        self.window.sig_recording.connect(self._on_recording)
        self.window.sig_copy.connect(self.text_manager.copy)
        self.window.sig_history_cleared.connect(
            lambda: self.command_bar.set_recent(self.history.recent_commands()))

        # Tray Icon
        self.tray_icon.sig_open.connect(self.open_window)
        self.tray_icon.sig_copy_original.connect(self._copy_last_original)
        self.tray_icon.sig_toggle_bubble.connect(self._on_toggle_bubble)
        self.tray_icon.sig_pause.connect(self.set_paused)
        self.tray_icon.sig_quit_app.connect(self.quit_app)

        # Global Hotkeys
        self.hotkey_manager.sig_pressed.connect(self._on_hotkey)

        # Mouse & Keyboard Hook
        self.mouse_hook.sig_selection_detected.connect(self._on_selection_detected)
        self.text_field.sig_answer.connect(self._on_text_field_answer)
        self.mouse_hook.sig_dismiss_bubble.connect(self._on_dismiss_bubble)
        self.mouse_hook.sig_escape_pressed.connect(self._on_escape_pressed)

        # Popup and changes card
        self.popup.sig_action.connect(self.run_action)
        self.popup.sig_command.connect(self.open_command_bar)
        self.popup.sig_cancel.connect(self._cancel)
        self.popup.sig_undo.connect(self.trigger_undo)
        self.popup.sig_retry.connect(self._retry)
        self.popup.sig_changes.connect(self._show_changes)
        self.popup.sig_settings.connect(lambda: self.open_window("settings"))
        self.popup.sig_copy.connect(self.text_manager.copy)
        self.diff_card.sig_copy.connect(self.text_manager.copy)

        # Command bar
        self.command_bar.sig_action.connect(self._on_bar_action)
        self.command_bar.sig_command.connect(self._on_bar_command)
        self.command_bar.sig_cancelled.connect(lambda: TextManager.activate(self._bar_target.hwnd))

    def _init_services(self):
        problems = self.apply_settings()
        self.mouse_hook.start()
        self.tray_icon.show()
        notices = [n for n in (self.config_manager.notice, self.history.notice) if n]
        if problems:
            notices += problems + ["Choose another in Settings."]
        if notices:
            QTimer.singleShot(0, lambda: self._warn(" ".join(notices)))

    def _warn(self, text: str):
        self.tray_icon.showMessage("Polish AI", text, SystemTrayIcon.MessageIcon.Warning, 8000)

    def apply_settings(self) -> List[str]:
        """Puts the current settings to work. Returns shortcuts that failed, in plain English."""
        cfg = self.config_manager.config
        self.api_client.update(cfg["api"]["base_url"], cfg["api"]["api_key"])
        self.api_client.local_model = cfg["api"]["local_model"]
        if not self._uses_local_ai:
            self.local_ai.stop_if_idle(0)
        self.tray_icon.set_shortcuts(cfg["shortcuts"]["polish"], cfg["shortcuts"]["undo"])
        self.tray_icon.action_bubble.setChecked(cfg["ui"]["show_floating_bubble"])
        self.mouse_hook.set_enabled(cfg["ui"]["show_floating_bubble"] and not self.is_paused)
        problems = self._register_shortcuts()
        self.window.show_problems(problems)
        if self._recording:  # Still choosing keys, so they must not fire yet
            self.hotkey_manager.unregister_all()
        return problems

    # --- AI on this PC ---

    @property
    def _uses_local_ai(self) -> bool:
        return self.config_manager.config["api"]["base_url"] == BUILT_IN

    def _prepare_local_ai(self):
        """Loads the model while you are still choosing, so the wait is shorter."""
        api = self.config_manager.config["api"]
        if self._uses_local_ai and api["local_early_start"] and self.config_manager.has_connection():
            self.local_ai.prepare(api["local_model"])

    def _rest_local_ai(self):
        keep = self.config_manager.config["api"]["local_keep_seconds"]
        if keep >= 0:
            self.local_ai.stop_if_idle(keep)

    def _register_shortcuts(self) -> List[str]:
        if self.is_paused:
            self.hotkey_manager.unregister_all()
            return []
        cfg = self.config_manager.config
        return self.hotkey_manager.register(
            [("command", cfg["shortcuts"]["polish"]), ("undo", cfg["shortcuts"]["undo"])]
            + [(f"action:{a.id}", a.shortcut) for a in load_actions(cfg) if a.prompt.strip()])

    def _on_recording(self, recording: bool):
        self._recording = recording
        if recording:
            self.hotkey_manager.unregister_all()
        else:
            self._register_shortcuts()

    @property
    def is_paused(self) -> bool:
        return self._pause_timer.isActive()

    def set_paused(self, paused: bool):
        """Pausing turns off the shortcuts and the pen for an hour."""
        if paused:
            self._pause_timer.start()
            self._forget_pen()
            self.popup.dismiss()
            self.command_bar.hide()
            self.local_ai.stop_if_idle(0)
        else:
            self._pause_timer.stop()
        self.tray_icon.set_paused(time.strftime("%H:%M", time.localtime(time.time() + 3600)) if paused else "")
        self.apply_settings()

    @pyqtSlot(str)
    def _on_hotkey(self, name: str):
        if name == "undo":
            self._undo_by_shortcut()
        elif name == "command" and self.command_bar.isVisible():
            self.command_bar.press_again()
        elif not self.is_polishing and not self.command_bar.isVisible():
            self._forget_pen()
            self.popup.dismiss()
            self._anchor_popup()
            if name == "command":
                self.open_command_bar()
            else:
                self.run_action(name.partition(":")[2])

    # --- Highlight button ---

    def _selected_area(self) -> QRect:
        """Where the selected text is. If it wasn't selected with the mouse, near the mouse is the best guess."""
        if self._text_area and self._text_window == winapi.foreground_window():
            return self._text_area
        return text_around(QCursor.pos())

    def _anchor_popup(self):
        area, mouse = self._selected_area(), QCursor.pos()
        self.popup.move_anchor(mouse if area.contains(mouse) else area.center(), area)

    @pyqtSlot(int, int)
    def _on_selection_detected(self, dx: int, dy: int):
        cfg = self.config_manager.config.get("ui", {})
        if self.is_polishing or self.command_bar.isVisible() or not cfg.get("show_floating_bubble", True):
            return
        hwnd = winapi.foreground_window()
        mouse = QCursor.pos()  # Correct on scaled displays, unlike the raw mouse position
        scale = (QGuiApplication.screenAt(mouse) or QGuiApplication.primaryScreen()).devicePixelRatio()
        self._text_area = text_around(mouse, mouse + QPoint(round(dx / scale), round(dy / scale)))
        self._text_window = hwnd
        app = winapi.app_name(hwnd)
        if winapi.is_own_window(hwnd) or self.config_manager.is_off_in(app):
            return
        self.diff_card.hide()
        self._waiting_pen = (mouse, self._text_area, app)
        if app in SKIP_APPS:
            self._show_pen()
        else:
            self._check_id += 1
            self._check_timer.start()
            self.text_field.ask(self._check_id)

    @pyqtSlot(int, object)
    def _on_text_field_answer(self, check_id: int, editable: Optional[bool]):
        if check_id != self._check_id:
            return
        if editable is False:
            self._forget_pen()
        else:
            self._show_pen()

    def _forget_pen(self):
        self._waiting_pen = None
        self._check_timer.stop()

    def _show_pen(self):
        waiting = self._waiting_pen
        self._forget_pen()
        if waiting is None or self.is_polishing or self.command_bar.isVisible():
            return
        mouse, area, app = waiting
        self.popup.set_actions(usable_actions(self.config_manager.config, app))
        self.popup.show_button(mouse, self.config_manager.config["ui"].get("bubble_auto_hide_seconds", 6), area)
        self._prepare_local_ai()

    @pyqtSlot(int, int)
    def _on_dismiss_bubble(self, x: int, _y: int):
        """A click elsewhere, or typing (x is -1)."""
        self._forget_pen()
        if self.popup.state in ("button", "menu"):
            self.popup.dismiss()
        if x != -1:
            self._text_area = None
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
        if self._uses_local_ai:
            self.local_ai.stop()  # Otherwise it would keep writing an answer nobody wants
        self.popup.show_message("Cancelled. Your text was not changed.", 2)

    # --- One path for every AI request ---

    def _capture(self) -> Optional[Target]:
        """The window in front and its selected text. None if a request can't start here."""
        if self.is_polishing or self.command_bar.isVisible():
            return None
        self.diff_card.hide()
        target = self.text_manager.current_target()
        if not target.hwnd or winapi.is_own_window(target.hwnd):
            return None
        if self.config_manager.is_off_in(target.app):
            self.popup.show_message(f"Polish AI is off in {app_label(target.app)}.", 4)
            return None

        if not self.config_manager.has_connection():
            self.popup.show_message("Finish setting up your AI to get started.", 10, button="settings")
            return None
        target.text = self.text_manager.read_selection(target.hwnd) or ""
        return target

    @pyqtSlot(str)
    def run_action(self, action_id: str):
        """Straight to the result, without the command bar."""
        target = self._capture()
        if target is None:
            return
        if not target.text:
            self.popup.show_message("Select some text first.", 3)
            return
        self._run_on(target, action_id)

    def _run_on(self, target: Target, action_id: str):
        cfg = self.config_manager.config
        action = next((a for a in load_actions(cfg) if a.id == action_id), None)
        if action is not None:
            self._start(Request(target, target.text, prompt_for(action, cfg), action.working, action.done, "action", action.name))

    # --- Command bar ---

    @pyqtSlot()
    def open_command_bar(self):
        target = self._capture()
        if target is None:
            return
        self.popup.dismiss()
        self._bar_target = target
        self.command_bar.open(QCursor.pos(), self._selected_area(), usable_actions(self.config_manager.config, target.app), target.text)
        self._prepare_local_ai()

    def _on_bar_action(self, action_id: str):
        TextManager.activate(self._bar_target.hwnd)
        self._run_on(self._bar_target, action_id)

    def _on_bar_command(self, text: str):
        target = self._bar_target
        TextManager.activate(target.hwnd)
        if target.text:
            self._start(Request(target, target.text, prompt_for_command(text), "Working", "Done", "command", text))
        else:
            self._start(Request(target, text, DEFAULT_GENERATION_PROMPT, "Writing", "Written", "write", text))

    def _start(self, request: Request, retry: bool = False):
        self.is_polishing = True
        self._request_id += 1
        self._request = request
        self.popup.show_working("Starting the AI" if self._uses_local_ai and not self.local_ai.ready else request.working)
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
            key_problem = "API Key" in result or "Settings" in result
            self.popup.show_message(result, 12, "error", button="settings" if key_problem else "retry")
            return
        if target.text and result == target.text:
            self.popup.show_message("Nothing to change.", 3, "ok")
            return
        if self.config_manager.config["privacy"]["save_history"]:
            # Before pasting, so a result that can't be pasted isn't lost
            self.history.add(target.app, self._request.kind, self._request.label, target.text, result)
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
            self.diff_card.show_changes(record.original, record.result, self.popup.card(), self.popup.above_text)

    # --- Undo and retry ---

    @pyqtSlot()
    def _undo_by_shortcut(self):
        if not self.popup.isVisible():
            self._anchor_popup()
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

    # --- Window and tray ---

    def open_window(self, page: str = ""):
        if not self.is_polishing:
            self.popup.dismiss()
        self.command_bar.hide()
        self.window.open(page)

    def _on_toggle_bubble(self, enabled: bool):
        self.config_manager.config["ui"]["show_floating_bubble"] = enabled
        self.config_manager.save_config()
        self.apply_settings()
        if self.window.isVisible():
            self.window.settings_page.load()
        if not enabled and self.popup.state in ("button", "menu"):
            self.popup.dismiss()

    def quit_app(self):
        self.window.flush()
        self.hotkey_manager.unregister_all()
        self.mouse_hook.stop()
        self.tray_icon.hide()
        self.history.close()
        self.local_ai.cancel_download()  # What is there is kept, to continue later
        self.local_ai.stop()
        self.q_app.quit()
