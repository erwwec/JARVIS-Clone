# -*- coding: utf-8 -*-
"""Floating JARVIS controls for quick settings, voice and active requests."""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QLinearGradient, QPainter,
                           QPen, QRadialGradient)
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

from .icons import icon_pixmap


class OverlayPill(QWidget):
    toggled = Signal()
    shortcut_clicked = Signal()
    menu_clicked = Signal()
    mic_clicked = Signal()

    def __init__(self, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowTitle("JARVIS · Плавающая панель")
        self._wayland = QApplication.platformName().startswith("wayland")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(172, 46)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self._hovered = ""
        self._waiting = False
        self.accent = QColor(accent)
        self._level = 0.0
        self._target = 0.0
        self._t = 0.0
        self._drag_start: QPoint | None = None
        self._moved = False
        self._speaking = False
        self._listening = False
        self._eye = False
        self._gear_icon = icon_pixmap("chrome_sun", "#bdbdd0", 18)
        self._stop_icon = icon_pixmap("stop", "#e8deff", 18)
        self._mic_icon = icon_pixmap("mic_off", "#bdbdd0", 18)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    @property
    def eye_enabled(self):
        return self._eye

    def enable_animation(self, enabled):
        if enabled:
            self._timer.start(33)
        else:
            self._timer.stop()
            self.update()

    def set_accent(self, color: str) -> None:
        self.accent = QColor(color)
        self.update()

    def set_level(self, level: float) -> None:
        self._target = max(0.0, min(1.0, level))
        if not self._timer.isActive():
            self._level = self._target
            self.update()

    def set_waiting(self, value: bool):
        self._waiting = value
        self.update()

    def set_speaking(self, value: bool) -> None:
        self._speaking = value
        self.update()

    def set_listening(self, value: bool) -> None:
        self._listening = value
        self.update()

    def set_eye(self, value: bool) -> None:
        self._eye = bool(value)
        self.update()

    def _tick(self) -> None:
        if not (self._listening or self._speaking):
            return
        self._t += 0.08
        self._level += (self._target - self._level) * 0.25
        if not self._listening:
            self._target = 0.0
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(10, 10, 14, 238))
        p.drawRoundedRect(QRectF(1, 2, w - 2, h - 4), (h - 4) / 2, (h - 4) / 2)

        # orb — click opens / hides the main window
        cx, cy, r = 27, h / 2, 13
        halo = QRadialGradient(cx, cy, r * 2.2)
        halo.setColorAt(0, QColor(self.accent.red(), self.accent.green(), self.accent.blue(), 150))
        halo.setColorAt(1, QColor(self.accent.red(), self.accent.green(), self.accent.blue(), 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(cx - r * 2.2, cy - r * 2.2, r * 4.4, r * 4.4))
        grad = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
        grad.setColorAt(0, QColor("#b9a6ff"))
        grad.setColorAt(0.45, self.accent)
        grad.setColorAt(1, QColor("#0c0a1a"))
        p.setBrush(grad)
        p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 70), 0.8))
        for i in range(3):
            rr = r * (0.4 + i * 0.22)
            p.drawEllipse(QRectF(cx - rr, cy - rr * 0.65, rr * 2, rr * 1.3))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 8, 24, 190))
        p.drawEllipse(QRectF(cx - r * 0.28, cy - r * 0.34, r * 0.56, r * 0.68))

        # Keep each shortcut identifiable while the microphone is idle.
        p.setPen(Qt.NoPen)
        area = {"orb": (9, 48), "shortcut": (55, 92), "mic": (99, 140), "menu": (141, 166)}
        if self._hovered in area:
            left, right = area[self._hovered]
            p.setBrush(QColor(255, 255, 255, 21))
            p.drawRoundedRect(QRectF(left, 7, right - left, h - 14), 13, 13)
        p.drawPixmap(64, int(cy) - 9, self._stop_icon if self._waiting else self._gear_icon)

        # equalizer
        bars = 4
        base_x = 108
        max_h = h * 0.42
        if not (self._speaking or self._listening):
            p.drawPixmap(110, int(cy) - 9, self._mic_icon)
        else:
            for i in range(bars):
                phase = self._t * 2.0 + i * 1.3
                amp = 0.22 + 0.10 * math.sin(phase)
                if self._speaking:
                    amp += 0.24 + 0.19 * math.sin(phase * 1.8)
                amp += self._level * 0.9 * (0.55 + 0.45 * math.sin(phase * 0.7 + 1.0))
                amp = max(0.12, min(1.0, amp))
                bh = max_h * amp
                x = base_x + i * 7
                p.setBrush(QColor(self.accent.red(), self.accent.green(), self.accent.blue(),
                                  150 + int(105 * amp)))
                p.drawRoundedRect(QRectF(x, cy - bh / 2, 4, bh), 2, 2)

        # dots — context menu
        p.setBrush(QColor("#c8c8d6"))
        for dx in (-6, 0, 6):
            p.drawEllipse(QRectF(150 + dx - 1.7, cy - 1.7, 3.4, 3.4))
        p.end()

    # -- interaction ------------------------------------------------------
    def _zone(self, x: int) -> str:
        if x < 52:
            return "orb"
        if x < 96:
            return "shortcut"
        if x < 145:
            return "mic"
        return "menu"

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self._drag_start = e.globalPosition().toPoint()
            self._drag_origin = self.pos()
            self._moved = False
            e.accept()

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            zone = self._zone(event.pos().x())
            hints = {
                "orb": "Показать / скрыть JARVIS",
                "shortcut": "Отменить запрос ИИ" if self._waiting else "Быстрые настройки",
                "mic": "Завершить запись" if self._listening else "Голосовой ввод",
                "menu": "Новый диалог, режим ответов и другие действия",
            }
            QToolTip.showText(event.globalPos(), hints[zone], self)
            return True
        return super().event(event)

    def leaveEvent(self, event):
        self._hovered = ""
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, e) -> None:
        zone = self._zone(e.position().x())
        if self._hovered != zone:
            self._hovered = zone
            self.update()
        if self._drag_start is not None and (e.buttons() & Qt.LeftButton):
            offset = e.globalPosition().toPoint() - self._drag_start
            if offset.manhattanLength() > 4:
                if self._wayland:
                    if not self._moved and self.windowHandle():
                        self.windowHandle().startSystemMove()
                else:
                    self.move(self._drag_origin + offset)
                self._moved = True
            e.accept()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            zone = self._zone(e.position().x())
            self._drag_start = None
            if not self._moved:
                if zone == "shortcut":
                    self.shortcut_clicked.emit()
                elif zone == "menu":
                    self.menu_clicked.emit()
                elif zone == "mic":
                    self.mic_clicked.emit()
                else:
                    self.toggled.emit()
            e.accept()

    def place_default(self) -> None:
        if not self._wayland:
            screen = QApplication.primaryScreen().availableGeometry()
            self.move(screen.center().x() - self.width() // 2, screen.y() + 6)
