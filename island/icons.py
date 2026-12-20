# -*- coding: utf-8 -*-
"""Векторные иконки в стиле Fluent (рисуются QPainter'ом, без шрифтов).

Все иконки рисуются в квадрате 24x24 пером нужной толщины; вызывающий код
масштабирует трансформацией. Единый стиль — скруглённые концы, ровная геометрия.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen


def _pen(color: QColor, w: float) -> QPen:
    p = QPen(color)
    p.setWidthF(w)
    p.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return p


def draw(p: QPainter, name: str, rect: QRectF, color: QColor, weight: float = 1.8):
    """Нарисовать иконку `name` внутри rect цветом color."""
    s = min(rect.width(), rect.height())
    p.save()
    p.translate(rect.center())
    p.scale(s / 24.0, s / 24.0)
    p.translate(-12, -12)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    fn = _ICONS.get(name)
    if fn:
        fn(p, color, weight)
    p.restore()


# ----------------------------------------------------------------------
def _play(p, c, w):
    path = QPainterPath()
    path.moveTo(7.5, 5.2)
    path.lineTo(18.5, 12)
    path.lineTo(7.5, 18.8)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(path)


def _pause(p, c, w):
    pen = _pen(c, w + 1.4)
    p.setPen(pen)
    p.drawLine(QPointF(8.6, 5.5), QPointF(8.6, 18.5))
    p.drawLine(QPointF(15.4, 5.5), QPointF(15.4, 18.5))


def _next(p, c, w):
    tri = QPainterPath()
    tri.moveTo(5.5, 6.0)
    tri.lineTo(13.5, 12)
    tri.lineTo(5.5, 18.0)
    tri.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(tri)
    bar = _pen(c, w + 0.6)
    p.setPen(bar)
    p.drawLine(QPointF(17.5, 6.0), QPointF(17.5, 18.0))


def _prev(p, c, w):
    tri = QPainterPath()
    tri.moveTo(18.5, 6.0)
    tri.lineTo(10.5, 12)
    tri.lineTo(18.5, 18.0)
    tri.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(tri)
    bar = _pen(c, w + 0.6)
    p.setPen(bar)
    p.drawLine(QPointF(6.5, 6.0), QPointF(6.5, 18.0))


def _music_note(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    # ножка
    p.drawLine(QPointF(9.2, 17.0), QPointF(9.2, 6.6))
    path = QPainterPath()
    path.moveTo(9.2, 6.6)
    path.cubicTo(11.5, 7.0, 14.5, 7.6, 16.8, 6.4)
    path.lineTo(16.8, 15.2)
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawEllipse(QRectF(5.6, 14.6, 4.6, 3.8))
    p.drawEllipse(QRectF(13.2, 13.4, 4.6, 3.8))


def _timer(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QRectF(4.0, 4.0, 16.0, 16.0))
    p.drawLine(QPointF(12, 12), QPointF(12, 7.6))
    p.drawLine(QPointF(12, 12), QPointF(15.4, 13.6))
    p.drawLine(QPointF(9.6, 2.4), QPointF(14.4, 2.4))


def _battery(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(3.0, 8.0, 15.0, 8.0), 2.4, 2.4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(19.6, 10.4, 1.8, 3.2), 0.9, 0.9)


def _bell(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(6.2, 16.0)
    path.cubicTo(6.2, 10.5, 7.2, 5.5, 12, 5.5)
    path.cubicTo(16.8, 5.5, 17.8, 10.5, 17.8, 16.0)
    p.drawPath(path)
    p.drawLine(QPointF(4.6, 16.0), QPointF(19.4, 16.0))
    p.drawArc(QRectF(10.1, 17.4, 3.8, 3.2), 200 * 16, 140 * 16)
    p.drawLine(QPointF(12, 5.5), QPointF(12, 3.6))


def _plane(p, c, w):
    path = QPainterPath()
    path.moveTo(21.0, 12.0)
    path.cubicTo(18.6, 11.2, 16.4, 10.6, 14.2, 10.2)
    path.lineTo(9.8, 4.6)
    path.lineTo(7.4, 4.6)
    path.lineTo(10.4, 10.0)
    path.cubicTo(8.4, 9.8, 6.6, 9.7, 5.2, 9.0)
    path.lineTo(3.6, 9.0)
    path.lineTo(4.6, 11.0)
    path.lineTo(3.6, 13.0)
    path.lineTo(5.2, 13.0)
    path.cubicTo(6.6, 12.3, 8.4, 12.2, 10.4, 12.0)
    path.lineTo(7.4, 19.4)
    path.lineTo(9.8, 19.4)
    path.lineTo(14.2, 13.8)
    path.cubicTo(16.4, 13.4, 18.6, 12.8, 21.0, 12.0)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(path)


def _chevron_down(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.drawLine(QPointF(7.5, 10), QPointF(12, 14.5))
    p.drawLine(QPointF(12, 14.5), QPointF(16.5, 10))


def _chevron_left(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.drawLine(QPointF(14.5, 7.5), QPointF(10, 12))
    p.drawLine(QPointF(10, 12), QPointF(14.5, 16.5))


def _close(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.drawLine(QPointF(7, 7), QPointF(17, 17))
    p.drawLine(QPointF(17, 7), QPointF(7, 17))


def _settings(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QRectF(9.4, 9.4, 5.2, 5.2))
    import math
    for i in range(8):
        a = i * math.pi / 4
        x1, y1 = 12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)
        x2, y2 = 12 + 8.6 * math.cos(a), 12 + 8.6 * math.sin(a)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _power(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(6.0, 6.0, 12.0, 12.0), 60 * 16, 360 * 16 - 120 * 16)
    p.drawLine(QPointF(12, 3.4), QPointF(12, 10.0))


def _vol_up(p, c, w):
    pen = _pen(c, w)
    spk = QPainterPath()
    spk.moveTo(4, 9.5)
    spk.lineTo(8, 9.5)
    spk.lineTo(12.5, 5.5)
    spk.lineTo(12.5, 18.5)
    spk.lineTo(8, 14.5)
    spk.lineTo(4, 14.5)
    spk.closeSubpath()
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(spk)
    a1 = QPainterPath()
    a1.moveTo(15.5, 9.0)
    a1.cubicTo(17.6, 10.6, 17.6, 13.4, 15.5, 15.0)
    p.drawPath(a1)
    a2 = QPainterPath()
    a2.moveTo(18.0, 6.5)
    a2.cubicTo(21.4, 9.2, 21.4, 14.8, 18.0, 17.5)
    p.drawPath(a2)


def _vol_down(p, c, w):
    pen = _pen(c, w)
    spk = QPainterPath()
    spk.moveTo(4, 9.5)
    spk.lineTo(8, 9.5)
    spk.lineTo(12.5, 5.5)
    spk.lineTo(12.5, 18.5)
    spk.lineTo(8, 14.5)
    spk.lineTo(4, 14.5)
    spk.closeSubpath()
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(spk)
    a1 = QPainterPath()
    a1.moveTo(15.5, 9.5)
    a1.cubicTo(17.2, 10.8, 17.2, 13.2, 15.5, 14.5)
    p.drawPath(a1)


def _vol_mute(p, c, w):
    pen = _pen(c, w)
    spk = QPainterPath()
    spk.moveTo(4, 9.5)
    spk.lineTo(8, 9.5)
    spk.lineTo(12.5, 5.5)
    spk.lineTo(12.5, 18.5)
    spk.lineTo(8, 14.5)
    spk.lineTo(4, 14.5)
    spk.closeSubpath()
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(spk)
    p.drawLine(QPointF(16, 9.5), QPointF(20.5, 14.5))
    p.drawLine(QPointF(20.5, 9.5), QPointF(16, 14.5))


def _sun(p, c, w):
    pen = _pen(c, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(12, 12), 4.2, 4.2)
    import math as _m
    for i in range(8):
        ang = _m.pi / 4 * i
        x0, y0 = 12 + _m.cos(ang) * 7.0, 12 + _m.sin(ang) * 7.0
        x1, y1 = 12 + _m.cos(ang) * 9.6, 12 + _m.sin(ang) * 9.6
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


_ICONS = {
    "vol_up": _vol_up, "vol_down": _vol_down, "vol_mute": _vol_mute,
    "sun": _sun,
    "play": _play, "pause": _pause, "next": _next, "prev": _prev,
    "music": _music_note, "timer": _timer, "battery": _battery,
    "bell": _bell, "plane": _plane, "chevron_down": _chevron_down,
    "chevron_left": _chevron_left, "close": _close,
    "settings": _settings, "power": _power,
}
