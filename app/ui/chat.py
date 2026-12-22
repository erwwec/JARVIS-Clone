# -*- coding: utf-8 -*-
"""Home / chat page."""
from __future__ import annotations

from datetime import datetime
from html import escape
import re

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .icons import icon_pixmap
from .widgets import IconButton


_SOURCE_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s<>]+?)\)|https?://[^\s<>]+")


def source_links(text):
    parts, start = [], 0
    for match in _SOURCE_LINK.finditer(text):
        parts.append(escape(text[start:match.start()]))
        url = match[2] or match[0].rstrip(".,;!?)]")
        label = match[1] or url
        parts.append(f'<a style="color:#bca6ff" href="{escape(url, quote=True)}">{escape(label)}</a>')
        if match[1] is None:
            parts.append(escape(match[0][len(url):]))
        start = match.end()
    if not parts:
        return None
    parts.append(escape(text[start:]))
    return "".join(parts).replace("\n", "<br>")


class MessageWidget(QWidget):
    def __init__(self, role: str, text: str, accent: str, parent=None) -> None:
        super().__init__(parent)
        self.role = role
        self._text = text
        self._accent = accent
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)
        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 0)
        name = QLabel("JARVIS" if role != "user" else "")
        name.setObjectName("ChatName")
        name.setStyleSheet("background: transparent; color: #ffffff; font-size: 13px; font-weight: 700; letter-spacing: 1px;")
        if role == "user":
            name.hide()
        name.setAutoFillBackground(False)
        head_row.addWidget(name)
        head_row.addStretch(1)
        outer.addLayout(head_row)
        bubble_row = QHBoxLayout()
        bubble_row.setContentsMargins(0, 0, 0, 0)
        bubble_row.setSpacing(0)
        card = QFrame()
        card.setObjectName("UserMessageCard" if role == "user" else "MessageCard")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        card.setMinimumWidth(0)
        card.setMaximumWidth(780)
        box = QVBoxLayout(card)
        box.setContentsMargins(0 if role != "user" else 12, 2, 8, 4)
        box.setSpacing(6)
        body = QLabel(text)
        body.setObjectName("ChatText")
        body.setWordWrap(True)
        linked = source_links(text) if role == "assistant" else None
        body.setTextFormat(Qt.RichText if linked else Qt.PlainText)
        if linked:
            body.setText(linked)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        body.setOpenExternalLinks(True)
        body.setAutoFillBackground(False)
        body.setStyleSheet("background: transparent; color: #eaeaf1; font-size: 15px;")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        copy = IconButton("copy", "#7a7a8c", 15, "rgba(255,255,255,0.07)")
        copy.setFixedSize(27, 27)
        copy.setToolTip("Копировать")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self._text))
        row.addWidget(copy)
        row.addStretch(1)
        box.addWidget(body)
        box.addLayout(row)
        if role == "user":
            bubble_row.insertStretch(0)
        bubble_row.addWidget(card)
        outer.addLayout(bubble_row)


