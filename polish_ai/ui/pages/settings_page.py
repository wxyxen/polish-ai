"""All settings on one page. Everything saves by itself."""
from typing import List

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox,
    QVBoxLayout, QWidget)

from polish_ai import winapi
from polish_ai.actions import load_actions
from polish_ai.ui.connection_form import ConnectionForm, field
from polish_ai.ui.pages.history_page import app_label
from polish_ai.ui.shortcut_edit import ShortcutEdit
from polish_ai.ui.theme import set_tone


class NoWheel:
    """Scrolling the page must not change a value the mouse happens to pass over."""

    def wheelEvent(self, event):
        event.ignore()


class Combo(NoWheel, QComboBox):
    pass


class Spin(NoWheel, QSpinBox):
    pass


class DecimalSpin(NoWheel, QDoubleSpinBox):
    pass


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hintLabel")
    label.setWordWrap(True)
    return label


class SettingsPage(QWidget):
    sig_changed = pyqtSignal()
    sig_recording = pyqtSignal(bool)

    def __init__(self, config_manager, local_ai=None):
        super().__init__()
        self._config = config_manager
        self._local_ai = local_ai
        self._loading = False
        self._save_timer = QTimer(self, singleShot=True, interval=300, timeout=self.save)

        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(20, 14, 20, 20)
        column.setSpacing(4)
        for group in (self._general(), self._shortcuts(), self._connection(), self._apps()):
            column.addWidget(group)
        column.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    # --- Layout ---

    @staticmethod
    def _group(title: str):
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        return box, layout

    def _general(self) -> QGroupBox:
        box, layout = self._group("General")
        self.autostart = QCheckBox("Start with Windows")
        self.autostart.clicked.connect(self._on_autostart)
        self.button = QCheckBox("Show the pen button when I highlight text")
        self.button_seconds = Spin(minimum=2, maximum=20, suffix=" s")
        self.bar = QCheckBox("Show Undo, Retry and Changes after a change")
        self.bar_seconds = Spin(minimum=3, maximum=30, suffix=" s")
        self.clipboard = QCheckBox("Give back what I had copied")
        self.clipboard.setToolTip("Polish AI uses the clipboard for a moment to replace your text.")
        layout.addWidget(self.autostart)
        for check, seconds in ((self.button, self.button_seconds), (self.bar, self.bar_seconds)):
            seconds.setFixedWidth(84)
            seconds.setAccessibleName("Hide after")
            row = QHBoxLayout()
            row.addWidget(check)
            row.addStretch()
            row.addWidget(hint("Hide after"))
            row.addWidget(seconds)
            layout.addLayout(row)
            check.toggled.connect(seconds.setEnabled)
            check.toggled.connect(self._on_edited)
            seconds.valueChanged.connect(self._on_edited)
        layout.addWidget(self.clipboard)
        self.clipboard.toggled.connect(self._on_edited)
        return box

    def _shortcuts(self) -> QGroupBox:
        box, layout = self._group("Shortcuts")
        self.command_key, self.undo_key = ShortcutEdit(), ShortcutEdit()
        for text, edit in (("Command bar", self.command_key), ("Undo last change", self.undo_key)):
            edit.setAccessibleName(text)
            edit.setFixedWidth(240)
            edit.sig_changed.connect(self._on_edited)
            edit.sig_recording.connect(self.sig_recording)
            row = QHBoxLayout()
            row.addWidget(QLabel(text))
            row.addStretch()
            row.addWidget(edit)
            layout.addLayout(row)
        layout.addWidget(hint("Click a box and press the keys you want. Backspace clears it. "
                              "Each action can also have its own shortcut, on the Actions page."))
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        set_tone(self.problems, "error")
        layout.addWidget(self.problems)
        return box

    def _connection(self) -> QGroupBox:
        box, layout = self._group("AI connection")
        self.connection = ConnectionForm(self._config, self._local_ai)
        self.connection.sig_changed.connect(self.sig_changed)
        self.creativity = DecimalSpin(minimum=0.0, maximum=1.0, singleStep=0.1, decimals=1)
        self.creativity.setFixedWidth(84)
        self.creativity.valueChanged.connect(self._on_edited)
        row = QHBoxLayout()
        row.addWidget(QLabel("Creativity"))
        row.addWidget(hint("Lower stays closer to your words"), 1)
        row.addWidget(self.creativity)
        layout.addWidget(self.connection)
        layout.addSpacing(4)
        layout.addLayout(row)
        return box

    def _apps(self) -> QGroupBox:
        box, layout = self._group("Apps")
        self.sensitive = QCheckBox("Stay off in terminals and password managers")
        self.sensitive.setToolTip("In a terminal, copying can stop a running command and pasting can run one.")
        self.sensitive.toggled.connect(self._on_edited)
        layout.addWidget(self.sensitive)
        layout.addWidget(hint("Turn Polish AI off in an app, or choose which action comes first there."))
        self._rows = QVBoxLayout()
        self._rows.setSpacing(8)
        layout.addLayout(self._rows)
        row = QHBoxLayout()
        self.new_app = Combo()
        self.new_app.setAccessibleName("App to add")
        self._add = QPushButton("Add app")
        self._add.clicked.connect(lambda: self.add_app(self.new_app.currentData()))
        row.addWidget(self.new_app, 1)
        row.addWidget(self._add)
        layout.addLayout(row)
        return box

    # --- Loading and saving ---

    def load(self):
        self._loading = True
        cfg = self._config.config
        ui, general = cfg["ui"], cfg["general"]
        self.autostart.setChecked(self._config.is_autostart_enabled())
        self.button.setChecked(ui["show_floating_bubble"])
        self.button_seconds.setValue(int(ui["bubble_auto_hide_seconds"]))
        self.button_seconds.setEnabled(self.button.isChecked())
        self.bar.setChecked(ui["show_undo_toast"])
        self.bar_seconds.setValue(int(ui["undo_toast_duration_seconds"]))
        self.bar_seconds.setEnabled(self.bar.isChecked())
        self.clipboard.setChecked(general["restore_clipboard_after_paste"])
        self.command_key.set_shortcut(cfg["shortcuts"]["polish"])
        self.undo_key.set_shortcut(cfg["shortcuts"]["undo"])
        self.creativity.setValue(float(cfg["api"]["temperature"]))
        self.sensitive.setChecked(cfg["privacy"]["skip_sensitive_apps"])
        self.connection.load()
        self.show_problems([])
        self._show_apps()
        self._loading = False

    def _on_edited(self, *_):
        if not self._loading:
            self._save_timer.start()

    def save(self):
        self._save_timer.stop()
        cfg = self._config.config
        cfg["ui"].update(show_floating_bubble=self.button.isChecked(),
                         bubble_auto_hide_seconds=self.button_seconds.value(),
                         show_undo_toast=self.bar.isChecked(),
                         undo_toast_duration_seconds=self.bar_seconds.value())
        cfg["general"]["restore_clipboard_after_paste"] = self.clipboard.isChecked()
        cfg["shortcuts"].update(polish=self.command_key.shortcut(), undo=self.undo_key.shortcut())
        cfg["api"]["temperature"] = round(self.creativity.value(), 1)
        cfg["privacy"]["skip_sensitive_apps"] = self.sensitive.isChecked()
        self.sig_changed.emit()

    def flush(self):
        """Saves right away if something is still waiting."""
        self.connection.flush()
        if self._save_timer.isActive():
            self.save()

    def hideEvent(self, event):
        self.flush()
        super().hideEvent(event)

    def _on_autostart(self, on: bool):
        if self._config.set_autostart(on):
            self._config.config["general"]["start_with_windows"] = on
            self.sig_changed.emit()
        else:
            self.autostart.setChecked(not on)

    def show_problems(self, problems: List[str]):
        self.problems.setText(" ".join(problems))
        self.problems.setVisible(bool(problems))

    # --- Apps ---

    def _show_apps(self):
        while self._rows.count():
            old = self._rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        apps = self._config.config["apps"]
        actions = [a for a in load_actions(self._config.config) if a.usable]
        for app in sorted(apps):
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            choice = Combo()
            choice.setAccessibleName(f"What to do in {app_label(app)}")
            choice.setFixedWidth(200)
            choice.addItem("Off", "off")
            for action in actions:
                choice.addItem(f"{action.name} first", action.id)
            if choice.findData(apps[app]) < 0:  # That action was hidden or deleted
                choice.addItem("Usual order", apps[app])
            choice.setCurrentIndex(choice.findData(apps[app]))
            choice.activated.connect(lambda _, a=app, c=choice: self.set_app(a, c.currentData()))
            remove = QPushButton("Remove")
            remove.clicked.connect(lambda _, a=app: self.set_app(a, None))
            row.addWidget(QLabel(app_label(app)))
            row.addStretch()
            row.addWidget(choice)
            row.addWidget(remove)
            self._rows.addWidget(line)
        self.new_app.clear()
        for app in winapi.open_apps():
            if app not in apps:
                self.new_app.addItem(app_label(app), app)
        self.new_app.setEnabled(self.new_app.count() > 0)
        self._add.setEnabled(self.new_app.count() > 0)

    def add_app(self, app: str):
        if app:
            self.set_app(app, "off")

    def set_app(self, app: str, choice):
        """choice is 'off', an action's id, or None to treat it like any other app."""
        apps = self._config.config["apps"]
        added = app not in apps
        if choice is None:
            apps.pop(app, None)
        else:
            apps[app] = choice
        if added or choice is None:
            self._show_apps()
        self.sig_changed.emit()
