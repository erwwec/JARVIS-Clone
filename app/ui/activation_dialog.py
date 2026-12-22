"""Device activation. Request export is an explicit, local action."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout)

from core.activation import install, request_data
from core.build_info import ACTIVATION_BOT
from core.settings import SettingsError, atomic_write
from core.signatures import SignatureError
from ui.widgets import qss


class ActivationDialog(QDialog):
    def __init__(self, hwid: str):
        super().__init__()
        self.hwid = hwid
        self.setWindowTitle("Активация JARVIS для Windows")
        self.setMinimumWidth(500)
        self.setStyleSheet(qss("#6436ff", 0) + "QDialog { background: #141419; }")
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 20)
        heading = QLabel("АКТИВАЦИЯ JARVIS")
        heading.setObjectName("PageTitle")
        box.addWidget(heading)
        info = QLabel("Сохраните запрос и отправьте его боту активации. Полученный файл лицензии откройте здесь. "
                      "Для переноса на другой компьютер создайте запрос на новом ПК и передайте его боту через /reset.")
        info.setWordWrap(True)
        box.addWidget(info)
        fingerprint = QLineEdit(hwid)
        fingerprint.setReadOnly(True)
        fingerprint.setToolTip("Псевдоним устройства. Его можно скопировать для поддержки.")
        box.addWidget(fingerprint)
        self.details = QCheckBox("Включить имя компьютера и версию Windows в запрос")
        box.addWidget(self.details)
        actions = QHBoxLayout()
        export = QPushButton("Сохранить запрос")
        export.clicked.connect(self._export)
        actions.addWidget(export)
        if ACTIVATION_BOT:
            bot = QPushButton("Открыть бота")
            bot.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://t.me/" + ACTIVATION_BOT)))
            actions.addWidget(bot)
        button = QPushButton("Импортировать лицензию")
        button.setObjectName("Accent")
        button.clicked.connect(self._import)
        actions.addWidget(button)
        box.addLayout(actions)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        box.addWidget(self.status)

    def _export(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Запрос активации",
                                                 "JARVIS.jarvis-request", "Запрос (*.jarvis-request)")
        if filename:
            from pathlib import Path
            try:
                data = request_data(self.hwid, self.details.isChecked())
                atomic_write(Path(filename), json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
                self.status.setText("Запрос сохранён. Отправьте файл боту активации.")
            except SettingsError as error:
                self.status.setText(str(error))

    def _import(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Лицензия JARVIS", "",
                                                 "Лицензия (*.jarvis-license);;Все файлы (*)")
        if filename:
            try:
                with open(filename, "rb") as source:
                    install(source.read(32769), self.hwid)
            except (OSError, SettingsError, SignatureError) as error:
                self.status.setText(str(error))
            else:
                self.accept()
