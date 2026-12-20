# -*- coding: utf-8 -*-
"""
Top Island — «динамический остров» для Windows в стиле Top Island
из Microsoft Store.

Принципы дизайна:
  * Тёмная матовая capsule, приклеена к верхнему краю экрана по центру.
  * БЕЗ лишних движений: нет пульсаций, бегущих строк, прыгающих
    эквалайзеров и постоянных перерисовок. Единственная анимация —
    короткое (200 мс) изменение размера капсулы при смене состояния.
  * Никаких сторонних библиотек, кроме PyQt6: никаких pystray / Pillow /
    keyboard (частые причины «exe не запускается»). Трей — средствами Qt.

Состояния:
  Idle        — компактная капсула: часы · батарея · статус.
  Menu        — клик по капсуле: список активностей.
  Now Playing — карточка плеера: обложка, трек, прогресс, ⏮ ⏯ ⏭.
  Timer       — реальный обратный отсчёт с круговым индикатором.
  Battery     — реальный заряд (WinAPI GetSystemPowerStatus).
  Notify      — уведомление, автоскрытие через 5 секунд.

Управление:
  ЛКМ   — действие / меню
  ПКМ   — контекстное меню
  Esc   — свернуть
  Колесо мыши над плеером — системная громкость (Windows)
  Иконка в системном трее (QSystemTrayIcon)

Запуск:  python dynamic_island.py   или   DynamicIsland.exe
"""

import os
import sys
import time
import ctypes

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QTimer, QVariantAnimation, QEasingCurve,
    QBuffer, QIODevice,
)
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QFont, QFontMetrics, QPainterPath,
    QLinearGradient, QPolygonF, QIcon, QPixmap, QAction,
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QMenu, QSystemTrayIcon,
)

import base64

IS_WINDOWS = sys.platform == "win32"

# Встроенная PNG-иконка (не зависит от внешних файлов — важно для .exe)
_ICON_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAABV0lEQVR4nO3Zy3HCMBSF"
    "YZEe0kJqSB1ZMCmAFQ0kJSQNsEoBGRbUQQ20kCLISjNGcH2PJHtkjf9vh20Z3SP5gQgB"
    "AAAAAAAAwJpsahrv95/XqTpS63D4KqqlqNGSCk/lBpF1cFr48fiT03xW2+3u5rMahBzA"
    "sPglFZ4aBqGE8KSctJfiQ7jtn3KpugH0VHyUE4I0A9KT9kDt7+g1EtOrLf719He37fz2"
    "LLd/v3zcbft9+ZbaxnuCdT+QZ0CpR8WPbU89Kn5sey4zgClG3yvS2+8VqYQQ+2/dC2ab"
    "AeoIW8epI1w7E2a/BJaOAFp3oDUCmOvE6nPeOk59zqvHWcwA4otD+isrhxeCt98rTim+"
    "+YuQVaQ6Q6wia0c+cn8uTvU63II3+iFkzICaS6EFtb9uAMP0egkhZ1FEmgE9hZC7IsSa"
    "YMmXrXZVOLWkIEr/FwAAAAAAAABW5h/wfY0q3dHpQAAAAABJRU5ErkJggg=="
)


def app_icon():
    data = base64.b64decode(_ICON_PNG_B64)
    pm = QPixmap()
    pm.loadFromData(data, "PNG")
    return QIcon(pm)

# ---------------------------------------------------------------------------
# Палитра (Fluent / Top Island)
# ---------------------------------------------------------------------------

BG_TOP = QColor("#1B1B1D")
BG_BOT = QColor("#0A0A0B")
STROKE = QColor(255, 255, 255, 26)
TEXT = QColor("#FFFFFF")
DIM = QColor(255, 255, 255, 140)
FAINT = QColor(255, 255, 255, 90)
ACCENT = QColor("#4CC2FF")
GREEN = QColor("#6CEE8B")
YELLOW = QColor("#FFD166")
RED = QColor("#FF6B6B")
BTN_BG = QColor(255, 255, 255, 20)

FONT = "Segoe UI"

# Размеры состояний (ширина, высота)
S_IDLE = (270, 36)
S_MENU = (320, 236)
S_NP = (360, 150)
S_TIMER = (320, 64)
S_BATT = (300, 60)
S_NOTIFY = (360, 84)

