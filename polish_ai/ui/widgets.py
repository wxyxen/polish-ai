"""Shared pieces for everything that floats above other apps."""
import win32con
import win32gui
from typing import Optional

from PyQt6.QtCore import QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QApplication, QWidget

from polish_ai.ui.icons import paint_icon
from polish_ai.ui.theme import FADE_MS, FONT_BODY, RADIUS, animations_enabled, font, theme

SHADOW = 12  # Room around the card for its shadow
EDGE = 4     # Kept free at the edges of the screen


class FloatingCard(QWidget):
    """A rounded card that stays on top. Unless it takes focus, clicking it leaves
    the selection in the other app untouched. It can be dragged, and never leaves the screen."""

    def __init__(self, takes_focus: bool = False):
        super().__init__(None)
        self._takes_focus = takes_focus
        self.radius = float(RADIUS)
        self.dragging = False
        self._grab: Optional[QPoint] = None  # Where the mouse went down
        self._grab_pos = QPoint()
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
        self.stay_on_screen()

    # --- Position ---

    def card(self) -> QRect:
        """What you see, without the shadow."""
        return self.geometry().adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)

    def stay_on_screen(self):
        if self.dragging:
            return
        card = self.card()
        inside = keep_inside(card, usable_area(card.center()))
        if inside != card:
            self.move(inside.topLeft() - QPoint(SHADOW, SHADOW))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible():
            self.stay_on_screen()

    # --- Dragging. Buttons pass their mouse moves on, so any spot works as a handle. ---

    def grab_at(self, point: QPoint):
        self._grab, self._grab_pos = point, self.pos()

    def drag_to(self, point: QPoint) -> bool:
        """True once the mouse moved far enough to be a drag instead of a click."""
        if self._grab is None:
            return False
        if not self.dragging:
            if (point - self._grab).manhattanLength() < QApplication.startDragDistance():
                return False
            self.dragging = True
        self.move(self._grab_pos + point - self._grab)
        return True

    def drop(self):
        self._grab = None
        if self.dragging:
            self.dragging = False
            self.stay_on_screen()
            self.dropped()

    def dropped(self):
        """For cards that need to know they were moved by hand."""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.grab_at(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        self.drag_to(event.globalPosition().toPoint())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drop()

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


def usable_area(point: QPoint) -> QRect:
    return screen_area(point).adjusted(EDGE, EDGE, -EDGE, -EDGE)


def keep_inside(rect: QRect, area: QRect) -> QRect:
    x = max(area.left(), min(rect.left(), area.right() + 1 - rect.width()))
    y = max(area.top(), min(rect.top(), area.bottom() + 1 - rect.height()))
    return QRect(QPoint(x, y), rect.size())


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

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and isinstance(self.window(), FloatingCard):
            self.window().grab_at(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        card = self.window()
        if isinstance(card, FloatingCard) and card.drag_to(event.globalPosition().toPoint()):
            self.setDown(False)  # Moved, not clicked
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        card = self.window()
        if isinstance(card, FloatingCard):
            if card.dragging:
                self.setDown(False)
                card.drop()
                return
            card.drop()
        super().mouseReleaseEvent(event)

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
