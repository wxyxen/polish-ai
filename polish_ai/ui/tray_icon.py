from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from polish_ai.ui.icons import app_icon, icon
from polish_ai.ui.theme import menu_qss, theme


class SystemTrayIcon(QSystemTrayIcon):
    """The icon by the clock. Polish and Undo are not in this menu: opening it takes
    the focus away from your text, so they could not work reliably from here."""
    sig_open_settings = pyqtSignal()
    sig_copy_original = pyqtSignal()
    sig_toggle_bubble = pyqtSignal(bool)
    sig_toggle_shortcuts = pyqtSignal(bool)
    sig_quit_app = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(app_icon(), parent)
        self.menu = QMenu()
        self.action_settings = QAction("Settings", self, triggered=lambda: self.sig_open_settings.emit())
        self.action_copy = QAction("Copy last original text", self, triggered=lambda: self.sig_copy_original.emit())
        self.action_copy.setEnabled(False)
        self.action_bubble = QAction("Show button on highlighted text", self, checkable=True, checked=True)
        self.action_bubble.toggled.connect(self.sig_toggle_bubble.emit)
        self.action_shortcuts = QAction("Keyboard shortcuts", self, checkable=True, checked=True)
        self.action_shortcuts.toggled.connect(self.sig_toggle_shortcuts.emit)
        self.action_quit = QAction("Quit", self, triggered=lambda: self.sig_quit_app.emit())

        self.menu.addActions([self.action_settings, self.action_copy])
        self.menu.addSeparator()
        self.menu.addActions([self.action_bubble, self.action_shortcuts])
        self.menu.addSeparator()
        self.menu.addAction(self.action_quit)
        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)
        theme.changed.connect(self._restyle)
        self._restyle()

    def _restyle(self):
        muted = theme.colors.muted
        self.menu.setStyleSheet(menu_qss())
        self.action_settings.setIcon(icon("settings", muted))
        self.action_copy.setIcon(icon("copy", muted))
        self.action_quit.setIcon(icon("power", muted))

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.sig_open_settings.emit()

    def update_shortcut_labels(self, polish_key: str, undo_key: str):
        self.setToolTip(f"Polish AI\nPolish: {polish_key.upper()}\nUndo: {undo_key.upper()}")