ANIM_MS = 200          # единственная анимация — размер капсулы
AUTO_HIDE_MS = 6000    # автоскрытие временных состояний

_last_volume = [65]    # оценка текущей громкости для VolUp/Down


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ---------------------------------------------------------------------------
# Системные данные
# ---------------------------------------------------------------------------

class SystemInfo:
    """Батарея — WinAPI GetSystemPowerStatus; fallback psutil (необязательный).
    Громкость — эмуляция клавиш Volume Up/Down (только по действию юзера)."""

    def __init__(self):
        self.percent = None       # None = батарея не обнаружена
        self.charging = False

    def read(self):
        if IS_WINDOWS:
            try:
                from ctypes import wintypes

                class SPS(ctypes.Structure):
                    _fields_ = [
                        ("ACLineStatus", ctypes.c_ubyte),
                        ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte),
                        ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", wintypes.DWORD),
                        ("BatteryFullLifeTime", wintypes.DWORD),
                    ]
                sps = SPS()
                if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
                    if sps.BatteryFlag != 128 and sps.BatteryLifePercent <= 100:
                        self.percent = int(sps.BatteryLifePercent)
                        self.charging = bool(sps.ACLineStatus)
                    else:
                        self.percent = None
                    return
            except Exception:
                pass
        # вне Windows / ошибка API — необязательный fallback
        try:
            import psutil
            b = psutil.sensors_battery()
            if b:
                self.percent = int(b.percent)
                self.charging = bool(b.power_plugged)
        except Exception:
            pass

    @staticmethod
    def set_volume(percent):
        if not IS_WINDOWS:
            return
        try:
            vk_up, vk_down = 0xAF, 0xAE
            keyevent, keyup = 0, 2
            target = clamp(int(percent), 0, 100)
            delta = target - _last_volume[0]
            keys = ([vk_up] * delta) + ([vk_down] * -delta)
            for vk in keys:
                ctypes.windll.user32.keybd_event(vk, 0, keyevent, 0)
                ctypes.windll.user32.keybd_event(vk, 0, keyup, 0)
            _last_volume[0] = target
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Окно-остров
# ---------------------------------------------------------------------------

