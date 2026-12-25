"""The bar for writing from scratch. Stage 3 turns it into the full command bar."""
from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit

from polish_ai.ui.theme import FONT_SMALL, font, theme
from polish_ai.ui.widgets import SHADOW, FloatingCard, Glyph, screen_area


class GlassyPromptBar(FloatingCard):
    sig_prompt_submitted = pyqtSignal(str, int)  # What to write, window to return to

    def __init__(self):
        super().__init__(takes_focus=True)
        self._target_hwnd = 0
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SHADOW + 12, SHADOW + 8, SHADOW + 16, SHADOW + 8)
        layout.setSpacing(8)
        self.txt_prompt = QLineEdit(placeholderText="What should I write?")
        self.txt_prompt.setFont(font(15))
        self.txt_prompt.setFrame(False)
        self.txt_prompt.returnPressed.connect(self._on_submit)
        self._hint = QLabel("Enter to write")
        self._hint.setFont(font(FONT_SMALL))
        layout.addWidget(Glyph("pen"))
        layout.addWidget(self.txt_prompt)
        layout.addWidget(self._hint)
        self.setFixedSize(600 + 2 * SHADOW, 52 + 2 * SHADOW)
        theme.changed.connect(self._restyle)
        self._restyle()

    def _restyle(self):
        c = theme.colors
        self.txt_prompt.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {c.text}; placeholder-text-color: {c.muted};"
            f" selection-background-color: {c.accent}; selection-color: {c.on_accent}; }}")
        self._hint.setStyleSheet(f"color: {c.muted}")

    def show_prompt_bar(self, target_hwnd: int, cursor_x: int, cursor_y: int):
        self._target_hwnd = target_hwnd
        self.txt_prompt.clear()
        area = screen_area(QPoint(cursor_x, cursor_y))
        self.move(area.x() + (area.width() - self.width()) // 2, area.y() + int(area.height() * 0.28))
        self.fade_in()
        self.raise_()
        self.activateWindow()
        self.txt_prompt.setFocus()

    def _on_submit(self):
        text = self.txt_prompt.text().strip()
        if text:
            self.sig_prompt_submitted.emit(text, self._target_hwnd)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
