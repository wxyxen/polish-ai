import os
import sys
from typing import Dict, Any, List, Optional
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QSize
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTextEdit, QCheckBox, QTabWidget,
    QWidget, QGroupBox, QDoubleSpinBox, QSpinBox, QMessageBox,
    QProgressBar, QSplitter, QScrollArea, QFrame, QSizePolicy
)
from PyQt6.QtGui import QFont, QCursor

from polish_ai.config import TONE_PRESETS, DEFAULT_SYSTEM_PROMPT
from polish_ai.api_client import APIClient, DEFAULT_POPULAR_MODELS
from polish_ai.ui.theme import DARK_THEME_QSS
from polish_ai.ui.tray_icon import create_app_icon

class FetchModelsWorker(QThread):
    sig_done = pyqtSignal(bool, str, list)

    def __init__(self, base_url: str, api_key: str):
        super().__init__()
        self.base_url = base_url
        self.api_key = api_key

    def run(self):
        client = APIClient(self.base_url, self.api_key)
        success, msg, models = client.test_connection_and_fetch_models()
        self.sig_done.emit(success, msg, models)


class SandboxWorker(QThread):
    sig_done = pyqtSignal(bool, str)

    def __init__(self, base_url: str, api_key: str, text: str, model: str, prompt: str, temp: float):
        super().__init__()
        self.base_url = base_url
        self.api_key = api_key
        self.text = text
        self.model = model
        self.prompt = prompt
        self.temp = temp

    def run(self):
        client = APIClient(self.base_url, self.api_key)
        success, result = client.polish(self.text, self.model, self.prompt, self.temp)
        self.sig_done.emit(success, result)


