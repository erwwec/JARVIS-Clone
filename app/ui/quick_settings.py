# -*- coding: utf-8 -*-
"""Compact floating panel opened by the sun icon in the window chrome."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout,
                               QWidget)

from .widgets import ToggleSwitch


class QuickSettings(QFrame):
    changed = Signal(str, object)
    dismissed = Signal()

    def __init__(self, settings, parent=None) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.settings = settings
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName("QuickSettings")
        self.setStyleSheet("""
            QFrame#QuickSettings { background: #080808; border: 1px solid rgba(255,255,255,0.09);
                                   border-radius: 20px; }
            QLabel { color: #e9e9f2; font-size: 13px; }
            QLabel#Title { font-size: 15px; font-weight: 700; letter-spacing: 1px;
                           color: #ffffff; }
        """)
        self.setFixedWidth(360)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(6)
        title = QLabel("БЫСТРЫЕ НАСТРОЙКИ")
        title.setObjectName("Title")
        box.addWidget(title)

        self.rows: list[tuple[str, ToggleSwitch]] = []
        self.sliders = {}
        toggles = (
            ("Откликаться только на «Джарвис»", "prefix_mode_enabled", False),
            ("Тихий режим", "quiet_mode", False),
            ("Поверх всех окон", "always_on_top", False),
        )
        for label, key, default in toggles:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            lab = QLabel(label)
            sw = ToggleSwitch()
            sw.setChecked(bool(settings.get(key, default)))
            sw.toggled.connect(lambda v, k=key: self._emit(k, v))
            row.addWidget(lab)
            row.addStretch(1)
            row.addWidget(sw)
            box.addLayout(row)
            self.rows.append((key, sw))

        def slider_row(label: str, key: str, value: int, lo: int = 0, hi: int = 100) -> None:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            lab = QLabel(label)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            sl.setValue(int(value))
            sl.setFixedWidth(84)
            value_label = QLabel(f"{int(value)}%")
            value_label.setFixedWidth(42)
            value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            sl.valueChanged.connect(lambda v: value_label.setText(f"{v}%"))
            self.sliders[key] = (sl, value_label)
            sl.valueChanged.connect(lambda v, k=key: self._emit(k, v))
            row.addWidget(lab)
            row.addStretch(1)
            row.addWidget(sl)
            row.addWidget(value_label)
            box.addLayout(row)

        slider_row("Громкость", "tts_volume", int(float(settings.get("tts_volume", 1.0)) * 100))
        slider_row("Блюр фона", "background_blur", int(settings.get("background_blur", 7)))
        slider_row("Прозрачность", "glass_transparency", int(settings.get("glass_transparency", 60)))
        self.sliders["glass_transparency"][0].setToolTip("0% — непрозрачный фон, 100% — прозрачный")

    def set_blur_available(self, available):
        slider, label = self.sliders["background_blur"]
        slider.setEnabled(available)
        hint = ("Подмешивает размытие Hyprland к фону JARVIS. Радиус задаётся в композиторе."
                if available else "Размытие в текущем композиторе недоступно или выключено.")
        slider.setToolTip(hint)
        label.setToolTip(hint)

    def _emit(self, key: str, value) -> None:
        if key == "tts_volume" and isinstance(value, (int, float)):
            value = float(value) / 100.0
        self.settings.set(key, value)
        self.changed.emit(key, value)

    def sync(self) -> None:
        for key, widget in self.rows:
            widget.blockSignals(True)
            widget.setChecked(bool(self.settings.get(key, False)))
            widget.blockSignals(False)
        for key, (slider, value_label) in self.sliders.items():
            value = self.settings.get(key, {"tts_volume": 1.0, "background_blur": 7, "glass_transparency": 60}[key])
            slider.blockSignals(True)
            slider.setValue(int(float(value) * 100) if key == "tts_volume" else int(value))
            slider.blockSignals(False)
            value_label.setText(f"{slider.value()}%")
