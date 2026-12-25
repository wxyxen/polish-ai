"""Shows what changed, word by word."""
import difflib
import html
import re
from typing import List, Tuple

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout

from polish_ai.ui.theme import FONT_BODY, FONT_SMALL, font, theme
from polish_ai.ui.widgets import SHADOW, FlatButton, FloatingCard, screen_area

Piece = Tuple[str, str]  # ("same" | "removed" | "added", text)


def compare(before: str, after: str) -> List[Piece]:
    a, b = (re.findall(r"\s+|\w+(?:['\u2019]\w+)*|[^\w\s]", t) for t in (before, after))
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=len(a) + len(b) > 4000)
    pieces: List[Piece] = []
    removed = added = ""

    def flush():
        nonlocal removed, added
        if removed:
            pieces.append(("removed", removed))
        if added:
            pieces.append(("added", added))
        removed = added = ""

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old, new = "".join(a[i1:i2]), "".join(b[j1:j2])
        # A lone space between two changed words would only chop the change into bits
        if tag == "equal" and (not old.isspace() or "\n" in old or not (removed or added)):
            flush()
            pieces.append(("same", old))
        else:
            removed += old
            added += new
    if removed != added:
        flush()
    elif removed:
        pieces.append(("same", removed))
    return pieces


def to_html(pieces: List[Piece]) -> str:
    c = theme.colors
    styles = {"same": "", "removed": f"color:{c.muted}; text-decoration:line-through;",
              "added": f"color:{c.text}; background-color:{c.accent_soft};"}
    gap = "\u2009"  # A thin space, so the old and new word don't touch
    spans = (f'<span style="{styles[kind]}">{html.escape(text)}</span>' + (gap if kind == "removed" else "")
             for kind, text in pieces)
    body = "".join(spans).replace("\n", "<br>")
    return f'<div style="white-space:pre-wrap; line-height:140%; color:{c.text}">{body}</div>'


class DiffCard(FloatingCard):
    sig_copy = pyqtSignal(str)
    WIDTH, MAX_TEXT_HEIGHT = 440, 300

    def __init__(self):
        super().__init__()
        self._before = self._after = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SHADOW + 12, SHADOW + 6, SHADOW + 6, SHADOW + 8)
        layout.setSpacing(4)

        top = QHBoxLayout()
        self._title = QLabel("Changes")
        self._title.setFont(font(FONT_SMALL, font().Weight.DemiBold))
        close = FlatButton("close", name="Close")
        close.clicked.connect(self.hide)
        top.addWidget(self._title)
        top.addStretch()
        top.addWidget(close)
        layout.addLayout(top)

        self._text = QTextBrowser()
        self._text.setFrameShape(QFrame.Shape.NoFrame)
        self._text.setFont(font(FONT_BODY))
        self._text.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._text.document().setDocumentMargin(0)
        layout.addWidget(self._text)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 4, 0, 0)
        bottom.addStretch()
        self._copy_before = FlatButton("copy", "Copy original")
        self._copy_after = FlatButton("copy", "Copy result")
        self._copy_before.clicked.connect(lambda: self._copy(self._copy_before, self._before))
        self._copy_after.clicked.connect(lambda: self._copy(self._copy_after, self._after))
        bottom.addWidget(self._copy_before)
        bottom.addWidget(self._copy_after)
        layout.addLayout(bottom)
        theme.changed.connect(self._recolor)

    def show_changes(self, before: str, after: str, popup: QRect):
        """Opens just below the result bar, or above it if there is no room."""
        self._before, self._after = before, after
        for button, label in ((self._copy_before, "Copy original"), (self._copy_after, "Copy result")):
            button.icon_name = "copy"
            button.setText(label)
        self._recolor()
        self._text.document().setTextWidth(self.WIDTH - 32)
        height = int(self._text.document().size().height()) + 4
        self._text.setFixedSize(self.WIDTH - 18, max(24, min(height, self.MAX_TEXT_HEIGHT)))
        self._text.verticalScrollBar().setValue(0)
        self.adjustSize()

        area = screen_area(popup.center())
        overlap = 2 * SHADOW - 8
        y = popup.bottom() - overlap
        if y + self.height() - SHADOW > area.bottom():
            y = max(area.top() - SHADOW, popup.top() - self.height() + overlap)
        x = max(area.left(), min(popup.left(), area.right() - self.width()))
        self.move(QPoint(x, y))
        self.fade_in()

    def _recolor(self):
        c = theme.colors
        self._title.setStyleSheet(f"color: {c.muted}")
        self._text.setStyleSheet(
            f"QTextBrowser {{ background: transparent; color: {c.text}; }}"
            "QScrollBar:vertical { background: transparent; width: 8px; }"
            f"QScrollBar::handle:vertical {{ background: {c.border}; border-radius: 4px; min-height: 24px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")
        self._text.setHtml(to_html(compare(self._before, self._after)))

    def _copy(self, button: FlatButton, text: str):
        self.sig_copy.emit(text)
        button.icon_name = "check"
        button.setText("Copied")
        button.updateGeometry()
