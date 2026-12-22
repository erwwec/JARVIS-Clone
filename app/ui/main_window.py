# -*- coding: utf-8 -*-
"""Main window: rail, pages, right sphere panel, window chrome."""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
                               QMenu)

from . import widgets
from .icons import application_icon, icon_pixmap
from .sphere import SphereWidget
from .quick_settings import QuickSettings
from .widgets import AnimatedStack, IconButton, ToggleSwitch, qss


class MainWindow(QWidget):
    appearance_changed = Signal(str, str, int)
    quick_changed = Signal(str, object)
    toggle_pill = Signal()
    close_requested = Signal()
    minimize_requested = Signal()
    shown = Signal()

    def __init__(self, settings, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._accent = accent
        self._bg = str(settings.get("background_color", "#020204"))
        self._radius = int(settings.get("ui_window_corner_radius", 8))
        self._transparency = max(0, min(100, int(settings.get("glass_transparency", 60))))
        self._blur = 0
        self.blur_available = False
        self._drag_offset: QPoint | None = None
        self._maximized = False
        self._hyprland_maximized = None
        self.setWindowTitle("JARVIS Interface")
        self.setWindowIcon(application_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(760, 420)
        self.resize(839, 443)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self._wayland = QGuiApplication.platformName().startswith("wayland")
        if not self._wayland:
            self.move(screen.center() - self.rect().center())

        self._build_ui()
        self.apply_theme(accent, self._bg, self._radius)

    # ------------------------------------------------------------------ ui
    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(7)

        # rail ----------------------------------------------------------
        self.rail = QWidget()
        self.rail.setObjectName("Rail")
        self.rail.setFixedWidth(48)
        rail = QVBoxLayout(self.rail)
        self.rail_layout = rail
        rail.setContentsMargins(0, 12, 0, 10)
        rail.setSpacing(13)
        rail.setAlignment(Qt.AlignHCenter)

        self.logo = IconButton("logo_mark", "#eeeeef", 34, "#252525")
        self.logo.setFixedSize(36, 36)
        self.logo.enable_animation(bool(self.settings.get("animations_enabled", True)))
        self.logo.setToolTip("JARVIS PRO")
        self.logo.clicked.connect(lambda: self.show_page(0))
        rail.addWidget(self.logo, 0, Qt.AlignHCenter)
        rail.addSpacing(18)

        self.rail_buttons: list[IconButton] = []
        specs = [("rail_home", "Главная"), ("rail_commands", "Команды"), ("rail_gear", "Настройки"), ("rail_history", "История")]
        for i, (icon, tip) in enumerate(specs):
            b = IconButton(icon, "#dedede", 23, "", solid="#383838")
            b.setFixedSize(36, 36)
            b.enable_animation(bool(self.settings.get("animations_enabled", True)))
            b.set_active_style("#e4e4e7", "#161618")
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, idx=i: self.show_page(idx))
            rail.addWidget(b, 0, Qt.AlignHCenter)
            self.rail_buttons.append(b)
        rail.addStretch(1)
        self.profile = IconButton("rail_user", "#dedede", 23, "", solid="#383838")
        self.profile.setFixedSize(36, 36)
        self.profile.enable_animation(bool(self.settings.get("animations_enabled", True)))
        self.profile.set_active_style("#e4e4e7", "#161618")
        self.profile.setToolTip("Профиль")
        rail.addWidget(self.profile, 0, Qt.AlignHCenter)
        root.addWidget(self.rail)

        # content --------------------------------------------------------
        content = QWidget()
        self.content = content
        content.setObjectName("HomeContent")
        content.setStyleSheet("QWidget#HomeContent { background: transparent; }")
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        head = QWidget()
        self.head = head
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 6, 10, 2)
        brand = QLabel("JARVIS PRO")
        self.brand = brand
        brand.setObjectName("Brand")
        hl.addWidget(brand)
        hl.addStretch(1)
        self.pill_hint = QLabel("Джарвис слушает: «Джарвис»")
        self.pill_hint.setObjectName("Dim")
        self.pill_hint.hide()
        hl.addWidget(self.pill_hint)
        self.other_controls = QWidget(self)
        control_row = QHBoxLayout(self.other_controls)
        control_row.setContentsMargins(0, 0, 0, 0)
        control_row.setSpacing(0)
        self._chrome_buttons = []
        for icon, action in (("chrome_sun", self._open_quick_settings), ("minimize", self.minimize_requested.emit),
                             ("expand_diagonal", self.toggle_maximize), ("close", self.close_requested.emit)):
            button = IconButton(icon, "#cfcfdc", 18, "#252525")
            button.enable_animation(bool(self.settings.get("animations_enabled", True)))
            button.clicked.connect(action)
            self._chrome_buttons.append(button)
            control_row.addWidget(button)
        self.other_controls.hide()
        cv.addWidget(head)

        self.stack = AnimatedStack(lambda: bool(self.settings.get("animations_enabled", True)))
        self.stack.setObjectName("MainStack")
        self.stack.setStyleSheet("QStackedWidget#MainStack { background: transparent; }")
        cv.addWidget(self.stack, 1)
        root.addWidget(content, 1)

        # right sphere panel ---------------------------------------------
        self.right = QFrame()
        self.right.setObjectName("RightPanel")
        self.right.setMinimumWidth(245)
        self.right.setFixedWidth(max(245, int((self.width() - 16) * 0.32)))
        rv = QVBoxLayout(self.right)
        rv.setContentsMargins(0, 12, 14, 10)
        rv.setSpacing(0)
        ctrl = QHBoxLayout()
        ctrl.setContentsMargins(0, 0, 0, 0)
        ctrl.addStretch(1)
        self.btn_settings = IconButton("chrome_sun", "#cfcfdc", 19, "#252525")
        self.btn_settings.clicked.connect(self._open_quick_settings)
        self.btn_min = IconButton("minimize", "#cfcfdc", 18, "#252525")
        self.btn_min.clicked.connect(self.minimize_requested.emit)
        self.btn_max = IconButton("expand_diagonal", "#cfcfdc", 18, "#252525")
        self.btn_max.clicked.connect(self.toggle_maximize)
        self.btn_close = IconButton("close", "#cfcfdc", 18, "#252525")
        self.btn_close.clicked.connect(self.close_requested.emit)
        for b in (self.btn_settings, self.btn_min, self.btn_max, self.btn_close):
            b.enable_animation(bool(self.settings.get("animations_enabled", True)))
            self._chrome_buttons.append(b)
            ctrl.addWidget(b)
        rv.addLayout(ctrl)
        self.sphere = SphereWidget(self._accent)
        rv.addWidget(self.sphere, 1)
        foot = QLabel("BY AMBIONYS")
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet("color: rgba(255,255,255,0.22); font-size: 9px; letter-spacing: 2px;")
        rv.addWidget(foot)
        root.addWidget(self.right, 0)
        root.setStretchFactor(content, 3)
        root.setStretchFactor(self.right, 2)


    # -------------------------------------------------------------- pages
    def _open_quick_settings(self) -> None:
        if not hasattr(self, "quick"):
            self.quick = QuickSettings(self.settings, self)
            self.quick.changed.connect(self.quick_changed.emit)
            for toggle in self.quick.findChildren(ToggleSwitch):
                toggle.enable_animation(bool(self.settings.get("animations_enabled", True)))
        if self.quick.isVisible():
            self.quick.hide()
            return
        pos = self.content.mapToGlobal(QPoint(0, self.head.height() + 12))
        self.quick.set_blur_available(self.blur_available)
        self.quick.sync()
        self.quick.move(pos)
        self.quick.show()

    def set_pages(self, pages: list[QWidget], icons: list[str] | None = None) -> None:
        for page in pages:
            self.stack.addWidget(page)
        if icons:
            for btn, icon in zip(self.rail_buttons, icons):
                btn.set_icon(icon)
        self.show_page(0)
        self.set_animation_enabled(bool(self.settings.get("animations_enabled", True)))

    def show_page(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.right.setVisible(index == 0)
            self._style_home_content(index == 0)
            self.sphere.set_active(index == 0)
            self.brand.setVisible(index == 0)
            self.other_controls.setVisible(index != 0)
            self.head.setFixedHeight(40 if index == 0 else 0)
            self._position_controls()
            self.profile.set_active(index == 4)
            for i, b in enumerate(self.rail_buttons):
                b.set_active(i == index)

    def set_background_blur(self, percent):
        self._blur = max(0, min(100, int(percent))) if self.blur_available else 0
        self._style_panels()
        self.update()

    def _style_panels(self):
        # Subtle panel tints add definition without covering the glass surface.
        tint = round(50 * (1 - self._transparency / 100) * (1 - 0.50 * self._blur / 100))
        self.right.setStyleSheet(
            f"QFrame#RightPanel {{ background: rgba(19,19,26,{tint});"
            f" border: 1px solid rgba(255,255,255,0.10); border-radius: {self._radius + 16}px; }}"
        )
        self._style_home_content(self.stack.currentIndex() == 0)

    def _style_home_content(self, home: bool) -> None:
        if home:
            tint = round(48 * (1 - self._transparency / 100) * (1 - 0.50 * self._blur / 100))
            self.content.setStyleSheet(
                f"QWidget#HomeContent {{ background: rgba(19,19,26,{tint});"
                " border: 1px solid rgba(255,255,255,0.10); border-radius: 22px; }"
            )
        else:
            self.content.setStyleSheet("QWidget#HomeContent { background: transparent; }")

    def _position_controls(self) -> None:
        self.other_controls.adjustSize()
        self.other_controls.move(max(0, self.width() - self.other_controls.width() - 17), 13)
        self.other_controls.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "other_controls"):
            self._position_controls()
        if hasattr(self, "rail_layout"):
            self.rail_layout.setSpacing(int(max(16, min(55, 16 + (self.height() - 443) * 0.085))))
        if hasattr(self, "right"):
            self.right.setFixedWidth(max(245, int((self.width() - 16) * 0.32)))

    def set_animation_enabled(self, enabled: bool) -> None:
        if not enabled:
            self.stack.finish_animation()
        for button in self.rail_buttons + [self.profile, self.logo] + self._chrome_buttons:
            button.enable_animation(enabled)
        for toggle in self.findChildren(ToggleSwitch):
            toggle.enable_animation(enabled)
        self.sphere.set_reduced(not enabled)

    def current_page(self) -> int:
        return self.stack.currentIndex()

    def toggle(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            if self.isMinimized():
                self.showNormal()
            else:
                self.show()
            self.raise_()
            self.activateWindow()

    def toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ------------------------------------------------------------- visual
    def apply_theme(self, accent: str, bg: str, radius: int) -> None:
        self._accent = accent
        self._bg = bg
        self._radius = radius
        if hasattr(self, "sphere"):
            self.sphere.set_accent(accent)
            self.sphere.set_reduced(not bool(self.settings.get("animations_enabled", True)))
        self.setStyleSheet(qss(accent, self._transparency))
        if hasattr(self, "stack") and hasattr(self, "right"):
            self._style_panels()
        self.update()

    def set_transparency(self, value: int) -> None:
        self._transparency = max(0, min(100, int(value)))
        self.setStyleSheet(qss(self._accent, self._transparency))
        self._style_panels()
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        base = QColor(self._bg)
        alpha = round(255 * (1 - self._transparency / 100))
        base.setAlpha(alpha)
        p.setBrush(base)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        radius = self._window_radius()
        p.drawRoundedRect(rect, radius, radius)
        # accent glow along the top edge
        grad = QLinearGradient(0, 0, self.width(), 0)
        glow = QColor(self._accent)
        glow.setAlpha(70)
        grad.setColorAt(0, QColor(0, 0, 0, 0))
        grad.setColorAt(0.35, glow)
        grad.setColorAt(0.65, glow)
        grad.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(60, 0, self.width() - 120, 2.2), 1.2, 1.2)
        p.end()

    def _window_radius(self) -> int:
        # Radius setting remains adjustable, with a softer base for the frame.
        return max(0, self._radius + 16)

    # ---------------------------------------------------------- interaction
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self._is_maximized():
            return
        handle = self.windowHandle()
        edges = Qt.Edge(0)
        if event.position().x() < 6:
            edges |= Qt.LeftEdge
        elif event.position().x() >= self.width() - 6:
            edges |= Qt.RightEdge
        if event.position().y() < 6:
            edges |= Qt.TopEdge
        elif event.position().y() >= self.height() - 6:
            edges |= Qt.BottomEdge
        if handle is not None:
            if edges and handle.startSystemResize(edges):
                return
            if not edges and handle.startSystemMove():
                return
        if not self._wayland:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

    def _is_maximized(self):
        if self._hyprland_maximized is not None:
            return self._hyprland_maximized
        return self.isMaximized()

    def _update_maximize_icon(self):
        if hasattr(self, "btn_max"):
            icon = "restore" if self._is_maximized() else "expand_diagonal"
            self.btn_max.set_icon(icon)
            self._chrome_buttons[2].set_icon(icon)

    def changeEvent(self, event):
        super().changeEvent(event)
        self._update_maximize_icon()

    def showEvent(self, event) -> None:
        # A translucent frameless window that was hidden can come back with a
        # stale DWM surface (white); force a full repaint on every show.
        super().showEvent(event)
        self.update()
        if hasattr(self, "sphere"):
            self.sphere.update()
        QTimer.singleShot(30, self.update)
        self.shown.emit()

    def closeEvent(self, event):
        event.ignore()
        self.close_requested.emit()
