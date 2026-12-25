"""One bar for everything: polish, apply a command, pick an action, or write from scratch."""
from dataclasses import dataclass
from typing import List, Optional

from PyQt6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from polish_ai import winapi
from polish_ai.actions import Action
from polish_ai.global_hotkey import pretty
from polish_ai.ui.icons import paint_icon
from polish_ai.ui.theme import FONT_SMALL, font, theme
from polish_ai.ui.widgets import SHADOW, FlatButton, FloatingCard, Glyph, keep_inside, usable_area

WIDTH, MAX_ROWS = 600, 8


@dataclass
class Choice:
    """A row in the list: a saved action, or exactly what was typed."""
    label: str
    icon: str
    hint: str = ""
    action: Optional[Action] = None


def _fold(text: str) -> str:
    """For matching only: ignores capitals, and Turkish dotted and dotless i."""
    return text.replace("\u0130", "i").replace("\u0131", "i").casefold()


def choices_for(typed: str, actions: List[Action]) -> List[Choice]:
    """The first one is what Enter does."""
    typed = " ".join(typed.split())
    rows = [Choice(a.name, a.icon, pretty(a.shortcut), a) for a in actions]
    if not typed:
        return rows
    low = _fold(typed)
    starts = [r for r in rows if _fold(r.label).startswith(low)]
    contains = [r for r in rows if low in _fold(r.label) and r not in starts]
    command = Choice(typed, "pen", "Apply to text")
    # "sho" means Shorten; "translate to Spanish" is a command of its own
    if starts and len(low) > 1:
        return starts + [command] + contains
    return [command] + starts + contains