class Island(QWidget):
    IDLE, MENU, NP, TIMER, BATTERY, NOTIFY = range(6)

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Top Island")

        self.state = self.IDLE
        self.sys = SystemInfo()

        # Плеер (демо-трек; кнопки работают как UI-плеер)
        self.track = "Midnight City"
        self.artist = "M83"
        self.playing = True
        self.pos_s = 42.0
        self.dur_s = 243.0
        self.volume = 65

        # Таймер
        self.timer_end = 0.0
        self.timer_total = 300

        # Уведомление
        self.note_title = ""
        self.note_body = ""

        # Анимация размера (единственная в приложении)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(ANIM_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(lambda: self.set_state(self.IDLE))

        screen = QApplication.primaryScreen().availableGeometry()
        self._cx = screen.center().x()
        self.resize(*S_IDLE)
        self._place()

        # Такт обновления 1 раз/сек (часы, прогресс, таймер) — без «бегов»
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._on_tick)
        self.tick.start(1000)

    # ---------------- геометрия ----------------

    def _on_anim(self, val):
        w, h = val.toTuple() if hasattr(val, "toTuple") else val
        self.resize(int(w), int(h))
        self._place()

    def _place(self):
        g = QApplication.primaryScreen().availableGeometry()
        x = clamp(self._cx, g.left() + self.width() / 2,
                  g.right() - self.width() / 2) - self.width() / 2
        self.move(int(x), int(g.top()))

    # ---------------- состояния ----------------

    def size_for(self, st):
        return {self.IDLE: S_IDLE, self.MENU: S_MENU, self.NP: S_NP,
                self.TIMER: S_TIMER, self.BATTERY: S_BATT,
                self.NOTIFY: S_NOTIFY}[st]

    def set_state(self, st, animate=True):
        if st in (self.MENU, self.NP, self.TIMER, self.BATTERY, self.NOTIFY):
            self.raise_()
        self.state = st
        tw, th = self.size_for(st)
        if animate:
            self._anim.stop()
            self._anim.setStartValue((self.width(), self.height()))
            self._anim.setEndValue((tw, th))
            self._anim.start()
        else:
            self.resize(tw, th)
            self._place()
        if st in (self.NOTIFY, self.BATTERY):
            self._auto_timer.start(AUTO_HIDE_MS)
        else:
            self._auto_timer.stop()
        self.update()

    # ---------------- действия ----------------

    def toggle_play(self):
        self.playing = not self.playing
        if self.state != self.NP:
            self.set_state(self.NP)
        else:
            self.update()

    def next_track(self):
        self.track, self.artist = "Resonance", "HOME"
        self.pos_s = 0.0
        self.update()

    def prev_track(self):
        self.track, self.artist = "Midnight City", "M83"
        self.pos_s = 0.0
        self.update()

    def start_timer(self, seconds=300):
        self.timer_total = seconds
        self.timer_end = time.time() + seconds
        self.set_state(self.TIMER)

    def stop_timer(self):
        self.timer_end = 0.0
        self.set_state(self.IDLE)

    def show_battery(self):
        self.sys.read()
        self.set_state(self.BATTERY)

    def show_notification(self, title="Top Island", body="Готово!"):
        self.note_title, self.note_body = title, body
        self.set_state(self.NOTIFY)

    def _on_tick(self):
        if self.state == self.NP and self.playing:
            self.pos_s = min(self.pos_s + 1.0, self.dur_s)
            if self.pos_s >= self.dur_s:
                self.next_track()
        elif self.state == self.TIMER and self.timer_end:
            if time.time() >= self.timer_end:
                self.timer_end = 0.0
                self.show_notification("Таймер завершён", "Время вышло!")
                return
        elif self.state == self.BATTERY:
            self.sys.read()
        self.update()

    # ---------------- мышь / клавиатура ----------------

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._click(ev.position())
        elif ev.button() == Qt.MouseButton.RightButton:
            self._context_menu(ev.globalPosition().toPoint())

    def _click(self, pos):
        w, h = self.width(), self.height()
        if self.state == self.IDLE:
            self.set_state(self.MENU)
        elif self.state == self.MENU:
            idx = self._menu_hit(pos)
            if idx is not None:
                self._menu_rows()[idx][2]()
            else:
                self.set_state(self.IDLE)
        elif self.state == self.NP:
            for i, r in enumerate(self._np_buttons(w, h)):
                if r.contains(pos):
                    (self.prev_track, self.toggle_play, self.next_track)[i]()
                    return
            self.set_state(self.IDLE)
        else:  # TIMER / BATTERY / NOTIFY
            self.set_state(self.IDLE)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.set_state(self.IDLE)
        else:
            super().keyPressEvent(ev)

    def wheelEvent(self, ev):
        if self.state == self.NP:
            d = 1 if ev.angleDelta().y() > 0 else -1
            self.volume = clamp(self.volume + d * 5, 0, 100)
            self.sys.set_volume(self.volume)
            self.update()

    # ---------------- хиттест ----------------

    def _menu_rows(self):
        return [("music", "Now Playing", lambda: self.set_state(self.NP)),
                ("timer", "Таймер 5 минут", lambda: self.start_timer(300)),
                ("battery", "Батарея", self.show_battery),
                ("bell", "Тест уведомления",
                 lambda: self.show_notification(
                     "Top Island", "Так выглядит уведомление"))]

    def _menu_row_rects(self, w, h):
        rects, y = [], 44
        for _ in self._menu_rows():
            rects.append(QRectF(10, y, w - 20, 42))
            y += 46
        return rects

    def _menu_hit(self, pos):
        for i, r in enumerate(self._menu_row_rects(self.width(),
                                                   self.height())):
            if r.contains(pos):
                return i
        return None

    def _np_buttons(self, w, h):
        cy = h - 34
        cx = w - 74
        return [QRectF(cx - 44, cy - 15, 30, 30),
                QRectF(cx - 8, cy - 15, 30, 30),
                QRectF(cx + 28, cy - 15, 30, 30)]

    def _context_menu(self, global_pos):
        m = QMenu()
        m.setStyleSheet(
            "QMenu{background:#1c1c1e;color:white;border:1px solid #333;"
            "font-family:'Segoe UI';font-size:13px;padding:4px;}"
            "QMenu::item:selected{background:#2f2f34;border-radius:6px;}")
        a1 = QAction("Now Playing", m)
        a1.triggered.connect(lambda: self.set_state(self.NP))
        a2 = QAction("Таймер 5 мин", m)
        a2.triggered.connect(lambda: self.start_timer(300))
        a3 = QAction("Батарея", m)
        a3.triggered.connect(self.show_battery)
        a4 = QAction("Показать/скрыть", m)
        a4.triggered.connect(self.toggle_visible)
        a5 = QAction("Выход", m)
        a5.triggered.connect(QApplication.quit)
        for a in (a1, a2, a3):
            m.addAction(a)
        m.addSeparator()
        m.addAction(a4)
        m.addAction(a5)
        m.exec(global_pos)

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    # ---------------- отрисовка ----------------

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()

        path = QPainterPath()
        rad = min(h / 2, 22)
        path.addRoundedRect(QRectF(0.5, 0, w - 1, h - 1), rad, rad)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, BG_TOP)
        grad.setColorAt(1.0, BG_BOT)
        p.fillPath(path, QBrush(grad))
        p.setPen(QPen(STROKE, 1))
        p.drawPath(path)

        if self.state == self.IDLE:
            self._draw_idle(p, w, h)
        elif self.state == self.MENU:
            self._draw_menu(p, w, h)
        elif self.state == self.NP:
            self._draw_np(p, w, h)
        elif self.state == self.TIMER:
            self._draw_timer(p, w, h)
        elif self.state == self.BATTERY:
            self._draw_battery(p, w, h)
        elif self.state == self.NOTIFY:
            self._draw_notify(p, w, h)
        p.end()

    # -- шрифты-хелперы --
    @staticmethod
    def _f(px, weight=QFont.Weight.Normal):
        f = QFont(FONT)
        f.setPixelSize(int(round(px)))
        f.setWeight(weight)
        return f

    def _text(self, p, x, y, s, px, col, weight=QFont.Weight.Normal,
              right=False):
        p.setFont(self._f(px, weight))
        p.setPen(col)
        fm = QFontMetrics(self._f(px, weight))
        tw = fm.horizontalAdvance(s)
        if right:
            p.drawText(QPointF(x - tw, y), s)
        else:
            p.drawText(QPointF(x, y), s)

    # -- Idle --
    def _draw_idle(self, p, w, h):
        t = time.strftime("%H:%M")
        self._text(p, 16, h / 2 + 5, t, 14, TEXT, QFont.Weight.DemiBold)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawLine(QPointF(72, 10), QPointF(72, h - 10))
        status = "Готов" if self.sys.percent is None else \
            ("Зарядка" if self.sys.charging else f"{self.sys.percent}%")
        scol = GREEN if (self.sys.charging or self.sys.percent is None) \
            else (YELLOW if (self.sys.percent or 100) <= 20 else DIM)
        p.setBrush(scol)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(86, h / 2), 3.2, 3.2)
        self._text(p, 96, h / 2 + 5, status, 13, DIM)
        pct = self.sys.percent if self.sys.percent is not None else 100
        self._icon_battery(p, QRectF(w - 52, h / 2 - 7, 26, 14),
                           GREEN if (self.sys.charging or pct > 20) else RED,
                           pct, self.sys.charging)

    # -- векторные иконки (статичные) --
    def _icon_battery(self, p, r, col, pct, charging):
        p.save()
        body = QRectF(r.x(), r.y() + 1, r.width() - 4, r.height() - 2)
        p.setPen(QPen(col, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.addRoundedRect(body, 3, 3)
        p.drawPath(path)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(r.right() - 3, r.center().y() - 2.5,
                                 2.4, 5), 1, 1)
        fill_w = (body.width() - 3) * clamp(pct, 0, 100) / 100
        p.drawRoundedRect(QRectF(body.x() + 1.5, body.y() + 1.5,
                                 fill_w, body.height() - 3), 1.5, 1.5)
        if charging:
            p.setPen(QPen(BG_BOT, 1.2))
            c = r.center()
            p.drawLine(QPointF(c.x() - 1, c.y() - 3),
                       QPointF(c.x() + 0.5, c.y() - 0.5))
            p.drawLine(QPointF(c.x() + 0.5, c.y() - 0.5),
                       QPointF(c.x() - 0.8, c.y() + 0.6))
            p.drawLine(QPointF(c.x() - 0.8, c.y() + 0.6),
                       QPointF(c.x() + 1.2, c.y() + 3))
        p.restore()

    def _icon_music(self, p, r, col):
        p.save()
        p.setPen(QPen(col, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = r.center().x(), r.center().y()
        p.drawLine(QPointF(cx + 4.5, cy - 6), QPointF(cx + 4.5, cy + 3.5))
        p.drawLine(QPointF(cx + 4.5, cy - 6), QPointF(cx - 4.5, cy - 4))
        p.drawLine(QPointF(cx - 4.5, cy - 4), QPointF(cx - 4.5, cy + 4))
        p.setBrush(col)
        p.drawEllipse(QPointF(cx - 6, cy + 4), 2.6, 2.2)
        p.drawEllipse(QPointF(cx + 3, cy + 3.5), 2.6, 2.2)
        p.restore()

    def _icon_timer(self, p, r, col):
        p.save()
        c = r.center()
        p.setPen(QPen(col, 1.7))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, 7.5, 7.5)
        p.drawLine(c, QPointF(c.x(), c.y() - 4.5))
        p.drawLine(c, QPointF(c.x() + 3.4, c.y() + 1.2))
        p.setPen(QPen(col, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(c.x() - 3, r.top() - 1.5),
                   QPointF(c.x() + 3, r.top() - 1.5))
        p.restore()

    def _icon_bell(self, p, r, col):
        p.save()
        p.setPen(QPen(col, 1.7, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        c = r.center()
        path = QPainterPath()
        path.moveTo(c.x() - 6, c.y() + 3)
        path.cubicTo(c.x() - 5, c.y() + 1, c.x() - 5, c.y() - 4,
                     c.x(), c.y() - 5.5)
        path.cubicTo(c.x() + 5, c.y() - 4, c.x() + 5, c.y() + 1,
                     c.x() + 6, c.y() + 3)
        p.drawPath(path)
        p.drawLine(QPointF(c.x() - 7, c.y() + 3), QPointF(c.x() + 7, c.y() + 3))
        p.drawArc(QRectF(c.x() - 2, c.y() + 3, 4, 4), 200 * 16, 140 * 16)
        p.restore()

    # -- Menu --
    def _draw_menu(self, p, w, h):
        self._text(p, 16, 26, "Активности", 12, FAINT, QFont.Weight.DemiBold)
        rects = self._menu_row_rects(w, h)
        names = ["music", "timer", "battery", "bell"]
        for i, (_, label, _) in enumerate(self._menu_rows()):
            r = rects[i]
            path = QPainterPath()
            path.addRoundedRect(r, 10, 10)
            p.fillPath(path, QColor(255, 255, 255, 14))
            ir = QRectF(r.x() + 10, r.y() + r.height() / 2 - 10, 20, 20)
            fn = getattr(self, "_icon_" + names[i])
            if names[i] == "battery":
                fn(p, ir, ACCENT, self.sys.percent or 100, self.sys.charging)
            else:
                fn(p, ir, ACCENT)
            self._text(p, r.x() + 42, r.center().y() + 5, label, 14, TEXT)
            p.setPen(QPen(FAINT, 1.6, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            ax, ay = r.right() - 16, r.center().y()
            p.drawPolyline(QPolygonF([QPointF(ax - 2.5, ay - 4.5),
                                      QPointF(ax + 2, ay),
                                      QPointF(ax - 2.5, ay + 4.5)]))

    # -- Now Playing --
    def _draw_np(self, p, w, h):
        cover = QRectF(14, 14, 74, 74)
        path = QPainterPath()
        path.addRoundedRect(cover, 12, 12)
        g = QLinearGradient(cover.topLeft(), cover.bottomRight())
        g.setColorAt(0, QColor("#2b6cb0"))
        g.setColorAt(1, QColor("#1a365d"))
        p.fillPath(path, QBrush(g))
        self._icon_music(p, QRectF(cover.center().x() - 11,
                                   cover.center().y() - 11, 22, 22),
                         QColor(255, 255, 255, 220))
        tx = cover.right() + 14
        self._text(p, tx, 34, self.track, 15, TEXT, QFont.Weight.DemiBold)
        self._text(p, tx, 54, self.artist, 12.5, DIM)
        py = 74
        frac = clamp(self.pos_s / self.dur_s, 0, 1) if self.dur_s else 0
        bar = QRectF(tx, py, w - tx - 14, 4)
        bp = QPainterPath()
        bp.addRoundedRect(bar, 2, 2)
        p.fillPath(bp, QColor(255, 255, 255, 36))
        fp = QPainterPath()
        fp.addRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * frac, 4), 2, 2)
        p.fillPath(fp, ACCENT)
        self._text(p, tx, py + 18, self._fmt(self.pos_s), 11, FAINT)
        self._text(p, bar.right(), py + 18, self._fmt(self.dur_s), 11,
                   FAINT, right=True)
        glyphs = ("prev", "play" if self.playing else "pause", "next")
        for r, gl in zip(self._np_buttons(w, h), glyphs):
            circ = QPainterPath()
            circ.addRoundedRect(r, 15, 15)
            p.fillPath(circ, BTN_BG)
            self._glyph(p, r, gl)
        vx, vy = 14, h - 24
        p.setPen(DIM)
        p.setFont(self._f(12))
        p.drawText(QPointF(vx, vy), "♪")
        vbar = QRectF(vx + 16, vy - 5, 60, 4)
        vp = QPainterPath()
        vp.addRoundedRect(vbar, 2, 2)
        p.fillPath(vp, QColor(255, 255, 255, 36))
        vf = QPainterPath()
        vf.addRoundedRect(QRectF(vbar.x(), vbar.y(),
                                 vbar.width() * self.volume / 100, 4), 2, 2)
        p.fillPath(vf, DIM)

    def _glyph(self, p, r, name):
        c = r.center()
        p.setBrush(TEXT)
        p.setPen(Qt.PenStyle.NoPen)
        if name == "play":
            p.drawPolygon(QPolygonF([QPointF(c.x() - 4, c.y() - 6.5),
                                     QPointF(c.x() - 4, c.y() + 6.5),
                                     QPointF(c.x() + 6, c.y())]))
        elif name == "pause":
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 6, 3.6, 12), 1.4, 1.4)
            p.drawRoundedRect(QRectF(c.x() + 1.6, c.y() - 6, 3.6, 12), 1.4, 1.4)
        elif name == "prev":
            p.drawRoundedRect(QRectF(c.x() - 6, c.y() - 5.5, 2.4, 11), 1, 1)
            p.drawPolygon(QPolygonF([QPointF(c.x() + 6, c.y() - 5.5),
                                     QPointF(c.x() + 6, c.y() + 5.5),
                                     QPointF(c.x() - 2.5, c.y())]))
        elif name == "next":
            p.drawRoundedRect(QRectF(c.x() + 3.8, c.y() - 5.5, 2.4, 11), 1, 1)
            p.drawPolygon(QPolygonF([QPointF(c.x() - 6, c.y() - 5.5),
                                     QPointF(c.x() - 6, c.y() + 5.5),
                                     QPointF(c.x() + 2.5, c.y())]))

    # -- Timer --
    def _draw_timer(self, p, w, h):
        remain = max(0.0, self.timer_end - time.time())
        frac = clamp(remain / self.timer_total, 0, 1) if self.timer_total else 0
        c = QPointF(38, h / 2)
        rr = 15
        p.setPen(QPen(QColor(255, 255, 255, 40), 3.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, rr, rr)
        p.setPen(QPen(ACCENT, 3.2, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2),
                  90 * 16, int(-360 * 16 * frac))
        self._text(p, 66, h / 2 + 6, self._fmt(remain), 19, TEXT,
                   QFont.Weight.DemiBold)
        self._text(p, w - 16, h / 2 + 5, "клик — стоп", 12.5, DIM, right=True)

    # -- Battery --
    def _draw_battery(self, p, w, h):
        pct = self.sys.percent
        if pct is None:
            title, sub, col = "Питание от сети", "Батарея не обнаружена", ACCENT
        else:
            col = GREEN if (self.sys.charging or pct > 20) else RED
            title = f"{pct}%"
            sub = "На зарядке" if self.sys.charging else "От батареи"
        self._icon_battery(p, QRectF(16, h / 2 - 11, 40, 22), col,
                           pct if pct is not None else 100, self.sys.charging)
        self._text(p, 68, h / 2 - 1, title, 18, TEXT, QFont.Weight.DemiBold)
        self._text(p, 68, h / 2 + 17, sub, 11.5, DIM)
        self._text(p, w - 16, h / 2 + 5, "Батарея", 12.5, FAINT, right=True)

    # -- Notify --
    def _draw_notify(self, p, w, h):
        ir = QRectF(14, h / 2 - 15, 30, 30)
        ip = QPainterPath()
        ip.addRoundedRect(ir, 9, 9)
        p.fillPath(ip, QColor(76, 194, 255, 36))
        self._icon_bell(p, ir, ACCENT)
        tx = 54
        self._text(p, tx, 30, self.note_title, 14, TEXT, QFont.Weight.DemiBold)
        fm = QFontMetrics(self._f(12.5))
        body = self.note_body
        while fm.horizontalAdvance(body) > w - tx - 16 and len(body) > 3:
            body = body[:-2]
        if body != self.note_body:
            body = body.rstrip("., ") + "…"
        self._text(p, tx, 52, body, 12.5, DIM)

    @staticmethod
    def _fmt(seconds):
        seconds = int(max(0, seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"


# ---------------------------------------------------------------------------
# Трей (штатными средствами Qt — без pystray/PIL)
# ---------------------------------------------------------------------------

def make_tray(island):
    tray = QSystemTrayIcon(app_icon())
    menu = QMenu()
    menu.addAction("Now Playing",
                   lambda: (island.show(), island.set_state(Island.NP)))
    menu.addAction("Таймер 5 мин",
                   lambda: (island.show(), island.start_timer(300)))
    menu.addAction("Уведомление",
                   lambda: (island.show(), island.show_notification()))
    menu.addSeparator()
    act_vis = QAction("Скрыть остров", menu)

    def toggle_vis():
        island.toggle_visible()
        act_vis.setText("Показать остров" if not island.isVisible()
                        else "Скрыть остров")

    act_vis.triggered.connect(toggle_vis)
    menu.addAction(act_vis)
    menu.addSeparator()
    menu.addAction("Выход", QApplication.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: island.show() if reason ==
        QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()
    return tray


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def _enable_dpi_awareness():
    """Чёткость на экранах с масштабированием 125–200%."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _ensure_app_icon_file():
    """Создаёт app.ico рядом с exe (если нет) — многоразмерная иконка."""
    try:
        base = os.path.dirname(os.path.abspath(sys.argv[0]))
        path = os.path.join(base, "app.ico")
        if os.path.exists(path):
            return path
        import struct
        sizes = (16, 24, 32, 48, 64, 128, 256)
        imgs = []
        for s in sizes:
            pm = _render_pixmap(s)
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.ReadWrite)
            pm.save(buf, "PNG")
            imgs.append((s, bytes(buf.data())))
        hdr = struct.pack("<HHH", 0, 1, len(imgs))
        entries, data = b"", b""
        offset = 6 + 16 * len(imgs)
        for s, blob in imgs:
            ss = 0 if s >= 256 else s
            entries += struct.pack("<BBBBHHII", ss, ss, 0, 0, 1, 32,
                                   len(blob), offset)
            offset += len(blob)
            data += blob
        with open(path, "wb") as f:
            f.write(hdr + entries + data)
        return path
    except Exception:
        return None


def _render_pixmap(size):
    from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt6.QtCore import QRectF
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = max(1.0, size * 0.09)
    capsule = QRectF(m, size * 0.32, size - 2 * m, size * 0.36)
    r = capsule.height() / 2
    path = QPainterPath()
    path.addRoundedRect(capsule, r, r)
    p.fillPath(path, QColor("#141414"))
    p.setPen(QPen(QColor("#6a6a78"), max(1.0, size * 0.03)))
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    d = size * 0.15
    p.setBrush(QColor("#4CC2FF"))
    p.drawEllipse(QRectF(size * 0.40 - d / 2, size * 0.5 - d / 2, d, d))
    p.setBrush(QColor("#6CEE8B"))
    p.drawEllipse(QRectF(size * 0.60 - d / 2, size * 0.5 - d / 2, d, d))
    p.end()
    return pm


def main():
    _enable_dpi_awareness()
    if getattr(sys, "frozen", False):
        _ensure_app_icon_file()
    app = QApplication(sys.argv)
    app.setApplicationName("Top Island")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)

    island = Island()
    island.sys.read()
    island.show()
    tray = make_tray(island)  # noqa: F841 — нужна постоянная ссылка
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
