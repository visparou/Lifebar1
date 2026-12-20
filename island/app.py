# -*- coding: utf-8 -*-
"""Top Island — динамический остров для Windows в стиле Top Island (Microsoft Store).

Запуск:  python -m island            (или python main.py)
"""
from __future__ import annotations

import math
import sys
import time

from PyQt6.QtCore import (QAbstractAnimation, QEasingCurve, QObject, QPointF,
                          QRect, QRectF, QSettings, Qt, QTimer, QVariantAnimation)
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QIcon, QImage,
                         QLinearGradient, QPainter, QPainterPath, QPen,
                         QPixmap, QRadialGradient)
from PyQt6.QtWidgets import (QApplication, QGraphicsDropShadowEffect, QMenu,
                             QWidget)

try:
    from . import icons
    from .media import MediaController, demo_track
except ImportError:  # запуск скриптом
    import icons  # type: ignore
    from media import MediaController, demo_track  # type: ignore

IS_WIN = sys.platform == "win32"

# -----------------------------------------------------------------------------
# Дизайн-токены (логические px @96dpi; перемножаются на DPR при рисовании)
# -----------------------------------------------------------------------------
C_BG        = QColor(16, 16, 18)          # capsule background
C_BG_TOP    = QColor(30, 30, 34)          # лёгкий верхний блик
C_TEXT      = QColor(245, 245, 247)
C_SUB       = QColor(152, 152, 160)
C_FAINT     = QColor(96, 96, 104)
C_ACCENT    = QColor(16, 192, 216)        # teal как у Windows/Store
C_ACCENT_2  = QColor(90, 220, 235)
C_GREEN     = QColor(102, 217, 128)
C_RED       = QColor(255, 120, 114)
C_AMBER     = QColor(255, 205, 95)
C_HAIRLINE  = QColor(255, 255, 255, 22)   # тонкая светящаяся кромка

W_COMPACT   = 300.0
H_COMPACT   = 42.0
W_MENU      = 360.0
H_MENU      = 210.0
W_MEDIA     = 400.0
H_MEDIA     = 132.0
W_TIMER     = 340.0
H_TIMER     = 118.0
W_NOTIFY    = 380.0
H_NOTIFY    = 84.0
W_FLIGHT    = 400.0
H_FLIGHT    = 128.0
TOP_GAP     = 6.0                          # отступ от края экрана

T_MORPH_MS  = 260                          # морфинг геометрии
T_SPRING_MS = 420                          # «пружинный» финал
T_FADE_MS   = 160                          # кросс-фейд контента


def _ease_out_back(t: float) -> float:
    s = 1.25
    t -= 1.0
    return t * t * ((s + 1) * t + s) + 1.0


QEasingCurve._OutBackFn = _ease_out_back  # noqa


