"""Colours, sizes and the stylesheet. Every screen takes its look from here."""
import ctypes
from dataclasses import dataclass
from pathlib import Path
from string import Template

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QGuiApplication

RADIUS = 8
FONT_SMALL, FONT_BODY, FONT_TITLE = 12, 13, 18  # Pixels
FADE_MS = 120


@dataclass(frozen=True)
class Colors:
    background: str
    surface: str
    hover: str
    pressed: str
    border: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    on_accent: str
    error: str


LIGHT = Colors(background="#F6F7F8", surface="#FFFFFF", hover="#EFF1F2", pressed="#E4E7E9", border="#D9DDE0",
               text="#1B1E21", muted="#5F666D", accent="#0F7377", accent_hover="#0B5F63", accent_soft="#D7EDEE",
               on_accent="#FFFFFF", error="#B3261E")
DARK = Colors(background="#17191B", surface="#212426", hover="#2D3134", pressed="#383D40", border="#3A3F43",
              text="#ECEEEF", muted="#A3AAB0", accent="#5BB9BC", accent_hover="#74C8CB", accent_soft="#1F4547",
              on_accent="#0B2021", error="#F28B82")


class Theme(QObject):
    """Follows the Windows light/dark setting, also while the app is running."""
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.colors = LIGHT

    def start(self):
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(self.apply)
        self.apply(hints.colorScheme())

    def apply(self, scheme: Qt.ColorScheme):
        self.colors = DARK if scheme == Qt.ColorScheme.Dark else LIGHT
        self.changed.emit()


theme = Theme()


def font(size: int = FONT_BODY, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI"])
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


def animations_enabled() -> bool:
    """The 'Animation effects' switch in Windows accessibility settings."""
    value = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(value), 0)
    return bool(value.value)


def set_tone(label, tone: str):
    """Colours a status line: ok, muted or error."""
    label.setProperty("tone", tone)
    label.style().unpolish(label)
    label.style().polish(label)


def floating_scroll_qss() -> str:
    """A thin scroll bar on a see-through background, for popups."""
    return ("QScrollArea { background: transparent; } QScrollBar:vertical { background: transparent; width: 8px; }"
            f"QScrollBar::handle:vertical {{ background: {theme.colors.border}; border-radius: 4px; min-height: 24px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")


_ASSETS = (Path(__file__).parent / "assets").as_posix()

_WINDOW_QSS = Template("""
QWidget { background-color: $background; color: $text; font-size: 13px;
          font-family: 'Segoe UI Variable Text', 'Segoe UI'; }
QLabel, QCheckBox { background: transparent; }
QLabel#titleLabel { font-size: 18px; font-weight: 600; }
QLabel#subtitleLabel, QLabel#hintLabel { font-size: 12px; color: $muted; }
QLabel#fieldLabel { font-size: 12px; font-weight: 600; }
QLabel[tone="muted"] { font-size: 12px; color: $muted; }
QLabel[tone="ok"] { font-size: 12px; color: $accent; }
QLabel[tone="error"] { font-size: 12px; color: $error; }

QGroupBox { background: $surface; border: 1px solid $border; border-radius: 8px; margin-top: 24px;
            padding: 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 2px; color: $muted; }
QGroupBox QWidget { background-color: $surface; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: $surface; border: 1px solid $border;
    border-radius: 6px; padding: 0 10px; min-height: 32px; max-height: 32px; }
QTextEdit, QPlainTextEdit { background-color: $surface; border: 1px solid $border; border-radius: 6px; padding: 8px; }
QLineEdit, QTextEdit, QPlainTextEdit { selection-background-color: $accent; selection-color: $on_accent; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus
    { border: 1px solid $accent; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url("$assets/down.svg"); width: 16px; height: 16px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button
    { border: none; background: transparent; width: 20px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url("$assets/up.svg"); width: 14px; height: 14px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url("$assets/down.svg"); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $border; padding: 4px;
    selection-background-color: $accent_soft; selection-color: $text; }

QPushButton { background: $surface; border: 1px solid $border; border-radius: 6px; padding: 0 16px;
              min-height: 32px; max-height: 32px; }
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $pressed; }
QPushButton:focus { border: 1px solid $accent; }
QPushButton:disabled { color: $muted; }
QPushButton#primaryButton { background: $accent; color: $on_accent; border: 1px solid $accent; font-weight: 600; }
QPushButton#primaryButton:hover { background: $accent_hover; }
QPushButton#primaryButton:focus { border: 2px solid $text; }

QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid $muted; border-radius: 4px; background: $surface; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border: 1px solid $accent; }
QCheckBox::indicator:checked { border: 1px solid $accent; background: $accent_soft; image: url("$assets/check.svg"); }

QListWidget#nav { background: $surface; border: none; border-right: 1px solid $border; padding: 16px 8px; outline: none; }
QListWidget#nav::item { padding: 8px; margin-bottom: 2px; border-radius: 6px; color: $text; }
QListWidget#nav::item:hover { background: $hover; }
QListWidget#nav::item:selected { background: $accent_soft; color: $text; }
QListWidget#plainList { border: none; outline: none; }
QPushButton#segment { background: transparent; border: 1px solid transparent; color: $muted; padding: 0 12px;
                      min-height: 28px; max-height: 28px; }
QPushButton#segment:hover { background: $hover; }
QPushButton#segment:checked { background: $accent_soft; color: $text; }
QPushButton#segment:focus { border: 1px solid $accent; }
QPushButton#primaryButton:disabled { background: $pressed; color: $muted; border: 1px solid $border; }
QPushButton#iconButton { padding: 0; min-width: 32px; max-width: 32px; }
QListWidget#sideList { background: $surface; border: 1px solid $border; border-radius: 8px; padding: 4px; outline: none; }
QListWidget#sideList::item { padding: 7px 6px; border-radius: 6px; color: $text; }
QListWidget#sideList::item:hover { background: $hover; }
QListWidget#sideList::item:selected { background: $accent_soft; color: $text; }
QListWidget#sideList:focus { border: 1px solid $accent; }

QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 3px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
""")

_MENU_QSS = Template("""
QMenu { background: $surface; color: $text; border: 1px solid $border; padding: 6px;
        font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; }
QMenu::item { padding: 7px 28px 7px 8px; border-radius: 5px; }
QMenu::item:selected { background: $hover; }
QMenu::item:disabled { color: $muted; }
QMenu::icon { padding-left: 8px; }
QMenu::indicator { width: 16px; height: 16px; padding-left: 4px; }
QMenu::indicator:checked { image: url("$assets/check.svg"); }
QMenu::separator { height: 1px; background: $border; margin: 5px 6px; }
""")


def window_qss() -> str:
    return _WINDOW_QSS.substitute(vars(theme.colors), assets=_ASSETS)


def menu_qss() -> str:
    return _MENU_QSS.substitute(vars(theme.colors), assets=_ASSETS)
