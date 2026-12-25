from PyQt6.QtWidgets import QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QLinearGradient, QAction
from PyQt6.QtCore import Qt, QRectF, pyqtSignal

def create_app_icon(size: int = 64) -> QIcon:
    """Generates a high-resolution, anti-aliased icon."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Violet/Indigo rounded rectangle badge
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor("#6366F1"))
    gradient.setColorAt(1.0, QColor("#8B5CF6"))

    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), 16, 16)

    # Sparkling star emblem
    painter.setPen(QColor("#FFFFFF"))
    font = QFont("Segoe UI Emoji", int(size * 0.45))
    painter.setFont(font)
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, "✨")
    painter.end()

    return QIcon(pixmap)

class SystemTrayIcon(QSystemTrayIcon):
    sig_open_settings = pyqtSignal()
    sig_trigger_polish = pyqtSignal()
    sig_trigger_undo = pyqtSignal()
    sig_toggle_bubble = pyqtSignal(bool)
    sig_toggle_shortcuts = pyqtSignal(bool)
    sig_quit_app = pyqtSignal()

    def __init__(self, parent=None):
        icon = create_app_icon(64)
        super().__init__(icon, parent)
        self.setToolTip("Polish AI - Instant Text Polisher")

        self.menu = QMenu()
        self.menu.setStyleSheet("""
            QMenu {
                background-color: #1E1E22;
                color: #F4F4F5;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 6px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 13px;
            }
            QMenu::item {
                padding: 6px 24px 6px 12px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #6366F1;
                color: #FFFFFF;
            }
            QMenu::separator {
                height: 1px;
                background-color: #2E2E33;
                margin: 4px 0;
            }
        """)

        # Action: Polish
        self.action_polish = QAction("✨ Polish Selection", self)
        self.action_polish.triggered.connect(self.sig_trigger_polish.emit)
        self.menu.addAction(self.action_polish)

        # Action: Undo
        self.action_undo = QAction("⎌ Undo Last Polish", self)
        self.action_undo.triggered.connect(self.sig_trigger_undo.emit)
        self.menu.addAction(self.action_undo)

        self.menu.addSeparator()

        # Action: Toggle Bubble
        self.action_bubble = QAction("Floating Selection Bubble", self)
        self.action_bubble.setCheckable(True)
        self.action_bubble.setChecked(True)
        self.action_bubble.toggled.connect(self.sig_toggle_bubble.emit)
        self.menu.addAction(self.action_bubble)

        # Action: Toggle Shortcuts
        self.action_shortcuts = QAction("Global Shortcuts", self)
        self.action_shortcuts.setCheckable(True)
        self.action_shortcuts.setChecked(True)
        self.action_shortcuts.toggled.connect(self.sig_toggle_shortcuts.emit)
        self.menu.addAction(self.action_shortcuts)

        self.menu.addSeparator()

        # Action: Settings
        self.action_settings = QAction("⚙ Settings...", self)
        self.action_settings.triggered.connect(self.sig_open_settings.emit)
        self.menu.addAction(self.action_settings)

        self.menu.addSeparator()

        # Action: Quit
        self.action_quit = QAction("✕ Quit", self)
        self.action_quit.triggered.connect(self.sig_quit_app.emit)
        self.menu.addAction(self.action_quit)

        self.setContextMenu(self.menu)
        self.activated.connect(self._on_tray_activated)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Single click on tray opens settings
            self.sig_open_settings.emit()

    def update_shortcut_labels(self, polish_key: str, undo_key: str):
        self.action_polish.setText(f"✨ Polish Selection ({polish_key.upper()})")
        self.action_undo.setText(f"⎌ Undo Last Polish ({undo_key.upper()})")

