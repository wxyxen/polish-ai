"""The one window: History, Actions and Settings."""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QStackedWidget, QWidget

from polish_ai.ui.icons import app_icon, icon
from polish_ai.ui.pages.actions_page import ActionsPage
from polish_ai.ui.pages.history_page import HistoryPage
from polish_ai.ui.pages.settings_page import SettingsPage
from polish_ai.ui.pages.setup_page import SetupPage
from polish_ai.ui.theme import theme, window_qss

PAGES = [("History", "history"), ("Actions", "bolt"), ("Settings", "settings")]


class MainWindow(QWidget):
    sig_changed = pyqtSignal()  # Settings were changed and saved
    sig_recording = pyqtSignal(bool)
    sig_copy = pyqtSignal(str)
    sig_history_cleared = pyqtSignal()

    def __init__(self, config_manager, api_client, history):
        super().__init__()
        self._config = config_manager
        self.setWindowTitle("Polish AI")
        self.setWindowIcon(app_icon())
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(720, area.width()), min(480, area.height()))
        self.resize(min(920, area.width() - 40), min(700, area.height() - 60))

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(156)
        self.nav.setAccessibleName("Pages")
        for name, _ in PAGES:
            self.nav.addItem(QListWidgetItem(name))

        self.history_page = HistoryPage(config_manager, history)
        self.actions_page = ActionsPage(config_manager, api_client)
        self.settings_page = SettingsPage(config_manager, api_client.local)
        self.setup_page = SetupPage(config_manager, api_client.local)
        self._stack = QStackedWidget()
        for page in (self.history_page, self.actions_page, self.settings_page, self.setup_page):
            self._stack.addWidget(page)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.nav)
        layout.addWidget(self._stack, 1)

        self.nav.currentRowChanged.connect(self._open_row)
        self.history_page.sig_copy.connect(self.sig_copy)
        self.history_page.sig_cleared.connect(self.sig_history_cleared)
        for page in (self.history_page, self.settings_page, self.setup_page):
            page.sig_changed.connect(self._save)
        self.actions_page.sig_changed.connect(self._save)
        for page in (self.actions_page, self.settings_page):
            page.sig_recording.connect(self.sig_recording)
        self.setup_page.sig_finished.connect(self.close)
        theme.changed.connect(self._restyle)
        self._restyle()

    def _restyle(self):
        self.setStyleSheet(window_qss())
        for i, (_, name) in enumerate(PAGES):
            self.nav.item(i).setIcon(icon(name, theme.colors.muted))

    def open(self, page: str = ""):
        """page is history, actions, settings or setup. Empty keeps the last one."""
        self.nav.setVisible(page != "setup")
        if page == "setup":
            self.setup_page.load()
            self._stack.setCurrentWidget(self.setup_page)
        else:
            names = [name.lower() for name, _ in PAGES]
            row = names.index(page) if page else max(0, self.nav.currentRow())
            if self.nav.currentRow() == row:
                self._open_row(row)
            else:
                self.nav.setCurrentRow(row)
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_row(self, row: int):
        page = self._stack.widget(row)
        if self._stack.currentWidget() is not page:
            self._stack.setCurrentWidget(page)  # The old page saves what it still had waiting
        page.load()

    def flush(self):
        self.actions_page.flush()
        self.settings_page.flush()
        self.setup_page.form.flush()

    def closeEvent(self, event):
        self.flush()
        super().closeEvent(event)

    def _save(self):
        if not self._config.save_config():
            QMessageBox.warning(self, "Polish AI", "Your changes could not be saved to disk. "
                                                   "They will work until you close the app.")
        self.sig_changed.emit()

    def show_problems(self, problems):
        self.actions_page.show_problems(problems)
        self.settings_page.show_problems(problems)
