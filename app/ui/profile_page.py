# -*- coding: utf-8 -*-
"""Profile page — personal data and assistant character."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPlainTextEdit,
                               QVBoxLayout, QWidget, QScrollArea)

from .widgets import qss  # noqa: F401  (keeps the shared stylesheet loaded)


class ProfilePage(QWidget):
    def __init__(self, settings, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 8, 24, 16)
        outer.setSpacing(12)
        title = QLabel("ПРОФИЛЬ")
        title.setObjectName("PageTitle")
        outer.addWidget(title)
        scroller = QScrollArea()
        scroller.setStyleSheet("QLineEdit, QComboBox, QPlainTextEdit { border-radius: 12px; }")
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        container = QWidget()
        body = QHBoxLayout(container)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(28)

        left = QVBoxLayout()
        left.setSpacing(10)
        self.first = self._line("Имя", "Ваше имя", "profile_first_name")
        self.last = self._line("Фамилия", "Ваша фамилия", "profile_last_name")
        left.addWidget(self.first[0])
        left.addWidget(self.first[1])
        left.addWidget(self.last[0])
        left.addWidget(self.last[1])
        about_lab = QLabel("Информация о себе")
        about_lab.setStyleSheet("color:#fff;font-size:14px;font-weight:600;")
        self.about = QPlainTextEdit(str(settings.get(
            "profile_about",
            "Я пользуюсь Windows и хочу управлять компьютером с помощью голосового "
            "помощника JARVIS. Мне интересны ИИ, компьютеры, программирование, игры и "
            "видеомонтаж. Общайся со мной по-русски и учитывай, что ответы я могу слушать: "
            "говори естественно и без длинных списков. Помогай запускать программы, "
            "находить файлы и настраивать ПК. Если даёшь инструкцию, объясняй простыми "
            "словами.")))
        self.about.setFixedHeight(190)
        self.about.textChanged.connect(lambda: self._save("profile_about", self.about.toPlainText()))
        left.addWidget(about_lab)
        left.addWidget(self.about)
        left.addStretch(1)
        body.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(10)
        self.address = self._combo("Обращение к вам", ["Мужской · сэр", "Женская · мадам", "Нейтрально"],
                                   "profile_address", "Мужской · сэр")
        self.browser = self._combo("Браузер по умолчанию",
                                   ["Системный браузер", "Google Chrome", "Microsoft Edge", "Firefox"],
                                   "profile_browser", "Системный браузер")
        self.music = self._combo("Приложение для музыки",
                                 ["Автоматически", "Яндекс Музыка", "Spotify", "Другие"],
                                 "profile_music", "Автоматически")
        right.addWidget(self.address[0])
        right.addWidget(self.address[1])
        right.addWidget(self.browser[0])
        right.addWidget(self.browser[1])
        right.addWidget(self.music[0])
        right.addWidget(self.music[1])
        char_lab = QLabel("Характер помощника")
        char_lab.setStyleSheet("color:#fff;font-size:14px;font-weight:600;")
        self.char = QPlainTextEdit(str(settings.get(
            "system_prompt",
            "Ты — мой голосовой помощник на компьютере с Windows. Общайся со мной по-"
            "русски, естественно, спокойно и доброжелательно. Твои главные задачи — "
            "понимать мои голосовые команды, помогать с компьютером и выполнять "
            "поручения, когда у тебя есть необходимые инструменты.")))
        self.char.setFixedHeight(190)
        self.char.textChanged.connect(lambda: self._save("system_prompt", self.char.toPlainText()))
        right.addWidget(char_lab)
        right.addWidget(self.char)
        hint = QLabel("До 4000 символов. Настройки сохраняются автоматически.")
        hint.setObjectName("Dim")
        right.addWidget(hint)
        right.addStretch(1)
        body.addLayout(right, 1)
        scroller.setWidget(container)
        outer.addWidget(scroller, 1)

    def _line(self, label: str, placeholder: str, key: str):
        lab = QLabel(label)
        lab.setStyleSheet("color:#fff;font-size:14px;font-weight:600;")
        from PySide6.QtWidgets import QLineEdit
        edit = QLineEdit(str(self.settings.get(key, "")))
        edit.setPlaceholderText(placeholder)
        edit.setMaximumWidth(380)
        edit.textChanged.connect(lambda v, k=key: self._save(k, v))
        return lab, edit

    def _combo(self, label: str, items: list[str], key: str, default: str):
        lab = QLabel(label)
        lab.setStyleSheet("color:#fff;font-size:14px;font-weight:600;")
        from PySide6.QtWidgets import QComboBox
        combo = QComboBox()
        combo.addItems(items)
        combo.setCurrentText(str(self.settings.get(key, default)))
        combo.currentTextChanged.connect(lambda v, k=key: self._save(k, v))
        return lab, combo

    def _save(self, key: str, value) -> None:
        self.settings.set(key, value)