class Island(QWidget):
    # ------------------------------------------------------------------ init
    def __init__(self, app_state: dict | None = None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setWindowTitle("Top Island")
        self.app_state = app_state or {}

        scr = QApplication.primaryScreen()
        self.dpr = float(scr.devicePixelRatio()) if scr else 1.0
        geo = scr.availableGeometry() if scr else QRect(0, 0, 1920, 1080)
        self.screen_geo = geo

        self.state = "idle"           # idle|menu|media|timer|battery|notify|flight
        self.prev_state = "idle"
        self.content_alpha = 1.0       # для кросс-фейда
        self.hover_index = -1

        self.media = {"title": "Не воспроизводится", "artist": "",
                     "playing": False, "position": 0.0, "duration": 0.0,
                     "demo": False}
        self.timer_end = 0.0
        self.timer_total = 0.0
        self.notify = {"title": "", "body": ""}
        self.battery = {"pct": -1, "charging": False}
        self.flight_t = 0.0

        self._geom_from = QRect()
        self._geom_to = QRect()
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._apply_geom)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(T_FADE_MS)
        self._fade.valueChanged.connect(lambda v: (setattr(self, "content_alpha", v), self.update()))

        # часы/тики
        self._tick = QTimer(self, interval=1000 // 30)
        self._tick.timeout.connect(self._on_tick)

        # авто-сворачивание всплывающих состояний
        self._auto_collapse_ms = 0
        self._auto_at = 0.0

        # плавное появление при старте
        self._boot_a = 0.0

        # реальные медиа через SMTC (Windows)
        self._media_ctl = MediaController(on_change=self._push_media)
        self._media_ctl.start()

        self._build_tray()

        self.resize(int(W_COMPACT * self.dpr), int((H_COMPACT + TOP_GAP) * self.dpr))
        self._center_on_top()
        self.move(self.x(), int(-H_COMPACT * self.dpr))
        self.show()
        QTimer.singleShot(40, self._boot_in)

        self.setMouseTracking(True)

    # ------------------------------------------------------------- geometry
    def _target_rect(self, state: str) -> QRect:
        w, h = {
            "idle": (W_COMPACT, H_COMPACT), "menu": (W_MENU, H_MENU),
            "media": (W_MEDIA, H_MEDIA), "timer": (W_TIMER, H_TIMER),
            "battery": (W_TIMER, H_TIMER), "notify": (W_NOTIFY, H_NOTIFY),
            "flight": (W_FLIGHT, H_FLIGHT),
        }[state]
        x = self.screen_geo.center().x() - w / 2
        return QRect(int(x * self.dpr), int(TOP_GAP * self.dpr),
                     int(w * self.dpr), int(h * self.dpr))

    def _center_on_top(self):
        r = self._target_rect(self.state)
        self.setGeometry(r)

    def _morph_to(self, state: str, springy: bool = True):
        self._geom_from = self.geometry()
        self._geom_to = self._target_rect(state)
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(T_SPRING_MS if springy else T_MORPH_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack if springy
                                  else QEasingCurve.Type.OutQuint)
        self._anim.start()

    def _apply_geom(self, v: float):
        a, b = self._geom_from, self._geom_to
        x = a.x() + (b.x() - a.x()) * v
        y = a.y() + (b.y() - a.y()) * v
        w = a.width() + (b.width() - a.width()) * v
        h = a.height() + (b.height() - a.height()) * v
        self.setGeometry(int(x), int(y), int(w), int(h))

    # ------------------------------------------------------------ states
    def set_state(self, state: str, auto_ms: int = 0):
        if state == self.state and state != "notify":
            if auto_ms:
                self._auto_at = time.monotonic() + auto_ms / 1000.0
            return
        self.prev_state = self.state if self.state in ("media", "timer", "flight") else self.prev_state
        old = self.state
        self.state = state
        self.hover_index = -1
        self._auto_collapse_ms = auto_ms
        self._auto_at = time.monotonic() + auto_ms / 1000.0 if auto_ms else 0.0

        # кросс-фейд контента
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._fade.start()

        springy = state in ("menu", "media", "flight")
        self._morph_to(state, springy=springy)
        if state in ("idle", "menu"):
            self._tick.stop()
        else:
            self._tick.start()
        self.update()

    def collapse(self):
        self.set_state("idle")

    # ------------------------------------------------------------ actions
    def notify_show(self, title: str, body: str = ""):
        self.notify = {"title": title, "body": body}
        self.set_state("notify", auto_ms=5200)

    def timer_start(self, seconds: int = 600):
        self.timer_end = time.time() + seconds
        self.timer_total = seconds
        self.set_state("timer")

    def timer_stop(self):
        self.timer_end = 0.0
        self.collapse()

    def media_toggle(self):
        m = self.media
        if not IS_WIN or m.get("demo"):
            m["playing"] = not m["playing"]
            self.update()
        else:
            self._media_ctl.play_pause()

    def media_next(self):
        if IS_WIN and not self.media.get("demo"):
            self._media_ctl.next()
        else:
            seed = int(time.time()) % 3
            self.media = demo_track(seed)
            self.update()

    def media_prev(self):
        if IS_WIN and not self.media.get("demo"):
            self._media_ctl.prev()
        else:
            seed = max(0, int(time.time()) % 3 - 1)
            self.media = demo_track(seed)
            self.update()

    def flight_demo(self):
        self.flight_t = 0.0
        self.set_state("flight")

    def _push_media(self, info: dict):
        # из фонового потока → в GUI через queued signal
        QTimer.singleShot(0, lambda: self._apply_media(info))

    def _apply_media(self, info: dict):
        self.media = info
        if info.get("playing"):
            self.set_state("media")
        self.update()

    # ------------------------------------------------------------ events
    def _boot_in(self):
        self._anim_boot = QVariantAnimation(self)
        self._anim_boot.setDuration(520)
        self._anim_boot.setStartValue(0.0)
        self._anim_boot.setEndValue(1.0)
        self._anim_boot.setEasingCurve(QEasingCurve.Type.OutBack)
        def apply(v):
            r = self._target_rect("idle")
            y = -r.height() + (r.y() + r.height()) * v
            self.setGeometry(r.x(), int(y), r.width(), r.height())
            self._boot_a = min(1.0, v * 1.6)
            self.update()
        self._anim_boot.valueChanged.connect(apply)
        self._anim_boot.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            pos = QPointF(e.position().x() / self.dpr, e.position().y() / self.dpr)
            hit = self._hit_test(pos)
            if hit:
                hit()
            elif self.state != "idle":
                self.collapse()
        elif e.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(e.globalPosition())

    def mouseMoveEvent(self, e):
        pos = QPointF(e.position().x() / self.dpr, e.position().y() / self.dpr)
        idx = self._hover_row(pos)
        if idx != self.hover_index:
            self.hover_index = idx
            self.update()

    def leaveEvent(self, e):
        if self.hover_index != -1:
            self.hover_index = -1
            self.update()
        super().leaveEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.collapse()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------- hit testing
    def _rows(self):
        """Логические строки меню с действиями."""
        return [
            ("music",  "Now Playing", "плеер", self._row_media),
            ("timer",  "Таймер", "10 минут", lambda: self.timer_start(600)),
            ("battery", "Батарея", "состояние", self._row_battery),
            ("plane",  "Live Activity", "демо полёта", self.flight_demo),
            ("bell",   "Тест уведомления", "", lambda: self.notify_show(
                "Top Island", "Остров работает на вашем ПК")),
        ]

    def _row_media(self):
        if IS_WIN and self._media_ctl.available:
            self.set_state("media")
        else:
            if not self.media.get("demo"):
                self.media = demo_track(0)
            self.set_state("media")

    def _row_battery(self):
        self._read_battery()
        self.set_state("battery")

    def _menu_row_rects(self):
        out = []
        top = H_COMPACT + 10
        rh = 34.0
        for i in range(len(self._rows())):
            out.append(QRectF(12, top + i * (rh + 4), W_MENU - 24, rh))
        return out

    def _hit_test(self, pos: QPointF):
        st = self.state
        if st == "idle":
            return lambda: self.set_state("menu")
        if st == "menu":
            rects = self._menu_row_rects()
            for i, r in enumerate(rects):
                if r.contains(pos):
                    return self._rows()[i][3]
            if pos.y() < H_COMPACT:
                return lambda: self.collapse()
            return None
        if st == "media":
            cx = W_MEDIA / 2
            if QRectF(cx - 20, H_MEDIA - 44, 40, 34).contains(pos):
                return self.media_toggle
            if QRectF(cx - 66, H_MEDIA - 44, 34, 34).contains(pos):
                return self.media_prev
            if QRectF(cx + 32, H_MEDIA - 44, 34, 34).contains(pos):
                return self.media_next
            if QRectF(14, 14, 52, 52).contains(pos):
                return lambda: self.set_state("menu")
            return lambda: self.set_state("menu")
        if st in ("timer", "battery"):
            return lambda: (self.timer_stop() if st == "timer" else self.collapse())
        if st == "notify":
            return lambda: self.collapse()
        if st == "flight":
            return lambda: self.collapse()
        return None

    def _hover_row(self, pos: QPointF):
        if self.state != "menu":
            return -1
        rects = self._menu_row_rects()
        for i, r in enumerate(rects):
            if r.contains(pos):
                return i
        return -1

    # ------------------------------------------------------- context/tray
    def _show_context_menu(self, gpos):
        menu = QMenu()
        menu.addAction("Свернуть", self.collapse)
        menu.addSeparator()
        menu.addAction("Now Playing", self._row_media)
        menu.addAction("Таймер 10 мин", lambda: self.timer_start(600))
        menu.addAction("Батарея", self._row_battery)
        menu.addAction("Live Activity", self.flight_demo)
        menu.addAction("Уведомление", lambda: self.notify_show("Top Island", "Всё работает"))
        menu.addSeparator()
        menu.addAction("Выход", QApplication.quit)
        menu.exec(gpos.toPoint())

    def _build_tray(self):
        self.tray = None
        try:
            pm = self._tray_pixmap()
            from PyQt6.QtWidgets import QSystemTrayIcon
            self.tray = QSystemTrayIcon(QIcon(pm), self)
            m = QMenu()
            m.addAction("Показать / свернуть", lambda: self.set_state(
                "idle" if self.state != "idle" else "menu"))
            m.addAction("Уведомление", lambda: self.notify_show("Top Island", "Привет!"))
            m.addSeparator()
            m.addAction("Выход", QApplication.quit)
            self.tray.setContextMenu(m)
            self.tray.activated.connect(
                lambda reason: self.set_state("menu")
                if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.setToolTip("Top Island")
            self.tray.show()
        except Exception:
            self.tray = None

    def _tray_pixmap(self):
        size = 64
        img = QImage(size, size, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(C_BG)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(6, 22, 52, 20), 10, 10)
        p.setBrush(C_ACCENT)
        p.drawEllipse(QRectF(16, 28, 8, 8))
        p.setBrush(C_TEXT)
        p.drawEllipse(QRectF(40, 28, 8, 8))
        p.end()
        return QPixmap.fromImage(img)

    # ------------------------------------------------------- tick loop
    def _on_tick(self):
        now = time.time()
        changed = False
        if self.state == "timer" and self.timer_end:
            if now >= self.timer_end:
                self.timer_end = 0.0
                self.notify_show("⏱ Таймер завершён", "Готово!")
                return
            changed = True
        if self.state == "media":
            m = self.media
            if m.get("playing"):
                if m.get("demo"):
                    m["position"] = (m.get("position", 0) + 1 / 30.0) % max(1.0, m.get("duration", 228))
                elif m.get("duration"):
                    m["position"] = min(m["duration"], m.get("position", 0) + 1 / 30.0)
                changed = True
        if self.state == "flight":
            self.flight_t += 1 / 30.0
            if self.flight_t > 24.0:
                self.collapse()
                return
            changed = True
        if self.state == "battery":
            self._read_battery()
            changed = True
        if self._auto_collapse_ms and self._auto_at and time.monotonic() >= self._auto_at:
            self.collapse()
            return
        if changed:
            self.update()

    def _read_battery(self):
        if IS_WIN:
            try:
                import ctypes

                class SYSTEM_POWER_STATUS(ctypes.Structure):
                    _fields_ = [("ACLineStatus", ctypes.c_byte),
                                ("BatteryFlag", ctypes.c_byte),
                                ("BatteryLifePercent", ctypes.c_byte),
                                ("SystemStatusFlag", ctypes.c_byte),
                                ("BatteryLifeTime", ctypes.c_ulong),
                                ("BatteryFullLifeTime", ctypes.c_ulong)]
                s = SYSTEM_POWER_STATUS()
                if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
                    pct = s.BatteryLifePercent
                    self.battery = {"pct": pct if pct <= 100 else -1,
                                    "charging": s.ACLineStatus == 1}
                    return
            except Exception:
                pass
        self.battery = {"pct": 86, "charging": False}

    # ================================================================= paint
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.scale(self.dpr, self.dpr)
        w = self.width() / self.dpr
        h = self.height() / self.dpr
        running = (getattr(self, "_anim_boot", None) is not None and
                   self._anim_boot.state() == QAbstractAnimation.State.Running)
        p.setOpacity(max(0.2, getattr(self, "_boot_a", 1.0)) if running else 1.0)

        # --- capsule -----------------------------------------------------
        cap = QRectF(0, TOP_GAP, w, h - TOP_GAP)
        radius = cap.height() / 2 if self.state == "idle" else min(cap.height() / 2, 26)
        path = QPainterPath()
        path.addRoundedRect(cap, radius, radius)

        grad = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        grad.setColorAt(0.0, C_BG_TOP)
        grad.setColorAt(0.22, C_BG)
        grad.setColorAt(1.0, QColor(10, 10, 12))
        p.fillPath(path, grad)

        # тонкая светящаяся кромка сверху
        pen = QPen(QColor(255, 255, 255, 26))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        p.setClipPath(path)
        content = self.content_alpha
        st = self.state
        if st == "idle":
            self._paint_idle(p, cap, content)
        elif st == "menu":
            self._paint_menu(p, cap, content)
        elif st == "media":
            self._paint_media(p, cap, content)
        elif st == "timer":
            self._paint_timer(p, cap, content)
        elif st == "battery":
            self._paint_battery(p, cap, content)
        elif st == "notify":
            self._paint_notify(p, cap, content)
        elif st == "flight":
            self._paint_flight(p, cap, content)
        p.setClipping(False)
        p.end()

    # ---- helpers to draw text with proper fonts ------------------------
    def _font(self, px: float, weight=QFont.Weight.Normal):
        f = QFont("Segoe UI Variable Text")
        f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Arial"])
        f.setPixelSize(int(round(px)))
        f.setWeight(weight)
        return f

    def _elide(self, text: str, fm: QFontMetrics, maxw: float) -> str:
        return fm.elidedText(text, Qt.TextElideMode.ElideRight, int(maxw))

    # ---- IDLE ------------------------------------------------------------
    def _paint_idle(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        cy = cap.center().y()
        left = cap.left() + 18
        right = cap.right() - 18
        # левая линза — иконка состояния
        col = C_FAINT
        icon = "music"
        if self.media.get("playing"):
            col = C_ACCENT
        elif self.timer_end:
            icon = "timer"
            col = C_AMBER
        icons.draw(p, icon, QRectF(left, cy - 9, 18, 18), col, 1.9)
        # правая сторона — миниатюрные часы (статично, без секунд)
        t = time.localtime()
        f = self._font(12.5, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(C_SUB)
        txt = f"{t.tm_hour:02d}:{t.tm_min:02d}"
        tw = QFontMetrics(f).horizontalAdvance(txt)
        p.drawText(QRectF(right - tw - 26, cy - 9, tw, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, txt)
        # центральная точка-разделитель
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawEllipse(QPointF(cap.center().x(), cy), 2.2, 2.2)

    # ---- MENU ------------------------------------------------------------
    def _paint_menu(self, p: QPainter, cap: QRectF, a: float):
        # шапка как compact
        p.setOpacity(a)
        self._paint_idle_header(p, cap)
        # разделитель
        y0 = cap.top() + H_COMPACT + 2
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawLine(QPointF(cap.left() + 16, y0), QPointF(cap.right() - 16, y0))
        rows = self._rows()
        rects = self._menu_row_rects()
        for i, ((ic, title, sub, _fn), r) in enumerate(zip(rows, rects)):
            hov = (i == self.hover_index)
            rr = QRectF(r)
            if hov:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 16))
                p.drawRoundedRect(rr, 12, 12)
            col = C_TEXT if hov else C_SUB
            icons.draw(p, ic, QRectF(rr.left() + 10, rr.center().y() - 9, 18, 18),
                       C_ACCENT if hov else C_FAINT, 1.9)
            f = self._font(13, QFont.Weight.Medium if hov else QFont.Weight.Normal)
            p.setFont(f)
            p.setPen(col)
            p.drawText(QRectF(rr.left() + 38, rr.top(), rr.width() - 120, rr.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
            if sub:
                fs = self._font(11.5)
                p.setFont(fs)
                p.setPen(C_FAINT)
                p.drawText(QRectF(rr.right() - 96, rr.top(), 78, rr.height()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, sub)

    def _paint_idle_header(self, p: QPainter, cap: QRectF):
        cy = cap.top() + H_COMPACT / 2
        icons.draw(p, "music", QRectF(cap.left() + 18, cy - 9, 18, 18), C_ACCENT, 1.9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawEllipse(QPointF(cap.center().x(), cy), 2.2, 2.2)
        t = time.localtime()
        f = self._font(12.5, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(C_SUB)
        txt = f"{t.tm_hour:02d}:{t.tm_min:02d}"
        tw = QFontMetrics(f).horizontalAdvance(txt)
        p.drawText(QRectF(cap.right() - tw - 18, cy - 9, tw, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, txt)

    # ---- MEDIA -----------------------------------------------------------
    def _paint_media(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        m = self.media
        art = QRectF(cap.left() + 14, cap.top() + 14, 52, 52)
        self._paint_artwork(p, art)
        tx = art.right() + 14
        f1 = self._font(14, QFont.Weight.DemiBold)
        fm1 = QFontMetrics(f1)
        p.setFont(f1)
        p.setPen(C_TEXT)
        title = self._elide(m.get("title", "—"), fm1, cap.right() - tx - 16)
        p.drawText(QRectF(tx, cap.top() + 14, cap.right() - tx - 16, 20),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
        f2 = self._font(12)
        fm2 = QFontMetrics(f2)
        p.setFont(f2)
        p.setPen(C_SUB)
        artist = self._elide(m.get("artist", ""), fm2, cap.right() - tx - 16)
        p.drawText(QRectF(tx, cap.top() + 34, cap.right() - tx - 16, 16),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, artist)
        # прогресс
        dur = max(1.0, float(m.get("duration") or 228.0))
        pos = min(dur, float(m.get("position") or 0.0))
        frac = pos / dur
        py = cap.top() + 78
        p.setPen(QPen(QColor(255, 255, 255, 34), 3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(tx, py), QPointF(cap.right() - 16, py))
        p.setPen(QPen(C_ACCENT, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(tx, py), QPointF(tx + (cap.right() - 16 - tx) * frac, py))
        f3 = self._font(10.5)
        p.setFont(f3)
        p.setPen(C_FAINT)
        mm = int(pos) // 60, int(pos) % 60
        dd = int(dur) // 60, int(dur) % 60
        p.drawText(QRectF(tx, py + 4, 60, 14), Qt.AlignmentFlag.AlignLeft,
                   f"{mm[0]}:{mm[1]:02d}")
        p.drawText(QRectF(cap.right() - 76, py + 4, 60, 14), Qt.AlignmentFlag.AlignRight,
                   f"{dd[0]}:{dd[1]:02d}")
        # транспорт
        cx = cap.center().x()
        by = cap.bottom() - 27
        playing = bool(m.get("playing"))
        for name, dx, act_col in (("prev", -50, C_SUB),
                                  ("pause" if playing else "play", 0, C_TEXT),
                                  ("next", 50, C_SUB)):
            r = QRectF(cx + dx - 13, by - 13, 26, 26)
            if dx == 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 22))
                p.drawEllipse(r.adjusted(-3, -3, 3, 3))
            icons.draw(p, name, r, act_col, 1.8)

    def _paint_artwork(self, p: QPainter, r: QRectF):
        # генеративная обложка по хэшу трека (детерминированная, без сети)
        seed = abs(hash((self.media.get("title", ""), self.media.get("artist", "")))) % 360
        g = QRadialGradient(r.center(), r.width() * 0.9)
        c1 = QColor.fromHsl(seed, 190, 52)
        c2 = QColor.fromHsl((seed + 60) % 360, 200, 26)
        g.setColorAt(0.0, c1)
        g.setColorAt(1.0, c2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 12, 12)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(r, 12, 12)
        p.setClipPath(clip)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1.4))
        cx, cy = r.center().x(), r.center().y()
        rad = r.width() * 0.28
        p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.drawEllipse(QPointF(cx, cy), rad * 0.62, rad * 0.62)
        p.setBrush(QColor(255, 255, 255, 210))
        p.drawEllipse(QPointF(cx, cy), 2.4, 2.4)
        p.restore()

    # ---- TIMER -----------------------------------------------------------
    def _paint_timer(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        remain = max(0.0, self.timer_end - time.time())
        total = max(1.0, self.timer_total)
        frac = remain / total
        d = 64.0
        ring = QRectF(cap.left() + 20, cap.center().y() - d / 2 + 4, d, d)
        p.setPen(QPen(QColor(255, 255, 255, 30), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(ring)
        p.setPen(QPen(C_AMBER, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        arc = QRectF(ring).adjusted(2.5, 2.5, -2.5, -2.5)
        p.drawArc(arc, 90 * 16, int(-360 * 16 * frac))
        mm, ss = int(remain) // 60, int(remain) % 60
        f = self._font(24, QFont.Weight.Light)
        p.setFont(f)
        p.setPen(C_TEXT)
        p.drawText(ring, Qt.AlignmentFlag.AlignCenter, f"{mm}:{ss:02d}")
        tx = ring.right() + 18
        f1 = self._font(14, QFont.Weight.DemiBold)
        p.setFont(f1)
        p.setPen(C_TEXT)
        p.drawText(QRectF(tx, cap.top() + 24, cap.right() - tx - 16, 20),
                   Qt.AlignmentFlag.AlignLeft, "Таймер")
        f2 = self._font(12)
        p.setFont(f2)
        p.setPen(C_SUB)
        end = time.localtime(self.timer_end)
        p.drawText(QRectF(tx, cap.top() + 46, cap.right() - tx - 16, 16),
                   Qt.AlignmentFlag.AlignLeft,
                   f"завершится в {end.tm_hour:02d}:{end.tm_min:02d}")
        # кнопка стоп
        stop = QRectF(cap.right() - 46, cap.bottom() - 40, 30, 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawEllipse(stop)
        icons.draw(p, "close", stop, C_SUB, 1.9)

    # ---- BATTERY ---------------------------------------------------------
    def _paint_battery(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        b = self.battery
        pct = b.get("pct", -1)
        charging = b.get("charging")
        col = C_GREEN if (charging or pct > 20) else C_RED
        d = 64.0
        ring = QRectF(cap.left() + 20, cap.center().y() - d / 2 + 4, d, d)
        p.setPen(QPen(QColor(255, 255, 255, 30), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(ring)
        if pct >= 0:
            p.setPen(QPen(col, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            arc = QRectF(ring).adjusted(2.5, 2.5, -2.5, -2.5)
            p.drawArc(arc, 90 * 16, int(-360 * 16 * pct / 100.0))
        f = self._font(19, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(C_TEXT)
        label = f"{pct}%" if pct >= 0 else "—"
        p.drawText(ring, Qt.AlignmentFlag.AlignCenter, label)
        tx = ring.right() + 18
        f1 = self._font(14, QFont.Weight.DemiBold)
        p.setFont(f1)
        p.setPen(C_TEXT)
        p.drawText(QRectF(tx, cap.top() + 24, cap.right() - tx - 60, 20),
                   Qt.AlignmentFlag.AlignLeft,
                   "Заряд батареи" if pct >= 0 else "Питание от сети")
        f2 = self._font(12)
        p.setFont(f2)
        p.setPen(C_SUB)
        st = "зарядка от сети" if charging else ("от батареи" if pct >= 0 else "без батареи")
        p.drawText(QRectF(tx, cap.top() + 46, cap.right() - tx - 60, 16),
                   Qt.AlignmentFlag.AlignLeft, st)
        icons.draw(p, "battery", QRectF(cap.right() - 44, cap.center().y() - 10, 26, 20), col, 1.9)

    # ---- NOTIFY ----------------------------------------------------------
    def _paint_notify(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        badge = QRectF(cap.left() + 16, cap.center().y() - 15, 30, 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C_ACCENT.red(), C_ACCENT.green(), C_ACCENT.blue(), 40))
        p.drawRoundedRect(badge, 9, 9)
        icons.draw(p, "bell", badge, C_ACCENT_2, 1.9)
        tx = badge.right() + 12
        f1 = self._font(13.5, QFont.Weight.DemiBold)
        fm1 = QFontMetrics(f1)
        p.setFont(f1)
        p.setPen(C_TEXT)
        p.drawText(QRectF(tx, cap.top() + 16, cap.right() - tx - 40, 18),
                   Qt.AlignmentFlag.AlignLeft,
                   self._elide(self.notify["title"], fm1, cap.right() - tx - 40))
        if self.notify.get("body"):
            f2 = self._font(12)
            fm2 = QFontMetrics(f2)
            p.setFont(f2)
            p.setPen(C_SUB)
            p.drawText(QRectF(tx, cap.top() + 36, cap.right() - tx - 40, 16),
                       Qt.AlignmentFlag.AlignLeft,
                       self._elide(self.notify["body"], fm2, cap.right() - tx - 40))
        close = QRectF(cap.right() - 34, cap.top() + 14, 22, 22)
        icons.draw(p, "close", close, C_FAINT, 1.7)

    # ---- FLIGHT (live activity) ------------------------------------------
    def _paint_flight(self, p: QPainter, cap: QRectF, a: float):
        p.setOpacity(a)
        t = min(1.0, self.flight_t / 22.0)
        f0 = self._font(13.5, QFont.Weight.DemiBold)
        p.setFont(f0)
        p.setPen(C_TEXT)
        p.drawText(QRectF(cap.left() + 18, cap.top() + 12, 220, 18),
                   Qt.AlignmentFlag.AlignLeft, "SU 1472 · SVO → LED")
        f1 = self._font(11.5)
        p.setFont(f1)
        p.setPen(C_SUB)
        p.drawText(QRectF(cap.right() - 150, cap.top() + 13, 132, 16),
                   Qt.AlignmentFlag.AlignRight, "в пути · посадка в 14:05")
        # маршрут
        y = cap.center().y() + 12
        x0, x1 = cap.left() + 40, cap.right() - 40
        p.setPen(QPen(QColor(255, 255, 255, 40), 1.6, Qt.PenStyle.DashLine))
        path = QPainterPath()
        path.moveTo(x0, y)
        path.cubicTo((x0 + x1) / 2, y - 34, (x0 + x1) / 2, y - 34, x1, y)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(C_SUB)
        p.drawEllipse(QPointF(x0, y), 3.4, 3.4)
        p.drawEllipse(QPointF(x1, y), 3.4, 3.4)
        # самолётик по дуге
        pt = path.pointAtPercent(t)
        pr = path.percentAtLength(0.02)
        ang = 0.0
        try:
            p1 = path.pointAtPercent(max(0.0, t - 0.01))
            p2 = path.pointAtPercent(min(1.0, t + 0.01))
            ang = math.degrees(math.atan2(p2.y() - p1.y(), p2.x() - p1.x()))
        except Exception:
            pass
        p.save()
        p.translate(pt)
        p.rotate(ang)
        icons.draw(p, "plane", QRectF(-9, -9, 18, 18), C_ACCENT_2, 1.8)
        p.restore()
        # подпись под точками
        f2 = self._font(11)
        p.setFont(f2)
        p.setPen(C_FAINT)
        p.drawText(QRectF(x0 - 24, y + 8, 60, 14), Qt.AlignmentFlag.AlignCenter, "SVO")
        p.drawText(QRectF(x1 - 36, y + 8, 60, 14), Qt.AlignmentFlag.AlignCenter, "LED")

    # ------------------------------------------------------------- cleanup
    def closeEvent(self, e):
        self._media_ctl.stop()
        if self.tray:
            self.tray.hide()
        super().closeEvent(e)
