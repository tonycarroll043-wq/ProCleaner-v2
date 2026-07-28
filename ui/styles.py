STYLESHEET = """
QMainWindow, QDialog {
    background-color: #1a1a2e;
}
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: Segoe UI;
    font-size: 13px;
}
QWidget#sidebar {
    background-color: #12122a;
    border-right: 1px solid #0f3460;
}
QWidget#page {
    background-color: #1a1a2e;
}
QPushButton#nav_btn {
    background-color: transparent;
    color: #8888aa;
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 11px 16px;
    font-size: 13px;
    border-radius: 0;
}
QPushButton#nav_btn:hover {
    background-color: #1e1e3a;
    color: #ccccee;
}
QPushButton#nav_btn:checked {
    background-color: #1e1e3a;
    color: #00d4aa;
    border-left: 3px solid #00d4aa;
    font-weight: bold;
}
QLabel#title {
    color: #ffffff;
    font-size: 22px;
    font-weight: bold;
}
QLabel#subtitle {
    color: #8888aa;
    font-size: 13px;
}
QLabel#stat_value {
    color: #00d4aa;
    font-size: 28px;
    font-weight: bold;
}
QLabel#stat_label {
    color: #8888aa;
    font-size: 11px;
}
QLabel#health_good { color: #00d4aa; font-weight: bold; }
QLabel#health_warn { color: #fdcb6e; font-weight: bold; }
QLabel#health_bad  { color: #ff6b6b; font-weight: bold; }
QPushButton#primary_btn {
    background-color: #00d4aa;
    color: #0a0a1a;
    border: none;
    padding: 9px 22px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#primary_btn:hover { background-color: #00f0c0; }
QPushButton#primary_btn:disabled { background-color: #2a2a4a; color: #555577; }
QPushButton#danger_btn {
    background-color: #c0392b;
    color: white;
    border: none;
    padding: 9px 22px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#danger_btn:hover { background-color: #e74c3c; }
QPushButton#danger_btn:disabled { background-color: #2a2a4a; color: #555577; }
QPushButton#secondary_btn {
    background-color: #1e1e3a;
    color: #ccccee;
    border: 1px solid #0f3460;
    padding: 9px 22px;
    border-radius: 6px;
    font-size: 13px;
}
QPushButton#secondary_btn:hover { background-color: #2a2a4a; }
QTableWidget {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 6px;
    gridline-color: #1e1e3a;
    selection-background-color: #1e3a5f;
}
QTableWidget::item { padding: 5px 8px; }
QTableWidget::item:selected { background-color: #1e3a5f; color: #ffffff; }
QHeaderView::section {
    background-color: #0f1a3a;
    color: #00d4aa;
    padding: 8px;
    border: none;
    border-right: 1px solid #1e1e3a;
    font-weight: bold;
    font-size: 12px;
}
QTreeWidget {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 6px;
}
QTreeWidget::item:selected { background-color: #1e3a5f; }
QProgressBar {
    background-color: #12122a;
    border: 1px solid #0f3460;
    border-radius: 4px;
    color: white;
    text-align: center;
    height: 18px;
}
QProgressBar::chunk { background-color: #00d4aa; border-radius: 4px; }
QTextEdit, QPlainTextEdit {
    background-color: #12122a;
    color: #c0c0d0;
    border: 1px solid #0f3460;
    border-radius: 6px;
    font-family: Consolas, monospace;
    font-size: 12px;
}
QLineEdit {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 4px;
    padding: 6px 8px;
}
QLineEdit:focus { border-color: #00d4aa; }
QComboBox {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 4px;
    padding: 6px 8px;
    min-width: 120px;
}
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    selection-background-color: #1e3a5f;
}
QSpinBox {
    background-color: #12122a;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 4px;
    padding: 6px;
}
QGroupBox {
    color: #00d4aa;
    border: 1px solid #0f3460;
    border-radius: 8px;
    margin-top: 14px;
    padding: 12px 8px 8px 8px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    background-color: #1a1a2e;
}
QCheckBox { color: #ccccee; spacing: 8px; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid #0f3460;
    border-radius: 3px;
    background-color: #12122a;
}
QCheckBox::indicator:checked { background-color: #00d4aa; border-color: #00d4aa; }
QScrollBar:vertical {
    background: #12122a; width: 8px; border-radius: 4px; margin: 0;
}
QScrollBar::handle:vertical {
    background: #2a2a5a; border-radius: 4px; min-height: 20px;
}
QScrollBar::handle:vertical:hover { background: #00d4aa; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: #12122a; height: 8px; border-radius: 4px;
}
QScrollBar::handle:horizontal { background: #2a2a5a; border-radius: 4px; min-width: 20px; }
QScrollBar::handle:horizontal:hover { background: #00d4aa; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QTabWidget::pane {
    background-color: #12122a;
    border: 1px solid #0f3460;
    border-radius: 6px;
    top: -1px;
}
QTabBar::tab {
    background-color: #1a1a2e;
    color: #8888aa;
    padding: 8px 18px;
    border: 1px solid #0f3460;
    border-bottom: none;
    border-radius: 4px 4px 0 0;
    margin-right: 2px;
}
QTabBar::tab:selected { background-color: #12122a; color: #00d4aa; }
QSplitter::handle { background-color: #0f3460; width: 2px; }
QFrame#card {
    background-color: #12122a;
    border: 1px solid #0f3460;
    border-radius: 10px;
}
QFrame#card:hover { border: 1px solid #00d4aa; }
QTableWidget::item:hover { background-color: #182040; }
QStatusBar { background-color: #12122a; color: #8888aa; border-top: 1px solid #0f3460; }
"""
