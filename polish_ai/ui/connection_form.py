"""Provider, key and model. Used by Settings and by the first-run setup."""
from typing import List, Optional

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QCompleter, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from polish_ai.api_client import DEFAULT_POPULAR_MODELS, APIClient
from polish_ai.config import DEFAULT_MODEL
from polish_ai.ui.theme import set_tone, theme

PROVIDERS = [  # Name, address, where to get a key
    ("OpenRouter (recommended)", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys"),
    ("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys"),
    ("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    ("Ollama (on this PC, no key)", "http://localhost:11434/v1", ""),
    ("Other", "", ""),
]


class FetchModelsWorker(QThread):
    sig_done = pyqtSignal(object, bool, str, list)  # Itself, so late answers can be told apart

    def __init__(self, base_url: str, api_key: str):
        super().__init__()
        self._client = APIClient(base_url, api_key)

    def run(self):
        self.sig_done.emit(self, *self._client.test_connection_and_fetch_models())


def field(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("fieldLabel")
    return label


class ConnectionForm(QWidget):
    sig_changed = pyqtSignal()
    sig_checked = pyqtSignal(bool)

    def __init__(self, config_manager):
        super().__init__()
        self._config = config_manager
        self._loading = False
        self._workers: List[FetchModelsWorker] = []
        self._latest: Optional[FetchModelsWorker] = None
        self._save_timer = QTimer(self, singleShot=True, interval=500, timeout=self.save)

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.provider = QComboBox()
        self.provider.addItems([p[0] for p in PROVIDERS])
        self.address = QLineEdit(placeholderText="https://example.com/v1")
        self._address_label = field("Address")
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self._show_key = QPushButton("Show")
        self._show_key.setFixedWidth(72)
        self._show_key.clicked.connect(self._toggle_key)
        self._key_label = field("Key")
        self._key_link = QLabel()
        self._key_link.setObjectName("hintLabel")
        self._key_link.setOpenExternalLinks(True)
        self._key_link.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                               | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.model = QComboBox(editable=True)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._set_models(DEFAULT_POPULAR_MODELS)
        self.check = QPushButton("Check connection")
        self.check.clicked.connect(self.check_connection)
        self.status = QLabel()
        self.status.setWordWrap(True)

        column.addWidget(field("Provider"))
        column.addWidget(self.provider)
        column.addWidget(self._address_label)
        column.addWidget(self.address)
        top = QHBoxLayout()
        top.addWidget(self._key_label)
        top.addStretch()
        top.addWidget(self._key_link)
        column.addSpacing(4)
        column.addLayout(top)
        self._key_row = QWidget()
        row = QHBoxLayout(self._key_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.key)
        row.addWidget(self._show_key)
        column.addWidget(self._key_row)
        column.addSpacing(4)
        column.addWidget(field("Model (type to search)"))
        column.addWidget(self.model)
        column.addSpacing(6)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self.check)
        bottom.addWidget(self.status, 1)
        column.addLayout(bottom)

        theme.changed.connect(self._show_fields)
        self.provider.activated.connect(self._on_provider)
        self.address.textEdited.connect(self._on_edited)
        self.key.textEdited.connect(self._on_edited)
        self.model.currentTextChanged.connect(self._on_edited)

    def load(self):
        self._loading = True
        api = self._config.config["api"]
        url = api.get("base_url", "")
        index = next((i for i, p in enumerate(PROVIDERS) if p[1] and p[1] == url.rstrip("/")), len(PROVIDERS) - 1)
        self.provider.setCurrentIndex(index)
        self.address.setText(url)
        self.key.setText(api.get("api_key", ""))
        self.model.setCurrentText(self._config.get_effective_model())
        self._show_fields()
        self._loading = False

    def _show_fields(self):
        _, address, link = PROVIDERS[self.provider.currentIndex()]
        local = "localhost" in address
        self._address_label.setVisible(not address)
        self.address.setVisible(not address)
        self._key_label.setVisible(not local)
        self._key_row.setVisible(not local)
        self._key_link.setVisible(bool(link))
        self._key_link.setText(f'<a href="{link}" style="color:{theme.colors.accent}">Get a key</a>')

    def _on_provider(self, index: int):
        address = PROVIDERS[index][1]
        if address:
            self.address.setText(address)
        self._show_fields()
        self._on_edited()

    def _on_edited(self, *_):
        if not self._loading:
            self._latest = None  # An answer about the old values no longer counts
            self.check.setEnabled(True)
            self.check.setText("Check connection")
            self.status.clear()
            self._save_timer.start()

    def save(self):
        self._save_timer.stop()
        api = self._config.config["api"]
        api["base_url"] = self.address.text().strip() or PROVIDERS[0][1]
        api["api_key"] = self.key.text().strip()
        if not api["api_key"]:
            api.pop("api_key_encrypted", None)
        api["model"] = self.model.currentText().strip() or DEFAULT_MODEL
        self.sig_changed.emit()

    def flush(self):
        if self._save_timer.isActive():
            self.save()

    def _toggle_key(self):
        hidden = self.key.echoMode() == QLineEdit.EchoMode.Password
        self.key.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        self._show_key.setText("Hide" if hidden else "Show")

    def _set_models(self, models: List[str]):
        self.model.clear()
        self.model.addItems(models)
        completer = QCompleter(models, self.model)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setMaxVisibleItems(10)
        self.model.setCompleter(completer)

    def check_connection(self):
        self.flush()
        self.check.setEnabled(False)
        self.check.setText("Checking")
        self.status.clear()
        worker = FetchModelsWorker(self.address.text(), self.key.text())
        self._latest = worker
        self._workers.append(worker)
        worker.sig_done.connect(self._on_checked)
        worker.finished.connect(lambda: self._workers.remove(worker))
        worker.start()

    def _on_checked(self, worker, ok: bool, message: str, models: List[str]):
        if worker is not self._latest:
            return
        self.check.setEnabled(True)
        self.check.setText("Check connection")
        if ok and models:
            self._loading = True
            chosen = self.model.currentText()
            self._set_models(models)
            self.model.setCurrentText(chosen)  # Never changes your model by itself
            self._loading = False
        self.status.setText(message)
        set_tone(self.status, "ok" if ok else "error")
        self.sig_checked.emit(ok)
