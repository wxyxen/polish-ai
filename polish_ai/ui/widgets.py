"""Shared pieces for everything that floats above other apps."""
import win32con
import win32gui
from PyQt6.QtCore import QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget

from polish_ai.ui.icons import paint_icon
from polish_ai.ui.theme import FADE_MS, FONT_BODY, RADIUS, animations_enabled, font, theme

SHADOW = 12  # Room around the card for its shadow


class FloatingCard(QWidget):
    """A rounded card that stays on top. Unless it takes focus, clicking it leaves
    the selection in the other app untouched."""

    def __init__(self, takes_focus: bool = False):
        super().__init__(None)
        self._takes_focus = takes_focus
        self.radius = float(RADIUS)
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                 | Qt.WindowType.NoDropShadowWindowHint)
        if not takes_focus:
            flags |= Qt.WindowType.WindowDoesNotAcceptFocus
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFont(font())
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        theme.changed.connect(self.update)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._takes_focus:
            hwnd = int(self.winId())
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style | win32con.WS_EX_NOACTIVATE)

    def fade_in(self):
        if self.isVisible():
            return
        if animations_enabled():
            self.setWindowOpacity(0.0)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
        else:
            self.setWindowOpacity(1.0)
        self.show()

    def paintEvent(self, _):
        c = theme.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        p.setPen(Qt.PenStyle.NoPen)
        for spread in range(SHADOW - 2, 0, -1):
            p.setBrush(QColor(0, 0, 0, 3))
            p.drawRoundedRect(card.adjusted(-spread, -spread + 2, spread, spread + 2),
                              self.radius + spread, self.radius + spread)
        p.setBrush(QColor(c.surface))
        p.setPen(QPen(QColor(c.border), 1))
        p.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)


def screen_area(point: QPoint):
    screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
    return screen.availableGeometry()


class FlatButton(QAbstractButton):
    """Icon, text or both, on a transparent background."""
    HEIGHT, ICON, PAD, GAP = 32, 18, 7, 7

    def __init__(self, icon: str = "", text: str = "", accent: bool = False, name: str = ""):
        super().__init__()
        self.icon_name, self.accent = icon, accent
        self.setText(text)
        self.setAccessibleName(name or text)
        self.setFont(font(FONT_BODY))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:
        width = 2 * self.PAD + (self.ICON if self.icon_name else 0)
        if self.text():
            width += self.fontMetrics().horizontalAdvance(self.text()) + 2 + (self.GAP if self.icon_name else 2)
        return QSize(width, self.HEIGHT)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        c = theme.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isDown() or self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.pressed if self.isDown() else c.hover))
            p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        x = float(self.PAD)
        if self.icon_name:
            top = (self.height() - self.ICON) / 2
            paint_icon(p, QRectF(x, top, self.ICON, self.ICON), self.icon_name, c.accent if self.accent else c.muted)
            x += self.ICON + self.GAP
        if self.text():
            p.setPen(QColor(c.text))
            p.drawText(QRectF(x, 0, self.width() - x, self.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class Glyph(QWidget):
    """A small icon that isn't a button."""

    def __init__(self, name: str, color: str = "accent"):
        super().__init__()
        self._name, self._color = name, color
        self.setFixedSize(26, 32)

    def paintEvent(self, _):
        paint_icon(QPainter(self), QRectF(6, 7, 18, 18), self._name, getattr(theme.colors, self._color))


class Spinner(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(28, 32)
        self._angle = 0
        self._timer = QTimer(self, interval=30, timeout=self._turn)
        self._timer.start()

    def _turn(self):
        self._angle = (self._angle - 12) % 360
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring = QRectF(7, 9, 14, 14)
        p.setPen(QPen(QColor(theme.colors.border), 2))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor(theme.colors.accent), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(ring, self._angle * 16, 100 * 16)


class Divider(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(9, 32)

    def paintEvent(self, _):
        QPainter(self).fillRect(4, 8, 1, 16, QColor(theme.colors.border))
