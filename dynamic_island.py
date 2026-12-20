# -*- coding: utf-8 -*-
"""
Top Island для Windows — «динамический остров» в стиле Top Island
из Microsoft Store: тёмная матовая capsule, приклеенная к верхнему краю
экрана по центру. Спокойный интерфейс без лишних движений:
никаких прыгающих анимаций и бегущих строк — только статичные карточки,
плавное (короткое) изменение размера и деликатные индикаторы.

Состояния:
  * Idle        — компактная капсула: часы + статус-иконки (как в Top Island).
  * Now Playing — обложка, трек, прогресс, кнопки ⏮ ⏯ ⏭.
  * Timer       — обратный отсчёт с круговым прогрессом.
  * Battery     — уровень заряда (GetSystemPowerStatus).
  * Notify      — уведомление, автоскрытие.
  * Menu        — клик по капсуле открывает список активностей.

Горячие клавиши: Ctrl+Alt+N уведомление · Ctrl+Alt+P плей/пауза ·
Ctrl+Alt+T таймер · Ctrl+Alt+F меню. Esc — свернуть. ПКМ — контекстное меню.

Запуск: python dynamic_island.py   (или DynamicIsland.exe после сборки)
"""

import sys
import time
import math
import ctypes
from ctypes import wintypes

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QPoint, QPropertyAnimation, QEasingCurve,
    pyqtProperty, QTimer, QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QFont, QFontMetrics, QPainterPath,
    QLinearGradient, QRadialGradient, QIcon, QCursor, QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QMenu, QGraphicsDropShadowEffect,
)

IS_WINDOWS = sys.platform == "win32"

# ---------------------------------------------------------------------------
# Конфигурация
# ---------------------------------------------------------------------------

CAP_BG_TOP = QColor("#141414")     # лёгкий Mica-градиент capsule
CAP_BG_BOT = QColor("#050505")
TEXT_PRIMARY = QColor("#FFFFFF")
TEXT_SECONDARY = QColor(255, 255, 255, 150)
ACCENT = QColor("#4CC2FF")         # спокойный синий (стиль Fluent)
GREEN = QColor("#6CEE8B")

IDLE_W, IDLE_H = 260, 36
MENU_W, MENU_H = 320, 250
NP_ROW_W, NP_ROW_H = 340, 40          # компактная строка проигрывания
NP_CARD_W, NP_CARD_H = 360, 168       # развёрнутая карточка
TIMER_W, TIMER_H = 320, 44
BATTERY_W, BATTERY_H = 280, 40
NOTIFY_W, NOTIFY_H = 360, 84

ANIM_MS = 200                          # короткое, спокойное морфинг-переход
ANIM_EASE = QEasingCurve.Type.OutCubic # без «отскоков»

TRACKS = [
    ("Blinding Lights", "The Weeknd", QColor("#e63946")),
    ("Save Your Tears", "The Weeknd", QColor("#457b9d")),
    ("Starboy", "The Weeknd", QColor("#f4a261")),
]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# Реальные медиа-контролы Windows — опционально
# ---------------------------------------------------------------------------

