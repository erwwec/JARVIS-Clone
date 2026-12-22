# -*- coding: utf-8 -*-
"""Shared visual language for the clone."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QSize, QPropertyAnimation, QVariantAnimation, Property, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QSizePolicy, QWidget, QStackedWidget,
                               QGraphicsOpacityEffect)

from .icons import icon_pixmap
from pathlib import Path


def qss(accent: str, transparency: int) -> str:
    opacity = 1 - transparency / 100
    rail_alpha = round(128 * opacity)
    composer_alpha = round(158 * opacity)
    bubble_alpha = round(195 * opacity)
    muted = "rgba(235,235,245,0.55)"
    border = "rgba(255,255,255,0.07)"
    chevron = (Path(__file__).resolve().parent.parent / "assets" / "ui_chevron_down.png").as_posix()
    return f"""
    * {{ font-family: 'Segoe UI', 'Inter', sans-serif; color: #ececf3; }}
    QWidget {{ background: transparent; }}
    QWidget#Root {{ background: transparent; }}
    QWidget#Rail {{ background: rgba(30,30,38,{rail_alpha}); border: 1px solid rgba(255,255,255,0.18); border-radius: 19px; }}
    QLabel#Brand {{ color: #f2f2f7; font-size: 24px; font-weight: 600; letter-spacing: 1px; }}
    QLabel#PageTitle {{ color: #ffffff; font-size: 24px; font-weight: 600; letter-spacing: 1px; }}
    QLabel#Section {{ color: {muted}; font-size: 11px; font-weight: 600; letter-spacing: 2px; }}
    QLabel#Dim {{ color: {muted}; font-size: 13px; }}
    QLabel#ChatText {{ color: #eaeaf1; font-size: 16px; line-height: 150%; }}
    QLabel#ChatName {{ color: #ffffff; font-size: 14px; font-weight: 700; letter-spacing: .5px; }}
    QWidget#ChatPane {{ background: transparent; }}
    QFrame#Composer {{ background: rgba(30,30,40,{composer_alpha}); border: 1px solid rgba(255,255,255,0.15);
                       border-radius: 20px; }}
    QFrame#UserMessageCard {{ background: rgba(43,43,55,{bubble_alpha}); border-radius: 12px; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 1px; }}
    QScrollArea#SettingsScroll QScrollBar:vertical {{ margin-top: 29px; }}
    QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.28); border-radius: 3px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QLineEdit#Input {{ background: transparent; border: none; font-size: 16px; color: #f3f3f8; }}
    QLineEdit#Search {{ background: rgba(255,255,255,0.05); border: 1px solid {border};
                        border-radius: 12px; padding: 9px 14px; font-size: 14px; }}
    QLineEdit#Search:focus {{ border: 1px solid {accent}; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: rgba(41,41,49,0.66); border: 1px solid rgba(255,255,255,0.14);
        border-radius: 12px; padding: 7px 10px; selection-background-color: {accent};
        font-size: 13px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {accent}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: url("{chevron}"); width: 16px; height: 16px; }}
    QComboBox QAbstractItemView {{ background: #17171c; border: 1px solid {border}; border-radius: 10px; padding: 4px;
        selection-background-color: {accent}; selection-color: white; outline: none; }}
    QPushButton {{ background: rgba(48,48,56,0.68); border: 1px solid rgba(255,255,255,0.15);
                   border-radius: 12px; padding: 8px 16px; font-size: 13px; font-weight: 500; }}
    QPushButton:hover {{ background: #474747; }}
    QPushButton:pressed {{ background: #545454; }}
    QPushButton:disabled {{ color: #777777; background: #242424; border-color: #303030; }}
    QPushButton#Accent {{ background: {accent}; border: none; color: white; }}
    QPushButton#Accent:hover {{ background: {QColor(accent).lighter(115).name()}; }}
    QPushButton#Ghost {{ background: transparent; border: 1px solid {border}; }}
    QListWidget, QTreeWidget, QTableWidget {{ background: transparent; border: none;
        outline: none; font-size: 13px; }}
    QListWidget::item {{ padding: 10px 12px; border-radius: 9px; color: #d9d9e3; }}
    QListWidget::item:hover {{ background: rgba(255,255,255,0.05); }}
    QListWidget::item:selected {{ background: rgba(255,255,255,0.09); color: #ffffff; }}
    QTableWidget {{ gridline-color: transparent; }}
    QTableWidget::item {{ padding: 8px 10px; border-bottom: 1px solid rgba(255,255,255,0.05); }}
    QTableWidget::item:selected {{ background: rgba(100,54,255,0.17); color: white; }}
    QHeaderView::section {{ background: transparent; color: {muted}; border: none;
        padding: 8px 10px; font-size: 11px; letter-spacing: 1px; }}
    QCheckBox {{ spacing: 9px; font-size: 13px; }}
    QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px;
        border: 1px solid rgba(255,255,255,0.22); background: rgba(255,255,255,0.04); }}
    QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ color: {muted}; background: transparent; padding: 9px 16px;
        font-size: 13px; border: none; margin-right: 4px; }}
    QTabBar::tab:selected {{ color: #ffffff; background: rgba(255,255,255,0.07); border-radius: 9px; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; }}
    QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.14); border-radius: 4px; }}
    QMenu {{ background: #111116; border: 1px solid {border}; border-radius: 14px; padding: 7px; }}
    QMenu::item {{ padding: 8px 22px; border-radius: 7px; }}
    QMenu::item:selected {{ background: rgba(255,255,255,0.09); }}
    QToolTip {{ background: #17171d; color: #ececf3; border: 1px solid {border}; padding: 6px 9px; }}
    QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,0.12); border-radius: 2px; }}
    QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
        background: {accent}; }}
    QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
    """


class _FadeOverlay(QWidget):
    """A click-through dark overlay, avoiding nested graphics effects."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._strength = 0.0
        self.hide()

    def set_strength(self, value):
        self._strength = float(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(2, 2, 4, int(255 * self._strength)))
        p.end()


class AnimatedStack(QStackedWidget):
    """Fade in new content without delaying or intercepting navigation."""
    def __init__(self, animations_enabled=lambda: True, parent=None):
        super().__init__(parent)
        self.animations_enabled = animations_enabled
        self._overlay = _FadeOverlay(self)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(210)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.valueChanged.connect(self._overlay.set_strength)
        self._fade.finished.connect(self._overlay.hide)

    def setCurrentIndex(self, index):
        changed = index != self.currentIndex()
        self._fade.stop()
        self._overlay.hide()
        super().setCurrentIndex(index)
        if changed and self.animations_enabled() and self.isVisible():
            self._overlay.setGeometry(self.rect())
            self._overlay.set_strength(0.48)
            self._overlay.show()
            self._overlay.raise_()
            self._fade.setStartValue(0.48)
            self._fade.setEndValue(0.0)
            self._fade.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._overlay.setGeometry(self.rect())

    def finish_animation(self):
        self._fade.stop()
        self._overlay.hide()


class IconButton(QAbstractButton):
    def __init__(self, name: str, color: str = "#e9e9f2", size: int = 26,
                 hover_bg: str = "rgba(255,255,255,0.09)", parent=None,
                 solid: str = "") -> None:
        super().__init__(parent)
        self._name = name
        self._color = color
        self._icon_size = size
        self._hover_bg = QColor(hover_bg) if hover_bg else None
        self._hover = False
        self._active = False
        self._solid = QColor(solid) if solid else None
        self._active_fill: QColor | None = None
        self._active_icon: QColor | None = None
        self._active_progress = 0.0
        self._hover_progress = 0.0
        self._animate_feedback = False
        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(180)
        self._active_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._active_anim.valueChanged.connect(self._on_active_progress)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_progress)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(size + 18, size + 18)
        self.setStyleSheet("background: transparent; border: none;")

    def set_icon(self, name: str) -> None:
        self._name = name
        self.update()

    def enable_animation(self, enabled: bool) -> None:
        self._animate_feedback = bool(enabled)
        if not enabled:
            self._active_anim.stop(); self._hover_anim.stop()
            self._active_progress = float(self._active)
            self._hover_progress = float(self._hover)
            self.update()

    def _on_active_progress(self, value) -> None:
        self._active_progress = float(value)
        self.update()

    def _on_hover_progress(self, value) -> None:
        self._hover_progress = float(value)
        self.update()

    def _animate_value(self, animation, current, target) -> None:
        animation.stop()
        if self._animate_feedback and self.isVisible():
            animation.setStartValue(current); animation.setEndValue(target); animation.start()
        elif animation is self._active_anim:
            self._on_active_progress(target)
        else:
            self._on_hover_progress(target)

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._active:
            return
        self._active = active
        self._animate_value(self._active_anim, self._active_progress, float(active))

    def set_active_style(self, fill: str = "", icon: str = "") -> None:
        self._active_fill = QColor(fill) if fill else None
        self._active_icon = QColor(icon) if icon else None
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(self._icon_size + 18, self._icon_size + 18)

    def enterEvent(self, e) -> None:
        self._hover = True
        self._animate_value(self._hover_anim, self._hover_progress, 1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self._hover = False
        self._animate_value(self._hover_anim, self._hover_progress, 0.0)
        super().leaveEvent(e)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._solid is not None:
            p.setPen(Qt.NoPen)
            fill = QColor(self._solid)
            if self._active_fill is not None:
                t = self._active_progress
                fill = QColor.fromRgbF(
                    fill.redF() + (self._active_fill.redF() - fill.redF()) * t,
                    fill.greenF() + (self._active_fill.greenF() - fill.greenF()) * t,
                    fill.blueF() + (self._active_fill.blueF() - fill.blueF()) * t)
            if self._hover_progress and self._active_progress < 0.5:
                fill = fill.lighter(100 + int(self._hover_progress * 20))
            p.setBrush(fill)
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        elif self._hover_progress and self._hover_bg is not None:
            p.setPen(Qt.NoPen)
            hover = QColor(self._hover_bg)
            hover.setAlphaF(hover.alphaF() * self._hover_progress)
            p.setBrush(hover)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 10, 10)
        if self._solid is None and self._active_progress:
            p.setPen(Qt.NoPen)
            fill = QColor(self._active_fill or QColor(100, 54, 255, 60))
            fill.setAlphaF(fill.alphaF() * self._active_progress)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 10, 10)
        icon_color = QColor(self._color)
        if self._active_icon is not None:
            t = self._active_progress
            icon_color = QColor.fromRgbF(
                icon_color.redF() + (self._active_icon.redF() - icon_color.redF()) * t,
                icon_color.greenF() + (self._active_icon.greenF() - icon_color.greenF()) * t,
                icon_color.blueF() + (self._active_icon.blueF() - icon_color.blueF()) * t)
        icon = icon_pixmap(self._name, icon_color.name(), self._icon_size)
        x = (self.width() - self._icon_size) / 2
        y = (self.height() - self._icon_size) / 2
        p.drawPixmap(int(x), int(y), icon)
        p.end()


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._progress = 0.0
        self._animate = True
        self._motion = QVariantAnimation(self)
        self._motion.setDuration(160)
        self._motion.setEasingCurve(QEasingCurve.OutCubic)
        self._motion.valueChanged.connect(self._set_progress)
        self.toggled.connect(self._checked_changed)

    def enable_animation(self, enabled: bool) -> None:
        self._animate = bool(enabled)
        if not enabled:
            self._motion.stop()
            self._set_progress(float(self.isChecked()))

    def _set_progress(self, value) -> None:
        self._progress = float(value)
        self.update()

    def _checked_changed(self, checked) -> None:
        self._motion.stop()
        if self._animate and self.isVisible():
            self._motion.setStartValue(self._progress)
            self._motion.setEndValue(float(checked))
            self._motion.start()
        else:
            self._set_progress(float(checked))

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.4)
        p.setPen(Qt.NoPen)
        t = self._progress
        p.setBrush(QColor.fromRgbF((51 + (100-51)*t)/255, (51 + (54-51)*t)/255,
                                   (51 + (255-51)*t)/255))
        p.drawRoundedRect(QRectF(0, 0, 42, 24), 12, 12)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(3 + 18*t, 3, 18, 18))
        p.end()


class StatusDot(QWidget):
    def __init__(self, color: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(8, 8)
        self._color = QColor(color)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(self.rect())
        p.end()
