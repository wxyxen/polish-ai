"""One set of thin line icons, drawn as vectors so they are sharp at any size."""
from functools import lru_cache

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_SHAPES = {  # On a 24 x 24 grid
    "pen": '<path d="M4 20l1-4.6L16.1 4.3a1.8 1.8 0 0 1 2.6 0l1 1a1.8 1.8 0 0 1 0 2.6L8.6 19z"/><path d="M14 6.5l3.5 3.5"/>',
    "shorten": '<path d="M5 7h14M5 12h9M5 17h5"/>',
    "translate": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c3.6 3.6 3.6 13.4 0 17M12 3.5c-3.6 3.6-3.6 13.4 0 17"/>',
    "more": '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="2.6"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "grammar": '<path d="M4 16l4-10 4 10M5.4 12.6h5.2M13 17l2.5 2.5L21 14"/>',
    "professional": '<rect x="4" y="8" width="16" height="11" rx="2"/><path d="M9 8V6.5A1.5 1.5 0 0 1 10.5 5h3A1.5 1.5 0 0 1 15 6.5V8M4 13h16"/>',
    "friendly": '<circle cx="12" cy="12" r="8.5"/><path d="M8.5 14c1.8 2.3 5.2 2.3 7 0M9 9.5v.01M15 9.5v.01"/>',
    "bolt": '<path d="M13 3.5L5.5 13.5H11L10.5 20.5L18.5 10.5H13z"/>',
    "history": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.2l3.4 2"/>',
    "pause": '<path d="M9 6v12M15 6v12"/>',
    "play": '<path d="M8 5.5v13l10.5-6.5z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "up": '<path d="M7 14l5-5 5 5"/>',
    "down": '<path d="M7 10l5 5 5-5"/>',
    "undo": '<path d="M9 14L4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "retry": '<path d="M20 12a8 8 0 1 1-2.4-5.7L20 8.5M20 4v4.5h-4.5"/>',
    "changes": '<path d="M12 4v9M7.5 8.5h9M7.5 18.5h9"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>',
    "close": '<path d="M7 7l10 10M17 7L7 17"/>',
    "settings": '<path d="M4 8h9M17 8h3M4 16h3M11 16h9"/><circle cx="15" cy="8" r="2"/><circle cx="9" cy="16" r="2"/>',
    "alert": '<circle cx="12" cy="12" r="8.5"/><path d="M12 8v4.5M12 16v.01"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11.5V16M12 8v.01"/>',
    "power": '<path d="M12 4v8M7.5 7a7.5 7.5 0 1 0 9 0"/>',
}


@lru_cache(maxsize=256)
def _renderer(name: str, color: str) -> QSvgRenderer:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{_SHAPES[name]}</svg>')
    return QSvgRenderer(QByteArray(svg.encode()))


def paint_icon(painter: QPainter, rect: QRectF, name: str, color: str):
    _renderer(name, color).render(painter, rect)


def icon(name: str, color: str) -> QIcon:
    result = QIcon()
    for size in (16, 20, 24, 32, 40, 48):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        paint_icon(painter, QRectF(0, 0, size, size), name, color)
        painter.end()
        result.addPixmap(pixmap)
    return result


def app_icon(paused: bool = False) -> QIcon:
    """White pen on the accent colour, or grey while paused. Readable on light and dark taskbars."""
    result = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#7A8187" if paused else "#0F7377"))
        painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.24, size * 0.24)
        inset = size * 0.17
        paint_icon(painter, QRectF(inset, inset, size - 2 * inset, size - 2 * inset), "pen", "#FFFFFF")
        painter.end()
        result.addPixmap(pixmap)
    return result
