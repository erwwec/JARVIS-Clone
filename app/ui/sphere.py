# -*- coding: utf-8 -*-
"""Animated wireframe sphere with the JARVIS violet glow."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class SphereWidget(QWidget):
    def __init__(self, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.accent = QColor(accent)
        self._t = 0.0
        self._active = True
        self._reduced = False
        self._voice_state = "idle"
        self._level = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        rnd = random.Random(7)
        self._wobble = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, math.tau))
                        for _ in range(2000)]
        self._lat_lines = 45
        self._lon_lines = 55
        self._lat_steps = 72
        self._lon_steps = 64

    def set_voice_state(self, state):
        self._voice_state = state
        self.update()

    def set_level(self, level):
        self._level = level

    def set_accent(self, color: str) -> None:
        self.accent = QColor(color)
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = active
        if not active:
            self._timer.stop()
        elif not self._reduced:
            self._timer.start(33)

    def set_reduced(self, reduced: bool) -> None:
        self._reduced = bool(reduced)
        if self._reduced:
            self._timer.stop()
        elif self._active:
            self._timer.start(33)

    def _tick(self) -> None:
        self._t += {"listening": 0.013, "speaking": 0.021}.get(self._voice_state, 0.006)
        self.update()

    def _project(self, theta: float, phi: float, radius: float, i: int):
        wob = self._wobble[i % len(self._wobble)]
        rr = radius * (1.0 + 0.003 * math.sin(self._t * 2.0 + wob[2] + theta * 3.0))
        x = rr * math.sin(theta) * math.cos(phi)
        y = rr * math.cos(theta)
        z = rr * math.sin(theta) * math.sin(phi)
        rot = self._t * 1.15
        xr = x * math.cos(rot) - z * math.sin(rot)
        zr = x * math.sin(rot) + z * math.cos(rot)
        tilt = 0.08 + 0.02 * math.sin(self._t * 0.7)
        yr = y * math.cos(tilt) - zr * math.sin(tilt)
        zr2 = y * math.sin(tilt) + zr * math.cos(tilt)
        cx, cy = self.width() / 2, self.height() / 2
        scale = min(self.height(), self.width()) * 0.44
        depth = 1.0 + 0.03 * (zr2 / max(radius, 1e-6))
        return QPointF(cx + xr * scale / depth, cy + yr * scale / depth), zr2 / max(radius, 1e-6)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if w < 20 or h < 20:
            return
        # soft halo behind the wireframe
        grad = QRadialGradient(w / 2, h / 2, max(w, h) * 0.55)
        c = QColor(self.accent)
        c.setAlpha({"listening": 23, "speaking": 32}.get(self._voice_state, 8))
        grad.setColorAt(0.0, c)
        c2 = QColor(self.accent)
        c2.setAlpha(0)
        grad.setColorAt(1.0, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRect(self.rect())

        radius = 1.0
        if self._voice_state == "listening":
            radius += 0.025 + 0.055 * self._level
        elif self._voice_state == "speaking":
            radius += 0.025 * math.sin(self._t * 13)
        base = QColor(self.accent)
        for li in range(self._lat_lines):
            theta = math.pi * (li + 0.5) / self._lat_lines
            path = QPainterPath()
            for si in range(self._lat_steps + 1):
                phi = math.tau * si / self._lat_steps
                pt, z = self._project(theta, phi, radius, li * 97 + si)
                if si == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            col = QColor(base).lighter(115)
            alpha = int(155 + 26 * math.sin(li * 1.7 + self._t))
            col.setAlpha(max(95, min(180, alpha)))
            p.setPen(QPen(col, 0.75))
            p.drawPath(path)

        for li in range(self._lon_lines):
            phi = math.tau * li / self._lon_lines
            path = QPainterPath()
            for si in range(self._lon_steps + 1):
                theta = math.pi * si / self._lon_steps
                pt, z = self._project(theta, phi, radius, 500 + li * 61 + si)
                if si == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            col = QColor(base).lighter(115)
            col.setAlpha(150)
            p.setPen(QPen(col, 0.75))
            p.drawPath(path)
        p.end()
