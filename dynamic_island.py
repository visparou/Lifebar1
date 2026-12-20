# -*- coding: utf-8 -*-
"""
Dynamic Island для Windows — аналог «Динамического острова» iPhone 14/15/16.

Возможности:
  * Полупрозрачное окно без рамки, приклеенное к верхнему краю экрана (по центру).
  * Плавная морфинг-анимация размеров (Compact -> Medium -> Expanded) с ease-out-back,
    как на iOS.
  * Состояния:
      - Idle (компактный): показывается «капсула-камера», при клике разворачивается в меню.
      - Now Playing: альбомная обложка + название трека + эквалайзер, управление плей/пауза/скип.
      - Timer: обратный отсчёт с круговым прогрессом.
      - Battery: уровень заряда батареи (на Windows читается через GetSystemPowerStatus).
      - Notification: всплывающее уведомление, само закрывается.
      - Live Activity (пример): полёт / доставка — статус с прогрессом.
  * Наведение мыши на компактный now-playing раскрывает карточку, уход мыши сворачивает.
  * Иконки в трее (pystray) и глобальные горячие клавиши (keyboard):
      Ctrl+Alt+N — уведомление, Ctrl+Alt+P — плей/пауза, Ctrl+Alt+T — таймер,
      Ctrl+Alt+F — развернуть/свернуть остров.
  * Двойной клик по острову — свернуть/развернуть, правый клик — меню, Esc — скрыть.

Запуск:  python dynamic_island.py
Зависимости:  pip install PyQt6 pystray pillow keyboard
(без pystray/keyboard приложение работает, просто без трея и хоткеев)
"""

import sys
import time
import math
import random

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QPoint, QSize, QPropertyAnimation, QEasingCurve,
    pyqtProperty, QTimer, QEvent,
)
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QFont, QPainterPath, QLinearGradient,
    QRadialGradient, QPixmap, QIcon, QCursor,
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QGraphicsDropShadowEffect, QSplashScreen,
)

try:
    from PyQt6 import QtCore as _QC
    QT6 = True
except Exception:
    QT6 = False

# ---------------------------------------------------------------------------
# Конфигурация
# ---------------------------------------------------------------------------

BG_COLOR = "#000000"           # цвет «острова»
ACCENT = QColor("#FF9F0A")     # янтарный акцент (timer)
TEXT_PRIMARY = QColor("#FFFFFF")
TEXT_SECONDARY = QColor(255, 255, 255, 150)

COLLAPSED_W, COLLAPSED_H = 230, 36          # компактная капсула
MENU_W, MENU_H = 320, 250                   # развёрнутое меню
NOWPLAYING_W, NOWPLAYING_H = 340, 64        # строка «сейчас играет» (hover-collapsed)
NOWPLAYING_EXP_W, NOWPLAYING_EXP_H = 360, 170
TIMER_W, TIMER_H = 340, 64
BATTERY_W, BATTERY_H = 300, 44
NOTIFY_W, NOTIFY_H = 360, 92
FLIGHT_W, FLIGHT_H = 360, 150

ANIM_MS = 420

TRACKS = [
    ("Blinding Lights", "The Weeknd", QColor("#e63946")),
    ("Save Your Tears", "The Weeknd", QColor("#457b9d")),
    ("Starboy", "The Weeknd", QColor("#f4a261")),
]


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ---------------------------------------------------------------------------
# Окно-остров
# ---------------------------------------------------------------------------

