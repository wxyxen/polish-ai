"""The one popup: highlight button, progress, result bar and messages."""
from typing import List, Optional

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from polish_ai.actions import Action
from polish_ai.ui.theme import RADIUS, theme
from polish_ai.ui.widgets import SHADOW, Divider, FlatButton, FloatingCard, Glyph, Spinner, screen_area

IN_ROW = 3  # Actions shown directly; the rest are under "More"


class Popup(FloatingCard):
    sig_action = pyqtSignal(str)
    sig_command = pyqtSignal()  # Open the command bar
    sig_cancel = pyqtSignal()
    sig_undo = pyqtSignal()
    sig_retry = pyqtSignal()
    sig_changes = pyqtSignal()
    sig_settings = pyqtSignal()
    sig_copy = pyqtSignal(str)

    def __init__(self, actions: List[Action]):
        super().__init__()
        self.state = "hidden"  # button, menu, working, done, message
        self.message = ""
        self._actions = actions
        self._anchor = QPoint(200, 200)
        self._mirrored = False
        self._seconds = 0.0
        self._body: Optional[QWidget] = None
        self._extra: Optional[QWidget] = None
        self._hidden_until_hover: List[QWidget] = []

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        self._outer.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

        self._hide_timer = QTimer(self, singleShot=True, timeout=self.dismiss)
        self._expand_timer = QTimer(self, singleShot=True, interval=160, timeout=self._expand)
        self._collapse_timer = QTimer(self, singleShot=True, interval=450, timeout=self._collapse)

    def set_actions(self, actions: List[Action]):
        """The first one is the default. Takes effect the next time the button appears."""
        self._actions = actions
        if self.state in ("button", "menu"):
            self.dismiss()

    # --- States ---

    def show_button(self, anchor: QPoint, seconds: float):
        """The small round button beside highlighted text."""
        self._anchor = anchor
        self._begin("button", seconds)
        row = self._row(margin=2)
        self._main_button = FlatButton(self._actions[0].icon, accent=True, name=self._actions[0].name)
        self._main_button.clicked.connect(lambda: self.sig_action.emit(self._actions[0].id))
        row.addWidget(self._main_button)
        self._hidden_until_hover = []
        for action in self._actions[1:IN_ROW]:
            button = FlatButton(action.icon, action.name)
            button.clicked.connect(lambda _, a=action.id: self.sig_action.emit(a))
            self._hidden_until_hover.append(button)
        more = FlatButton("more", name="More actions")
        more.clicked.connect(self._toggle_extra)
        self._hidden_until_hover.append(more)
        for widget in self._hidden_until_hover:
            widget.hide()
            row.addWidget(widget)

        # Near the right edge the bar opens to the left, so the button never moves from under the mouse
        needed = sum(w.sizeHint().width() for w in self._hidden_until_hover) + 120
        self._mirrored = anchor.x() + 8 + needed > screen_area(anchor).right()
        self._present()

    def show_working(self, text: str):
        self._begin("working", 0)
        row = self._row()
        row.addWidget(Spinner())
        row.addWidget(self._label(text))
        row.addSpacing(4)
        self._add_button(row, FlatButton("close", name="Cancel"), self.sig_cancel.emit)
        self._present()

    def show_done(self, text: str, seconds: float, can_compare: bool):
        self._begin("done", seconds)
        row = self._row()
        row.addWidget(Glyph("check"))
        row.addWidget(self._label(text))
        row.addWidget(Divider())
        self._add_button(row, FlatButton("undo", "Undo"), self.sig_undo.emit)
        self._add_button(row, FlatButton("retry", "Retry"), self.sig_retry.emit)
        if can_compare:
            self._add_button(row, FlatButton("changes", "Changes"), self.sig_changes.emit)
        self._add_button(row, FlatButton("close", name="Close"), self.dismiss)
        self._present()

    def show_message(self, text: str, seconds: float, kind: str = "info", button: str = "", copy_text: str = ""):
        """kind is info, ok or error. button is '', 'retry', 'settings' or the label of a Copy button."""
        self._begin("message", seconds)
        row = self._row()
        glyph, color = {"info": ("info", "muted"), "ok": ("check", "accent"), "error": ("alert", "error")}[kind]
        row.addWidget(Glyph(glyph, color), alignment=Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._label(text, wrap_at=320))
        row.addSpacing(4)
        if button == "retry":
            self._add_button(row, FlatButton("retry", "Retry"), self.sig_retry.emit)
        elif button == "settings":
            self._add_button(row, FlatButton("settings", "Open settings"), self.sig_settings.emit)
        elif button:
            copy = FlatButton("copy", button)
            self._add_button(row, copy, lambda: self._copy(copy, copy_text))
        self._add_button(row, FlatButton("close", name="Close"), self.dismiss)
        self._present()

    def move_anchor(self, anchor: QPoint):
        """Used when a new request starts somewhere else on screen."""
        self._anchor = anchor

    def dismiss(self):
        for timer in (self._hide_timer, self._expand_timer, self._collapse_timer):
            timer.stop()
        self.state, self.message = "hidden", ""
        self.hide()

    # --- Building ---

    def _begin(self, state: str, seconds: float):
        self._expand_timer.stop()
        self._collapse_timer.stop()
        self.state, self._seconds, self._mirrored = state, seconds, False
        self._extra = None
        if self._body is not None:
            self._outer.removeWidget(self._body)
            self._body.hide()
            self._body.deleteLater()
        self._body = QWidget(self)
        self._stack = QVBoxLayout(self._body)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.setSpacing(0)
        self._outer.addWidget(self._body)

    def _row(self, margin: int = 4) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(margin, margin, margin, margin)
        row.setSpacing(2)
        self._stack.addLayout(row)
        return row

    def _label(self, text: str, wrap_at: int = 0) -> QLabel:
        self.message = text
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setFont(self.font())
        label.setStyleSheet(f"color: {theme.colors.text}")
        label.setContentsMargins(2, 0, 4, 0)
        if wrap_at and label.fontMetrics().horizontalAdvance(text) > wrap_at:
            label.setWordWrap(True)
            label.setFixedWidth(wrap_at)
            label.setContentsMargins(2, 7, 4, 7)
        return label

    @staticmethod
    def _add_button(row: QHBoxLayout, button: FlatButton, slot):
        button.clicked.connect(lambda: slot())
        row.addWidget(button, alignment=Qt.AlignmentFlag.AlignTop)

    def _present(self):
        self._place()
        self.fade_in()
        self.update()
        if self._seconds and not self._mouse_inside():
            self._hide_timer.start(int(self._seconds * 1000))
        else:
            self._hide_timer.stop()

    def _place(self):
        round_button = self.state == "button"
        self.radius = 18.0 if round_button else float(RADIUS)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self._mirrored else Qt.LayoutDirection.LeftToRight)
        self._outer.activate()
        size = self._outer.totalSizeHint()
        area = screen_area(self._anchor).adjusted(4 - SHADOW, 4 - SHADOW, SHADOW - 4, SHADOW - 4)
        if self._mirrored:
            x = self._anchor.x() - 8 - size.width() + SHADOW
        else:
            x = self._anchor.x() + 8 - SHADOW
        y = self._anchor.y() - 44 - SHADOW
        if y < area.top():
            y = self._anchor.y() + 24 - SHADOW
        x = max(area.left(), min(x, area.right() - size.width()))
        y = max(area.top(), min(y, area.bottom() - size.height()))
        self.move(x, y)

    # --- Hover ---

    def _mouse_inside(self) -> bool:
        return self.isVisible() and self.geometry().contains(QCursor.pos())

    def enterEvent(self, event):
        self._hide_timer.stop()
        self._collapse_timer.stop()
        if self.state == "button":
            self._expand_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._expand_timer.stop()
        if self.state == "menu":
            self._collapse_timer.start()
        if self._seconds and self.state != "hidden":
            self._hide_timer.start(int(min(self._seconds, 5) * 1000))
        super().leaveEvent(event)

    def _expand(self):
        if self.state != "button" or self._main_button.isDown():
            return
        self.state = "menu"
        self._main_button.setText(self._actions[0].name)
        self._main_button.updateGeometry()
        for widget in self._hidden_until_hover:
            widget.show()
        self._place()
        self.update()

    def _collapse(self):
        if self.state != "menu" or self._mouse_inside():
            return
        self.state = "button"
        self._remove_extra()
        self._main_button.setText("")
        self._main_button.updateGeometry()
        for widget in self._hidden_until_hover:
            widget.hide()
        self._place()
        self.update()

    def _remove_extra(self):
        if self._extra is not None:
            self._stack.removeWidget(self._extra)
            self._extra.hide()
            self._extra.deleteLater()
            self._extra = None

    def _toggle_extra(self):
        if self._extra is not None:
            self._remove_extra()
        else:
            self._extra = QWidget()
            column = QVBoxLayout(self._extra)
            column.setContentsMargins(2, 0, 2, 2)
            column.setSpacing(0)
            for action in self._actions[IN_ROW:]:
                button = FlatButton(action.icon, action.name)
                button.clicked.connect(lambda _, a=action.id: self.sig_action.emit(a))
                column.addWidget(button)
            command = FlatButton("pen", "Type a command")
            command.clicked.connect(lambda: self.sig_command.emit())
            column.addWidget(command)
            self._stack.addWidget(self._extra)
        self._place()
        self.update()

    def _copy(self, button: FlatButton, text: str):
        self.sig_copy.emit(text)
        button.icon_name = "check"
        button.setText("Copied")
        button.updateGeometry()
        self._seconds = 1.5
        self._hide_timer.start(1500)
