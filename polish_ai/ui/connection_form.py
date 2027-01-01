"""Provider, key and model. Used by Settings and by the first-run setup."""
import os
import threading
import time
from typing import List, Optional

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QCompleter, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)

from polish_ai.api_client import DEFAULT_POPULAR_MODELS, APIClient
from polish_ai.config import BUILT_IN, DEFAULT_MODEL, DEFAULT_SYSTEM_PROMPT
from polish_ai.local_ai import (
    ENGINE_MB, MODEL_BYTES, MODEL_NAME, RECOMMENDED, LocalAI, Stopped, find_models, model_label)
from polish_ai.ui.theme import set_tone, theme

PROVIDERS = [  # Name, address, where to get a key
    ("OpenRouter (recommended)", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys"),
    ("On this PC (free and private)", BUILT_IN, ""),
    ("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys"),
    ("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    ("Ollama (separate app, no key)", "http://localhost:11434/v1", ""),
    ("Other", "", ""),
]


class FetchModelsWorker(QThread):
    sig_done = pyqtSignal(object, bool, str, list)  # Itself, so late answers can be told apart

    def __init__(self, base_url: str, api_key: str):
        super().__init__()
        self._client = APIClient(base_url, api_key)

    def run(self):
        self.sig_done.emit(self, *self._client.test_connection_and_fetch_models())


KEEP = [("20 seconds", 20), ("2 minutes", 120), ("10 minutes", 600), ("Until I quit Polish AI", -1)]


class TryLocalWorker(QThread):
    """Gets the engine if needed, then really polishes a sentence."""
    sig_step = pyqtSignal(object, str)
    sig_done = pyqtSignal(object, bool, str, list)

    def __init__(self, local_ai: LocalAI, model: str):
        super().__init__()
        self._ai, self._model = local_ai, model

    def run(self):
        try:
            if not self._ai.installed:
                self._ai.install(lambda percent: self.sig_step.emit(self, f"Downloading the engine: {percent}%"))
        except Exception as e:
            self.sig_done.emit(self, False, f"The engine could not be downloaded: {str(e)[:120]}", [])
            return
        self.sig_step.emit(self, "Starting the model. The first time can take a minute.")
        sample = "this sentense have two mistake."
        ok, answer = self._ai.polish(sample, self._model, DEFAULT_SYSTEM_PROMPT, 0.3, 200)
        if ok:
            started = time.monotonic()
            ok, answer = self._ai.polish(sample, self._model, DEFAULT_SYSTEM_PROMPT, 0.3, 200)
            took = time.monotonic() - started
        self.sig_done.emit(self, ok, f"It works. A short sentence takes {took:.1f} seconds." if ok else answer, [])


def field(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("fieldLabel")
    return label


class ConnectionForm(QWidget):
    sig_changed = pyqtSignal()
    sig_checked = pyqtSignal(bool)
    _sig_download = pyqtSignal(str)           # Progress, from the download's own thread
    _sig_downloaded = pyqtSignal(str, str)    # The model's path, or what went wrong

    def __init__(self, config_manager, local_ai: Optional[LocalAI] = None):
        super().__init__()
        self._config = config_manager
        self._local = local_ai or LocalAI(config_manager.config_dir)
        self._loading = False
        self._workers: List[QThread] = []
        self._latest: Optional[QThread] = None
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
        self._model_label = field("Model (type to search)")
        column.addWidget(self._model_label)
        column.addWidget(self.model)
        column.addWidget(self._local_fields())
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
        self.local_model.activated.connect(self._on_edited)
        self.keep.activated.connect(self._on_edited)
        self.early.toggled.connect(self._on_edited)

    def _local_fields(self) -> QWidget:
        self._local_box = QWidget()
        box = QVBoxLayout(self._local_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.local_model = QComboBox()
        self.local_model.setAccessibleName("Model")
        self.local_model.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        choose = QPushButton("Choose file")
        choose.clicked.connect(self._choose_model)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.local_model, 1)
        row.addWidget(choose)
        self._local_hint = QLabel()
        self._local_hint.setObjectName("hintLabel")
        self._local_hint.setWordWrap(True)
        self.get_model = QPushButton()
        self.get_model.clicked.connect(self._on_get_model)
        self._get_status = QLabel()
        self._get_status.setWordWrap(True)
        self._sig_download.connect(self._on_download_step)
        self._sig_downloaded.connect(self._on_downloaded)
        self._get_row = QWidget()
        get = QHBoxLayout(self._get_row)
        get.setContentsMargins(0, 0, 0, 0)
        get.setSpacing(12)
        get.addWidget(self.get_model)
        get.addWidget(self._get_status, 1)
        self.keep = QComboBox()
        self.keep.setAccessibleName("Keep in memory after use")
        for text, seconds in KEEP:
            self.keep.addItem(text, seconds)
        self.early = QCheckBox("Get ready when the pen appears, so the answer comes sooner")
        box.addWidget(field("Model"))
        box.addLayout(row)
        box.addWidget(self._local_hint)
        box.addWidget(self._get_row)
        box.addSpacing(4)
        box.addWidget(field("Keep in memory after use"))
        box.addWidget(self.keep)
        box.addWidget(self.early)
        return self._local_box

    def _load_local(self, api: dict):
        chosen = api.get("local_model", "")
        models = find_models(self._config.config_dir)
        if chosen and chosen not in models:
            models.insert(0, chosen)
        self.local_model.clear()
        for path in models:
            self.local_model.addItem(model_label(path), path)
        if not chosen:
            chosen = next((m for m in models if RECOMMENDED in os.path.basename(m).lower()), "")
        self.local_model.setCurrentIndex(max(0, self.local_model.findData(chosen)) if models else -1)
        self.keep.setCurrentIndex(max(0, self.keep.findData(api.get("local_keep_seconds", 120))))
        self.early.setChecked(api.get("local_early_start", True))

    def _show_download(self):
        """Only offered while the suggested model isn't here yet."""
        names = [os.path.basename(self.local_model.itemData(i) or "").lower() for i in range(self.local_model.count())]
        self._get_row.setVisible(self._local.downloading or not any(RECOMMENDED in name for name in names))
        if self._local.downloading:
            self.get_model.setText("Stop download")
        elif self._local.downloaded_bytes():
            self.get_model.setText(f"Continue download ({self._local.downloaded_bytes() * 100 // MODEL_BYTES}% done)")
        else:
            self.get_model.setText(f"Download {MODEL_NAME} ({MODEL_BYTES / 1e9:.1f} GB)")

    def _on_get_model(self):
        if self._local.downloading:
            self._local.cancel_download()
            self._get_status.setText("Stopping")
            return
        self._on_download_step("Starting the download")
        threading.Thread(target=self._download, daemon=True).start()
        self.get_model.setText("Stop download")

    def _download(self):
        path = problem = ""
        try:
            path = self._local.download_model(self._sig_download.emit)
        except Stopped:
            problem = "Stopped. You can continue later."
        except (OSError, RuntimeError) as e:
            problem = str(e)
        try:
            self._sig_downloaded.emit(path, problem)
        except RuntimeError:
            pass  # Polish AI is closing

    def _on_download_step(self, text: str):
        self._get_status.setText(text)
        set_tone(self._get_status, "muted")

    def _on_downloaded(self, path: str, problem: str):
        self._get_status.setText(problem)
        set_tone(self._get_status, "muted" if problem.startswith("Stopped") else "error")
        if path:
            if self.local_model.findData(path) < 0:
                self.local_model.addItem(model_label(path), path)
            self.local_model.setCurrentIndex(self.local_model.findData(path))
        self._show_fields()
        if path and self._is_built_in and self._latest is None:
            self.check_connection()  # Straight on to the engine and a first try

    def _choose_model(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a model", "", "AI models (*.gguf)")
        if path:
            path = os.path.normpath(path)
            if self.local_model.findData(path) < 0:
                self.local_model.addItem(model_label(path), path)
            self.local_model.setCurrentIndex(self.local_model.findData(path))
            self._show_fields()
            self._on_edited()

    @property
    def _is_built_in(self) -> bool:
        return PROVIDERS[self.provider.currentIndex()][1] == BUILT_IN

    def _check_text(self) -> str:
        if not self._is_built_in:
            return "Check connection"
        return "Try it" if self._local.installed else f"Set up ({ENGINE_MB} MB download)"

    def load(self):
        self._loading = True
        api = self._config.config["api"]
        url = api.get("base_url", "")
        index = next((i for i, p in enumerate(PROVIDERS) if p[1] and p[1] == url.rstrip("/")), len(PROVIDERS) - 1)
        self.provider.setCurrentIndex(index)
        self.address.setText(url)
        self.key.setText(api.get("api_key", ""))
        self.model.setCurrentText(self._config.get_effective_model())
        self._load_local(api)
        self._show_fields()
        self._loading = False

    def _show_fields(self):
        _, address, link = PROVIDERS[self.provider.currentIndex()]
        built_in = self._is_built_in
        local = built_in or "localhost" in address
        self._address_label.setVisible(not address)
        self.address.setVisible(not address)
        self._key_label.setVisible(not local)
        self._key_row.setVisible(not local)
        self._key_link.setVisible(bool(link))
        self._model_label.setVisible(not built_in)
        self.model.setVisible(not built_in)
        self._local_box.setVisible(built_in)
        has_model = self.local_model.count() > 0
        self._local_hint.setText("Your text never leaves this PC. Smaller models are faster and need less memory."
                                 if has_model else f"No models found. {MODEL_NAME} is a good start, "
                                 "or choose a .gguf file you already have.")
        self._show_download()
        if self._latest is None:
            self.check.setText(self._check_text())
            self.check.setEnabled(has_model or not built_in)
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
            self._show_fields()
            self.status.clear()
            self._save_timer.start()

    def save(self):
        self._save_timer.stop()
        api = self._config.config["api"]
        if self._is_built_in:
            # The online key and model stay as they were, for when you switch back
            api.update(base_url=BUILT_IN, local_model=self.local_model.currentData() or "",
                       local_keep_seconds=self.keep.currentData(), local_early_start=self.early.isChecked())
            self.sig_changed.emit()
            return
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
        if self._is_built_in:
            self.save()  # The model shown may not have been picked by hand
            worker = TryLocalWorker(self._local, self.local_model.currentData() or "")
            worker.sig_step.connect(self._on_step)
        else:
            worker = FetchModelsWorker(self.address.text(), self.key.text())
        self._latest = worker
        self._workers.append(worker)
        worker.sig_done.connect(self._on_checked)
        worker.finished.connect(lambda: self._workers.remove(worker))
        worker.start()

    def _on_step(self, worker, text: str):
        if worker is self._latest:
            self.status.setText(text)
            set_tone(self.status, "muted")

    def _on_checked(self, worker, ok: bool, message: str, models: List[str]):
        if worker is not self._latest:
            return
        self._latest = None
        self._show_fields()
        if ok and models:
            self._loading = True
            chosen = self.model.currentText()
            self._set_models(models)
            self.model.setCurrentText(chosen)  # Never changes your model by itself
            self._loading = False
        self.status.setText(message)
        set_tone(self.status, "ok" if ok else "error")
        self.sig_checked.emit(ok)
