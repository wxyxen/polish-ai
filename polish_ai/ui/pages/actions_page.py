"""Edit, add, reorder and try actions. Changes save by themselves."""
from typing import List, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from polish_ai.actions import Action, default_for, load_actions, new_action, prompt_for, store_actions
from polish_ai.ui.connection_form import field
from polish_ai.ui.icons import icon
from polish_ai.ui.shortcut_edit import ShortcutEdit
from polish_ai.ui.theme import theme
from polish_ai.worker import AIWorker

LANGUAGES = ["Arabic", "Chinese", "Dutch", "English", "French", "German", "Greek", "Hindi", "Italian", "Japanese",
             "Korean", "Polish", "Portuguese", "Russian", "Spanish", "Swedish", "Turkish", "Ukrainian"]
SAMPLE = "i wants to say that we are happy with this results and will schedule next meet on monday."


class ActionsPage(QWidget):
    sig_changed = pyqtSignal()
    sig_recording = pyqtSignal(bool)

    def __init__(self, config_manager, api_client):
        super().__init__()
        self._config = config_manager
        self._api = api_client
        self._actions: List[Action] = []
        self._loading = False
        self._worker: Optional[AIWorker] = None
        self._try_id = 0
        self._save_timer = QTimer(self, singleShot=True, interval=500, timeout=self.save)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(20)
        layout.addLayout(self._build_list())
        editor = QWidget()
        editor.setLayout(self._build_editor())
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(editor)
        layout.addWidget(scroll, 1)
        theme.changed.connect(self._refresh_list)

    # --- Layout ---

    def _build_list(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(8)
        self.list = QListWidget()
        self.list.setObjectName("sideList")
        self.list.setFixedWidth(200)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setAccessibleName("Actions")
        self.list.currentRowChanged.connect(self._show_current)
        self.list.model().rowsMoved.connect(self._on_dragged)
        column.addWidget(self.list, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._add = QPushButton("Add action")
        self._add.clicked.connect(self.add)
        self._up, self._down = QPushButton(), QPushButton()
        for button, name, step in ((self._up, "Move up", -1), (self._down, "Move down", 1)):
            button.setObjectName("iconButton")
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.clicked.connect(lambda _, s=step: self.move_current(s))
        buttons.addWidget(self._add, 1)
        buttons.addWidget(self._up)
        buttons.addWidget(self._down)
        column.addLayout(buttons)
        hint = QLabel("The first one runs when you click the pen or press Enter in an empty command bar.")
        hint.setObjectName("hintLabel")
        hint.setWordWrap(True)
        hint.setFixedWidth(200)
        column.addWidget(hint)
        return column

    def _build_editor(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(6)
        self.name = QLineEdit(maxLength=40)
        self.prompt = QPlainTextEdit(placeholderText="Say what to do with the text, for example: Turn this into a short bullet list.")
        self.prompt.setTabChangesFocus(True)
        self.prompt.setMinimumHeight(110)
        self.language = QComboBox(editable=True)
        self.language.addItems(LANGUAGES)
        self.shortcut = ShortcutEdit()
        self.shown = QCheckBox("Show in the popup and command bar")

        column.addWidget(field("Name"))
        column.addWidget(self.name)
        column.addSpacing(4)
        column.addWidget(field("Instructions"))
        column.addWidget(self.prompt, 3)
        self._language_label = field("Translate to")
        column.addWidget(self._language_label)
        column.addWidget(self.language)
        column.addSpacing(4)
        column.addWidget(field("Shortcut (optional)"))
        column.addWidget(self.shortcut)
        column.addSpacing(4)
        row = QHBoxLayout()
        row.addWidget(self.shown)
        row.addStretch()
        self._reset = QPushButton("Reset")
        self._reset.clicked.connect(self.reset_current)
        self._delete = QPushButton("Delete")
        self._delete.clicked.connect(self._confirm_delete)
        row.addWidget(self._reset)
        row.addWidget(self._delete)
        column.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setProperty("tone", "error")
        column.addWidget(self.status)

        column.addWidget(field("Try it"))
        self.sample = QPlainTextEdit(SAMPLE)
        self.sample.setTabChangesFocus(True)
        self.output = QPlainTextEdit(readOnly=True, placeholderText="The result appears here.")
        for box in (self.sample, self.output):
            box.setMinimumHeight(56)
            column.addWidget(box, 1)
        self._try = QPushButton("Try")
        self._try.setObjectName("primaryButton")
        self._try.clicked.connect(self.try_it)
        row = QHBoxLayout()
        row.addWidget(self._try)
        row.addStretch()
        column.addLayout(row)

        self.name.textEdited.connect(self._on_edited)
        self.prompt.textChanged.connect(self._on_edited)
        self.language.currentTextChanged.connect(self._on_edited)
        self.shown.toggled.connect(self._on_edited)
        self.shortcut.sig_changed.connect(self._on_edited)
        self.shortcut.sig_recording.connect(self.sig_recording)
        return column

    # --- List ---

    def load(self):
        self._actions = load_actions(self._config.config)
        self.show_problems([])
        self._refresh_list(row=max(0, self.list.currentRow()))

    def _refresh_list(self, row: Optional[int] = None):
        row = self.list.currentRow() if row is None else row
        self._loading = True
        self.list.clear()
        for action in self._actions:
            self.list.addItem(self._item(action))
        self._up.setIcon(icon("up", theme.colors.text))
        self._down.setIcon(icon("down", theme.colors.text))
        self._loading = False
        self.list.setCurrentRow(min(row, len(self._actions) - 1))

    def _item(self, action: Action) -> QListWidgetItem:
        c = theme.colors
        item = QListWidgetItem(icon(action.icon, c.muted), action.name or "Untitled")
        item.setData(Qt.ItemDataRole.UserRole, action.id)
        if not action.usable:
            item.setText(f"{action.name or 'Untitled'} ({'hidden' if action.hidden else 'unfinished'})")
        return item

    def current(self) -> Optional[Action]:
        row = self.list.currentRow()
        return self._actions[row] if 0 <= row < len(self._actions) else None

    def _show_current(self, _row: int = 0):
        action = self.current()
        if self._loading or action is None:
            return
        self._loading = True
        self.name.setText(action.name)
        self.prompt.setPlainText(action.prompt)
        self.shortcut.set_shortcut(action.shortcut)
        self.shown.setChecked(not action.hidden)
        translates = "{language}" in action.prompt
        self._language_label.setVisible(translates)
        self.language.setVisible(translates)
        self.language.setCurrentText(self._config.config.get("general", {}).get("translate_to", "English"))
        self._reset.setVisible(action.built_in)
        self._delete.setVisible(not action.built_in)
        self._loading = False
        self._update_buttons()
        self._try_id += 1  # A result for the action you just left no longer belongs here
        self._try.setEnabled(True)
        self._try.setText("Try")
        self.output.clear()

    def _update_buttons(self):
        action, row = self.current(), self.list.currentRow()
        self._up.setEnabled(row > 0)
        self._down.setEnabled(0 <= row < len(self._actions) - 1)
        if action and action.built_in:
            default = default_for(action.id)
            self._reset.setEnabled((action.name, action.prompt) != (default.name, default.prompt))

    def _on_dragged(self, *_):
        order = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        self._actions.sort(key=lambda a: order.index(a.id))
        self.save()
        self._update_buttons()

    def move_current(self, step: int):
        row = self.list.currentRow()
        if 0 <= row + step < len(self._actions):
            self._actions.insert(row + step, self._actions.pop(row))
            self._refresh_list(row + step)
            self.save()

    def add(self):
        self._actions.append(new_action())
        self._refresh_list(len(self._actions) - 1)
        self.save()
        self.name.setFocus()
        self.name.selectAll()

    def _confirm_delete(self):
        action = self.current()
        answer = QMessageBox.question(self, "Polish AI", f"Delete \u201c{action.name}\u201d? This can't be undone.")
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_current()

    def delete_current(self):
        row = self.list.currentRow()
        del self._actions[row]
        self._refresh_list(row)
        self.save()

    def reset_current(self):
        action = self.current()
        default = default_for(action.id)
        action.name, action.prompt = default.name, default.prompt
        self._refresh_list()
        self.save()

    # --- Editing ---

    def _on_edited(self, *_):
        action = self.current()
        if self._loading or action is None:
            return
        action.name = self.name.text().strip()
        action.prompt = self.prompt.toPlainText()
        action.shortcut = self.shortcut.shortcut()
        action.hidden = not self.shown.isChecked()
        if self.language.isVisible() and self.language.currentText().strip():
            self._config.config.setdefault("general", {})["translate_to"] = self.language.currentText().strip()
        self.list.currentItem().setText(self._item(action).text())
        self._update_buttons()
        self._save_timer.start()

    def save(self):
        self._save_timer.stop()
        store_actions(self._config.config, self._actions)
        self.sig_changed.emit()

    def flush(self):
        """Saves right away if something is still waiting."""
        if self._save_timer.isActive():
            self.save()

    def hideEvent(self, event):
        self.flush()
        super().hideEvent(event)

    def show_problems(self, problems: List[str]):
        self.status.setText(" ".join(problems))
        self.status.setVisible(bool(problems))

    # --- Try it ---

    def try_it(self):
        action, text = self.current(), self.sample.toPlainText()
        if not text.strip() or action is None or not action.prompt.strip():
            self.output.setPlainText("Write some instructions and a sample first.")
            return
        cfg = self._config.config
        prompt, model = prompt_for(action, cfg), self._config.get_effective_model()
        temperature = float(cfg.get("api", {}).get("temperature", 0.3))
        self._try_id += 1
        self._try.setEnabled(False)
        self._try.setText("Trying")
        previous = self._worker
        self._worker = AIWorker(self._try_id, lambda: self._api.polish(text, model, prompt, temperature))
        self._worker.previous = previous if previous and previous.isRunning() else None  # Must not be thrown away while running
        self._worker.sig_done.connect(self._on_tried)
        self._worker.start()

    def _on_tried(self, try_id: int, _success: bool, result: str):
        if try_id == self._try_id:
            self._try.setEnabled(True)
            self._try.setText("Try")
            self.output.setPlainText(result)
