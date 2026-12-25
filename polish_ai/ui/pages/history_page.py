"""Search earlier changes, compare before and after, copy or delete them."""
import time
from typing import List, Optional

from PyQt6.QtCore import QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QStyle, QStyledItemDelegate, QTextBrowser, QVBoxLayout, QWidget)

from polish_ai.history import KEEP_DAYS, Entry
from polish_ai.ui.diff_card import compare, to_html
from polish_ai.ui.theme import FONT_SMALL, font, theme


_NAMES = {"winword": "Word", "powerpnt": "PowerPoint", "msedge": "Edge", "olk": "Outlook", "ms-teams": "Teams",
          "code": "VS Code"}


def app_label(app: str) -> str:
    """'discord.exe' -> 'Discord'"""
    name = app[:-4] if app.lower().endswith(".exe") else app
    return _NAMES.get(name.lower()) or name[:1].upper() + name[1:]


def when(created: float) -> str:
    then, now = time.localtime(created), time.localtime()
    clock = time.strftime("%H:%M", then)
    if then[:3] == now[:3]:
        return clock
    if then[:3] == time.localtime(time.time() - 86400)[:3]:
        return f"Yesterday {clock}"
    return f"{then.tm_mday} {time.strftime('%b', then)} {clock}"


class _TwoLines(QStyledItemDelegate):
    """The start of the text, and below it what, where and when."""

    def sizeHint(self, option, index) -> QSize:
        return QSize(100, 52)

    def paint(self, p, option, index):
        c, entry = theme.colors, index.data(Qt.ItemDataRole.UserRole)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        box = option.rect.adjusted(0, 1, 0, -1)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        if selected or hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.accent_soft if selected else c.hover))
            p.drawRoundedRect(box, 6, 6)
        text = QRect(box.left() + 10, box.top() + 6, box.width() - 20, 20)
        p.setPen(QColor(c.text))
        p.setFont(font())
        p.drawText(text, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(
            " ".join(entry.result[:200].split()), Qt.TextElideMode.ElideRight, text.width()))
        p.setPen(QColor(c.muted))
        p.setFont(font(FONT_SMALL))
        detail = "  \u00b7  ".join((when(entry.created), app_label(entry.app), entry.label))
        p.drawText(text.translated(0, 20), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(
            detail, Qt.TextElideMode.ElideRight, text.width()))
        p.restore()


