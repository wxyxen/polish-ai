"""Shown once, when there is no AI key yet."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from polish_ai.global_hotkey import pretty
from polish_ai.ui.connection_form import ConnectionForm


class SetupPage(QWidget):
    sig_changed = pyqtSignal()
    sig_finished = pyqtSignal()

    def __init__(self, config_manager, local_ai=None):
        super().__init__()
        self._config = config_manager
        content = QWidget()
        content.setMaximumWidth(520)
        column = QVBoxLayout(content)
        column.setContentsMargins(24, 28, 24, 24)
        column.setSpacing(10)
        title = QLabel("Set up Polish AI")
        title.setObjectName("titleLabel")
        intro = QLabel("Polish AI sends the text you choose to an AI service, using your own key, "
                       "or to an AI model that runs on this PC. The key is stored encrypted.")
        intro.setWordWrap(True)
        self.form = ConnectionForm(config_manager, local_ai)
        self.form.sig_changed.connect(self._on_changed)
        self.form.sig_checked.connect(self._on_checked)
        self._how = QLabel()
        self._how.setWordWrap(True)
        self.autostart = QCheckBox("Start with Windows")
        self.done = QPushButton("Start using Polish AI")
        self.done.setObjectName("primaryButton")
        self.done.clicked.connect(self._finish)
        self.skip = QPushButton("Skip for now")
        self.skip.clicked.connect(self.sig_finished)
        for widget in (title, intro, self.form, self._how, self.autostart):
            column.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(self.done)
        row.addWidget(self.skip)
        row.addStretch()
        column.addSpacing(6)
        column.addLayout(row)
        column.addStretch()

        holder = QWidget()
        center = QHBoxLayout(holder)
        center.setContentsMargins(0, 0, 0, 0)
        center.addStretch()
        center.addWidget(content, 1)
        center.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(holder)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def load(self):
        self.form.load()
        keys = pretty(self._config.config["shortcuts"]["polish"])
        self._how.setText(f"<b>How to use it</b><br>Highlight text and click the pen, or press {keys} for more choices.")
        self.autostart.setChecked(self._config.is_autostart_enabled())
        self._on_checked(False)

    def _on_changed(self):
        self._on_checked(False)
        self.sig_changed.emit()

    def _on_checked(self, ok: bool):
        """You can start once the connection works."""
        self.done.setEnabled(ok)
        self.skip.setVisible(not ok)

    def _finish(self):
        if self.autostart.isChecked() != self._config.is_autostart_enabled():
            self._config.set_autostart(self.autostart.isChecked())
        self.sig_finished.emit()
