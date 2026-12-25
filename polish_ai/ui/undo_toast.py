import win32gui
import win32con
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPoint
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QGraphicsDropShadowEffect
)
from PyQt6.QtGui import QCursor, QFont, QGuiApplication

class UndoToast(QWidget):
    sig_undo_clicked = pyqtSignal()
    sig_copy_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._copy_text = ""
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.hide_toast)

        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        # Container card widget for border & background
        self.card = QWidget(self)
        self.card.setStyleSheet("""
            QWidget {
                background-color: #18181B;
                border: 1px solid #3F3F46;
                border-radius: 8px;
            }
        """)
        card_layout = QHBoxLayout(self.card)
        card_layout.setContentsMargins(10, 6, 10, 6)
        card_layout.setSpacing(10)

        # Checkmark & text
        self.lbl_status = QLabel("✓ Polished", self.card)
        self.lbl_status.setStyleSheet("color: #10B981; font-weight: 600; font-size: 13px; border: none; background: transparent;")
        card_layout.addWidget(self.lbl_status)

        # Undo Button
        self.btn_undo = QPushButton("⎌ Undo", self.card)
        self.btn_undo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_undo.setStyleSheet("""
            QPushButton {
                background-color: #27272A;
                color: #FFFFFF;
                border: 1px solid #52525B;
                border-radius: 5px;
                padding: 4px 10px;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #6366F1;
                border-color: #818CF8;
            }
        """)
        self.btn_undo.clicked.connect(self._on_undo_click)
        card_layout.addWidget(self.btn_undo)

        # Copy Original Button
        self.btn_copy = QPushButton("📋 Copy Original", self.card)
        self.btn_copy.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A1A1AA;
                border: 1px solid #3F3F46;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QPushButton:hover {
                color: #FFFFFF;
                background-color: #27272A;
                border-color: #52525B;
            }
        """)
        self.btn_copy.clicked.connect(self._on_copy_click)
        card_layout.addWidget(self.btn_copy)

        # Close button
        self.btn_close = QPushButton("✕", self.card)
        self.btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #71717A;
                border: none;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #FFFFFF;
                background-color: #27272A;
                border-radius: 11px;
            }
        """)
        self.btn_close.clicked.connect(self.hide_toast)
        card_layout.addWidget(self.btn_close)

        layout.addWidget(self.card)

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(
                hwnd,
                win32con.GWL_EXSTYLE,
                ex_style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW
            )
        except Exception as e:
            print(f"[UndoToast] win32 style error: {e}")

    def show_message(self, cursor_x: int, cursor_y: int, text: str, color: str = "#F4F4F5",
                     undo_label: str = "", copy_label: str = "", copy_text: str = "", duration_seconds: int = 7):
        """Shows a message near the cursor, with only the buttons that make sense for it."""
        self.lbl_status.setText(text)
        self.lbl_status.setStyleSheet(
            f"color: {color}; font-weight: 600; font-size: 13px; border: none; background: transparent;")
        long_text = self.lbl_status.fontMetrics().horizontalAdvance(text) > 360
        self.lbl_status.setWordWrap(long_text)
        self.lbl_status.setMinimumWidth(360 if long_text else 0)
        self.btn_undo.setVisible(bool(undo_label))
        self.btn_undo.setText(undo_label)
        self.btn_copy.setVisible(bool(copy_label))
        self.btn_copy.setText(copy_label)
        self._copy_text = copy_text
        self.layout().activate()
        self.adjustSize()

        # Place toast near the cursor or bottom-right
        target_x = cursor_x - (self.width() // 2)
        target_y = cursor_y - self.height() - 25

        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if not screen:
            screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            # If off top edge, position below
            if target_y < geo.top() + 10:
                target_y = cursor_y + 35
            # Keep within horizontal bounds
            if target_x + self.width() > geo.right() - 10:
                target_x = geo.right() - self.width() - 10
            if target_x < geo.left() + 10:
                target_x = geo.left() + 10

        self.move(target_x, target_y)
        self.show()
        self._auto_hide_timer.start(duration_seconds * 1000)

    def _on_undo_click(self):
        self.sig_undo_clicked.emit()

    def _on_copy_click(self):
        self.sig_copy_clicked.emit(self._copy_text)
        self.btn_copy.setText("Copied")
        self._auto_hide_timer.start(1500)

    def hide_toast(self):
        self._auto_hide_timer.stop()
        self.hide()