class MediaSession:
    """Play/pause через winmm.dll (без внешних зависимостей)."""

    def __init__(self):
        self.available = False
        if not IS_WINDOWS:
            return
        try:
            self._dll = ctypes.windll.winmm
            self.available = True
        except Exception:
            pass

    def play_pause(self):
        if self.available:
            try:
                self._dll.mciSendStringW("pause cdaudio", None, 0, None)
                return True
            except Exception:
                pass
        return False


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

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Top Island")

        screen = QApplication.primaryScreen().availableGeometry()
        self.screen_w = screen.width()
        self.top_y = screen.y()

        # анимируемые размеры
        self._w = float(IDLE_W)
        self._h = float(IDLE_H)
        self.state = self.STATE_IDLE
        self.np_expanded = False

        # now playing
        self.track_idx = 0
        self.playing = True
        self.progress = 0.35
        self.eq_phases = [0.6, 1.2, 0.3]   # фиксированные фазы — без случайности

        # timer
        self.timer_total = 5 * 60
        self.timer_left = self.timer_total
        self.timer_running = False

        # battery
        self.battery_pct = None
        self.battery_charging = False

        # notify
        self.notify_title = ""
        self.notify_body = ""

        # hover / drag
        self.hovered = False
        self._dragging = False
        self.drag_offset = None

        # media
        self.media = MediaSession()

        # animations — короткие, OutCubic (спокойно, без bounce)
        self.anim_w = QPropertyAnimation(self, b"targetW", self)
        self.anim_h = QPropertyAnimation(self, b"targetH", self)
        for a in (self.anim_w, self.anim_h):
            a.setDuration(ANIM_MS)
            a.setEasingCurve(ANIM_EASE)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 0, 0, 140))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)

        # медленный «живой» тик (часы, эквалайзер, прогресс) — 10 fps, без дёрганья
        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self._tick)
        self.frame_timer.start(100)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._auto_hide)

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

    # -- размещение ------------------------------------------------------------

    def _place(self):
        if self.drag_offset is not None:
            x = int(self.screen_w / 2 + self.drag_offset - self._w / 2)
        else:
            x = int(self.screen_w / 2 - self._w / 2)
        margin = 40
        x = clamp(x, margin, self.screen_w - int(self._w) - margin)
        self.move(x, int(self.top_y))

    def _set_center(self, cx):
        self.move(int(cx - self._w / 2), int(self.top_y))

    # -- смена состояния ---------------------------------------------------------

    def set_state(self, state, duration=ANIM_MS):
        np_relayout = (state == self.STATE_NOW_PLAYING
                       and self.state == self.STATE_NOW_PLAYING)
        if state == self.state and not np_relayout:
            return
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
        elif state == self.STATE_BATTERY:
            self.hide_timer.start(4000)
        else:
            self.hide_timer.stop()

    def _size_for_state(self, state):
        if state == self.STATE_MENU:
            return (MENU_W, MENU_H)
        if state == self.STATE_NOW_PLAYING:
            if self.np_expanded:
                return (NP_CARD_W, NP_CARD_H)
            return (NP_ROW_W, NP_ROW_H)
        if state == self.STATE_TIMER:
            return (TIMER_W, TIMER_H)
        if state == self.STATE_BATTERY:
            return (BATTERY_W, BATTERY_H)
        if state == self.STATE_NOTIFY:
            return (NOTIFY_W, NOTIFY_H)
        return (IDLE_W, IDLE_H)

    def _auto_hide(self):
        if self.state in (self.STATE_NOTIFY, self.STATE_BATTERY):
            self.set_state(self.STATE_IDLE)

    # -- действия ------------------------------------------------------------------

    def toggle_play(self):
        self.playing = not self.playing
        if IS_WINDOWS:
            self.media.play_pause()
        if self.state != self.STATE_NOW_PLAYING:
            self.show_now_playing(expand=False)
        else:
            self.update()

    def next_track(self):
        self.track_idx = (self.track_idx + 1) % len(TRACKS)
        self.progress = 0.0
        self.update()

    def prev_track(self):
        self.track_idx = (self.track_idx - 1) % len(TRACKS)
        self.progress = 0.0
        self.update()

    def show_now_playing(self, expand=False):
        self.np_expanded = expand
        self.set_state(self.STATE_NOW_PLAYING)

    def toggle_np_expand(self):
        self.np_expanded = not self.np_expanded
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

    def show_notification(self, title="Top Island", body="Готово!"):
        self.notify_title = title
        self.notify_body = body
        self.set_state(self.STATE_NOTIFY)

    def read_battery(self):
        try:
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
            if IS_WINDOWS and ctypes.windll.kernel32.GetSystemPowerStatus(
                    ctypes.byref(sps)):
                self.battery_pct = sps.BatteryLifePercent
                self.battery_charging = bool(sps.ACLineStatus)
            else:
                raise OSError
        except Exception:
            if self.battery_pct is None:
                self.battery_pct = 87  # демо вне Windows

    # -- события мыши ---------------------------------------------------------------

    def mouseMoveEvent(self, ev):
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
                self.drag_offset = None
                va = QVariantAnimation(self)
                va.setStartValue(self.x() + self._w / 2)
                va.setEndValue(self.screen_w / 2)
                va.setDuration(260)
                va.setEasingCurve(QEasingCurve.Type.OutCubic)
                va.valueChanged.connect(self._set_center)
                va.start()
            else:
                self._handle_click(ev.position())
        super().mouseReleaseEvent(ev)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(ev.globalPosition().toPoint())
        super().mousePressEvent(ev)

    def enterEvent(self, ev):
        self.hovered = True
        self.update()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.hovered = False
        self.update()
        super().leaveEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.set_state(self.STATE_IDLE)
        super().keyPressEvent(ev)

    def _handle_click(self, pos):
        if self.state == self.STATE_MENU:
            idx = self._menu_hit(pos)
            if idx is not None:
                self._menu_activate(idx)
            else:
                self.set_state(self.STATE_IDLE)
            return
        if self.state == self.STATE_NOW_PLAYING:
            if self.np_expanded:
                r = self._np_button_rects()
                if r["prev"].contains(pos):
                    self.prev_track(); return
                if r["play"].contains(pos):
                    self.toggle_play(); return
                if r["next"].contains(pos):
                    self.next_track(); return
            self.toggle_np_expand()
            return
        if self.state == self.STATE_TIMER:
            self.stop_timer(); return
        if self.state in (self.STATE_NOTIFY, self.STATE_BATTERY):
            self.set_state(self.STATE_IDLE); return
        if self.state == self.STATE_IDLE:
            self.set_state(self.STATE_MENU)

    # -- контекстное меню -------------------------------------------------------------

    def _show_context_menu(self, global_pos):
        m = QMenu(self)
        m.setStyleSheet("""
            QMenu { background:#1c1c1e; color:white; border:1px solid #333;
                    padding:6px; }
            QMenu::item { padding:6px 22px; border-radius:6px; }
            QMenu::item:selected { background:#2d2d30; }
            QMenu::separator { height:1px; background:#333; margin:4px 8px; }
        """)
        act_np = m.addAction("Now Playing")
        act_timer = m.addAction("Таймер 5 мин")
        act_batt = m.addAction("Батарея")
        act_notif = m.addAction("Уведомление")
        m.addSeparator()
        act_quit = m.addAction("Выход")
        chosen = m.exec(global_pos)
        if chosen == act_np:
            self.show_now_playing(expand=True)
        elif chosen == act_timer:
            self.start_timer()
        elif chosen == act_batt:
            self.show_battery()
        elif chosen == act_notif:
            self.show_notification("Привет", "Так выглядит уведомление на острове")
        elif chosen == act_quit:
            QApplication.quit()

    # -- элементы меню -------------------------------------------------------------------

    MENU_ITEMS = [
        ("music", "Now Playing"),
        ("timer", "Таймер"),
        ("battery", "Батарея"),
        ("bell", "Уведомление"),
    ]

    def _menu_item_rects(self):
        rects = []
        top = 58
        ih = 36
        for i in range(len(self.MENU_ITEMS)):
            y = top + i * (ih + 4)
            rects.append(QRectF(14, y, MENU_W - 28, ih))
        return rects

    def _menu_hit(self, pos):
        pt = QPointF(pos) if isinstance(pos, QPoint) else pos
        for i, r in enumerate(self._menu_item_rects()):
            if r.contains(pt):
                return i
        return None

    def _menu_activate(self, idx):
        if idx == 0:
            self.show_now_playing(expand=True)
        elif idx == 1:
            self.start_timer()
        elif idx == 2:
            self.show_battery()
        elif idx == 3:
            self.show_notification("Привет", "Уведомление из меню острова")

    def _np_button_rects(self):
        cy = NP_CARD_H - 32
        cx = NP_CARD_W / 2
        return {
            "prev": QRectF(cx - 66, cy - 13, 26, 26),
            "play": QRectF(cx - 13, cy - 13, 26, 26),
            "next": QRectF(cx + 40, cy - 13, 26, 26),
        }

    # -- тик -----------------------------------------------------------------------------

    def _tick(self):
        changed = False
        now = time.time()
        if self.playing and self.state == self.STATE_NOW_PLAYING:
            self.progress += 0.1 / 214.0  # реальный ход ~трек 3:34
            if self.progress > 1:
                self.progress = 0
                self.next_track()
            changed = True
        if self.timer_running:
            self.timer_left -= 0.1
            if self.timer_left <= 0:
                self.timer_left = 0
                self.timer_running = False
                self.show_notification("Таймер завершён", "Прошло время!")
            changed = True
        if self.state == self.STATE_IDLE and int(now) % 60 < 1:
            changed = True  # обновить часы раз в минуту
        if changed:
            self.update()

    def _eq_heights(self):
        """Спокойный эквалайзер: синусоиды с фиксированными фазами."""
        t = time.time()
        if not self.playing:
            return [0.18, 0.12, 0.18]
        hs = []
        for i, ph in enumerate(self.eq_phases):
            v = 0.5 + 0.42 * math.sin(t * (1.6 + 0.35 * i) + ph * 6.0)
            hs.append(clamp(v, 0.12, 1.0))
        return hs

    # =========================================================================
    # ОТРИСОВКА
    # =========================================================================

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w, h = self._w, self._h
        radius = h / 2.0

        # capsule — тёмная матовая подложка (стиль Top Island / Mica dark)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0, CAP_BG_TOP)
        grad.setColorAt(1, CAP_BG_BOT)
        p.fillPath(path, QBrush(grad))
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawPath(path)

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
        else:
            self._draw_idle(p, w, h)
        p.end()

    # -- Idle: часы + статус-иконки (вид как у Top Island) ----------------------

    def _draw_idle(self, p, w, h):
        # часы слева
        t = time.strftime("%H:%M")
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(16, 0, 56, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, t)

        # разделитель
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        p.drawLine(QPointF(76, h / 2 - 8), QPointF(76, h / 2 + 8))

        # центр — мини-индикатор проигрывания (спокойный, 3 полоски)
        hs = self._eq_heights()
        bx = w / 2 - 14
        for i, v in enumerate(hs):
            bh = 4 + v * 12
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 210 if self.playing else 90))
            p.drawRoundedRect(QRectF(bx + i * 9, (h - bh) / 2, 4, bh), 2, 2)

        # справа — батарея и wifi (статичные глифы)
        self._draw_glyph_battery(p, w - 46, h / 2, self.battery_pct or 87,
                                 self.battery_charging)
        self._draw_glyph_wifi(p, w - 24, h / 2)

    def _draw_glyph_battery(self, p, cx, cy, pct, charging):
        bw, bh = 18, 10
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(cx - bw / 2, cy - bh / 2, bw, bh), 2.5, 2.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 170))
        p.drawRoundedRect(QRectF(cx + bw / 2 + 1, cy - 2.2, 2, 4.4), 1, 1)
        col = GREEN if pct > 20 else QColor("#FF6B6B")
        fill_w = (bw - 4) * clamp(pct / 100.0, 0, 1)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(cx - bw / 2 + 2, cy - bh / 2 + 2,
                                 max(fill_w, 0.1), bh - 4), 1.2, 1.2)
        if charging:
            p.setBrush(QColor("#FFFFFF"))
            bolt = QPainterPath()
            bolt.moveTo(cx + 1.2, cy - 4.2)
            bolt.lineTo(cx - 1.8, cy + 0.4)
            bolt.lineTo(cx - 0.2, cy + 0.4)
            bolt.lineTo(cx - 1.2, cy + 4.2)
            bolt.lineTo(cx + 1.8, cy - 0.4)
            bolt.lineTo(cx + 0.2, cy - 0.4)
            bolt.closeSubpath()
            p.drawPath(bolt)

    def _draw_glyph_wifi(self, p, cx, cy):
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.6,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for r in (3.5, 6.5, 9.5):
            p.drawArc(QRectF(cx - r, cy - r + 3, 2 * r, 2 * r),
                      55 * 16, 70 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 170))
        p.drawEllipse(QPointF(cx, cy + 6.5), 1.4, 1.4)

    # -- Меню -------------------------------------------------------------------------

    def _draw_menu(self, p, w, h):
        f = QFont("Segoe UI", 11, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(16, 12, w - 32, 24),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "Активности")
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.drawLine(QPointF(14, 46), QPointF(w - 14, 46))

        local = QPointF(QCursor.pos()) - QPointF(self.mapToGlobal(QPoint(0, 0)))
        icons = {
            "music": self._icon_music, "timer": self._icon_timer,
            "battery": self._icon_battery, "bell": self._icon_bell,
        }
        for i, (icon, label) in enumerate(self.MENU_ITEMS):
            r = self._menu_item_rects()[i]
            hov = r.contains(local)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 22 if hov else 10))
            p.drawRoundedRect(r, 10, 10)
            box = QRectF(r.x() + 8, r.y() + (r.height() - 20) / 2, 20, 20)
            icons[icon](p, box, ACCENT if icon == "music" else QColor("#B9B9C1"))
            p.setFont(QFont("Segoe UI", 10))
            p.setPen(TEXT_PRIMARY)
            p.drawText(QRectF(r.x() + 40, r.y(), r.width() - 46, r.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       label)

    # -- иконки (векторные, без эмодзи — стабильный вид в .exe) ------------------

    def _icon_music(self, p, r, col):
        p.setPen(QPen(col, 1.6))
        p.setBrush(col)
        cx, cy = r.center().x(), r.center().y()
        s = r.width() / 20.0
        p.drawLine(QPointF(cx + 3 * s, cy - 6 * s), QPointF(cx + 3 * s, cy + 4 * s))
        p.drawEllipse(QPointF(cx + 0.8 * s, cy + 4 * s), 2.4 * s, 1.9 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(cx + 3 * s, cy - 6.6 * s, 5 * s, 2 * s))

    def _icon_timer(self, p, r, col):
        cx, cy = r.center().x(), r.center().y()
        rad = r.width() / 2 - 2
        p.setPen(QPen(col, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy + 1), rad, rad)
        p.drawLine(QPointF(cx, cy + 1), QPointF(cx, cy - rad + 3))
        p.drawLine(QPointF(cx, cy + 1), QPointF(cx + 3.5, cy + 3))

    def _icon_battery(self, p, r, col):
        cx, cy = r.center().x(), r.center().y()
        p.setPen(QPen(col, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(cx - 7, cy - 4, 12, 8), 2, 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(cx + 5.6, cy - 1.6, 1.8, 3.2), 0.8, 0.8)
        p.drawRoundedRect(QRectF(cx - 5.4, cy - 2.4, 6.5, 4.8), 1, 1)

    def _icon_bell(self, p, r, col):
        cx, cy = r.center().x(), r.center().y()
        p.setPen(QPen(col, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        bell = QPainterPath()
        bell.moveTo(cx - 5.5, cy + 3)
        bell.cubicTo(cx - 5.5, cy - 6, cx - 3.5, cy - 7, cx, cy - 7)
        bell.cubicTo(cx + 3.5, cy - 7, cx + 5.5, cy - 6, cx + 5.5, cy + 3)
        p.drawPath(bell)
        p.drawLine(QPointF(cx - 7, cy + 3), QPointF(cx + 7, cy + 3))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy + 5.5), 1.6, 1.6)

    # -- Now Playing ---------------------------------------------------------------------

    def _draw_now_playing(self, p, w, h):
        title, artist, cover_color = TRACKS[self.track_idx]
        if not self.np_expanded:
            # компактная строка: обложка + текст + eq (без движения окна)
            self._draw_cover(p, QRectF(10, (h - 24) / 2, 24, 24), 6, cover_color)
            p.setFont(QFont("Segoe UI", 9))
            p.setPen(TEXT_PRIMARY)
            fm = QFontMetrics(p.font())
            txt = fm.elidedText(f"{title} — {artist}",
                                Qt.TextElideMode.ElideRight, int(w - 110))
            p.drawText(QRectF(42, 0, w - 110, h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       txt)
            hs = self._eq_heights()
            bx = w - 52
            for i, v in enumerate(hs):
                bh = 3 + v * 13
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 200))
                p.drawRoundedRect(QRectF(bx + i * 8, (h - bh) / 2, 4, bh), 2, 2)
            return

        # ---- развёрнутая карточка ----
        self._draw_cover(p, QRectF(16, 16, 68, 68), 12, cover_color)
        p.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(98, 22, w - 114, 22),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(title, Qt.TextElideMode.ElideRight, int(w - 114)))
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(98, 46, w - 114, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   artist)

        bar_y = 76
        p.setPen(QPen(QColor(255, 255, 255, 36), 3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(98, bar_y), QPointF(w - 20, bar_y))
        p.setPen(QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(98, bar_y),
                   QPointF(98 + (w - 118) * self.progress, bar_y))

        dur = 214
        cur = int(dur * self.progress)
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(98, bar_y + 3, 40, 14), Qt.AlignmentFlag.AlignLeft,
                   self._fmt(cur))
        p.drawText(QRectF(w - 60, bar_y + 3, 40, 14), Qt.AlignmentFlag.AlignRight,
                   self._fmt(dur))

        rects = self._np_button_rects()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        for key in rects:
            p.drawEllipse(rects[key])
        # векторные кнопки
        p.setBrush(TEXT_PRIMARY)
        self._glyph_prev(p, rects["prev"])
        self._glyph_next(p, rects["next"])
        if self.playing:
            self._glyph_pause(p, rects["play"])
        else:
            self._glyph_play(p, rects["play"])

    def _glyph_play(self, p, r):
        cx, cy = r.center().x(), r.center().y()
        tri = QPainterPath()
        tri.moveTo(cx - 4, cy - 6)
        tri.lineTo(cx + 6, cy)
        tri.lineTo(cx - 4, cy + 6)
        tri.closeSubpath()
        p.drawPath(tri)

    def _glyph_pause(self, p, r):
        cx, cy = r.center().x(), r.center().y()
        p.drawRoundedRect(QRectF(cx - 5, cy - 6, 3.4, 12), 1.4, 1.4)
        p.drawRoundedRect(QRectF(cx + 1.6, cy - 6, 3.4, 12), 1.4, 1.4)

    def _glyph_prev(self, p, r):
        cx, cy = r.center().x(), r.center().y()
        p.drawRect(QRectF(cx - 6, cy - 5, 2, 10))
        tri = QPainterPath()
        tri.moveTo(cx + 5, cy - 5.5)
        tri.lineTo(cx - 2, cy)
        tri.lineTo(cx + 5, cy + 5.5)
        tri.closeSubpath()
        p.drawPath(tri)

    def _glyph_next(self, p, r):
        cx, cy = r.center().x(), r.center().y()
        p.drawRect(QRectF(cx + 4, cy - 5, 2, 10))
        tri = QPainterPath()
        tri.moveTo(cx - 5, cy - 5.5)
        tri.lineTo(cx + 2, cy)
        tri.lineTo(cx - 5, cy + 5.5)
        tri.closeSubpath()
        p.drawPath(tri)

    def _draw_cover(self, p, rect, rad, color):
        p.setPen(Qt.PenStyle.NoPen)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, color.lighter(115))
        g.setColorAt(1, color.darker(170))
        p.setBrush(g)
        p.drawRoundedRect(rect, rad, rad)
        self._icon_music(p, rect.adjusted(rect.width() * 0.28, rect.height() * 0.28,
                                          -rect.width() * 0.28,
                                          -rect.height() * 0.28),
                         QColor(255, 255, 255, 225))

    # -- Таймер ----------------------------------------------------------------------------

    def _draw_timer(self, p, w, h):
        frac = (self.timer_left / self.timer_total) if self.timer_total else 0
        cx, cy = 30, h / 2
        r = 14
        p.setPen(QPen(QColor(255, 255, 255, 36), 3.5))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 0, 360 * 16)
        p.setPen(QPen(ACCENT, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r),
                  90 * 16, int(-frac * 360 * 16))

        p.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        secs = int(math.ceil(self.timer_left))
        p.drawText(QRectF(56, 0, w - 150, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self._fmt(secs))
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        p.drawText(QRectF(w - 92, 0, 80, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   "клик — стоп")

    # -- Батарея ------------------------------------------------------------------------------

    def _draw_battery(self, p, w, h):
        pct = self.battery_pct if self.battery_pct is not None else 100
        self._draw_glyph_battery(p, 28, h / 2, pct, self.battery_charging)
        p.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        label = f"{pct}%" + ("   Зарядка" if self.battery_charging else "")
        p.drawText(QRectF(50, 0, w - 64, h),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

    # -- Уведомление ------------------------------------------------------------------------------

    def _draw_notify(self, p, w, h):
        p.setPen(Qt.PenStyle.NoPen)
        g = QLinearGradient(14, 14, 44, 44)
        g.setColorAt(0, QColor("#5E5CE6"))
        g.setColorAt(1, QColor("#0A84FF"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(14, (h - 30) / 2, 30, 30), 8, 8)
        self._icon_bell(p, QRectF(19, (h - 30) / 2 + 5, 20, 20), QColor("#FFFFFF"))

        p.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        p.setPen(TEXT_PRIMARY)
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(56, 16, w - 72, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.notify_title, Qt.TextElideMode.ElideRight,
                                 int(w - 72)))
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(TEXT_SECONDARY)
        fm2 = QFontMetrics(p.font())
        p.drawText(QRectF(56, 40, w - 72, h - 48),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                   fm2.elidedText(self.notify_body, Qt.TextElideMode.ElideRight,
                                  int(w - 72)))

    # -- утилиты ------------------------------------------------------------------------------------

    @staticmethod
    def _fmt(seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"


# ---------------------------------------------------------------------------
# Трей + горячие клавиши (опционально)
# ---------------------------------------------------------------------------

def make_tray(island):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:
        return None

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 20, 60, 44], radius=12, fill=(20, 20, 20, 255),
                        outline=(90, 90, 100, 255), width=2)
    d.ellipse([26, 27, 38, 37], fill=(76, 194, 255, 255))

    def on_play(icon, item):
        island.toggle_play()

    def on_timer(icon, item):
        island.start_timer()

    def on_notify(icon, item):
        island.show_notification("Привет", "Уведомление из трея")

    def on_show(icon, item):
        island.show_now_playing(expand=True)

    def on_quit(icon, item):
        icon.stop()
        QTimer.singleShot(50, QApplication.quit)

    menu = pystray.Menu(
        pystray.MenuItem("Play/Pause", on_play, default=True),
        pystray.MenuItem("Now Playing", on_show),
        pystray.MenuItem("Таймер 5 мин", on_timer),
        pystray.MenuItem("Уведомление", on_notify),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Выход", on_quit),
    )
    icon = pystray.Icon("TopIsland", img, "Top Island", menu)
    icon.run_detached()
    return icon


def make_hotkeys(island):
    try:
        import keyboard
    except Exception:
        return
    try:
        keyboard.add_hotkey(
            "ctrl+alt+n", lambda: QTimer.singleShot(
                0, lambda: island.show_notification(
                    "Горячая клавиша", "Ctrl+Alt+N работает!")))
        keyboard.add_hotkey("ctrl+alt+p",
                            lambda: QTimer.singleShot(0, island.toggle_play))
        keyboard.add_hotkey("ctrl+alt+t",
                            lambda: QTimer.singleShot(0, island.start_timer))
        keyboard.add_hotkey("ctrl+alt+f", lambda: QTimer.singleShot(
            0, lambda: island.set_state(
                island.STATE_MENU if island.state != island.STATE_MENU
                else island.STATE_IDLE)))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Top Island")
    app.setQuitOnLastWindowClosed(False)

    island = Island()
    island.read_battery()
    island.show()

    make_tray(island)
    make_hotkeys(island)

    # одно спокойное приветствие при старте
    QTimer.singleShot(800, lambda: island.show_notification(
        "Top Island запущен",
        "Клик — меню. Ctrl+Alt+N — уведомление."))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
