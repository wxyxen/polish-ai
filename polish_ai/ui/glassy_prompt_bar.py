import win32gui
import win32con
from typing import Optional
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRectF, QTimer
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLineEdit, QLabel, QPushButton,
    QGraphicsDropShadowEffect, QApplication
)
from PyQt6.QtGui import (
    QPainter, QColor, QFont, QLinearGradient, QCursor, QGuiApplication,
    QKeyEvent
)

class GlassyPromptBar(QWidget):
    sig_prompt_submitted = pyqtSignal(str, int)  # prompt_text, target_hwnd
    sig_cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(580, 56)

        self._target_hwnd: int = 0
        self._is_generating: bool = False
        self._spinner_angle: int = 0

        self.spinner_timer = QTimer(self)
        self.spinner_timer.setInterval(40)
        self.spinner_timer.timeout.connect(self._rotate_spinner)

        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        # Sparkle icon
        self.lbl_icon = QLabel("✨", self)
        self.lbl_icon.setStyleSheet("font-size: 18px; border: none; background: transparent;")
        layout.addWidget(self.lbl_icon)

        # Glassy input field
        self.txt_prompt = QLineEdit(self)
        self.txt_prompt.setPlaceholderText("What should AI write for you?...")
        self.txt_prompt.setFont(QFont("Segoe UI Variable Display", 13))
        self.txt_prompt.setStyleSheet("""
            QLineEdit {
                background: transparent;
                border: none;
                color: #FFFFFF;
                padding: 0;
                font-size: 14px;
                selection-background-color: #6366F1;
            }
        """)
        self.txt_prompt.returnPressed.connect(self._on_submit)
        layout.addWidget(self.txt_prompt)

        # Enter hint / Generate button
        self.btn_submit = QPushButton("Write ↵", self)
        self.btn_submit.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_submit.setFixedSize(78, 32)
        self.btn_submit.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366F1, stop:1 #8B5CF6);
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4F46E5, stop:1 #7C3AED);
            }
            QPushButton:pressed {
                background: #4338CA;
            }
        """)
        self.btn_submit.clicked.connect(self._on_submit)
        layout.addWidget(self.btn_submit)

        # Esc hint
        self.lbl_esc = QLabel("Esc", self)
        self.lbl_esc.setStyleSheet("""
            color: #71717A;
            background-color: #27272A;
            border: 1px solid #3F3F46;
            border-radius: 4px;
            padding: 3px 6px;
            font-size: 10px;
            font-weight: 600;
        """)
        layout.addWidget(self.lbl_esc)

    def show_prompt_bar(self, target_hwnd: int, cursor_x: int, cursor_y: int):
        self._target_hwnd = target_hwnd
        self._is_generating = False
        self.spinner_timer.stop()
        
        self.txt_prompt.setEnabled(True)
        self.txt_prompt.clear()
        self.txt_prompt.setPlaceholderText("What should AI write for you?...")
        self.btn_submit.setText("Write ↵")
        self.btn_submit.setEnabled(True)
        self.lbl_icon.setText("✨")

        # Position bar: centered horizontally relative to active screen, top third of display
        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if not screen:
            screen = QGuiApplication.primaryScreen()

        if screen:
            geo = screen.availableGeometry()
            target_x = geo.x() + (geo.width() - self.width()) // 2
            # Center on screen, slightly above middle (Spotlight/Raycast style)
            target_y = geo.y() + int(geo.height() * 0.28)
        else:
            target_x = max(10, cursor_x - self.width() // 2)
            target_y = max(10, cursor_y - 80)

        self.move(target_x, target_y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.txt_prompt.setFocus()

    def set_loading(self, generating: bool):
        self._is_generating = generating
        if generating:
            self.txt_prompt.setEnabled(False)
            self.btn_submit.setEnabled(False)
            self.btn_submit.setText("⏳ ...")
            self.spinner_timer.start()
        else:
            self.spinner_timer.stop()
            self.txt_prompt.setEnabled(True)
            self.btn_submit.setEnabled(True)
            self.btn_submit.setText("Write ↵")
        self.update()

    def _rotate_spinner(self):
        self._spinner_angle = (self._spinner_angle + 30) % 360
        self.update()

    def _on_submit(self):
        if self._is_generating:
            return
        prompt_text = self.txt_prompt.text().strip()
        if not prompt_text:
            return
        self.set_loading(True)
        self.sig_prompt_submitted.emit(prompt_text, self._target_hwnd)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.sig_cancelled.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(2, 2, w - 4, h - 4)

        # Glassmorphic gradient background
        bg_gradient = QLinearGradient(0, 0, 0, h)
        bg_gradient.setColorAt(0.0, QColor(28, 28, 34, 245))  # Deep acrylic dark
        bg_gradient.setColorAt(1.0, QColor(20, 20, 24, 250))

        painter.setBrush(bg_gradient)

        # Border: Subtle glowing Indigo/Violet border
        if self._is_generating:
            border_color = QColor("#818CF8")
        else:
            border_color = QColor("#6366F1")

        painter.setPen(border_color)
        painter.drawRoundedRect(rect, 14.0, 14.0)

        # Top highlight border shine
        shine_pen = QColor(255, 255, 255, 25)
        painter.setPen(shine_pen)
        painter.drawLine(16, 3, int(w - 16), 3)

        painter.end()