class _Row(FlatButton):
    def __init__(self, choice: Choice, selected: bool):
        super().__init__(choice.icon, choice.label)
        self.hint, self.selected = choice.hint, selected

    def sizeHint(self) -> QSize:
        return QSize(100, 34)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        c = theme.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.hover))
            p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        paint_icon(p, QRectF(9, 8, 18, 18), self.icon_name, c.accent if self.selected else c.muted)
        right = self.width() - 10
        p.setPen(QColor(c.muted))
        hint = self.hint or ("Enter" if self.selected else "")
        p.drawText(QRectF(0, 0, right, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, hint)
        room = right - 38 - (p.fontMetrics().horizontalAdvance(hint) + 16 if hint else 0)
        p.setPen(QColor(c.text))
        text = p.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, room)
        p.drawText(QRectF(36, 0, room + 2, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class CommandBar(FloatingCard):
    sig_action = pyqtSignal(str)   # A saved action
    sig_command = pyqtSignal(str)  # What to do with the text, or what to write
    sig_cancelled = pyqtSignal()   # Closed with Esc, so go back to the other window

    def __init__(self):
        super().__init__(takes_focus=True)
        self.writing = False
        self._actions: List[Action] = []
        self._choices: List[Choice] = []
        self._index = self._first = 0
        self._recent: List[str] = []  # Newest first
        self._recalled = -1
        self._max_rows = MAX_ROWS

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW + 6, SHADOW + 6, SHADOW + 6, SHADOW + 6)
        outer.setSpacing(0)
        outer.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

        self._preview = QLabel()
        self._preview.setFont(font(FONT_SMALL))
        self._preview.setTextFormat(Qt.TextFormat.PlainText)
        self._preview.setContentsMargins(10, 6, 10, 0)
        outer.addWidget(self._preview)

        top = QHBoxLayout()
        top.setContentsMargins(4, 5, 10, 5)
        top.setSpacing(4)
        self.input = QLineEdit()
        self.input.setFont(font(15))
        self.input.setFrame(False)
        self.input.setFixedHeight(30)
        self.input.textEdited.connect(self._on_edited)
        self.input.returnPressed.connect(self.submit)
        self.input.installEventFilter(self)
        self._hint = QLabel("Enter to write")
        self._hint.setFont(font(FONT_SMALL))
        top.addWidget(Glyph("pen"))
        top.addWidget(self.input)
        top.addWidget(self._hint)
        outer.addLayout(top)

        self._list = QWidget()
        self._list.setFixedWidth(WIDTH - 12)
        self._rows = QVBoxLayout(self._list)
        self._rows.setContentsMargins(0, 2, 0, 0)
        self._rows.setSpacing(0)
        outer.addWidget(self._list)

        theme.changed.connect(self._restyle)
        self._restyle()

    def _restyle(self):
        c = theme.colors
        self.input.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {c.text}; placeholder-text-color: {c.muted};"
            f" selection-background-color: {c.accent}; selection-color: {c.on_accent}; }}")
        for label in (self._hint, self._preview):
            label.setStyleSheet(f"color: {c.muted}")

    def set_recent(self, commands: List[str]):
        self._recent = list(commands)

    # --- Opening ---

    def open(self, near: QPoint, text_area: QRect, actions: List[Action], selected_text: str):
        """With selected text: polish, command or action. Without: write from scratch."""
        self.writing = not selected_text
        area = usable_area(near)
        self._max_rows = max(2, min(MAX_ROWS, (area.height() - 90) // 34))
        self._actions = actions
        self._recalled = -1
        self.input.clear()
        self._hint.setVisible(self.writing)
        self._preview.setVisible(not self.writing)
        self._list.setVisible(not self.writing)
        if self.writing:
            self.input.setPlaceholderText("What should I write?")
        else:
            self.input.setPlaceholderText(f"Enter to {actions[0].name.lower()}, or type a command")
            words = len(selected_text.split())
            count = f"{words} word" + ("" if words == 1 else "s")
            quote = self._preview.fontMetrics().elidedText(
                " ".join(selected_text[:400].split()), Qt.TextElideMode.ElideRight, WIDTH - 130)
            self._preview.setText(f"{count}  \u00b7  {quote}")
        self._refresh()
        self.input.setFixedWidth(WIDTH - 60 - (72 if self.writing else 0))
        for layout in (self._rows, self.layout()):
            layout.activate()
        self.move(self._spot(area, text_area) - QPoint(SHADOW, SHADOW))
        self.fade_in()
        self.raise_()
        self.activateWindow()
        if not winapi.is_own_window(winapi.foreground_window()):
            winapi.user32.SwitchToThisWindow(int(self.winId()), True)
        self.input.setFocus()

    def _spot(self, area: QRect, text: QRect) -> QPoint:
        """The usual place, or the nearest one that leaves the selected text visible."""
        size = self.layout().totalSizeHint() - QSize(2 * SHADOW, 2 * SHADOW)
        x = area.left() + (area.width() - size.width()) // 2
        usual = area.top() + int(area.height() * 0.24)
        places = [usual, text.top() - 8 - size.height(), text.bottom() + 8]
        cards = [keep_inside(QRect(QPoint(x, y), size), area) for y in places]

        def covered(card: QRect) -> int:
            return max(0, min(card.bottom(), text.bottom()) - max(card.top(), text.top()))

        if self.writing:  # Nothing is selected, so there is nothing to keep visible
            return cards[0].topLeft()
        return min(cards, key=lambda c: (covered(c), abs(c.top() - usual))).topLeft()

    # --- The list ---

    def _on_edited(self, _text: str):
        self._recalled = -1
        self._refresh()

    def _refresh(self):
        self._choices = [] if self.writing else choices_for(self.input.text(), self._actions)
        self._index = self._first = 0
        self._show_rows()

    def _show_rows(self):
        while self._rows.count():
            old = self._rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        # Keep the selected row in view when there are more than fit
        self._first = max(min(self._first, self._index), self._index - self._max_rows + 1)
        for i in range(self._first, min(self._first + self._max_rows, len(self._choices))):
            row = _Row(self._choices[i], i == self._index)
            row.clicked.connect(lambda _, n=i: self._run(self._choices[n]))
            self._rows.addWidget(row)
            row.show()  # Otherwise it counts as empty until a moment later

    def _move(self, step: int):
        text = self.input.text()
        browsing_recent = not text or self._recalled >= 0
        if step < 0 and self._index == 0 and browsing_recent:
            self._recall(self._recalled + 1)
        elif step > 0 and self._recalled >= 0 and self._index == 0:
            self._recall(self._recalled - 1)
        elif self._choices:
            self._index = max(0, min(len(self._choices) - 1, self._index + step))
            self._show_rows()

    def _recall(self, position: int):
        if position >= len(self._recent):
            return
        self._recalled = position
        self.input.setText(self._recent[position] if position >= 0 else "")
        self._refresh()

    # --- Running ---

    def press_again(self):
        """The shortcut was pressed while the bar is open: the quick way to polish."""
        if self.writing and not self.input.text().strip():
            self.cancel()
        else:
            self.submit()

    def submit(self):
        text = self.input.text().strip()
        if self.writing:
            if text:
                self._run(Choice(text, "pen"))
        elif self._choices:
            self._run(self._choices[self._index])

    def _run(self, choice: Choice):
        self.hide()
        if choice.action is not None:
            self.sig_action.emit(choice.action.id)
            return
        text = self.input.text().strip()
        self._recent = [text] + [r for r in self._recent if r != text][:29]
        self.sig_command.emit(text)

    def cancel(self):
        self.hide()
        self.sig_cancelled.emit()

    def eventFilter(self, watched, event):
        if watched is self.input and event.type() == QEvent.Type.KeyPress:
            step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
            if step:
                self._move(step)
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.cancel()
                return True
        return super().eventFilter(watched, event)

    def event(self, event):
        # Clicking anywhere else closes the bar. The right-click menu of the text box doesn't count.
        if event.type() == QEvent.Type.WindowDeactivate and not QApplication.activePopupWidget():
            self.hide()
        return super().event(event)
