"""通用小部件与辅助函数。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget


def h1(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("H1")
    return label


def h2(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("H2")
    return label


def muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    return label


def tiny(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Tiny")
    return label


def badge(text: str, kind: str = "neutral") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Badge")
    label.setProperty("kind", kind)
    label.setAlignment(Qt.AlignCenter)
    return label


def card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("Card")
    return frame


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("HLine")
    line.setFrameShape(QFrame.HLine)
    return line


def labeled_row(key: str, value: str) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 2, 0, 2)
    layout.setSpacing(10)
    k = QLabel(key)
    k.setObjectName("Muted")
    k.setFixedWidth(88)
    v = QLabel(value)
    v.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(k)
    layout.addWidget(v, 1)
    return row


def set_badge_kind(label: QLabel, kind: str) -> None:
    label.setProperty("kind", kind)
    label.style().unpolish(label)
    label.style().polish(label)
