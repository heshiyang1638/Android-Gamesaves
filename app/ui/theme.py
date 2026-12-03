"""深色主题样式表。

配色原则：正文与背景的对比度不低于 7:1，次要文字不低于 4.5:1，
避免出现"深灰字压在深色底上"看不清的情况。
"""

from __future__ import annotations

STYLE = """
* {
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
    outline: none;
}

QWidget {
    color: #E9EDF5;
}

QMainWindow, QWidget#Root {
    background: #0F1117;
}

QFrame#Sidebar {
    background: #14171F;
    border-right: 1px solid #222836;
}

QLabel#BrandTitle {
    font-size: 15px;
    font-weight: 700;
    color: #F4F7FD;
}

QLabel#BrandSub {
    color: #A0AABF;
    font-size: 12px;
}

QPushButton#Nav {
    text-align: left;
    padding: 11px 14px;
    border: none;
    border-radius: 9px;
    background: transparent;
    color: #B2BBCE;
    font-size: 13px;
}
QPushButton#Nav:hover {
    background: #1C2130;
    color: #F2F5FB;
}
QPushButton#Nav:checked {
    background: #1F3054;
    color: #FFFFFF;
    font-weight: 600;
}

QLabel#H1 {
    font-size: 20px;
    font-weight: 700;
    color: #F7F9FE;
}
QLabel#H2 {
    font-size: 14px;
    font-weight: 600;
    color: #EDF1F8;
}
QLabel#Muted {
    color: #AAB4C8;
}
QLabel#Tiny {
    color: #97A1B7;
    font-size: 12px;
}

QLabel#Badge {
    border-radius: 7px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#Badge[kind="ok"]      { background: #14382C; color: #52E0A6; }
QLabel#Badge[kind="info"]    { background: #172C46; color: #7FB6FF; }
QLabel#Badge[kind="warn"]    { background: #3E2E13; color: #FFBE4D; }
QLabel#Badge[kind="danger"]  { background: #3F1F25; color: #FF7A7A; }
QLabel#Badge[kind="neutral"] { background: #262D3E; color: #C2CBDD; }

QFrame#Card {
    background: #191D28;
    border: 1px solid #2A3140;
    border-radius: 12px;
}
QFrame#CardFlat {
    background: #191D28;
    border: none;
    border-radius: 12px;
}
QFrame#HLine {
    background: #2A3140;
    max-height: 1px;
}

QPushButton {
    background: #242B3A;
    border: 1px solid #333B4E;
    border-radius: 8px;
    padding: 7px 15px;
    color: #E9EDF5;
}
QPushButton:hover   { background: #2D3547; border-color: #414B62; }
QPushButton:pressed { background: #1E2532; }
QPushButton:disabled {
    background: #171B24;
    border-color: #262C3A;
    color: #7C8599;
}

QPushButton#Primary {
    background: #4C8DFF;
    border: none;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#Primary:hover   { background: #66A0FF; }
QPushButton#Primary:pressed { background: #3E7AE0; }
QPushButton#Primary:disabled {
    background: #2A3348;
    color: #8A93A6;
}

QPushButton#Ghost {
    background: transparent;
    border: 1px solid #333B4E;
}
QPushButton#Ghost:hover { background: #1F2534; }

QPushButton#Danger {
    background: #3A1D23;
    border: 1px solid #5C2B36;
    color: #FF7A7A;
}
QPushButton#Danger:hover { background: #48242C; }

QLineEdit, QComboBox {
    background: #14171F;
    border: 1px solid #2E3648;
    border-radius: 8px;
    padding: 7px 11px;
    color: #E9EDF5;
    selection-background-color: #2F4F84;
}
QLineEdit:focus, QComboBox:focus { border-color: #4C8DFF; }
QLineEdit::placeholder { color: #7F889C; }

QPlainTextEdit, QTextEdit, QTextBrowser {
    background: #12151D;
    border: 1px solid #2A3140;
    border-radius: 10px;
    padding: 8px;
    color: #C8D1E2;
    selection-background-color: #2F4F84;
    font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 12px;
}

QTableWidget {
    background: #151923;
    border: 1px solid #2A3140;
    border-radius: 10px;
    gridline-color: #232A38;
    color: #E4E9F3;
    selection-background-color: #24395C;
    selection-color: #FFFFFF;
}
QTableWidget::item {
    padding: 6px 8px;
    border: none;
    color: #E4E9F3;
}
QTableWidget::item:selected {
    background: #24395C;
    color: #FFFFFF;
}
QHeaderView::section {
    background: #1C2130;
    color: #AFB9CD;
    border: none;
    border-bottom: 1px solid #2A3140;
    padding: 9px 8px;
    font-weight: 600;
}
QTableCornerButton::section {
    background: #1C2130;
    border: none;
}

QListWidget {
    background: #151923;
    border: 1px solid #2A3140;
    border-radius: 10px;
    padding: 4px;
    color: #D3DAE8;
}
QListWidget::item {
    padding: 10px 12px;
    border-radius: 8px;
    color: #D3DAE8;
}
QListWidget::item:hover    { background: #1F2534; }
QListWidget::item:selected { background: #24395C; color: #FFFFFF; }

QCheckBox {
    color: #D3DAE8;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #414B62;
    background: #14171F;
}
QCheckBox::indicator:checked {
    background: #4C8DFF;
    border-color: #4C8DFF;
}

QProgressBar {
    background: #1D2230;
    border: none;
    border-radius: 5px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: #4C8DFF;
    border-radius: 5px;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #333B4E;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #445067; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #333B4E;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QStatusBar {
    background: #12151D;
    color: #A0AABF;
    border-top: 1px solid #222836;
}

QMessageBox {
    background: #191D28;
}
QMessageBox QLabel { color: #E9EDF5; }
QMessageBox QPushButton { min-width: 72px; }

QSplitter::handle { background: transparent; }

QToolTip {
    background: #232A3A;
    color: #E9EDF5;
    border: 1px solid #333B4E;
    padding: 6px;
    border-radius: 6px;
}
"""