class HistoryPage(QWidget):
    sig_copy = pyqtSignal(str)
    sig_cleared = pyqtSignal()
    sig_changed = pyqtSignal()  # A setting changed

    def __init__(self, config_manager, history):
        super().__init__()
        self._config, self._history = config_manager, history
        self._view = "changes"

        page = QHBoxLayout(self)
        page.setContentsMargins(20, 20, 20, 16)
        page.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.search = QLineEdit(placeholderText="Search history", clearButtonEnabled=True)
        self._search_timer = QTimer(self, singleShot=True, interval=150, timeout=self.refresh)
        self.search.textChanged.connect(lambda: self._search_timer.start())
        self.list = QListWidget()
        self.list.setObjectName("plainList")
        self.list.setItemDelegate(_TwoLines(self.list))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setAccessibleName("History")
        self.list.currentItemChanged.connect(lambda *_: self._show_current())
        self.saving = QCheckBox(f"Save history for {KEEP_DAYS} days")
        self.saving.setToolTip("Kept only on this PC. It is not encrypted.")
        self.saving.clicked.connect(self._on_saving)
        self.clear_all = QPushButton("Clear all")
        self.clear_all.clicked.connect(self._confirm_clear)
        bottom = QHBoxLayout()
        bottom.addWidget(self.saving)
        bottom.addStretch()
        bottom.addWidget(self.clear_all)
        left.addWidget(self.search)
        left.addWidget(self.list, 1)
        left.addLayout(bottom)
        page.addLayout(left, 5)

        self._detail = QWidget()
        right = QVBoxLayout(self._detail)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self._tabs = QButtonGroup(self)
        for name in ("Changes", "Original", "Result"):
            button = QPushButton(name, checkable=True)
            button.setObjectName("segment")
            button.clicked.connect(lambda _, v=name.lower(): self._set_view(v))
            self._tabs.addButton(button)
            tabs.addWidget(button)
        self._tabs.buttons()[0].setChecked(True)
        tabs.addStretch()
        self.text = QTextBrowser()
        self.text.setFont(font())
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.copy_original = QPushButton("Copy original")
        self.copy_result = QPushButton("Copy result")
        self.remove = QPushButton("Delete")
        self.copy_original.clicked.connect(lambda: self._copy(self.copy_original, self.current().original))
        self.copy_result.clicked.connect(lambda: self._copy(self.copy_result, self.current().result))
        self.remove.clicked.connect(self.delete_current)
        actions.addWidget(self.copy_original)
        actions.addWidget(self.copy_result)
        actions.addStretch()
        actions.addWidget(self.remove)
        right.addLayout(tabs)
        right.addWidget(self.text, 1)
        right.addLayout(actions)
        page.addWidget(self._detail, 6)
        self._empty = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._empty.setObjectName("hintLabel")
        self._empty.setWordWrap(True)
        page.addWidget(self._empty, 6)
        theme.changed.connect(self._show_current)

    def load(self):
        self._history.purge()
        self.saving.setChecked(self._config.config["privacy"].get("save_history", True))
        self.refresh()

    def refresh(self):
        current = self.current()
        entries: List[Entry] = self._history.search(self.search.text())
        self.list.blockSignals(True)
        self.list.clear()
        row = 0
        for i, entry in enumerate(entries):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{entry.label}, {when(entry.created)}: {entry.result[:100]}")
            self.list.addItem(item)
            if current and entry.id == current.id:
                row = i
        self.list.blockSignals(False)
        if entries:
            self.list.setCurrentRow(row)
        self._show_current()

    def current(self) -> Optional[Entry]:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _set_view(self, view: str):
        self._view = view
        self._show_current()

    def _show_current(self):
        entry = self.current()
        self._detail.setVisible(entry is not None)
        self._empty.setVisible(entry is None)
        self.clear_all.setEnabled(entry is not None or bool(self.search.text()))
        if entry is None:
            self._empty.setText("Nothing found." if self.search.text() else
                                "Text you change with Polish AI appears here." if self.saving.isChecked() else
                                "History is off, so new changes are not saved.")
            return
        has_original = bool(entry.original)  # Text written from scratch has none
        for button in self._tabs.buttons():
            button.setVisible(has_original)
        self.copy_original.setVisible(has_original)
        if has_original and self._view == "changes":
            self.text.setHtml(to_html(compare(entry.original, entry.result)))
        else:
            shown = entry.original if has_original and self._view == "original" else entry.result
            self.text.setHtml(to_html([("same", shown)]))

    def _copy(self, button: QPushButton, text: str):
        self.sig_copy.emit(text)
        label = button.text()
        if label != "Copied":
            button.setText("Copied")
            QTimer.singleShot(1200, lambda: button.setText(label))

    def delete_current(self):
        entry, row = self.current(), self.list.currentRow()
        if entry:
            self._history.delete(entry.id)
            self.refresh()
            self.list.setCurrentRow(min(row, self.list.count() - 1))
            self.sig_cleared.emit()

    def _confirm_clear(self):
        answer = QMessageBox.question(self, "Polish AI", "Delete your whole history? This can't be undone.")
        if answer == QMessageBox.StandardButton.Yes:
            self.clear()

    def clear(self):
        self._history.clear()
        self.refresh()
        self.sig_cleared.emit()

    def _on_saving(self, on: bool):
        self._config.config["privacy"]["save_history"] = on
        self._show_current()
        self.sig_changed.emit()
