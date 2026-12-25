from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from polish_ai.global_hotkey import pretty
from polish_ai.ui.icons import app_icon, icon
from polish_ai.ui.theme import menu_qss, theme


class SystemTrayIcon(QSystemTrayIcon):
    """The icon by the clock. Polish and Undo are not in this menu: opening it takes
    the focus away from your text, so they could not work reliably from here."""
    sig_open = pyqtSignal(str)  # Page name, or empty for the last one
    sig_copy_original = pyqtSignal()
    sig_toggle_bubble = pyqtSignal(bool)
    sig_pause = pyqtSignal(bool)
    sig_quit_app = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(app_icon(), parent)
        self._paused_until = ""
        self._keys = ""
        self.menu = QMenu()
        self.action_history = QAction("History", self, triggered=lambda: self.sig_open.emit("history"))
        self.action_actions = QAction("Actions", self, triggered=lambda: self.sig_open.emit("actions"))
        self.action_settings = QAction("Settings", self, triggered=lambda: self.sig_open.emit("settings"))
        self.action_copy = QAction("Copy last original text", self, triggered=lambda: self.sig_copy_original.emit())
        self.action_copy.setEnabled(False)
        self.action_bubble = QAction("Show pen on highlighted text", self, checkable=True, checked=True)
        self.action_bubble.triggered.connect(self.sig_toggle_bubble)
        self.action_pause = QAction("", self, triggered=lambda: self.sig_pause.emit(not self._paused_until))
        self.action_quit = QAction("Quit", self, triggered=lambda: self.sig_quit_app.emit())

        self.menu.addActions([self.action_history, self.action_actions, self.action_settings])
        self.menu.addSeparator()
        self.menu.addActions([self.action_copy, self.action_bubble, self.action_pause])
        self.menu.addSeparator()
        self.menu.addAction(self.action_quit)
        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)
        theme.changed.connect(self._refresh)
        self._refresh()

    def set_paused(self, until: str):
        """until is a time such as '14:30', or empty when running."""
        self._paused_until = until
        self._refresh()

    def set_shortcuts(self, command: str, undo: str):
        self._keys = "".join(f"\n{name}: {pretty(keys)}" for name, keys in (("Command bar", command), ("Undo", undo)) if keys)
        self._refresh()

    def _refresh(self):
        muted, paused = theme.colors.muted, bool(self._paused_until)
        self.menu.setStyleSheet(menu_qss())
        for action, name in ((self.action_history, "history"), (self.action_actions, "bolt"),
                             (self.action_settings, "settings"), (self.action_copy, "copy"),
                             (self.action_pause, "play" if paused else "pause"), (self.action_quit, "power")):
            action.setIcon(icon(name, muted))
        self.action_pause.setText(f"Resume (paused until {self._paused_until})" if paused else "Pause for 1 hour")
        self.setIcon(app_icon(paused))
        self.setToolTip(f"Polish AI\nPaused until {self._paused_until}" if paused else "Polish AI" + self._keys)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.sig_open.emit("")
