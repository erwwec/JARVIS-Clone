# -*- coding: utf-8 -*-
"""Settings page wired to the persisted settings store."""
from __future__ import annotations

from pathlib import Path
import threading
import os

from core import codex_install, free_llm
from core.settings import SettingsError

from PySide6.QtCore import Qt, Signal, QUrl, QSignalBlocker
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QSpinBox, QTabWidget, QListWidget, QStackedWidget, QVBoxLayout, QWidget)

from .widgets import AnimatedStack, IconButton, ToggleSwitch


EFFORT_LABELS = {
    "none": "Без рассуждения", "minimal": "Минимальный", "low": "Низкий",
    "medium": "Средний", "high": "Высокий", "xhigh": "Очень высокий",
    "max": "Максимальный", "ultra": "Ультра", "persistent": "Длительный",
}


def _row(label: str, widget: QWidget, hint: str = "") -> QWidget:
    w = QWidget()
    box = QHBoxLayout(w)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(12)
    lab = QLabel(label)
    lab.setMinimumWidth(190)
    lab.setStyleSheet("color: #d7d7e2; font-size: 13px;")
    box.addWidget(lab)
    box.addWidget(widget, 1)
    if hint:
        h = QLabel(hint)
        h.setObjectName("Dim")
        box.addWidget(h)
    return w


def _section(title: str) -> QLabel:
    lab = QLabel(title.upper())
    lab.setObjectName("Section")
    lab.setContentsMargins(0, 14, 0, 2)
    return lab


