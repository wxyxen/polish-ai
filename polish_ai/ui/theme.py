# Modern Windows 11 Fluent Theme for Polish AI

DARK_THEME_QSS = """
QWidget {
    background-color: #18181B;
    color: #F4F4F5;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: 13px;
}

/* Window & Dialog styling */
QDialog, QMainWindow {
    background-color: #121214;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #27272A;
    background-color: #18181B;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: transparent;
    color: #A1A1AA;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 500;
    font-size: 13px;
}

QTabBar::tab:selected {
    color: #FFFFFF;
    background: #27272A;
    border-bottom: 2px solid #6366F1;
}

QTabBar::tab:hover:!selected {
    color: #E4E4E7;
    background: #1F1F23;
}

/* Group Boxes / Cards */
QGroupBox {
    border: 1px solid #27272A;
    border-radius: 8px;
    margin-top: 16px;
    padding: 14px 14px 14px 14px;
    background-color: #1C1C20;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #A1A1AA;
}

/* Input Fields - FIXED VERTICAL HEIGHT SO THEY NEVER FLEX */
QLineEdit {
    background-color: #27272A;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    color: #F4F4F5;
    padding: 0 10px;
    min-height: 34px;
    max-height: 34px;
    height: 34px;
    font-size: 13px;
    selection-background-color: #6366F1;
}

QLineEdit:focus {
    border: 1px solid #6366F1;
    background-color: #222226;
}

/* Multiline Editors - can expand */
QTextEdit, QPlainTextEdit {
    background-color: #27272A;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    color: #F4F4F5;
    padding: 8px 10px;
    selection-background-color: #6366F1;
}

QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #6366F1;
    background-color: #222226;
}

/* Combo Box - FIXED VERTICAL HEIGHT */
QComboBox {
    background-color: #27272A;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    color: #F4F4F5;
    padding: 0 12px;
    min-height: 34px;
    max-height: 34px;
    height: 34px;
    font-size: 13px;
}

QComboBox:hover {
    border-color: #52525B;
}

QComboBox:focus {
    border: 1px solid #6366F1;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border-left: none;
}

QComboBox::down-arrow {
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #A1A1AA;
    width: 0;
    height: 0;
    margin-right: 10px;
}

QComboBox QAbstractItemView {
    background-color: #1E1E22;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    selection-background-color: #6366F1;
    selection-color: #FFFFFF;
    color: #F4F4F5;
    padding: 4px;
}

/* SpinBox - FIXED VERTICAL HEIGHT */
QDoubleSpinBox, QSpinBox {
    background-color: #27272A;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    color: #F4F4F5;
    padding: 0 8px;
    min-height: 34px;
    max-height: 34px;
    height: 34px;
    font-size: 13px;
}

QDoubleSpinBox:focus, QSpinBox:focus {
    border: 1px solid #6366F1;
}

/* Buttons - FIXED VERTICAL HEIGHT */
QPushButton {
    background-color: #27272A;
    color: #F4F4F5;
    border: 1px solid #3F3F46;
    border-radius: 6px;
    padding: 0 16px;
    min-height: 34px;
    max-height: 34px;
    height: 34px;
    font-weight: 500;
    font-size: 13px;
}

QPushButton:hover {
    background-color: #3F3F46;
    border-color: #52525B;
}

QPushButton:pressed {
    background-color: #1E1E22;
}

QPushButton:disabled {
    background-color: #1F1F23;
    color: #71717A;
    border-color: #27272A;
}

/* Primary Action Button */
QPushButton#primaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366F1, stop:1 #8B5CF6);
    color: #FFFFFF;
    border: none;
    font-weight: 600;
}

QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4F46E5, stop:1 #7C3AED);
}

QPushButton#primaryButton:pressed {
    background: #4338CA;
}

/* Secondary Button */
QPushButton#secondaryButton {
    background-color: #27272A;
    border: 1px solid #3F3F46;
}

QPushButton#secondaryButton:hover {
    background-color: #323238;
    border-color: #6366F1;
}

/* Checkboxes */
QCheckBox {
    spacing: 8px;
    color: #F4F4F5;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #52525B;
    border-radius: 4px;
    background-color: #27272A;
}

QCheckBox::indicator:hover {
    border-color: #6366F1;
}

QCheckBox::indicator:checked {
    background-color: #6366F1;
    border-color: #6366F1;
}

/* Labels */
QLabel {
    color: #F4F4F5;
}

QLabel#titleLabel {
    font-size: 18px;
    font-weight: 700;
    color: #FFFFFF;
}

QLabel#subtitleLabel {
    font-size: 12px;
    color: #A1A1AA;
}

QLabel#fieldLabel {
    font-size: 12px;
    font-weight: 600;
    color: #E4E4E7;
}

QLabel#hintLabel {
    font-size: 11px;
    color: #A1A1AA;
}

/* Scroll Area & Bars */
QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background-color: transparent;
}

QScrollBar:vertical {
    background: #18181B;
    width: 8px;
    margin: 0;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #3F3F46;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #52525B;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