class ChatPage(QWidget):
    send_requested = Signal(str)
    cancel_requested = Signal()
    mode_changed = Signal(str)
    mic_clicked = Signal()
    stop_clicked = Signal()
    attach_clicked = Signal()
    settings_clicked = Signal()
    quick_clicked = Signal()

    def __init__(self, accent: str = "#6436ff", mode: str = "hybrid", parent=None) -> None:
        super().__init__(parent)
        self._accent = accent
        self._mode = mode or "hybrid"
        self.setObjectName("ChatPane")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
        self._messages = QVBoxLayout(self._container)
        self._messages.setContentsMargins(20, 8, 20, 16)
        self._messages.setSpacing(12)
        self._messages.addStretch(1)
        self.scroll.setWidget(self._container)
        layout.addWidget(self.scroll, 1)

        # status row
        status_row = QHBoxLayout()
        status_row.setContentsMargins(24, 0, 24, 6)
        status_row.setSpacing(8)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(8, 8)
        self.status_dot.setStyleSheet(f"background: {accent}; border-radius: 4px;")
        self.status = QLabel("Готов к работе")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setStyleSheet("color: rgba(235,235,245,0.5); font-size: 12px;")
        status_row.addWidget(self.status_dot)
        status_row.addWidget(self.status, 1)
        layout.addLayout(status_row)

        # composer
        composer = QFrame()
        composer.setObjectName("Composer")
        comp = QVBoxLayout(composer)
        comp.setContentsMargins(12, 8, 8, 7)
        comp.setSpacing(4)
        self.input = QLineEdit()
        self.input.setObjectName("Input")
        self.input.setPlaceholderText("Введите текст…")
        self.input.returnPressed.connect(self._emit_send)
        comp.addWidget(self.input)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.attach = IconButton("attach", "#e5e5e5", 18, "", solid="#404040")
        self.attach.setFixedSize(42, 28)
        self.attach.setToolTip("Прикрепить файл")
        self.attach.clicked.connect(self.attach_clicked.emit)
        self.send = IconButton("arrow_up", "#ffffff", 20, "", solid=self._accent)
        self.send.setFixedSize(30, 30)
        self.send.setToolTip("Отправить")
        self.send.clicked.connect(self._emit_send)
        self.mode_btn = QPushButton()
        self.mode_btn.setCursor(Qt.PointingHandCursor)
        self.mode_btn.setFixedHeight(28)
        self.mode_btn.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.09); border: none; border-radius: 14px;"
            " padding: 4px 14px; font-size: 12px; font-weight: 500; color: #e9e9f2; }"
            "QPushButton:hover { background: rgba(255,255,255,0.15); }"
        )
        self.mode_btn.clicked.connect(self._cycle_mode)
        self._sync_mode()
        self.quick = IconButton("moon", "#e2e2ee", 17, "", solid="#404040")
        self.quick.setFixedSize(42, 28)
        self.quick.setToolTip("Быстрые настройки")
        self.quick.clicked.connect(self.quick_clicked.emit)
        row.addWidget(self.attach)
        row.addWidget(self.quick)
        row.addWidget(self.mode_btn)
        row.addStretch(1)
        self.listen_hint = QLabel("")
        self.listen_hint.setStyleSheet("color: rgba(235,235,245,0.45); font-size: 12px;")
        row.addWidget(self.listen_hint)
        self.mic = IconButton("mic_off", "#333333", 19, "", solid="#dedede")
        self.mic.setFixedSize(30, 30)
        self.mic.setToolTip("Голосовой ввод")
        self.mic.clicked.connect(self.mic_clicked.emit)
        row.addWidget(self.mic)
        self.stop = IconButton("stop", "#0b0b0e", 20, "rgba(255,255,255,0.95)")
        self.stop.setFixedSize(36, 36)
        self.stop.setStyleSheet("background: #f3f3f7; border-radius: 18px;")
        self.stop.setToolTip("Стоп")
        self.stop.clicked.connect(self.stop_clicked.emit)
        self.stop.hide()
        row.addWidget(self.stop)
        row.addWidget(self.send)
        self.cancel_ai = QPushButton("Отменить запрос")
        self.cancel_ai.hide()
        self.cancel_ai.clicked.connect(lambda: self.cancel_requested.emit())
        row.addWidget(self.cancel_ai)
        comp.addLayout(row)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(16, 4, 16, 12)
        wrap.addWidget(composer)
        layout.addLayout(wrap)

    # -- messages ---------------------------------------------------------
    def add_message(self, role: str, text: str) -> None:
        widget = MessageWidget(role, text, self._accent)
        self._messages.insertWidget(self._messages.count() - 1, widget)
        QTimer.singleShot(30, self._scroll_bottom)

    def _scroll_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear(self) -> None:
        while self._messages.count() > 1:
            item = self._messages.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def set_status(self, text: str, accent: bool = False) -> None:
        self.status.setText(text)
        self.status.setToolTip(text)
        self.status_dot.setStyleSheet(
            f"background: {self._accent if accent else 'rgba(235,235,245,0.3)'}; border-radius: 4px;"
        )

    def set_listening(self, listening: bool) -> None:
        self.listen_hint.setText("слушаю…" if listening else "")
        self.mic.set_icon("mic" if listening else "mic_off")
        self.mic.set_active(listening)
        self.stop.setVisible(listening)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._sync_mode()

    def _sync_mode(self) -> None:
        text = {"hybrid": "Гибрид", "local": "Локально", "online": "Онлайн"}.get(self._mode, "Гибрид")
        self.mode_btn.setText(f"{text}")

    def _cycle_mode(self) -> None:
        order = ["hybrid", "local", "online"]
        try:
            idx = order.index(self._mode)
        except ValueError:
            idx = 0
        self._mode = order[(idx + 1) % len(order)]
        self._sync_mode()
        self.mode_changed.emit(self._mode)

    def _emit_send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.send_requested.emit(text)

    def set_accent(self, color: str) -> None:
        self._accent = color
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
