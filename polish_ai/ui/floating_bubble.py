import win32gui
import win32con
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPoint, QRectF
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QGraphicsDropShadowEffect, QApplication
from PyQt6.QtGui import QPainter, QColor, QFont, QLinearGradient, QCursor, QGuiApplication

class FloatingBubble(QWidget):
    sig_polish_clicked = pyqtSignal()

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
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.is_hovered = False
        self.is_loading = False
        self.status_text = "✨ Polish"
        self.status_icon = "✨"
        self._spinner_angle = 0

        # Auto-hide timer
        self.auto_hide_timer = QTimer(self)
        self.auto_hide_timer.setSingleShot(True)
        self.auto_hide_timer.timeout.connect(self.hide_bubble)

        # Spinner animation timer
        self.spinner_timer = QTimer(self)
        self.spinner_timer.setInterval(40)
        self.spinner_timer.timeout.connect(self._rotate_spinner)

        self.setFixedSize(100, 36)

    def showEvent(self, event):
        super().showEvent(event)
        # Apply Windows API WS_EX_NOACTIVATE to prevent stealing focus from active window
        try:
            hwnd = int(self.winId())
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(
                hwnd,
                win32con.GWL_EXSTYLE,
                ex_style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW
            )
        except Exception as e:
            print(f"[FloatingBubble] win32 style error: {e}")

    def show_at(self, cursor_x: int, cursor_y: int, auto_hide_seconds: int = 5):
        self.is_loading = False
        self.status_text = "✨ Polish"
        self.status_icon = "✨"
        self.spinner_timer.stop()
        self.setFixedSize(94, 36)

        # Place bubble ~25px above and 8px to right of cursor
        target_x = cursor_x + 8
        target_y = cursor_y - 42

        # Screen boundary guard
        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if not screen:
            screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            if target_x + self.width() > geo.right():
                target_x = cursor_x - self.width() - 8
            if target_y < geo.top():
                target_y = cursor_y + 24  # Show below cursor if near top

        self.move(target_x, target_y)
        self.show()

        if auto_hide_seconds > 0:
            self.auto_hide_timer.start(auto_hide_seconds * 1000)

    def set_loading(self, loading: bool, message: str = "Polishing..."):
        self.is_loading = loading
        if loading:
            self.auto_hide_timer.stop()
            self.status_text = message
            self.setFixedSize(124, 36)
            self._spinner_angle = 0
            self.spinner_timer.start()
        else:
            self.spinner_timer.stop()
        self.update()

    def set_success(self, message: str = "✓ Polished!"):
        self.is_loading = False
        self.spinner_timer.stop()
        self.status_text = message
        self.setFixedSize(104, 36)
        self.update()
        QTimer.singleShot(900, self.hide_bubble)

    def set_error(self, message: str = "Error"):
        self.is_loading = False
        self.spinner_timer.stop()
        self.status_text = f"⚠️ {message}"
        self.setFixedSize(110, 36)
        self.update()
        QTimer.singleShot(2200, self.hide_bubble)

    def hide_bubble(self):
        self.auto_hide_timer.stop()
        self.spinner_timer.stop()
        self.hide()

    def enterEvent(self, event):
        self.is_hovered = True
        self.auto_hide_timer.stop()  # Don't auto-hide while user is hovering
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        if not self.is_loading and self.isVisible():
            self.auto_hide_timer.start(3500)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.is_loading:
            self.sig_polish_clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)

    def _rotate_spinner(self):
        self._spinner_angle = (self._spinner_angle + 30) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(2, 2, w - 4, h - 4)

        # Background Gradient
        bg_gradient = QLinearGradient(0, 0, w, h)
        if self.is_loading:
            bg_gradient.setColorAt(0.0, QColor("#312E81"))  # Indigo-900
            bg_gradient.setColorAt(1.0, QColor("#1E1B4B"))
            border_color = QColor("#818CF8")
        elif self.is_hovered:
            bg_gradient.setColorAt(0.0, QColor("#4F46E5"))  # Indigo-600
            bg_gradient.setColorAt(1.0, QColor("#7C3AED"))  # Violet-600
            border_color = QColor("#C7D2FE")
        else:
            bg_gradient.setColorAt(0.0, QColor("#18181B"))  # Deep Zinc
            bg_gradient.setColorAt(1.0, QColor("#27272A"))
            border_color = QColor("#6366F1")  # Vibrant indigo border

        painter.setBrush(bg_gradient)
        painter.setPen(border_color)
        painter.drawRoundedRect(rect, 16.0, 16.0)

        # Text & Icon Rendering
        font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))

        if self.is_loading:
            # Draw rotating sparkle
            painter.save()
            center_x = 20.0
            center_y = h / 2.0
            painter.translate(center_x, center_y)
            painter.rotate(self._spinner_angle)
            icon_font = QFont("Segoe UI Emoji", 11)
            painter.setFont(icon_font)
            painter.drawText(QRectF(-10, -10, 20, 20), Qt.AlignmentFlag.AlignCenter, "✨")
            painter.restore()

            text_rect = QRectF(32, 0, w - 36, h)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.status_text)
        else:
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.status_text)
        
        painter.end()

