# -*- coding: utf-8 -*-
"""Vector icon factory — crisp at any DPI, no external assets."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from pathlib import Path

from PySide6.QtGui import (QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap,
                           QBrush, QLinearGradient)


def _canvas(size: int) -> tuple[QPixmap, QPainter]:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    return pm, p


def icon_pixmap(name: str, color: str = "#e9e9f2", size: int = 26) -> QPixmap:
    pm, p = _canvas(size)
    s = size
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.5, s * 0.068))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    m = s * 0.16   # margin

    if name == "logo_mark":
        # Four curved facets around an empty centre, like the reference mark.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(s*.49, s*.06)
        path.cubicTo(s*.20, s*.04, s*.06, s*.28, s*.07, s*.52)
        path.cubicTo(s*.11, s*.39, s*.18, s*.29, s*.27, s*.26)
        path.cubicTo(s*.31, s*.16, s*.40, s*.09, s*.49, s*.06)
        path.closeSubpath()
        for i in range(4):
            p.save(); p.translate(s/2,s/2); p.rotate(i*90); p.translate(-s/2,-s/2)
            p.drawPath(path); p.restore()

    elif name == "rail_home":
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        path = QPainterPath(); path.moveTo(s*.08,s*.43); path.lineTo(s*.5,s*.08)
        path.lineTo(s*.92,s*.43); path.lineTo(s*.82,s*.43); path.lineTo(s*.82,s*.86)
        path.lineTo(s*.58,s*.86); path.lineTo(s*.58,s*.61); path.lineTo(s*.42,s*.61)
        path.lineTo(s*.42,s*.86); path.lineTo(s*.18,s*.86); path.lineTo(s*.18,s*.43)
        path.closeSubpath(); p.drawPath(path)

    elif name == "rail_commands":
        # Crossed wrench and screwdriver.
        p.save(); p.translate(s*.5,s*.5); p.rotate(-45); p.translate(-s*.5,-s*.5)
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(s*.43,s*.24,s*.14,s*.56), s*.06, s*.06)
        path=QPainterPath(); path.moveTo(s*.32,s*.10); path.lineTo(s*.43,s*.20)
        path.lineTo(s*.50,s*.16); path.lineTo(s*.57,s*.20); path.lineTo(s*.68,s*.10)
        path.lineTo(s*.68,s*.28); path.lineTo(s*.58,s*.38); path.lineTo(s*.42,s*.38)
        path.lineTo(s*.32,s*.28); path.closeSubpath(); p.drawPath(path)
        p.drawEllipse(QRectF(s*.40,s*.73,s*.20,s*.20)); p.restore()
        p.save(); p.translate(s*.5,s*.5); p.rotate(45); p.translate(-s*.5,-s*.5)
        p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawRoundedRect(QRectF(s*.44,s*.19,s*.12,s*.48),s*.04,s*.04)
        p.drawRoundedRect(QRectF(s*.37,s*.58,s*.26,s*.31),s*.04,s*.04)
        p.drawRect(QRectF(s*.40,s*.12,s*.20,s*.12));p.restore()

    elif name == "rail_gear":
        import math
        path=QPainterPath(); path.setFillRule(Qt.OddEvenFill)
        for i in range(32):
            a=math.tau*i/32; r=s*(.45 if i%4 in (0,1) else .34)
            pt=QPointF(s*.5+math.cos(a)*r,s*.5+math.sin(a)*r)
            path.moveTo(pt) if i==0 else path.lineTo(pt)
        path.closeSubpath();path.addEllipse(QRectF(s*.37,s*.37,s*.26,s*.26))
        p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawPath(path)

    elif name == "rail_history":
        pen.setWidthF(s*.105);p.setPen(pen)
        p.drawArc(QRectF(s*.15,s*.14,s*.72,s*.72), -60*16, 290*16)
        p.drawLine(QPointF(s*.50,s*.29),QPointF(s*.50,s*.52))
        p.drawLine(QPointF(s*.50,s*.52),QPointF(s*.66,s*.62))
        p.setPen(Qt.NoPen);p.setBrush(QColor(color));path=QPainterPath()
        path.moveTo(s*.10,s*.18);path.lineTo(s*.40,s*.22);path.lineTo(s*.15,s*.43);path.closeSubpath();p.drawPath(path)

    elif name == "rail_user":
        p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawEllipse(QRectF(s*.31,s*.12,s*.38,s*.38))
        path=QPainterPath();path.moveTo(s*.12,s*.80);path.cubicTo(s*.14,s*.47,s*.86,s*.47,s*.88,s*.80)
        path.cubicTo(s*.88,s*.88,s*.79,s*.92,s*.72,s*.86);path.cubicTo(s*.58,s*.72,s*.42,s*.72,s*.28,s*.86)
        path.cubicTo(s*.20,s*.92,s*.12,s*.88,s*.12,s*.80);path.closeSubpath();p.drawPath(path)

    elif name == "chrome_sun":
        import math
        p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawEllipse(QRectF(s*.31,s*.31,s*.38,s*.38))
        p.setPen(pen)
        for i in range(8):
            a=math.tau*i/8
            p.drawLine(QPointF(s*.5+math.cos(a)*s*.29,s*.5+math.sin(a)*s*.29),QPointF(s*.5+math.cos(a)*s*.41,s*.5+math.sin(a)*s*.41))

    elif name == "expand_diagonal":
        p.setPen(Qt.NoPen);p.setBrush(QColor(color))
        path=QPainterPath();path.moveTo(s*.59,s*.13);path.lineTo(s*.87,s*.13);path.lineTo(s*.87,s*.41);path.closeSubpath();p.drawPath(path)
        path=QPainterPath();path.moveTo(s*.13,s*.59);path.lineTo(s*.13,s*.87);path.lineTo(s*.41,s*.87);path.closeSubpath();p.drawPath(path)

    elif name == "logo":
        p.setPen(Qt.NoPen)
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0, QColor("#e9e9f2"))
        grad.setColorAt(1, QColor("#9a9aa8"))
        p.setBrush(QBrush(grad))
        path = QPainterPath()
        r = s * 0.5
        path.addRoundedRect(QRectF(m, m, s - 2 * m, s - 2 * m), r, r)
        p.drawPath(path)
        p.setBrush(QColor("#08080b"))
        p.drawEllipse(QRectF(s * 0.36, s * 0.36, s * 0.28, s * 0.28))

    elif name == "home":
        path = QPainterPath()
        path.moveTo(m, s * 0.47)
        path.lineTo(s * 0.5, m + s * 0.03)
        path.lineTo(s - m, s * 0.47)
        p.drawPath(path)
        p.drawRoundedRect(QRectF(m + s * 0.05, s * 0.43, s - 2 * (m + s * 0.05), s * 0.4),
                          s * 0.04, s * 0.04)
        p.drawRoundedRect(QRectF(s * 0.41, s * 0.58, s * 0.18, s * 0.25), s * 0.03, s * 0.03)

    elif name == "close":
        p.drawLine(QPointF(m + s * 0.06, m + s * 0.06), QPointF(s - m - s * 0.06, s - m - s * 0.06))
        p.drawLine(QPointF(s - m - s * 0.06, m + s * 0.06), QPointF(m + s * 0.06, s - m - s * 0.06))

    elif name == "gear":
        p.setPen(pen)
        p.drawEllipse(QRectF(s * 0.32, s * 0.32, s * 0.36, s * 0.36))
        p.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))
        import math
        for i in range(8):
            ang = math.pi / 4 * i
            p.drawLine(QPointF(s / 2 + math.cos(ang) * (s * 0.34), s / 2 + math.sin(ang) * (s * 0.34)),
                       QPointF(s / 2 + math.cos(ang) * (s * 0.44), s / 2 + math.sin(ang) * (s * 0.44)))

    elif name == "commands":
        for i in range(3):
            y = s * (0.29 + i * 0.21)
            p.drawLine(QPointF(m + s * 0.02, y), QPointF(s * 0.40, y))
            p.drawLine(QPointF(s * 0.52, y), QPointF(s - m, y))

    elif name == "history":
        p.drawArc(QRectF(m + s * 0.02, m, s - 2 * m - s * 0.04, s - 2 * m), 40 * 16, 300 * 16)
        path = QPainterPath()
        path.moveTo(s * 0.5, s * 0.3)
        path.lineTo(s * 0.5, s * 0.52)
        path.lineTo(s * 0.66, s * 0.6)
        p.drawPath(path)
        p.drawLine(QPointF(m + s * 0.02, s * 0.27), QPointF(m + s * 0.02, s * 0.44))

    elif name == "user":
        p.drawEllipse(QRectF(s * 0.35, m, s * 0.3, s * 0.3))
        path = QPainterPath()
        path.moveTo(m + s * 0.03, s - m)
        path.arcTo(QRectF(m + s * 0.03, s * 0.55, s - 2 * m - s * 0.06, s * 0.5), 0, 180)
        p.drawPath(path)

    elif name == "attach":
        p.save(); p.translate(s*.5, s*.5); p.rotate(42); p.translate(-s*.5, -s*.5)
        path = QPainterPath(); path.moveTo(s*.68, s*.28); path.lineTo(s*.68,s*.68)
        path.cubicTo(s*.68,s*.91,s*.27,s*.91,s*.27,s*.68)
        path.lineTo(s*.27,s*.33);path.cubicTo(s*.27,s*.10,s*.57,s*.10,s*.57,s*.33)
        path.lineTo(s*.57,s*.66);path.cubicTo(s*.57,s*.76,s*.40,s*.76,s*.40,s*.66)
        path.lineTo(s*.40,s*.35);p.drawPath(path);p.restore()

    elif name == "moon":
        # Crescent used by the quick-controls button.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(s*.26, s*.12)
        path.cubicTo(s*.43, s*.29, s*.44, s*.58, s*.26, s*.77)
        path.cubicTo(s*.52, s*.73, s*.69, s*.78, s*.80, s*.88)
        path.cubicTo(s*.71, s*.47, s*.51, s*.22, s*.26, s*.12)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "cursor":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.18)
        path.lineTo(s * 0.78, s * 0.52)
        path.lineTo(s * 0.5, s * 0.56)
        path.lineTo(s * 0.62, s * 0.82)
        path.lineTo(s * 0.48, s * 0.88)
        path.lineTo(s * 0.36, s * 0.62)
        path.lineTo(s * 0.2, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "arrow_up":
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        path = QPainterPath(); path.moveTo(s*.12, s*.67); path.lineTo(s*.44, s*.28)
        path.quadTo(s*.50, s*.20, s*.56, s*.28); path.lineTo(s*.88, s*.67)
        path.quadTo(s*.94, s*.79, s*.81, s*.79); path.lineTo(s*.50, s*.62)
        path.lineTo(s*.19, s*.79); path.quadTo(s*.06, s*.79, s*.12, s*.67)
        path.closeSubpath(); p.drawPath(path)

    elif name == "send":
        p.drawLine(QPointF(m + s * 0.02, s * 0.5), QPointF(s - m, s * 0.5))
        p.drawLine(QPointF(s * 0.6, s * 0.28), QPointF(s - m, s * 0.5))
        p.drawLine(QPointF(s * 0.6, s * 0.72), QPointF(s - m, s * 0.5))

    elif name == "mic":
        p.drawRoundedRect(QRectF(s * 0.38, m, s * 0.24, s * 0.38), s * 0.12, s * 0.12)
        path = QPainterPath()
        path.moveTo(s * 0.26, s * 0.47)
        path.arcTo(QRectF(s * 0.26, s * 0.32, s * 0.48, s * 0.36), 180, -180)
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.5, s * 0.69), QPointF(s * 0.5, s * 0.82))
        p.drawLine(QPointF(s * 0.36, s * 0.84), QPointF(s * 0.64, s * 0.84))

    elif name == "mic_off":
        # Recognizable capsule, cradle and stand with a separated mute slash.
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(s*.37, s*.13, s*.26, s*.43), s*.13, s*.13)
        stroke = QPen(QColor(color), max(1.5, s*.075), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setBrush(Qt.NoBrush); p.setPen(stroke)
        cradle = QPainterPath(); cradle.moveTo(s*.25, s*.43)
        cradle.cubicTo(s*.25, s*.78, s*.75, s*.78, s*.75, s*.43)
        p.drawPath(cradle)
        p.drawLine(QPointF(s*.5, s*.70), QPointF(s*.5, s*.85))
        p.drawLine(QPointF(s*.36, s*.85), QPointF(s*.64, s*.85))
        # The light under-stroke keeps the slash distinct from the silhouette.
        gap = QPen(QColor("#dedede"), max(3.8, s*.22), Qt.SolidLine, Qt.RoundCap)
        p.setPen(gap); p.drawLine(QPointF(s*.16, s*.17), QPointF(s*.84, s*.84))
        slash = QPen(QColor(color), max(1.6, s*.09), Qt.SolidLine, Qt.RoundCap)
        p.setPen(slash); p.drawLine(QPointF(s*.16, s*.17), QPointF(s*.84, s*.84))

    elif name == "stop":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.32, s * 0.36, s * 0.36), s * 0.06, s * 0.06)

    elif name == "sun":
        p.drawEllipse(QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24))
        import math
        for i in range(8):
            ang = math.pi / 4 * i
            p.drawLine(QPointF(s / 2 + math.cos(ang) * (s * 0.27), s / 2 + math.sin(ang) * (s * 0.27)),
                       QPointF(s / 2 + math.cos(ang) * (s * 0.39), s / 2 + math.sin(ang) * (s * 0.39)))
        p.drawLine(QPointF(s * 0.5, s * 0.1), QPointF(s * 0.5, s * 0.17))

    elif name == "minimize":
        p.drawLine(QPointF(s * 0.25, s * 0.5), QPointF(s * 0.75, s * 0.5))

    elif name == "expand":
        p.drawLine(QPointF(s * 0.25, s * 0.5), QPointF(s * 0.75, s * 0.5))
        p.drawLine(QPointF(s * 0.5, s * 0.25), QPointF(s * 0.5, s * 0.75))

    elif name == "restore":
        p.drawRect(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))

    elif name == "copy":
        p.drawRoundedRect(QRectF(s * 0.3, s * 0.3, s * 0.4, s * 0.4), s * 0.05, s * 0.05)
        p.drawRoundedRect(QRectF(s * 0.2, s * 0.2, s * 0.4, s * 0.4), s * 0.05, s * 0.05)

    elif name == "plus":
        p.drawLine(QPointF(s * 0.25, s * 0.5), QPointF(s * 0.75, s * 0.5))
        p.drawLine(QPointF(s * 0.5, s * 0.25), QPointF(s * 0.5, s * 0.75))

    elif name == "search":
        p.drawEllipse(QRectF(s * 0.22, s * 0.22, s * 0.38, s * 0.38))
        p.drawLine(QPointF(s * 0.56, s * 0.56), QPointF(s * 0.8, s * 0.8))

    elif name == "trash":
        p.drawLine(QPointF(s * 0.3, s * 0.3), QPointF(s * 0.7, s * 0.3))
        p.drawLine(QPointF(s * 0.42, s * 0.3), QPointF(s * 0.46, s * 0.22))
        p.drawLine(QPointF(s * 0.58, s * 0.3), QPointF(s * 0.54, s * 0.22))
        p.drawRoundedRect(QRectF(s * 0.34, s * 0.36, s * 0.32, s * 0.42), s * 0.04, s * 0.04)

    elif name == "play":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(s * 0.36, s * 0.24)
        path.lineTo(s * 0.78, s * 0.5)
        path.lineTo(s * 0.36, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "chevron_left":
        p.drawLine(QPointF(s * 0.58, s * 0.28), QPointF(s * 0.38, s * 0.5))
        p.drawLine(QPointF(s * 0.38, s * 0.5), QPointF(s * 0.58, s * 0.72))

    elif name == "chevron_right":
        p.drawLine(QPointF(s * 0.42, s * 0.28), QPointF(s * 0.62, s * 0.5))
        p.drawLine(QPointF(s * 0.62, s * 0.5), QPointF(s * 0.42, s * 0.72))

    elif name == "reset":
        p.drawArc(QRectF(m, m, s - 2 * m, s - 2 * m), 120 * 16, 300 * 16)
        p.drawLine(QPointF(s * 0.5, s * 0.14), QPointF(s * 0.5, s * 0.3))

    p.end()
    return pm


def app_icon(size: int = 64) -> QPixmap:
    pm, p = _canvas(size)
    p.setRenderHint(QPainter.Antialiasing, True)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#7c4dff"))
    grad.setColorAt(1, QColor("#3a1cff"))
    p.setBrush(QBrush(grad))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88))
    p.setBrush(QColor("#07070a"))
    p.drawEllipse(QRectF(size * 0.3, size * 0.3, size * 0.4, size * 0.4))
    p.setBrush(QColor("#b9a6ff"))
    for r in (0.5, 0.62, 0.74):
        pen = QPen(QColor(185, 166, 255, 90))
        pen.setWidthF(1.2)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(size * (0.5 - r / 2), size * (0.5 - r / 2), size * r, size * r))
    p.end()
    return pm


def application_icon() -> QIcon:
    """Multiresolution Windows icon shared by the window and system tray."""
    icon_path = Path(__file__).resolve().parent.parent / "assets" / "jarvis.ico"
    icon = QIcon(str(icon_path))
    if icon.isNull():
        # Keep an identifiable icon even if a user accidentally deletes the file.
        icon = QIcon(icon_pixmap("logo_mark", "#f0f0f2", 128))
    return icon