class SettingsPage(QWidget):
    appearance_changed = Signal(str, str, int)
    setting_changed = Signal(str, object)
    report_error_requested = Signal()
    router_test_result = Signal(bool, str)
    codex_state = Signal(str, str)
    codex_models_received = Signal(object, str)

    def __init__(self, settings, store, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.store = store
        self._accent = accent
        self.router_test_result.connect(self._router_test_done)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 24, 16)
        layout.setSpacing(16)
        sidebar = QVBoxLayout()
        sidebar.setSpacing(12)
        title = QLabel("НАСТРОЙКИ")
        title.setObjectName("PageTitle")
        title.setStyleSheet("color: #dedede; font-size: 24px; font-weight: 600;")
        sidebar.addWidget(title)
        self.sections = QListWidget()
        self.sections.setFixedWidth(174)
        self.sections.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sections.setStyleSheet("""
            QListWidget { border: none; border-right: 1px solid #444; padding-right: 20px; }
            QListWidget::item { color: #a3a3a3; font-size: 14px; border-radius: 11px; padding: 11px 10px; min-height: 20px; }
            QListWidget::item:hover { background: #262626; color: #eeeeee; }
            QListWidget::item:selected { background: #353535; color: #f4f4f4; }
        """)
        self.pages = AnimatedStack(lambda: bool(self.settings.get("animations_enabled", True)))
        names = ("Озвучка", "Нейросеть", "Система", "Распознавание", "Дизайн", "Режимы", "ТГ-бот", "Прочее")
        parts = {name: QWidget() for name in names}
        for name, page in parts.items():
            box = QVBoxLayout(page)
            box.setContentsMargins(8, 8, 8, 8)
            box.setSpacing(8)
        self._split_sections(self._interface_tab(), parts, {
            "ТЕМА": "Дизайн", "ПОВЕДЕНИЕ": "Система", "РЕЖИМ ОТВЕТОВ": "Режимы"})
        self._split_sections(self._voice_tab(), parts, {
            "МИКРОФОН": "Распознавание", "РАСПОЗНАВАНИЕ": "Распознавание",
            "РЕЖИМЫ": "Режимы", "СИНТЕЗ РЕЧИ": "Озвучка"})
        self.quiet = ToggleSwitch()
        self.quiet.setChecked(bool(self.settings.get("quiet_mode", False)))
        self.quiet.toggled.connect(lambda v: self._set("quiet_mode", v))
        parts["Режимы"].layout().addWidget(_row("Тихий режим", self.quiet))
        parts["Система"].layout().addWidget(self._commands_tab())
        for page in parts.values():
            page.layout().addStretch(1)
        parts["Нейросеть"] = self._ai_tab()
        parts["ТГ-бот"] = self._tg_tab()
        parts["Прочее"] = self._about_tab()
        for name in names:
            self.sections.addItem(name)
            self.pages.addWidget(self._wrap(parts[name]))
        self.sections.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.sections.currentRowChanged.connect(self._maybe_load_codex_models)
        self.sections.setCurrentRow(0)
        sidebar.addWidget(self.sections, 1)
        layout.addLayout(sidebar)
        layout.addWidget(self.pages, 1)

    def _split_sections(self, page, targets, mapping) -> None:
        """Move existing controls into named pages without changing their handlers."""
        source = page.layout()
        target = None
        while source.count():
            item = source.takeAt(0)
            widget = item.widget()
            if widget is None:
                continue
            if isinstance(widget, QLabel) and widget.objectName() == "Section":
                name = mapping.get(widget.text())
                target = targets[name].layout() if name else None
            if target is not None:
                target.addWidget(widget)

    def sync_setting(self, key: str, value) -> None:
        """Keep duplicate controls in sync with the quick panel and composer."""
        toggles = {"prefix_mode_enabled": self.prefix_mode, "quiet_mode": self.quiet,
                   "always_on_top": self.on_top, "animations_enabled": self.anim}
        toggle = toggles.get(key)
        if toggle is not None and toggle.isChecked() != bool(value):
            previous = toggle.blockSignals(True)
            toggle.setChecked(bool(value))
            toggle.blockSignals(previous)
            toggle._set_progress(float(bool(value)))
        if key == "glass_transparency" and self.transparency.value() != int(value):
            previous = self.transparency.blockSignals(True)
            self.transparency.setValue(int(value))
            self.transparency.blockSignals(previous)
        if key == "home_mode":
            idx = self.mode_combo.findData(value)
            if idx >= 0 and self.mode_combo.currentIndex() != idx:
                previous = self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(idx)
                self.mode_combo.blockSignals(previous)

    def finish_animations(self) -> None:
        self.pages.finish_animation()

    def _wrap(self, inner: QWidget) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(inner)
        return scroll

    # -- interface --------------------------------------------------------
    def _interface_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(8)
        box.addWidget(_section("Тема"))

        color_row = QWidget()
        cr = QHBoxLayout(color_row)
        cr.setContentsMargins(0, 0, 0, 0)
        self.accent_edit = QLineEdit(str(self.settings.get("accent_color", "#6436ff")))
        self.accent_edit.setFixedWidth(120)
        self.accent_edit.editingFinished.connect(self._apply_accent)
        swatches = QHBoxLayout()
        for col in ("#6436ff", "#7c4dff", "#00c2ff", "#00e0a4", "#ff3d81", "#ff8a3d", "#e8e8f2"):
            b = QPushButton()
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background: {col}; border-radius: 13px; border: 1px solid rgba(255,255,255,0.25);")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=col: self._pick_accent(c))
            swatches.addWidget(b)
        pick = QPushButton("Палитра…")
        pick.clicked.connect(self._accent_dialog)
        cr.addWidget(QLabel("Акцент"))
        cr.addWidget(self.accent_edit)
        cr.addSpacing(10)
        cr.addLayout(swatches)
        cr.addWidget(pick)
        cr.addStretch(1)
        box.addWidget(color_row)

        self.bg_edit = QLineEdit(str(self.settings.get("background_color", "#020204")))
        self.bg_edit.setFixedWidth(120)
        self.bg_edit.editingFinished.connect(self._apply_appearance)
        box.addWidget(_row("Фон", self.bg_edit))

        self.radius = QSpinBox()
        self.radius.setRange(0, 24)
        self.radius.setValue(int(self.settings.get("ui_window_corner_radius", 8)))
        self.radius.valueChanged.connect(self._apply_appearance)
        box.addWidget(_row("Радиус окна", self.radius, "px"))

        self.transparency = QSlider(Qt.Horizontal)
        self.transparency.setRange(0, 100)
        self.transparency.setValue(int(self.settings.get("glass_transparency", 60)))
        self.transparency.setToolTip("0% — непрозрачный фон, 100% — прозрачный")
        self.transparency.valueChanged.connect(lambda value: self._set("glass_transparency", value))
        box.addWidget(_row("Прозрачность", self.transparency))

        box.addWidget(_section("Поведение"))
        self.on_top = ToggleSwitch()
        self.on_top.setChecked(bool(self.settings.get("always_on_top", False)))
        self.on_top.toggled.connect(lambda v: self._set("always_on_top", v))
        box.addWidget(_row("Поверх всех окон", self.on_top))

        self.anim = ToggleSwitch()
        self.anim.setChecked(bool(self.settings.get("animations_enabled", True)))
        self.anim.toggled.connect(lambda v: self._set("animations_enabled", v))
        box.addWidget(_row("Анимации", self.anim))

        self.greeting = ToggleSwitch()
        self.greeting.setChecked(bool(self.settings.get("startup_greeting_enabled", True)))
        self.greeting.toggled.connect(lambda v: self._set("startup_greeting_enabled", v))
        box.addWidget(_row("Приветствие при запуске", self.greeting))

        box.addWidget(_section("Режим ответов"))
        self.mode_combo = QComboBox()
        for label, value in (("Гибрид", "hybrid"), ("Локально", "local"), ("Онлайн", "online")):
            self.mode_combo.addItem(label, value)
        idx = self.mode_combo.findData(self.settings.get("home_mode", "hybrid"))
        self.mode_combo.setCurrentIndex(max(0, idx))
        self.mode_combo.currentIndexChanged.connect(
            lambda: self._set("home_mode", self.mode_combo.currentData()))
        box.addWidget(_row("Режим ответов", self.mode_combo))
        box.addStretch(1)
        return page

    # -- voice ------------------------------------------------------------
    def _voice_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(8)
        box.addWidget(_section("Микрофон"))

        self.mic_device = QComboBox()
        self.mic_device.addItem("Системный по умолчанию", "")
        from core.voice import input_devices
        for dev in input_devices():
            self.mic_device.addItem(dev.description(), dev.description())
        idx = self.mic_device.findData(str(self.settings.get("microphone_device", "") or ""))
        self.mic_device.setCurrentIndex(max(0, idx))
        self.mic_device.currentIndexChanged.connect(
            lambda: self._set("microphone_device", self.mic_device.currentData()))
        box.addWidget(_row("Устройство ввода", self.mic_device))

        test_row = QWidget()
        tr = QHBoxLayout(test_row)
        tr.setContentsMargins(0, 0, 0, 0)
        tr.setSpacing(12)
        self.mic_status = QLabel("Уровень сигнала не измерялся")
        self.mic_status.setObjectName("Dim")
        mic_test = QPushButton("Проверить микрофон")
        mic_test.clicked.connect(lambda: self._test_microphone(mic_test))
        tr.addWidget(mic_test)
        tr.addWidget(self.mic_status, 1)
        box.addWidget(_row("", test_row))
        self._mic_source = None

        box.addWidget(_section("Распознавание"))

        self.model_path = QLineEdit(str(self.settings.get("gigaam_model_path", "")))
        self.model_path.setPlaceholderText("runtime/gigaam")
        self.model_path.editingFinished.connect(lambda: self._set("gigaam_model_path", self.model_path.text().strip()))
        box.addWidget(_row("Модель GigaAM", self.model_path))

        self.sensitivity = QSlider(Qt.Horizontal)
        self.sensitivity.setRange(40, 200)
        self.sensitivity.setValue(int(self.settings.get("recognition_sensitivity", 130)))
        self.sensitivity.valueChanged.connect(lambda v: self._set("recognition_sensitivity", v))
        box.addWidget(_row("Чувствительность", self.sensitivity))

        box.addWidget(_section("Режимы"))
        self.prefix_mode = ToggleSwitch()
        self.prefix_mode.setChecked(bool(self.settings.get("prefix_mode_enabled", False)))
        self.prefix_mode.toggled.connect(lambda v: self._set("prefix_mode_enabled", v))
        box.addWidget(_row("Режим префикса", self.prefix_mode))

        self.prefix_word = QLineEdit(str(self.settings.get("prefix_word", "Джарвис")))
        self.prefix_word.editingFinished.connect(lambda: self._set("prefix_word", self.prefix_word.text().strip()))
        box.addWidget(_row("Слово-префикс", self.prefix_word))

        self.wake = QLineEdit(str(self.settings.get("ai_activation_phrase", "Джарвис")))
        self.wake.editingFinished.connect(lambda: self._set("ai_activation_phrase", self.wake.text().strip()))
        box.addWidget(_row("Фраза активации", self.wake))

        box.addWidget(_section("Синтез речи"))
        self.tts_provider = QComboBox()
        self.tts_provider.addItem("Windows SAPI (офлайн)", "sapi")
        self.tts_provider.addItem("Fish Audio", "fish")
        self.tts_provider.addItem("Piper (офлайн, отдельно)", "piper")
        idx = self.tts_provider.findData(self.settings.get("tts_provider", "builtin"))
        self.tts_provider.setCurrentIndex(max(0, idx))
        self.tts_provider.currentIndexChanged.connect(
            lambda: self._set("tts_provider", self.tts_provider.currentData()))
        box.addWidget(_row("Движок", self.tts_provider))

        self.fish_key = QLineEdit(str(self.settings.get("fish_audio_key", "")))
        self.fish_key.setEchoMode(QLineEdit.Password)
        self.fish_key.setPlaceholderText("Fish Audio API key")
        self.fish_key.editingFinished.connect(
            lambda: self._set("fish_audio_key", self.fish_key.text().strip()))
        box.addWidget(_row("API-ключ Fish", self.fish_key))

        self.fish_ref = QLineEdit(str(self.settings.get("fish_audio_reference_id", "")))
        self.fish_ref.setPlaceholderText("ID голоса ( reference_id ), необязательно")
        self.fish_ref.editingFinished.connect(
            lambda: self._set("fish_audio_reference_id", self.fish_ref.text().strip()))
        box.addWidget(_row("Голос Fish", self.fish_ref))

        self.voice_pack = QComboBox()
        from core.settings import RUNTIME_DIR
        packs = RUNTIME_DIR / "packs"
        if packs.exists():
            for p in sorted(packs.iterdir()):
                if p.is_dir():
                    self.voice_pack.addItem(p.name)
        # Previous archives could be extracted with corrupted UTF-8 names.
        # Repair a saved choice only if it maps to a real, existing pack.
        wanted = str(self.settings.get("selected_voice", "Джарвис") or "Джарвис")
        candidates = [wanted]
        for encoding in ("cp866", "cp437", "cp1251"):
            try:
                decoded = wanted.encode(encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if decoded not in candidates:
                candidates.append(decoded)
        if wanted.lower() == "jarvis":
            candidates.append("Джарвис")
        index = next((i for c in candidates if (i := self.voice_pack.findText(c)) >= 0), -1)
        if index < 0:
            index = self.voice_pack.findText("Джарвис")
        if index >= 0:
            self.voice_pack.setCurrentIndex(index)
            actual = self.voice_pack.currentText()
            if actual in candidates and actual != wanted:
                self.settings.set("selected_voice", actual)
        self.voice_pack.currentTextChanged.connect(lambda v: self._set("selected_voice", v))
        box.addWidget(_row("Голос", self.voice_pack))

        self.output_mode = QComboBox()
        for label, value in (("Текст и голос", "both"), ("Только текст", "text"), ("Только голос", "voice")):
            self.output_mode.addItem(label, value)
        idx = self.output_mode.findData(self.settings.get("voice_output_mode", "both"))
        self.output_mode.setCurrentIndex(max(0, idx))
        self.output_mode.currentIndexChanged.connect(
            lambda: self._set("voice_output_mode", self.output_mode.currentData()))
        box.addWidget(_row("Вывод", self.output_mode))

        test = QPushButton("Проверить голос")
        test.setObjectName("Accent")
        test.clicked.connect(lambda: self.setting_changed.emit("__test_voice__", "Привет. Я JARVIS, система готова."))
        box.addWidget(_row("", test))
        self.voice_status = QLabel()
        self.voice_status.setWordWrap(True)
        self.voice_status.setObjectName("Dim")
        self.voice_status.setTextFormat(Qt.PlainText)
        box.addWidget(self.voice_status)
        box.addStretch(1)
        return page

    def _test_microphone(self, button: QPushButton) -> None:
        """Record 2.5 s from the selected device and report the peak level."""
        from PySide6.QtCore import QTimer
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource
        from core.voice import pcm_samples, pick_input_device

        if self._mic_source is not None:
            return
        device = pick_input_device(str(self.settings.get("microphone_device", "") or ""))
        if device.isNull():
            self.mic_status.setText("Микрофон не найден")
            return
        fmt: QAudioFormat = device.preferredFormat()
        source = QAudioSource(device, fmt)
        io = source.start()
        if io is None:
            self.mic_status.setText("Не удалось открыть устройство")
            return
        self._mic_source = source
        button.setEnabled(False)
        self.mic_status.setText("Слушаю…")
        peak = [0.0]

        def on_read() -> None:
            import numpy as np
            data = pcm_samples(bytes(io.readAll()), fmt)
            if data.size:
                peak[0] = max(peak[0], float(np.abs(data).max()))

        io.readyRead.connect(on_read)

        def finish() -> None:
            try:
                source.stop()
            except RuntimeError:
                pass
            self._mic_source = None
            button.setEnabled(True)
            if peak[0] < 1e-4:
                self.mic_status.setText("Тишина: устройство не отдаёт сигнал")
            elif peak[0] < 0.02:
                self.mic_status.setText(f"Очень тихо (пик {peak[0]:.3f}) — проверьте уровень входа Windows")
            else:
                self.mic_status.setText(f"Сигнал есть (пик {peak[0]:.2f}) — микрофон работает")

        QTimer.singleShot(2500, finish)

    # -- telegram ---------------------------------------------------------
    def _tg_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(8)
        box.addWidget(_section("Telegram"))
        token = QLineEdit(str(self.settings.get("telegram_bot_token", "")))
        token.setEchoMode(QLineEdit.Password)
        token.setPlaceholderText("Токен бота от @BotFather")
        token.editingFinished.connect(lambda: self._set("telegram_bot_token", token.text().strip()))
        box.addWidget(_row("Токен бота", token))
        owner = QLineEdit(str(self.settings.get("telegram_owner_id", "") or ""))
        owner.setPlaceholderText("Числовой Telegram ID владельца")
        owner.editingFinished.connect(lambda: self._set("telegram_owner_id", owner.text().strip()))
        box.addWidget(_row("ID владельца", owner))
        enabled = ToggleSwitch()
        enabled.setChecked(bool(self.settings.get("telegram_enabled", False)))
        enabled.toggled.connect(lambda v: self._set("telegram_enabled", v))
        box.addWidget(_row("Включить Telegram-бота", enabled))
        hint = QLabel("Принимаются только личные сообщения от указанного ID. Бот работает в фоне.")
        hint.setWordWrap(True)
        hint.setObjectName("Dim")
        box.addWidget(hint)
        self.telegram_status = QLabel()
        self.telegram_status.setObjectName("Dim")
        self.telegram_status.setTextFormat(Qt.PlainText)
        self.telegram_status.setWordWrap(True)
        box.addWidget(self.telegram_status)
        box.addStretch(1)
        return page

    # -- ai ---------------------------------------------------------------
    def _ai_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(8)
        box.addWidget(_section("Провайдер"))
        self.provider = QComboBox()
        providers = [
            ("Free-LLM Router", "free_llm"), ("GPT", "openai"), ("DeepSeek", "deepseek"), ("Ollama (локально)", "ollama"),
            ("OpenAI (API-ключ)", "openai"), ("Anthropic (Claude)", "anthropic"),
            ("Google Gemini", "gemini"), ("OpenRouter", "openrouter"), ("Groq", "groq"),
            ("Mistral AI", "mistral"), ("Z.ai (GLM)", "zai"), ("Hugging Face", "huggingface"),
            ("Cerebras (пробный доступ)", "cerebras"), ("APINet Cloud", "apinet"),
            ("Свой API (совместимый с OpenAI)", "custom"), ("Codex CLI", "codex"),
        ]
        for label, value in providers:
            self.provider.addItem(label, value)
        idx = self.provider.findData(self.settings.get("ai_provider", "codex"))
        self.provider.setCurrentIndex(max(0, idx))
        self.provider.currentIndexChanged.connect(self._provider_changed)
        box.addWidget(_row("Сервис", self.provider))

        self.codex_controls = QWidget()
        codex_layout = QVBoxLayout(self.codex_controls)
        codex_layout.setContentsMargins(0, 0, 0, 0)
        self.codex_state.connect(self._show_codex_state)
        self.codex_button = QPushButton()
        self.codex_button.setObjectName("Accent")
        self.codex_button.clicked.connect(self._connect_codex)
        codex_layout.addWidget(_row("OpenAI Codex", self.codex_button))
        self.codex_status = QLabel()
        self.codex_status.setWordWrap(True)
        self.codex_status.setTextFormat(Qt.PlainText)
        codex_layout.addWidget(self.codex_status)
        copy_diagnostics = QPushButton("Скопировать диагностику")
        copy_diagnostics.clicked.connect(
            lambda: QApplication.clipboard().setText(self._codex_diagnostics)
        )
        self._codex_diagnostics = "Codex: проверка ещё не запускалась."
        codex_layout.addWidget(copy_diagnostics)
        hint = QLabel("JARVIS ищет Codex CLI в PATH, открывает браузер для входа в ChatGPT "
                      "и проверяет ответ. Вход подтверждаете вы сами.")
        hint.setObjectName("Dim")
        hint.setWordWrap(True)
        codex_layout.addWidget(hint)
        box.addWidget(self.codex_controls)
        if self.settings.get("codex_connected", False):
            self._show_codex_state("connected", "Codex подключён. Ответы в чате идут через ваш аккаунт ChatGPT.")
        else:
            self._show_codex_state("idle", "Codex ещё не подключён.")

        self._codex_models = []
        self._codex_catalog_loaded = False
        self.codex_models_received.connect(self._show_codex_models)
        picker = QWidget()
        picker_layout = QHBoxLayout(picker)
        picker_layout.setContentsMargins(0, 0, 0, 0)
        self.codex_model = QComboBox()
        self.codex_model.activated.connect(self._choose_codex_model)
        picker_layout.addWidget(self.codex_model, 1)
        self.refresh_models = QPushButton("Обновить")
        self.refresh_models.setToolTip("Загрузить модели и уровни рассуждения из Codex CLI")
        self.refresh_models.clicked.connect(self._load_codex_models)
        picker_layout.addWidget(self.refresh_models)
        self.codex_model_row = _row("Модель", picker)
        box.addWidget(self.codex_model_row)

        self.codex_effort = QComboBox()
        self.codex_effort.currentIndexChanged.connect(
            lambda: self._set("codex_effort", self.codex_effort.currentData() or "auto"))
        self.codex_effort_row = _row("Уровень рассуждения", self.codex_effort)
        box.addWidget(self.codex_effort_row)

        self.catalog_status = QLabel()
        self.catalog_status.setObjectName("Dim")
        self.catalog_status.setTextFormat(Qt.PlainText)
        self.catalog_status.setWordWrap(True)
        self.catalog_status.hide()
        box.addWidget(self.catalog_status)
        self._fill_codex_picker()

        self.model = QLineEdit()
        self.model.editingFinished.connect(self._save_fields)
        self.model_row = _row("Модель", self.model)
        box.addWidget(self.model_row)

        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://…/v1")
        self.base_url.editingFinished.connect(self._save_fields)
        self.base_url_row = _row("Base URL", self.base_url)
        box.addWidget(self.base_url_row)

        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.editingFinished.connect(self._save_fields)
        self.api_key_row = _row("API-ключ", self.api_key)
        box.addWidget(self.api_key_row)

        self.router_controls = QWidget()
        router_layout = QVBoxLayout(self.router_controls)
        router_layout.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("Ключ fllm-… берётся из панели роутера, а не у провайдера. Роутер должен быть запущен. Запросы отправляются облачному провайдеру.")
        hint.setWordWrap(True)
        hint.setObjectName("Dim")
        router_layout.addWidget(hint)
        row = QHBoxLayout()
        self.router_test = QPushButton("Проверить подключение")
        self.router_test.clicked.connect(self._test_router)
        row.addWidget(self.router_test)
        panel = QPushButton("Открыть панель роутера")
        panel.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("http://127.0.0.1:4000")))
        row.addWidget(panel)
        router_layout.addLayout(row)
        self.router_status = QLabel("")
        self.router_status.setWordWrap(True)
        router_layout.addWidget(self.router_status)
        box.addWidget(self.router_controls)

        self.ollama = QLineEdit(str(self.settings.get("ollama_url", "http://127.0.0.1:11434")))
        self.ollama.editingFinished.connect(lambda: self._set("ollama_url", self.ollama.text().strip()))
        self.ollama_row = _row("Ollama URL", self.ollama)
        box.addWidget(self.ollama_row)

        self.web = ToggleSwitch()
        self.web.setToolTip("Разрешить Codex искать актуальные сведения и приводить ссылки на источники")
        self.web.setChecked(bool(self.settings.get("ai_web_search_enabled", False)))
        self.web.toggled.connect(lambda v: self._set("ai_web_search_enabled", v))
        self.web_row = _row("Веб-поиск", self.web)
        box.addWidget(self.web_row)

        box.addWidget(_section("Нейро-режим"))
        self.ai_answers = ToggleSwitch()
        self.ai_answers.setChecked(bool(self.settings.get("ai_answers_enabled", True)))
        self.ai_answers.toggled.connect(lambda v: self._set("ai_answers_enabled", v))
        box.addWidget(_row("Ответы нейросети", self.ai_answers))

        self.ai_memory = ToggleSwitch()
        self.ai_memory.setChecked(bool(self.settings.get("ai_context_memory", True)))
        self.ai_memory.toggled.connect(lambda v: self._set("ai_context_memory", v))
        box.addWidget(_row("Контекстная память", self.ai_memory))

        self.access = QComboBox()
        self.access.addItems(["Запретить", "Только чтение", "Полный доступ"])
        self.access.setCurrentText(str(self.settings.get("ai_pc_access", "Запретить")))
        self.access.currentTextChanged.connect(lambda v: self._set("ai_pc_access", v))
        box.addWidget(_row("Доступ ИИ к компьютеру", self.access))

        self.show_work = ToggleSwitch()
        self.show_work.setEnabled(False)
        self.show_work.setToolTip("Настройка пока не реализована")
        self.show_work.setChecked(bool(self.settings.get("ai_show_work", True)))
        self.show_work.toggled.connect(lambda v: self._set("ai_show_work", v))
        box.addWidget(_row("Ход работы (пока недоступен)", self.show_work))

        box.addWidget(_section("Характер"))
        self.personality = QPlainTextEdit(str(self.settings.get("ai_personality_prompt", "")))
        self.personality.setFixedHeight(120)
        self.personality.textChanged.connect(
            lambda: self._set("ai_personality_prompt", self.personality.toPlainText()))
        box.addWidget(_row("Системный промпт", self.personality))
        save = QPushButton("Сохранить промпт")
        save.clicked.connect(self._save_prompt)
        box.addWidget(_row("", save))
        box.addStretch(1)
        self._shown = None
        self._provider_changed()
        return page

    def _maybe_load_codex_models(self, section):
        if section == 1 and self._shown == "codex" and not self._codex_catalog_loaded:
            self._load_codex_models()

    def _load_codex_models(self):
        if not self.refresh_models.isEnabled():
            return
        self.refresh_models.setEnabled(False)
        self.catalog_status.setText("Загружаю список моделей…")
        self.catalog_status.setVisible(self._shown == "codex")

        def work():
            try:
                self.codex_models_received.emit(codex_install.list_models(), "")
            except OSError as error:
                self.codex_models_received.emit(None, str(error))

        threading.Thread(target=work, daemon=True).start()

    def _show_codex_models(self, models, error):
        self.refresh_models.setEnabled(True)
        self._codex_catalog_loaded = models is not None
        if models is not None:
            self._codex_models = models
            self._fill_codex_picker()
        text = error or ("Codex CLI не вернул доступных моделей." if not models else "")
        self.catalog_status.setText(text)
        self.catalog_status.setVisible(bool(text) and self._shown == "codex")

    def _fill_codex_picker(self):
        selected = str(self.settings.get("ai_model_codex", "") or "")
        with QSignalBlocker(self.codex_model):
            self.codex_model.clear()
            self.codex_model.addItem("По умолчанию Codex", "")
            for model in self._codex_models:
                self.codex_model.addItem(str(model.get("displayName") or model["model"]), model["model"])
            if selected and self.codex_model.findData(selected) < 0:
                self.codex_model.addItem(selected, selected)
            self.codex_model.addItem("Указать ID модели…", None)
            self.codex_model.setCurrentIndex(self.codex_model.findData(selected))
        self._fill_codex_efforts(selected)

    def _choose_codex_model(self, index):
        selected = self.codex_model.itemData(index)
        if selected is None:
            selected, accepted = QInputDialog.getText(
                self, "Модель Codex", "ID модели", text=str(self.settings.get("ai_model_codex", "") or ""))
            if not accepted:
                self._fill_codex_picker()
                return
            selected = selected.strip()
        self._set("ai_model_codex", selected)
        self._fill_codex_picker()

    def _fill_codex_efforts(self, selected):
        model = next((m for m in self._codex_models if
                      (m["model"] == selected if selected else m.get("isDefault"))), None)
        selected_effort = str(self.settings.get("codex_effort", "auto") or "auto")
        levels = model.get("supportedReasoningEfforts", []) if model is not None else [
            {"reasoningEffort": level} for level in ("low", "medium", "high", "xhigh")]
        with QSignalBlocker(self.codex_effort):
            self.codex_effort.clear()
            self.codex_effort.addItem("Авто", "auto")
            for option in levels:
                effort = option["reasoningEffort"]
                self.codex_effort.addItem(EFFORT_LABELS.get(effort, effort), effort)
                self.codex_effort.setItemData(self.codex_effort.count() - 1, option.get("description", ""), Qt.ToolTipRole)
            index = self.codex_effort.findData(selected_effort)
            if index < 0 and model is None:
                self.codex_effort.addItem(EFFORT_LABELS.get(selected_effort, selected_effort), selected_effort)
                index = self.codex_effort.count() - 1
            self.codex_effort.setCurrentIndex(max(0, index))
        if index < 0:
            self._set("codex_effort", "auto")

    def _connect_codex(self) -> None:
        if not self.codex_button.isEnabled():
            return
        self._save_fields()
        model = str(self.settings.get("ai_model_codex", "") or "")
        effort = str(self.settings.get("codex_effort", "auto") or "auto")
        web_search = bool(self.settings.get("ai_web_search_enabled", False))
        self._show_codex_state("busy", "Проверяю, установлен ли Codex CLI…")

        def work():
            try:
                result = codex_install.connect(lambda text: self.codex_state.emit("busy", text), model,
                                               effort=effort, web_search=web_search)
            except Exception:
                result = ("error", "Не удалось подключить Codex. Повторите попытку.")
            self.codex_state.emit(*result)

        threading.Thread(target=work, daemon=True).start()

    def _show_codex_state(self, state: str, text: str) -> None:
        self.codex_status.setText(text)
        if state == "busy" and text.startswith("Проверяю, установлен"):
            self._codex_diagnostics = ""
        if state in ("busy", "connected", "error", "missing"):
            self._codex_diagnostics += text + "\n"
        self.codex_button.setEnabled(state != "busy")
        self.codex_button.setText({"busy": "Подождите…", "connected": "Проверить подключение",
                                   "idle": "Подключить Codex"}.get(state, "Повторить"))
        connected = state == "connected"
        if state in ("connected", "error", "missing") and bool(self.settings.get("codex_connected", False)) != connected:
            self._set("codex_connected", connected)
            if connected and hasattr(self, "refresh_models"):
                self._load_codex_models()

    def _save_prompt(self) -> None:
        self.settings.update({"ai_personality_prompt": self.personality.toPlainText()})
        self.setting_changed.emit("__saved__", "Промпт сохранён")

    def _provider_changed(self) -> None:
        provider = self.provider.currentData()
        try:
            # Unsaved edits belong to the service they were typed for.
            self._save_fields()
            self._set("ai_provider", provider)
        except SettingsError:
            # Keep the visible credential paired with its original provider.
            with QSignalBlocker(self.provider):
                self.provider.setCurrentIndex(self.provider.findData(self._shown or self.settings.get("ai_provider", "codex")))
            raise
        self._show_provider(provider)

    def _show_provider(self, provider: str) -> None:
        """Show only the fields this service uses, filled with its own saved values."""
        self._shown = provider
        router = provider == "free_llm"
        remote = provider not in ("ollama", "codex")
        self.base_url_row.setVisible(remote)
        self.api_key_row.setVisible(remote)
        self.base_url_row.findChild(QLabel).setText("Адрес роутера" if router else "Base URL")
        self.api_key_row.findChild(QLabel).setText("Ключ роутера" if router else "API-ключ")
        self.model_row.setVisible(provider != "codex")
        self.codex_model_row.setVisible(provider == "codex")
        self.codex_effort_row.setVisible(provider == "codex")
        self.web_row.setVisible(provider == "codex")
        self.catalog_status.setVisible(provider == "codex" and bool(self.catalog_status.text()))
        self.router_controls.setVisible(router)
        self.codex_controls.setVisible(provider == "codex")
        self.ollama_row.setVisible(provider == "ollama")
        self._router_key_unreadable = False
        self.base_url.setText(str(self.settings.get(f"ai_base_url_{provider}", "") or (free_llm.DEFAULT_URL if router else ""))
                              if remote else "")
        if router:
            try:
                self.api_key.setText(free_llm.load_key(self.settings))
            except free_llm.RouterError as exc:
                self._router_key_unreadable = True
                self.api_key.clear()
                self.router_status.setText(str(exc))
            self.api_key.setPlaceholderText("Ключ роутера fllm-…")
        else:
            self.api_key.setText(str(self.settings.get(f"{provider}_api_key", "") or "") if remote else "")
            self.api_key.setPlaceholderText("")
        default_model = {"free_llm": "auto", "codex": ""}.get(provider, self.settings.get("ai_model", ""))
        self.model.setText(str(self.settings.get(self._model_key(provider), default_model) or default_model))
        if provider == "codex":
            self._maybe_load_codex_models(self.sections.currentRow())

    @staticmethod
    def _model_key(provider: str) -> str:
        return "ai_model_" + ("ollama_local" if provider == "ollama" else provider)

    def _save_fields(self) -> None:
        """Save edited fields to the service they are shown for; untouched values stay as saved."""
        provider = self._shown
        if provider is None:
            return
        if provider != "codex" and self.model.isModified():
            self._save_model()
        if self.base_url_row.isVisibleTo(self) and self.base_url.isModified():
            self._set(f"ai_base_url_{provider}", self.base_url.text().strip())
            self.base_url.setModified(False)
        if self.api_key_row.isVisibleTo(self) and self.api_key.isModified():
            self._save_key()

    def _save_model(self) -> None:
        self._set(self._model_key(self._shown), self.model.text().strip())
        self.model.setModified(False)

    def _save_key(self) -> bool:
        provider = self._shown
        if provider == "free_llm":
            if self._router_key_unreadable and not self.api_key.text().strip():
                return False
            try:
                free_llm.save_key(self.settings, self.api_key.text())
                self._router_key_unreadable = False
            except free_llm.RouterError as exc:
                self.router_status.setText(str(exc))
                return False
        else:
            self._set(f"{provider}_api_key", self.api_key.text().strip())
        self.api_key.setModified(False)
        return True

    def _test_router(self) -> None:
        self._save_model()
        self._set("ai_base_url_free_llm", self.base_url.text().strip())
        if not self._save_key():
            return
        base, key = self.base_url.text().strip(), self.api_key.text().strip()
        self.router_test.setEnabled(False)
        self.router_status.setText("Проверяю подключение…")
        def work():
            try:
                free_llm.check(base, key)
                self.router_test_result.emit(True, "Роутер ответил. Отправьте сообщение в чате, чтобы проверить модель и ключи провайдеров.")
            except free_llm.RouterError as exc:
                self.router_test_result.emit(False, str(exc))
        threading.Thread(target=work, daemon=True).start()

    def _router_test_done(self, ok: bool, message: str) -> None:
        self.router_test.setEnabled(True)
        self.router_status.setText(message)

    # -- commands ---------------------------------------------------------
    def _commands_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(8)
        box.addWidget(_section("Распознавание команд"))
        self.fuzzy = QSlider(Qt.Horizontal)
        self.fuzzy.setRange(50, 100)
        self.fuzzy.setValue(int(self.settings.get("fuzzy_recognition_percent", 100)))
        self.fuzzy.valueChanged.connect(lambda v: self._set("fuzzy_recognition_percent", v))
        box.addWidget(_row("Точность совпадения", self.fuzzy, "%"))

        self.command_link = QComboBox()
        self.command_link.setEnabled(False)
        self.command_link.setToolTip("Связки пока не реализованы")
        self.command_link.addItems(["и", "и затем, потом", "затем", "потом"])
        self.command_link.setCurrentText(str(self.settings.get("command_link_word", "и затем, потом")))
        self.command_link.currentTextChanged.connect(lambda v: self._set("command_link_word", v))
        box.addWidget(_row("Связка команд", self.command_link))

        self.delay = QSpinBox()
        self.delay.setEnabled(False)
        self.delay.setToolTip("Задержка пока не реализована")
        self.delay.setRange(0, 3000)
        self.delay.setSingleStep(10)
        self.delay.setValue(int(self.settings.get("voice_command_execute_delay_ms", 30)))
        self.delay.valueChanged.connect(lambda v: self._set("voice_command_execute_delay_ms", v))
        box.addWidget(_row("Задержка выполнения", self.delay, "мс"))

        self.confirm_top = ToggleSwitch()
        self.confirm_top.setEnabled(False)
        self.confirm_top.setToolTip("Показ подтверждения поверх всех окон пока не реализован")
        self.confirm_top.setChecked(bool(self.settings.get("confirmation_on_top", False)))
        self.confirm_top.toggled.connect(lambda v: self._set("confirmation_on_top", v))
        box.addWidget(_row("Подтверждение поверх окон", self.confirm_top))

        self.sched = ToggleSwitch()
        self.sched.setEnabled(False)
        self.sched.setToolTip("Планировщик пока не реализован")
        self.sched.setChecked(bool(self.settings.get("command_scheduler_enabled", True)))
        self.sched.toggled.connect(lambda v: self._set("command_scheduler_enabled", v))
        box.addWidget(_row("Планировщик команд", self.sched))

        box.addWidget(_section("Каталог"))
        stats = QLabel(f"{self.store.total()} команд · {len(self.store.location_order)} разделов")
        stats.setObjectName("Dim")
        box.addWidget(_row("Загружено", stats))
        path = QLineEdit(str(self.store.path))
        path.setReadOnly(True)
        box.addWidget(_row("Файл", path))
        open_btn = QPushButton("Открыть папку каталога")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.path.parent))))
        box.addWidget(_row("", open_btn))
        box.addStretch(1)
        return page

    def _about_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        title = QLabel("JARVIS PRO · Windows")
        title.setStyleSheet("font-size: 22px; font-weight: 700; letter-spacing: 1px;")
        sub = QLabel("Нативный интерфейс Qt, локальный каталог команд, распознавание GigaAM и синтез Windows SAPI.")
        sub.setStyleSheet("color: rgba(235,235,245,0.6); font-size: 13px; line-height: 160%;")
        sub.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(sub)
        box.addSpacing(16)
        for name, val in (("Команд в каталоге", str(self.store.total())),
                          ("Голос", str(self.settings.get("selected_voice", "jarvis"))),
                          ("Распознавание", "GigaAM v3 (офлайн)"),
                          ("Синтез", "Windows SAPI (офлайн)")):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            k = QLabel(name)
            k.setMinimumWidth(190)
            k.setStyleSheet("color: rgba(235,235,245,0.55); font-size: 13px;")
            v = QLabel(val)
            v.setStyleSheet("font-size: 13px;")
            rl.addWidget(k)
            rl.addWidget(v)
            rl.addStretch(1)
            box.addWidget(row)
        report = QPushButton("Сообщить об ошибке")
        report.clicked.connect(self.report_error_requested.emit)
        box.addWidget(report)
        box.addStretch(1)
        foot = QLabel("BY ZEYROX · Windows")
        foot.setObjectName("Dim")
        box.addWidget(foot)
        return page

    # -- helpers ----------------------------------------------------------
    def _set(self, key: str, value, save: bool = True) -> None:
        self.settings.set(key, value, save=save)
        if key != "__saved__":
            self.setting_changed.emit(key, value)

    def _pick_accent(self, color: str) -> None:
        self.accent_edit.setText(color)
        self._apply_accent()

    def _accent_dialog(self) -> None:
        col = QColorDialog.getColor(QColor(self.accent_edit.text()), self, "Акцент")
        if col.isValid():
            self.accent_edit.setText(col.name())
            self._apply_accent()

    def _apply_accent(self) -> None:
        color = self.accent_edit.text().strip() or "#6436ff"
        self.settings.set("accent_color", color)
        self._accent = color
        self.setting_changed.emit("accent_color", color)
        self._apply_appearance()

    def _apply_appearance(self) -> None:
        self.settings.update({
            "background_color": self.bg_edit.text().strip() or "#020204",
            "ui_window_corner_radius": self.radius.value(),
        })
        self.appearance_changed.emit(
            self.accent_edit.text().strip(),
            self.bg_edit.text().strip(),
            self.radius.value(),
        )