class SettingsWindow(QDialog):
    sig_settings_saved = pyqtSignal(dict)

    def __init__(self, config_manager, api_client, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.api_client = api_client
        self.config = self.config_manager.config

        self._fetch_worker: Optional[FetchModelsWorker] = None
        self._sandbox_worker: Optional[SandboxWorker] = None

        self.setWindowTitle("Polish AI - Settings")
        self.setWindowIcon(create_app_icon(32))
        self.resize(740, 700)
        self.setMinimumSize(600, 500)
        self.setStyleSheet(DARK_THEME_QSS)

        self._setup_ui()
        self.load_values_from_config()

    def _wrap_in_scroll(self, content_widget: QWidget) -> QScrollArea:
        """Wraps any tab content widget in a frictionless, resizable scroll area."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(content_widget)
        return scroll

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(22, 20, 22, 18)
        main_layout.setSpacing(14)

        # Header with Logo & Title
        header_layout = QHBoxLayout()
        header_text_layout = QVBoxLayout()
        header_text_layout.setSpacing(2)
        
        lbl_title = QLabel("Polish AI Settings")
        lbl_title.setObjectName("titleLabel")
        lbl_subtitle = QLabel("Instant writing polisher anywhere in Windows")
        lbl_subtitle.setObjectName("subtitleLabel")
        
        header_text_layout.addWidget(lbl_title)
        header_text_layout.addWidget(lbl_subtitle)
        header_layout.addLayout(header_text_layout)
        header_layout.addStretch()

        self.lbl_active_model_badge = QLabel("Model: Loading...")
        self.lbl_active_model_badge.setStyleSheet("""
            background-color: #27272A;
            color: #818CF8;
            border: 1px solid #4F46E5;
            border-radius: 12px;
            padding: 5px 14px;
            font-size: 11px;
            font-weight: bold;
        """)
        header_layout.addWidget(self.lbl_active_model_badge)

        main_layout.addLayout(header_layout)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        
        self.tab_api = self._wrap_in_scroll(self._create_api_tab())
        self.tab_prompt = self._wrap_in_scroll(self._create_prompt_tab())
        self.tab_shortcuts = self._wrap_in_scroll(self._create_shortcuts_tab())
        self.tab_sandbox = self._wrap_in_scroll(self._create_sandbox_tab())

        self.tabs.addTab(self.tab_api, "🔑 API & Model (BYOK)")
        self.tabs.addTab(self.tab_prompt, "✍️ Prompt & Tone")
        self.tabs.addTab(self.tab_shortcuts, "⚡ Shortcuts & Triggers")
        self.tabs.addTab(self.tab_sandbox, "🧪 Test Sandbox")

        main_layout.addWidget(self.tabs)

        # Status & Footer
        footer_layout = QHBoxLayout()
        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet("font-size: 12px;")
        footer_layout.addWidget(self.lbl_status)
        footer_layout.addStretch()

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_cancel.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_cancel.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        footer_layout.addWidget(btn_cancel)

        btn_save = QPushButton("Save & Apply")
        btn_save.setObjectName("primaryButton")
        btn_save.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_save.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_save.clicked.connect(self._on_save_clicked)
        footer_layout.addWidget(btn_save)

        main_layout.addLayout(footer_layout)

    def _create_api_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        # Group 1: API Endpoint & Credentials
        grp_creds = QGroupBox("API Endpoint & Credentials")
        creds_layout = QVBoxLayout(grp_creds)
        creds_layout.setSpacing(10)
        creds_layout.setContentsMargins(14, 16, 14, 14)

        # Provider Preset
        lbl_preset = QLabel("Provider Preset:")
        lbl_preset.setObjectName("fieldLabel")
        self.cmb_provider = QComboBox()
        self.cmb_provider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cmb_provider.addItems([
            "OpenRouter (Default - Recommended)",
            "OpenAI Official",
            "Groq Cloud",
            "Ollama (Local)",
            "Custom Endpoint"
        ])
        self.cmb_provider.currentIndexChanged.connect(self._on_provider_preset_changed)
        creds_layout.addWidget(lbl_preset)
        creds_layout.addWidget(self.cmb_provider)

        # Base URL
        lbl_url = QLabel("Base URL:")
        lbl_url.setObjectName("fieldLabel")
        self.txt_base_url = QLineEdit()
        self.txt_base_url.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.txt_base_url.setPlaceholderText("https://openrouter.ai/api/v1")
        creds_layout.addWidget(lbl_url)
        creds_layout.addWidget(self.txt_base_url)

        # API Key
        lbl_key = QLabel("API Key (BYOK):")
        lbl_key.setObjectName("fieldLabel")
        key_layout = QHBoxLayout()
        key_layout.setSpacing(8)
        self.txt_api_key = QLineEdit()
        self.txt_api_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.txt_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_api_key.setPlaceholderText("sk-or-v1-... or your provider key")
        
        self.btn_toggle_key = QPushButton("👁")
        self.btn_toggle_key.setFixedSize(36, 34)
        self.btn_toggle_key.setToolTip("Show/Hide Key")
        self.btn_toggle_key.clicked.connect(self._toggle_key_visibility)

        key_layout.addWidget(self.txt_api_key)
        key_layout.addWidget(self.btn_toggle_key)
        creds_layout.addWidget(lbl_key)
        creds_layout.addLayout(key_layout)

        # Test Connection Button + Status
        test_bar = QHBoxLayout()
        test_bar.setSpacing(10)
        self.btn_fetch_models = QPushButton("🔄 Test Connection & Fetch Models")
        self.btn_fetch_models.setObjectName("secondaryButton")
        self.btn_fetch_models.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_fetch_models.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_fetch_models.clicked.connect(self._fetch_models_async)
        test_bar.addWidget(self.btn_fetch_models)

        self.lbl_fetch_status = QLabel("")
        self.lbl_fetch_status.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.lbl_fetch_status.setWordWrap(True)
        self.lbl_fetch_status.setStyleSheet("font-size: 12px;")
        test_bar.addWidget(self.lbl_fetch_status)
        creds_layout.addLayout(test_bar)

        layout.addWidget(grp_creds)

        # Group 2: Model Configuration (BYOK)
        grp_model = QGroupBox("Model Configuration")
        model_layout = QVBoxLayout(grp_model)
        model_layout.setSpacing(10)
        model_layout.setContentsMargins(14, 16, 14, 14)

        # Model Picker
        lbl_model_picker = QLabel("Model Picker:")
        lbl_model_picker.setObjectName("fieldLabel")
        self.cmb_model_picker = QComboBox()
        self.cmb_model_picker.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cmb_model_picker.setEditable(True)
        self.cmb_model_picker.addItems(DEFAULT_POPULAR_MODELS)
        self.cmb_model_picker.currentTextChanged.connect(self._update_model_badge)
        model_layout.addWidget(lbl_model_picker)
        model_layout.addWidget(self.cmb_model_picker)

        # Model Name Override
        lbl_model_override = QLabel("Model Name Override (Overrides Model Picker above):")
        lbl_model_override.setObjectName("fieldLabel")
        lbl_model_override_hint = QLabel("Type any model identifier (e.g. anthropic/claude-3.5-sonnet, gpt-4o-mini). If set, this exact model is used.")
        lbl_model_override_hint.setObjectName("hintLabel")
        self.txt_model_override = QLineEdit()
        self.txt_model_override.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.txt_model_override.setPlaceholderText("Leave empty to use the selected Model Picker dropdown")
        self.txt_model_override.textChanged.connect(self._update_model_badge)

        model_layout.addWidget(lbl_model_override)
        model_layout.addWidget(lbl_model_override_hint)
        model_layout.addWidget(self.txt_model_override)

        # Creativity (Temperature)
        adv_layout = QHBoxLayout()
        adv_layout.setSpacing(10)
        lbl_temp = QLabel("Creativity (Temperature):")
        lbl_temp.setObjectName("fieldLabel")
        self.spin_temp = QDoubleSpinBox()
        self.spin_temp.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.spin_temp.setRange(0.0, 1.5)
        self.spin_temp.setSingleStep(0.1)
        self.spin_temp.setValue(0.3)
        self.spin_temp.setFixedWidth(85)
        adv_layout.addWidget(lbl_temp)
        adv_layout.addWidget(self.spin_temp)
        adv_layout.addStretch()
        model_layout.addLayout(adv_layout)

        layout.addWidget(grp_model)

        layout.addStretch()
        return widget

    def _create_prompt_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Tone Preset Picker
        preset_layout = QHBoxLayout()
        lbl_preset = QLabel("Tone Preset:")
        lbl_preset.setObjectName("fieldLabel")
        self.cmb_tone_preset = QComboBox()
        self.cmb_tone_preset.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for preset_name in TONE_PRESETS.keys():
            self.cmb_tone_preset.addItem(preset_name)
        self.cmb_tone_preset.currentTextChanged.connect(self._on_tone_preset_changed)
        preset_layout.addWidget(lbl_preset)
        preset_layout.addWidget(self.cmb_tone_preset)
        layout.addLayout(preset_layout)

        # System Prompt Editor
        lbl_prompt = QLabel("System Prompt:")
        lbl_prompt.setObjectName("fieldLabel")
        lbl_prompt_hint = QLabel("Instructions guiding how the AI polishes your text. Rule #1 is critical: return ONLY the polished text.")
        lbl_prompt_hint.setObjectName("hintLabel")
        layout.addWidget(lbl_prompt)
        layout.addWidget(lbl_prompt_hint)

        self.txt_system_prompt = QTextEdit()
        self.txt_system_prompt.setFont(QFont("Consolas", 10))
        self.txt_system_prompt.setPlaceholderText("Enter system prompt here...")
        layout.addWidget(self.txt_system_prompt)

        # Reset button
        btn_reset_prompt = QPushButton("↺ Reset to Preset Default")
        btn_reset_prompt.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_reset_prompt.clicked.connect(self._reset_prompt_to_preset)
        layout.addWidget(btn_reset_prompt)

        return widget

    def _create_shortcuts_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Shortcuts Group
        grp_shortcuts = QGroupBox("Global Keyboard Shortcuts")
        grp_sc_layout = QVBoxLayout(grp_shortcuts)
        grp_sc_layout.setSpacing(10)
        grp_sc_layout.setContentsMargins(14, 16, 14, 14)

        # Polish Shortcut
        lbl_sc_polish = QLabel("Polish Shortcut:")
        lbl_sc_polish.setObjectName("fieldLabel")
        self.txt_sc_polish = QLineEdit()
        self.txt_sc_polish.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.txt_sc_polish.setPlaceholderText("ctrl+alt+p")
        grp_sc_layout.addWidget(lbl_sc_polish)
        grp_sc_layout.addWidget(self.txt_sc_polish)

        # Undo Shortcut
        lbl_sc_undo = QLabel("Undo Shortcut:")
        lbl_sc_undo.setObjectName("fieldLabel")
        self.txt_sc_undo = QLineEdit()
        self.txt_sc_undo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.txt_sc_undo.setPlaceholderText("ctrl+alt+z")
        grp_sc_layout.addWidget(lbl_sc_undo)
        grp_sc_layout.addWidget(self.txt_sc_undo)

        layout.addWidget(grp_shortcuts)

        # Floating Bubble Group
        grp_bubble = QGroupBox("Floating Selection Bubble (Grammarly-style)")
        grp_b_layout = QVBoxLayout(grp_bubble)
        grp_b_layout.setSpacing(10)
        grp_b_layout.setContentsMargins(14, 16, 14, 14)

        self.chk_enable_bubble = QCheckBox("Show subtle ✨ Polish button when text is highlighted anywhere")
        grp_b_layout.addWidget(self.chk_enable_bubble)

        # Auto-hide seconds
        hide_layout = QHBoxLayout()
        lbl_hide = QLabel("Auto-hide bubble after (seconds):")
        self.spin_hide_sec = QSpinBox()
        self.spin_hide_sec.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.spin_hide_sec.setRange(2, 20)
        self.spin_hide_sec.setValue(6)
        self.spin_hide_sec.setFixedWidth(75)
        hide_layout.addWidget(lbl_hide)
        hide_layout.addWidget(self.spin_hide_sec)
        hide_layout.addStretch()
        grp_b_layout.addLayout(hide_layout)

        layout.addWidget(grp_bubble)

        # Undo Toast Group
        grp_toast = QGroupBox("Undo Notification Toast")
        grp_t_layout = QVBoxLayout(grp_toast)
        grp_t_layout.setSpacing(10)
        grp_t_layout.setContentsMargins(14, 16, 14, 14)

        self.chk_enable_toast = QCheckBox("Show floating Undo pill after text is polished")
        grp_t_layout.addWidget(self.chk_enable_toast)

        toast_sec_layout = QHBoxLayout()
        lbl_toast_sec = QLabel("Toast duration (seconds):")
        self.spin_toast_sec = QSpinBox()
        self.spin_toast_sec.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.spin_toast_sec.setRange(3, 30)
        self.spin_toast_sec.setValue(7)
        self.spin_toast_sec.setFixedWidth(75)
        toast_sec_layout.addWidget(lbl_toast_sec)
        toast_sec_layout.addWidget(self.spin_toast_sec)
        toast_sec_layout.addStretch()
        grp_t_layout.addLayout(toast_sec_layout)

        layout.addWidget(grp_toast)

        # General System Options
        grp_gen = QGroupBox("General Options")
        grp_gen_layout = QVBoxLayout(grp_gen)
        grp_gen_layout.setSpacing(10)
        grp_gen_layout.setContentsMargins(14, 16, 14, 14)

        self.chk_restore_clipboard = QCheckBox("Restore previous clipboard content after in-place paste")
        grp_gen_layout.addWidget(self.chk_restore_clipboard)

        self.chk_autostart = QCheckBox("Launch Polish AI automatically when Windows starts")
        grp_gen_layout.addWidget(self.chk_autostart)

        layout.addWidget(grp_gen)

        layout.addStretch()
        return widget

    def _create_sandbox_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        lbl_desc = QLabel("Test your current API key, model, and prompt immediately:")
        lbl_desc.setObjectName("hintLabel")
        layout.addWidget(lbl_desc)

        # Input & Output split
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Input text
        widget_in = QWidget()
        layout_in = QVBoxLayout(widget_in)
        layout_in.setContentsMargins(0, 0, 0, 0)
        layout_in.setSpacing(6)
        lbl_in = QLabel("Sample Rough Text:")
        lbl_in.setObjectName("fieldLabel")
        layout_in.addWidget(lbl_in)
        self.txt_sandbox_in = QTextEdit()
        self.txt_sandbox_in.setPlainText("i wants to say that we are happy with this results and will schedule next meet on monday.")
        layout_in.addWidget(self.txt_sandbox_in)
        splitter.addWidget(widget_in)

        # Output text
        widget_out = QWidget()
        layout_out = QVBoxLayout(widget_out)
        layout_out.setContentsMargins(0, 0, 0, 0)
        layout_out.setSpacing(6)
        lbl_out = QLabel("Polished Output:")
        lbl_out.setObjectName("fieldLabel")
        layout_out.addWidget(lbl_out)
        self.txt_sandbox_out = QTextEdit()
        self.txt_sandbox_out.setReadOnly(True)
        self.txt_sandbox_out.setPlaceholderText("Polished text will appear here...")
        layout_out.addWidget(self.txt_sandbox_out)
        splitter.addWidget(widget_out)

        layout.addWidget(splitter)

        # Test button & status
        test_bar = QHBoxLayout()
        test_bar.setSpacing(10)
        self.btn_run_sandbox = QPushButton("✨ Run Polish Test")
        self.btn_run_sandbox.setObjectName("primaryButton")
        self.btn_run_sandbox.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_run_sandbox.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_run_sandbox.clicked.connect(self._run_sandbox_test)
        test_bar.addWidget(self.btn_run_sandbox)

        self.lbl_sandbox_status = QLabel("")
        self.lbl_sandbox_status.setStyleSheet("font-size: 12px;")
        test_bar.addWidget(self.lbl_sandbox_status)
        test_bar.addStretch()
        layout.addLayout(test_bar)

        return widget

    def load_values_from_config(self):
        self.config = self.config_manager.config
        cfg = self.config

        # Temporarily block signals on combo boxes to prevent cascading event triggers from wiping values
        self.cmb_provider.blockSignals(True)
        self.cmb_model_picker.blockSignals(True)
        self.cmb_tone_preset.blockSignals(True)

        try:
            # API
            api_cfg = cfg.get("api", {})
            base_url = api_cfg.get("base_url", "https://openrouter.ai/api/v1")
            self.txt_base_url.setText(base_url)
            self.txt_api_key.setText(api_cfg.get("api_key", ""))

            # Sync provider combo with base_url
            if "openrouter.ai" in base_url:
                self.cmb_provider.setCurrentIndex(0)
            elif "api.openai.com" in base_url:
                self.cmb_provider.setCurrentIndex(1)
            elif "groq.com" in base_url:
                self.cmb_provider.setCurrentIndex(2)
            elif "localhost" in base_url or "127.0.0.1" in base_url:
                self.cmb_provider.setCurrentIndex(3)
            else:
                self.cmb_provider.setCurrentIndex(4)
            
            picker_val = api_cfg.get("model_picker", "openai/gpt-4o-mini")
            idx = self.cmb_model_picker.findText(picker_val)
            if idx >= 0:
                self.cmb_model_picker.setCurrentIndex(idx)
            else:
                self.cmb_model_picker.setEditText(picker_val)

            self.txt_model_override.setText(api_cfg.get("model_override", ""))
            self.spin_temp.setValue(float(api_cfg.get("temperature", 0.3)))

            # Prompt
            prompt_cfg = cfg.get("prompt", {})
            current_preset = prompt_cfg.get("current_preset", "Clean & Natural (Default)")
            p_idx = self.cmb_tone_preset.findText(current_preset)
            if p_idx >= 0:
                self.cmb_tone_preset.setCurrentIndex(p_idx)
            # Your own wording for each tone, so switching tones never erases it
            self._prompt_drafts = dict(prompt_cfg.get("custom_prompts", {}))
            self._shown_tone = self.cmb_tone_preset.currentText()
            self.txt_system_prompt.setPlainText(prompt_cfg.get("system_prompt", DEFAULT_SYSTEM_PROMPT))

            # Shortcuts & UI
            sc_cfg = cfg.get("shortcuts", {})
            self.txt_sc_polish.setText(sc_cfg.get("polish", "ctrl+alt+p"))
            self.txt_sc_undo.setText(sc_cfg.get("undo", "ctrl+alt+z"))

            ui_cfg = cfg.get("ui", {})
            self.chk_enable_bubble.setChecked(ui_cfg.get("show_floating_bubble", True))
            self.spin_hide_sec.setValue(ui_cfg.get("bubble_auto_hide_seconds", 6))
            self.chk_enable_toast.setChecked(ui_cfg.get("show_undo_toast", True))
            self.spin_toast_sec.setValue(ui_cfg.get("undo_toast_duration_seconds", 7))

            # General
            gen_cfg = cfg.get("general", {})
            self.chk_restore_clipboard.setChecked(gen_cfg.get("restore_clipboard_after_paste", False))
            self.chk_autostart.setChecked(self.config_manager.is_autostart_enabled())
        finally:
            self.cmb_provider.blockSignals(False)
            self.cmb_model_picker.blockSignals(False)
            self.cmb_tone_preset.blockSignals(False)

        self._update_model_badge()

    def _update_model_badge(self):
        override = self.txt_model_override.text().strip()
        if override:
            self.lbl_active_model_badge.setText(f"Active: {override} (Override)")
            self.lbl_active_model_badge.setStyleSheet("""
                background-color: #2E1065;
                color: #C084FC;
                border: 1px solid #9333EA;
                border-radius: 12px;
                padding: 5px 14px;
                font-size: 11px;
                font-weight: bold;
            """)
        else:
            picker = self.cmb_model_picker.currentText().strip() or "openai/gpt-4o-mini"
            self.lbl_active_model_badge.setText(f"Active: {picker}")
            self.lbl_active_model_badge.setStyleSheet("""
                background-color: #27272A;
                color: #818CF8;
                border: 1px solid #4F46E5;
                border-radius: 12px;
                padding: 5px 14px;
                font-size: 11px;
                font-weight: bold;
            """)

    def _toggle_key_visibility(self):
        if self.txt_api_key.echoMode() == QLineEdit.EchoMode.Password:
            self.txt_api_key.setEchoMode(QLineEdit.EchoMode.Normal)
            self.btn_toggle_key.setText("🔒")
        else:
            self.txt_api_key.setEchoMode(QLineEdit.EchoMode.Password)
            self.btn_toggle_key.setText("👁")

    def _on_provider_preset_changed(self, index: int):
        if index == 0:  # OpenRouter
            self.txt_base_url.setText("https://openrouter.ai/api/v1")
        elif index == 1:  # OpenAI
            self.txt_base_url.setText("https://api.openai.com/v1")
        elif index == 2:  # Groq
            self.txt_base_url.setText("https://api.groq.com/openai/v1")
        elif index == 3:  # Ollama Local
            self.txt_base_url.setText("http://localhost:11434/v1")

    def _stash_prompt(self):
        """Remembers the wording on screen for the tone it belongs to."""
        text = self.txt_system_prompt.toPlainText().strip()
        if text and text != TONE_PRESETS.get(self._shown_tone, "").strip():
            self._prompt_drafts[self._shown_tone] = text
        else:
            self._prompt_drafts.pop(self._shown_tone, None)

    def _on_tone_preset_changed(self, preset_name: str):
        if preset_name in TONE_PRESETS:
            self._stash_prompt()
            self._shown_tone = preset_name
            self.txt_system_prompt.setPlainText(self._prompt_drafts.get(preset_name, TONE_PRESETS[preset_name]))

    def _reset_prompt_to_preset(self):
        preset_name = self.cmb_tone_preset.currentText()
        if preset_name in TONE_PRESETS:
            self.txt_system_prompt.setPlainText(TONE_PRESETS[preset_name])

    def _fetch_models_async(self):
        base_url = self.txt_base_url.text().strip()
        api_key = self.txt_api_key.text().strip()

        self.btn_fetch_models.setEnabled(False)
        self.btn_fetch_models.setText("⏳ Connecting...")
        self.lbl_fetch_status.setText("Contacting server...")
        self.lbl_fetch_status.setStyleSheet("color: #A1A1AA; font-size: 12px;")

        # Use QThread with pyqtSignal - completely prevents UI thread freeze or lost callbacks!
        self._fetch_worker = FetchModelsWorker(base_url, api_key)
        self._fetch_worker.sig_done.connect(self._on_fetch_models_done)
        self._fetch_worker.start()

    def _on_fetch_models_done(self, success: bool, msg: str, models: List[str]):
        self.btn_fetch_models.setEnabled(True)
        self.btn_fetch_models.setText("🔄 Test Connection & Fetch Models")

        if success:
            self.lbl_fetch_status.setText(f"✓ {msg}")
            self.lbl_fetch_status.setStyleSheet("color: #10B981; font-weight: bold; font-size: 12px;")

            current_text = self.cmb_model_picker.currentText()
            self.cmb_model_picker.clear()
            self.cmb_model_picker.addItems(models)

            idx = self.cmb_model_picker.findText(current_text)
            if idx >= 0:
                self.cmb_model_picker.setCurrentIndex(idx)
            elif models:
                self.cmb_model_picker.setCurrentIndex(0)
            self._update_model_badge()
        else:
            self.lbl_fetch_status.setText(f"✕ {msg}")
            self.lbl_fetch_status.setStyleSheet("color: #EF4444; font-weight: bold; font-size: 12px;")

    def _run_sandbox_test(self):
        input_text = self.txt_sandbox_in.toPlainText().strip()
        if not input_text:
            self.lbl_sandbox_status.setText("Enter some text first!")
            self.lbl_sandbox_status.setStyleSheet("color: #EF4444;")
            return

        base_url = self.txt_base_url.text().strip()
        api_key = self.txt_api_key.text().strip()
        override = self.txt_model_override.text().strip()
        model = override or self.cmb_model_picker.currentText().strip() or "openai/gpt-4o-mini"
        system_prompt = self.txt_system_prompt.toPlainText().strip()
        temp = self.spin_temp.value()

        self.btn_run_sandbox.setEnabled(False)
        self.btn_run_sandbox.setText("⏳ Polishing...")
        self.lbl_sandbox_status.setText("Sending to model...")
        self.lbl_sandbox_status.setStyleSheet("color: #A1A1AA;")

        # Use QThread with pyqtSignal
        self._sandbox_worker = SandboxWorker(base_url, api_key, input_text, model, system_prompt, temp)
        self._sandbox_worker.sig_done.connect(self._on_sandbox_done)
        self._sandbox_worker.start()

    def _on_sandbox_done(self, success: bool, result: str):
        self.btn_run_sandbox.setEnabled(True)
        self.btn_run_sandbox.setText("✨ Run Polish Test")

        if success:
            self.txt_sandbox_out.setPlainText(result)
            self.lbl_sandbox_status.setText("✓ Success!")
            self.lbl_sandbox_status.setStyleSheet("color: #10B981; font-weight: bold;")
        else:
            self.txt_sandbox_out.setPlainText(f"Error:\n{result}")
            self.lbl_sandbox_status.setText("✕ Failed")
            self.lbl_sandbox_status.setStyleSheet("color: #EF4444; font-weight: bold;")

    def _on_save_clicked(self):
        self._stash_prompt()
        changes = {
            "api": {
                "base_url": self.txt_base_url.text().strip() or "https://openrouter.ai/api/v1",
                "api_key": self.txt_api_key.text().strip(),
                "model_picker": self.cmb_model_picker.currentText().strip() or "openai/gpt-4o-mini",
                "model_override": self.txt_model_override.text().strip(),
                "temperature": round(self.spin_temp.value(), 2),
                "max_tokens": 4096
            },
            "shortcuts": {
                "polish": self.txt_sc_polish.text().strip().lower() or "ctrl+alt+p",
                "undo": self.txt_sc_undo.text().strip().lower() or "ctrl+alt+z"
            },
            "ui": {
                "show_floating_bubble": self.chk_enable_bubble.isChecked(),
                "bubble_auto_hide_seconds": self.spin_hide_sec.value(),
                "show_undo_toast": self.chk_enable_toast.isChecked(),
                "undo_toast_duration_seconds": self.spin_toast_sec.value(),
                "sound_feedback": False
            },
            "prompt": {
                "system_prompt": self.txt_system_prompt.toPlainText().strip() or DEFAULT_SYSTEM_PROMPT,
                "current_preset": self.cmb_tone_preset.currentText(),
            },
            "general": {
                "start_with_windows": self.chk_autostart.isChecked(),
                "restore_clipboard_after_paste": self.chk_restore_clipboard.isChecked()
            }
        }

        new_config = self.config_manager.merged(changes)
        new_config["prompt"]["custom_prompts"] = dict(self._prompt_drafts)
        if not new_config["api"]["api_key"]:
            new_config["api"].pop("api_key_encrypted", None)  # The key was cleared on purpose
        self.config = new_config
        self.config_manager.set_autostart(self.chk_autostart.isChecked())
        if not self.config_manager.save_config(new_config):
            QMessageBox.warning(self, "Polish AI", "Your settings could not be saved to disk. They will work until you close the app.")
        self.api_client.update(new_config["api"]["base_url"], new_config["api"]["api_key"])
        self.sig_settings_saved.emit(new_config)
        self.accept()