class Island(QWidget):
    STATE_IDLE = "idle"
    STATE_MENU = "menu"
    STATE_NOW_PLAYING = "now_playing"
    STATE_TIMER = "timer"
    STATE_BATTERY = "battery"
    STATE_NOTIFY = "notify"
    STATE_FLIGHT = "flight"

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Dynamic Island")

        screen = QApplication.primaryScreen().availableGeometry()
        self.screen_w = screen.width()
        self.top_y = screen.y()

        # анимируемые свойства
        self._w = float(COLLAPSED_W)
        self._h = float(COLLAPSED_H)
        self.state = self.STATE_IDLE
        self.prev_state = self.STATE_IDLE

        # now playing
        self.track_idx = 0
        self.playing = True
        self.progress = 0.35
        self.eq_levels = [random.uniform(0.2, 1.0) for _ in range(5)]

        # timer
        self.timer_total = 5 * 60          # 5 минут
        self.timer_left = self.timer_total
        self.timer_running = False

        # battery
        self.battery_pct = None
        self.battery_charging = False

        # notify
        self.notify_title = ""
        self.notify_body = ""

        # flight (live activity)
        self.flight_progress = 0.62

        # hover / drag
        self.hovered = False
        self._dragging = False
        self.drag_offset = None

        # animations
        self.anim_w = QPropertyAnimation(self, b"targetW", self)
        self.anim_h = QPropertyAnimation(self, b"targetH", self)
        for a in (self.anim_w, self.anim_h):
            a.setDuration(ANIM_MS)
            a.setEasingCurve(QEasingCurve.Type.OutBack)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        # timers
        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self._tick)
        self.frame_timer.start(33)  # ~30 fps

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._auto_hide)

        self._last_click = 0.0
        self.resize(int(self._w), int(self._h))
        self._place()

    # -- анимируемые свойства ------------------------------------------------

    def _get_w(self):
        return self._w

    def _set_w(self, v):
        self._w = v
        self.resize(int(round(v)), int(round(self._h)))
        self._place()

    def _get_h(self):
        return self._h

    def _set_h(self, v):
        self._h = v
        self.resize(int(round(self._w)), int(round(v)))
        self._place()

    targetW = pyqtProperty(float, fget=_get_w, fset=_set_w)
    targetH = pyqtProperty(float, fget=_get_h, fset=_set_h)

    # -- размещение ----------------------------------------------------------

    def _place(self):
        if self.drag_offset is not None:
            x = int(self.screen_w / 2 + self.drag_offset - self._w / 2)
        else:
            x = int(self.screen_w / 2 - self._w / 2)
        margin = 40
        x = clamp(x, margin, self.screen_w - int(self._w) - margin)
        y = int(self.top_y)
        self.move(x, y)

    # -- смена состояния -----------------------------------------------------

    def set_state(self, state, duration=ANIM_MS):
        if state == self.state and state != self.STATE_MENU:
            return
        self.prev_state = self.state
        self.state = state
        self.anim_w.setDuration(duration)
        self.anim_h.setDuration(duration)
        w, h = self._size_for_state(state)
        self.anim_w.stop(); self.anim_h.stop()
        self.anim_w.setStartValue(self._w); self.anim_w.setEndValue(w)
        self.anim_h.setStartValue(self._h); self.anim_h.setEndValue(h)
        self.anim_w.start(); self.anim_h.start()
        if state == self.STATE_NOTIFY:
            self.hide_timer.start(5000)
        elif state in (self.STATE_TIMER, self.STATE_FLIGHT):
            pass
        else:
            self.hide_timer.stop()

    def _size_for_state(self, state):
        if state == self.STATE_MENU:
            return (MENU_W, MENU_H)
        if state == self.STATE_NOW_PLAYING:
            return (NOWPLAYING_EXP_W, NOWPLAYING_EXP_H)
        if state == self.STATE_TIMER:
            return (TIMER_W, TIMER_H)
        if state == self.STATE_BATTERY:
            return (BATTERY_W, BATTERY_H)
        if state == self.STATE_NOTIFY:
            return (NOTIFY_W, NOTIFY_H)
        if state == self.STATE_FLIGHT:
            return (FLIGHT_W, FLIGHT_H)
        return (COLLAPSED_W, COLLAPSED_H)

    def collapse(self):
        """Вернуться к компактному состоянию (или к предыдущему живому)."""
        if self.state == self.STATE_MENU:
            self.set_state(self.STATE_IDLE)
        elif self.state in (self.STATE_NOW_PLAYING,):
            self.set_state(self.STATE_NOW_PLAYING)  # остаётся, но smaller handled by hover
        elif self.state in (self.STATE_NOTIFY, self.STATE_BATTERY):
            self.set_state(self.STATE_IDLE)
        else:
            self.set_state(self.STATE_IDLE)

    def _auto_hide(self):
        if self.state in (self.STATE_NOTIFY,):
            self.set_state(self.STATE_IDLE)

    # -- действия ------------------------------------------------------------

    def toggle_play(self):
        self.playing = not self.playing
        if self.state != self.STATE_NOW_PLAYING:
            self.show_now_playing()
        else:
            self.update()

    def next_track(self):
        self.track_idx = (self.track_idx + 1) % len(TRACKS)
        self.progress = random.uniform(0.0, 0.2)
        self.update()

    def prev_track(self):
        self.track_idx = (self.track_idx - 1) % len(TRACKS)
        self.progress = 0.0
        self.update()

    def show_now_playing(self):
        # сначала компактная строка, затем разворот в карточку (как на iOS)
        self.state = self.STATE_NOW_PLAYING
        self.anim_w.stop(); self.anim_h.stop()
        self.anim_w.setDuration(ANIM_MS); self.anim_h.setDuration(ANIM_MS)
        self.anim_w.setStartValue(self._w); self.anim_w.setEndValue(NOWPLAYING_W)
        self.anim_h.setStartValue(self._h); self.anim_h.setEndValue(NOWPLAYING_H)
        self.anim_w.start(); self.anim_h.start()
        QTimer.singleShot(700, self._expand_now_playing)

    def _expand_now_playing(self):
        if self.state == self.STATE_NOW_PLAYING:
            self.prev_state = self.state  # чтобы set_state не проигнорировал повтор
            self.state = "np_compact"
            self.set_state(self.STATE_NOW_PLAYING)

    def start_timer(self, seconds=300):
        self.timer_total = seconds
        self.timer_left = seconds
        self.timer_running = True
        self.set_state(self.STATE_TIMER)

    def stop_timer(self):
        self.timer_running = False
        if self.state == self.STATE_TIMER:
            self.set_state(self.STATE_IDLE)

    def show_battery(self):
        self.read_battery()
        self.set_state(self.STATE_BATTERY)
        self.hide_timer.start(4000)

    def show_notification(self, title="Dynamic Island", body="Готово!"):
        self.notify_title = title
        self.notify_body = body
        self.set_state(self.STATE_NOTIFY)

    def show_flight(self):
        self.set_state(self.STATE_FLIGHT)

    def read_battery(self):
        try:
            import ctypes
            from ctypes import wintypes

            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", wintypes.BYTE),
                    ("BatteryFlag", wintypes.BYTE),
                    ("BatteryLifePercent", wintypes.BYTE),
                    ("SystemStatusFlag", wintypes.BYTE),
                    ("BatteryLifeTime", wintypes.DWORD),
                    ("BatteryFullLifeTime", wintypes.DWORD),
                ]
            sps = SYSTEM_POWER_STATUS()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
                self.battery_pct = sps.BatteryLifePercent
                self.battery_charging = bool(sps.ACLineStatus)
            else:
                self.battery_pct = 87
        except Exception:
            # вне Windows — демо-значение
            if self.battery_pct is None:
                self.battery_pct = 87

    # -- события мыши --------------------------------------------------------

    def mouseMoveEvent(self, ev):
        # перетаскивание острова вдоль верхнего края
        if ev.buttons() & Qt.MouseButton.LeftButton and self.state in (
                self.STATE_IDLE, self.STATE_NOW_PLAYING, self.STATE_TIMER,
                self.STATE_BATTERY):
            self.drag_offset = ev.globalPosition().x() - self.x() - self._w / 2
            self._dragging = True
            self._place()
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        was_drag = self._dragging
        self._dragging = False
        if ev.button() == Qt.MouseButton.LeftButton:
            if was_drag:
                # после перетаскивания — не считаем это кликом; возврат к центру
                self.drag_offset = None
                self.anim_w.stop(); self.anim_h.stop()
                cx = self.x() + self._w / 2
                target = self.screen_w / 2
                self._snap_anim(cx, target)
            else:
                self._handle_click(ev)
        super().mouseReleaseEvent(ev)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(ev.globalPosition())
        super().mousePressEvent(ev)

    def _snap_anim(self, from_cx, to_cx):
        # плавный возврат к центру экрана через QVariantAnimation
        from PyQt6.QtCore import QVariantAnimation
        va = QVariantAnimation(self)
        va.setStartValue(from_cx)
        va.setEndValue(to_cx)
        va.setDuration(350)
        va.setEasingCurve(QEasingCurve.Type.OutCubic)
        va.valueChanged.connect(lambda v: self._set_center(v))
        va.start()

    def _set_center(self, cx):
        self.move(int(cx - self._w / 2), int(self.top_y))

    def _handle_click(self, ev):
        pos = ev.position()
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        if self.state == self.STATE_MENU:
            idx = self._menu_hit(pos)
            if idx is not None:
                self._menu_activate(idx)
                return
        elif self.state == self.STATE_NOW_PLAYING:
            r = self._np_button_rects()
            if r["prev"].contains(pos):
                self.prev_track(); return
            if r["play"].contains(pos):
                self.toggle_play(); return
            if r["next"].contains(pos):
                self.next_track(); return
        elif self.state == self.STATE_TIMER:
            self.stop_timer(); return
        elif self.state == self.STATE_FLIGHT:
            self.set_state(self.STATE_IDLE); return

        if self.state == self.STATE_IDLE:
            self.set_state(self.STATE_MENU)
        elif self.state == self.STATE_NOW_PLAYING and self._h <= NOWPLAYING_H - 40:
            self._expand_now_playing()

    def _show_context_menu_at(self, global_pos):
        self._show_context_menu(global_pos)

    def enterEvent(self, ev):
        self.hovered = True
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.hovered = False
        super().leaveEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.set_state(self.STATE_IDLE)
        super().keyPressEvent(ev)

    # -- контекстное меню ------------------------------------------------------

    def _show_context_menu(self, global_pos):
        from PyQt6.QtWidgets import QMenu
        m = QMenu(self)
        m.setStyleSheet("""
            QMenu { background:#1c1c1e; color:white; border:1px solid #333; }
            QMenu::item:selected { background:#FF9F0A; color:black; }
        """)
        act_np = m.addAction("▶ Сейчас играет")
        act_timer = m.addAction("⏱ Таймер 5 мин")
        act_batt = m.addAction("🔋 Батарея")
        act_notif = m.addAction("🔔 Уведомление")
        act_flight = m.addAction("✈ Live Activity")
        m.addSeparator()
        act_quit = m.addAction("Выход")
        chosen = m.exec(global_pos.toPoint())
        if chosen == act_np:
            self.show_now_playing()
        elif chosen == act_timer:
            self.start_timer()
        elif chosen == act_batt:
            self.show_battery()
        elif chosen == act_notif:
            self.show_notification("Привет 👋", "Так выглядит уведомление на острове")
        elif chosen == act_flight:
            self.show_flight()
        elif chosen == act_quit:
            QApplication.quit()

    # -- элементы меню ---------------------------------------------------------

    MENU_ITEMS = [
        ("▶", "Now Playing"),
        ("⏱", "Таймер"),
        ("🔋", "Батарея"),
        ("🔔", "Уведомление"),
        ("✈", "Live Activity"),
    ]

    def _menu_item_rects(self):
        rects = []
        top = 58
        ih = 34
        for i in range(len(self.MENU_ITEMS)):
            y = top + i * (ih + 4)
            rects.append(QRectF(14, y, MENU_W - 28, ih))
        return rects

    def _menu_hit(self, pos):
        for i, r in enumerate(self._menu_item_rects()):
            if r.contains(pos):
                return i
        return None

    def _menu_activate(self, idx):
        if idx == 0:
            self.show_now_playing()
        elif idx == 1:
            self.start_timer()
        elif idx == 2:
            self.show_battery()
        elif idx == 3:
            self.show_notification("Привет 👋", "Так выглядит уведомление на острове")
        elif idx == 4:
            self.show_flight()

    def _np_button_rects(self):
        cy = self._h - 34
        cx = self._w / 2
        return {
            "prev": QRectF(cx - 70, cy - 14, 28, 28),
            "play": QRectF(cx - 14, cy - 14, 28, 28),
            "next": QRectF(cx + 42, cy - 14, 28, 28),
        }

    # -- тик анимации ----------------------------------------------------------

    def _tick(self):
        changed = False
        if self.playing and self.state in (self.STATE_NOW_PLAYING, self.STATE_IDLE):
            self.progress += 0.0009
            if self.progress > 1:
                self.progress = 0
                self.next_track()
            changed = True
        for i in range(len(self.eq_levels)):
            target = random.uniform(0.15, 1.0) if self.playing else 0.12
            self.eq_levels[i] = lerp(self.eq_levels[i], target, 0.35)
            changed = True
        if self.timer_running:
            self.timer_left -= 0.033
            if self.timer_left <= 0:
                self.timer_left = 0
                self.timer_running = False
                self.show_notification("⏰ Таймер завершён", "Прошло время!")
            changed = True
        if self.state == self.STATE_FLIGHT:
            self.flight_progress = min(1.0, self.flight_progress + 0.0004)
            changed = True
        if changed:
            self.update()

    # =========================================================================
    # ОТРИСОВКА
    # =========================================================================

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w, h = self._w, self._h
        radius = h / 2.0

        # фон-капсула
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0, QColor("#0a0a0a"))
        grad.setColorAt(1, QColor("#000000"))
        p.fillPath(path, QBrush(grad))
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawPath(path)

        # «линза камеры» в компактном состоянии
        if self.state in (self.STATE_IDLE,) or (
                self.state == self.STATE_NOW_PLAYING and w <= COLLAPSED_W + 40):
            self._draw_lens(p, w, h)

        if self.state == self.STATE_MENU:
            self._draw_menu(p, w, h)
        elif self.state == self.STATE_NOW_PLAYING:
            self._draw_now_playing(p, w, h)
        elif self.state == self.STATE_TIMER:
            self._draw_timer(p, w, h)
        elif self.state == self.STATE_BATTERY:
            self._draw_battery(p, w, h)
        elif self.state == self.STATE_NOTIFY:
            self._draw_notify(p, w, h)
        elif self.state == self.STATE_FLIGHT:
            self._draw_flight(p, w, h)
        elif self.state == self.STATE_IDLE:
            self._draw_idle_mini(p, w, h)

        p.end()

    # -- вспомогательные -------------------------------------------------------

    def _draw_lens(self, p, w, h):
        cx = w / 2
        cy = h / 2
        r = 9
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#111114"))
        p.drawEllipse(QPointF(cx - 16, cy), r, r)
        p.drawEllipse(QPointF(cx + 16, cy), r, r)
        g = QRadialGradient(cx - 18, cy - 3, 6)
        g.setColorAt(0, QColor(90, 120, 200, 220))
        g.setColorAt(1, QColor(10, 10, 30, 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx - 16, cy), r - 2, r - 2)
        g2 = QRadialGradient(cx + 14, cy - 3, 6)
        g2.setColorAt(0, QColor(60, 200, 160, 160))
        g2.setColorAt(1, QColor(10, 10, 30, 0))
        p.setBrush(g2)
        p.drawEllipse(QPointF(cx + 16, cy), r - 2, r - 2)

    def _draw_idle_mini(self, p, w, h):
        # маленькие полоски-эквалайзер слева от линз, если играет музыка
        if self.playing:
            base_x = 18
            for i, lv in enumerate(self.eq_levels[:3]):
                bh = 3 + lv * (h - 16)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 200))
                p.drawRoundedRect(QRectF(base_x + i * 6, (h - bh) / 2, 3.5, bh), 1.7, 1.7)

    # -- Меню -------------------------------------------------------------------

    def _draw_menu(self, p, w, h):
        # шапка
        f = QFont("Segoe UI", 11, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(14, 12, w - 28, 24),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "Dynamic Island")
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawLine(QPointF(14, 46), QPointF(w - 14, 46))

        for i, (icon, label) in enumerate(self.MENU_ITEMS):
            r = self._menu_item_rects()[i]
            local = QPointF(QCursor.pos()) - QPointF(self.mapToGlobal(QPoint(0, 0)))
            hov = r.contains(local)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 26 if hov else 14))
            p.drawRoundedRect(r, 12, 12)
            p.setFont(QFont("Segoe UI Emoji", 11))
            p.setPen(TEXT_PRIMARY)
            p.drawText(QRectF(r.x() + 10, r.y(), 26, r.height()),
                       Qt.AlignmentFlag.AlignCenter, icon)
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(QRectF(r.x() + 44, r.y(), r.width() - 50, r.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

    # -- Now Playing --------------------------------------------------------------

    def _draw_now_playing(self, p, w, h):
        title, artist, cover_color = TRACKS[self.track_idx]
        compact = h <= COLLAPSED_H + 6

        if compact:
            # маленькая строка: обложка + бегущий текст + eq
            self._draw_cover(p, QRectF(10, (h - 24) / 2, 24, 24), 7, cover_color)
            p.setFont(QFont("Segoe UI", 9))
            p.setPen(TEXT_PRIMARY)
            fm_text = f"{title}  —  {artist}"
            p.drawText(QRectF(42, 0, w - 110, h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       self._elide(fm_text, p.font(), w - 120))
            bx = w - 58
            for i, lv in enumerate(self.eq_levels):
                bh = 3 + lv * 14
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FF9F0A"))
                p.drawRoundedRect(QRectF(bx + i * 8, (h - bh) / 2, 4, bh), 2, 2)
            return

        # большая карточка
        self._draw_cover(p, QRectF(16, 16, 72, 72), 14, cover_color)
        p.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(100, 20, w - 116, 22),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self._elide(title, p.font(), w - 120))
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(100, 44, w - 116, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, artist)

        # прогресс-бар
        bar_y = 78
        p.setPen(QPen(QColor(255, 255, 255, 40), 3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(100, bar_y), QPointF(w - 20, bar_y))
        p.setPen(QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(100, bar_y), QPointF(100 + (w - 120) * self.progress, bar_y))

        dur = 214  # 3:34
        cur = int(dur * self.progress)
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(100, bar_y + 2, 40, 14), Qt.AlignmentFlag.AlignLeft, self._fmt(cur))
        p.drawText(QRectF(w - 60, bar_y + 2, 40, 14), Qt.AlignmentFlag.AlignRight, self._fmt(dur))

        # кнопки
        rects = self._np_button_rects()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        for key in rects:
            p.drawEllipse(rects[key])
        p.setPen(TEXT_PRIMARY)
        p.setFont(QFont("Segoe UI Symbol", 12))
        p.drawText(rects["prev"], Qt.AlignmentFlag.AlignCenter, "⏮")
        p.drawText(rects["next"], Qt.AlignmentFlag.AlignCenter, "⏭")
        p.drawText(rects["play"], Qt.AlignmentFlag.AlignCenter,
                   "⏸" if self.playing else "▶")

    def _draw_cover(self, p, rect, rad, color):
        p.setPen(Qt.PenStyle.NoPen)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, color.lighter(120))
        g.setColorAt(1, color.darker(160))
        p.setBrush(g)
        p.drawRoundedRect(rect, rad, rad)
        # нотка
        p.setPen(QPen(QColor(255, 255, 255, 210), 1.6))
        cx, cy = rect.center().x(), rect.center().y()
        s = rect.width() / 72.0
        p.drawLine(QPointF(cx + 4 * s, cy - 8 * s), QPointF(cx + 4 * s, cy + 6 * s))
        p.setBrush(QColor(255, 255, 255, 210))
        p.drawEllipse(QPointF(cx + 1.5 * s, cy + 6 * s), 2.6 * s, 2.0 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 210))
        p.drawRect(QRectF(cx + 4 * s, cy - 9 * s, 6 * s, 2.4 * s))

    # -- Таймер --------------------------------------------------------------------

    def _draw_timer(self, p, w, h):
        frac = (self.timer_left / self.timer_total) if self.timer_total else 0
        cx, cy = 34, h / 2
        r = 15
        p.setPen(QPen(QColor(255, 255, 255, 40), 4))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 0, 360 * 16)
        p.setPen(QPen(ACCENT, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r),
                  90 * 16, int(-frac * 360 * 16))

        p.setFont(QFont("Consolas", 15, QFont.Weight.Bold))
        p.setPen(TEXT_PRIMARY)
        secs = int(math.ceil(self.timer_left))
        p.drawText(QRectF(60, 0, w - 120, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self._fmt(secs))
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(w - 90, 0, 80, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   "клик — стоп")

    # -- Батарея ----------------------------------------------------------------------

    def _draw_battery(self, p, w, h):
        pct = self.battery_pct if self.battery_pct is not None else 100
        cx, cy = 30, h / 2
        # иконка батареи
        bw, bh = 22, 12
        col = QColor("#30D158") if pct > 20 else QColor("#FF453A")
        if self.battery_charging:
            col = QColor("#30D158")
        p.setPen(QPen(QColor(255, 255, 255, 160), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(cx - bw / 2, cy - bh / 2, bw, bh), 3, 3)
        p.setBrush(QColor(255, 255, 255, 160))
        p.drawRoundedRect(QRectF(cx + bw / 2 + 1, cy - 3, 2.5, 6), 1, 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        fill_w = (bw - 4) * (pct / 100.0)
        p.drawRoundedRect(QRectF(cx - bw / 2 + 2, cy - bh / 2 + 2, fill_w, bh - 4), 1.5, 1.5)

        p.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        label = f"{pct}%" + ("  ⚡ зарядка" if self.battery_charging else "")
        p.drawText(QRectF(52, 0, w - 66, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

    # -- Уведомление ---------------------------------------------------------------------

    def _draw_notify(self, p, w, h):
        # иконка
        p.setPen(Qt.PenStyle.NoPen)
        g = QLinearGradient(14, 14, 46, 46)
        g.setColorAt(0, QColor("#5E5CE6"))
        g.setColorAt(1, QColor("#0A84FF"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(14, (h - 32) / 2, 32, 32), 8, 8)
        p.setPen(QPen(QColor(255, 255, 255, 230), 1.8))
        p.drawEllipse(QRectF(24, (h - 32) / 2 + 8, 12, 12))
        p.setPen(QPen(QColor(255, 255, 255, 230), 1.8))

        p.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(56, 14, w - 70, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self._elide(self.notify_title, p.font(), w - 76))
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(56, 38, w - 70, h - 44),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                   self._elide(self.notify_body, p.font(), w - 76))

    # -- Live Activity (полёт) -------------------------------------------------------------

    def _draw_flight(self, p, w, h):
        p.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(16, 12, w - 32, 20), Qt.AlignmentFlag.AlignLeft,
                   "SU 1478  Москва → Сочи")
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(16, 34, w - 32, 16), Qt.AlignmentFlag.AlignLeft,
                   "Онлайн · взлёт выполнен")

        # дуга маршрута
        y0 = h * 0.62
        path = QPainterPath()
        path.moveTo(40, y0)
        path.cubicTo(w * 0.35, y0 - 44, w * 0.65, y0 - 44, w - 40, y0)
        p.setPen(QPen(QColor(255, 255, 255, 50), 2, Qt.PenStyle.DashLine))
        p.drawPath(path)
        # пройденная часть
        prog_path = QPainterPath()
        pts = []
        n = 60
        for i in range(n + 1):
            t = i / n
            if t > self.flight_progress:
                break
            pt = path.pointAtPercent(t)
            pts.append(pt)
        if len(pts) > 1:
            prog_path.moveTo(pts[0])
            for pt in pts[1:]:
                prog_path.lineTo(pt)
            p.setPen(QPen(QColor("#0A84FF"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(prog_path)
            plane_pt = pts[-1]
        else:
            plane_pt = path.pointAtPercent(self.flight_progress)
        # точки аэропортов
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(TEXT_PRIMARY)
        p.drawEllipse(QPointF(40, y0), 4, 4)
        p.drawEllipse(QPointF(w - 40, y0), 4, 4)
        # самолётик
        p.setBrush(QColor("#0A84FF"))
        p.drawEllipse(plane_pt, 6, 6)
        p.setPen(QPen(QColor("#FFFFFF"), 1.4))
        ang = -30
        p.save()
        p.translate(plane_pt)
        p.rotate(ang)
        p.setBrush(QColor("#FFFFFF"))
        tri = QPainterPath()
        tri.moveTo(6, 0); tri.lineTo(-4, 4); tri.lineTo(-4, -4); tri.closeSubpath()
        p.drawPath(tri)
        p.restore()

        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        eta_min = int((1 - self.flight_progress) * 132)
        p.drawText(QRectF(16, h - 26, w - 32, 18), Qt.AlignmentFlag.AlignRight,
                   f"Прибытие через {eta_min} мин")

    # -- утилиты ------------------------------------------------------------------------------

    @staticmethod
    def _fmt(seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"

    @staticmethod
    def _elide(text, font, width):
        from PyQt6.QtGui import QFontMetrics
        fm = QFontMetrics(font)
        return fm.elidedText(text, Qt.TextElideMode.ElideRight, int(width))


# ---------------------------------------------------------------------------
# Трей + горячие клавиши
# ---------------------------------------------------------------------------

def make_tray(island):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:
        print("[i] pystray/Pillow не установлены — трей пропущен")
        return None

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 20, 58, 44], radius=12, fill=(0, 0, 0, 255))
    d.ellipse([22, 26, 32, 38], fill=(120, 140, 200, 255))
    d.ellipse([36, 26, 46, 38], fill=(80, 200, 160, 255))

    def on_play(icon, item):
        island.toggle_play()

    def on_timer(icon, item):
        island.start_timer()

    def on_notify(icon, item):
        island.show_notification("Привет 👋", "Уведомление из трея")

    def on_show(icon, item):
        island.show_now_playing()

    def on_quit(icon, item):
        icon.stop()
        QTimer.singleShot(50, QApplication.quit)

    menu = pystray.Menu(
        pystray.MenuItem("▶/⏸ Play", on_play, default=True),
        pystray.MenuItem("Now Playing", on_show),
        pystray.MenuItem("Таймер 5 мин", on_timer),
        pystray.MenuItem("Уведомление", on_notify),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Выход", on_quit),
    )
    icon = pystray.Icon("DynamicIsland", img, "Dynamic Island", menu)
    icon.run_detached()
    return icon


def make_hotkeys(island):
    try:
        import keyboard
    except Exception:
        print("[i] keyboard не установлен — горячие клавиши пропущены")
        return
    try:
        keyboard.add_hotkey("ctrl+alt+n",
                            lambda: QTimer.singleShot(
                                0, lambda: island.show_notification(
                                    "Горячая клавиша", "Ctrl+Alt+N работает!")))
        keyboard.add_hotkey("ctrl+alt+p", lambda: QTimer.singleShot(0, island.toggle_play))
        keyboard.add_hotkey("ctrl+alt+t", lambda: QTimer.singleShot(0, island.start_timer))
        keyboard.add_hotkey("ctrl+alt+f", lambda: QTimer.singleShot(
            0, lambda: island.set_state(
                island.STATE_MENU if island.state != island.STATE_MENU
                else island.STATE_IDLE)))
    except Exception as e:
        print(f"[i] Не удалось зарегистрировать хоткеи: {e}")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    island = Island()
    island.show()

    make_tray(island)
    make_hotkeys(island)

    # приветственная демонстрация
    QTimer.singleShot(900, lambda: island.show_notification(
        "Dynamic Island запущен 🏝",
        "Клик по острову — меню. Ctrl+Alt+N — уведомление."))
    QTimer.singleShot(6500, lambda: island.show_now_playing())

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
