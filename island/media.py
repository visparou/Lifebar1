# -*- coding: utf-8 -*-
"""Медиа-слой: реальный Now Playing из Windows (SMTC) + управление плеером.

Вне Windows или при отсутствии сессии всё деградирует в тихий демо-режим,
без исключений наружу.
"""
from __future__ import annotations

import threading

try:  # только Windows
    from comtypes import CoInitialize, CoUninitialize
    from pycaw.SMTC import GlobalSystemMediaTransportControlsSessionManager as GSMTCManager
    _WIN = True
except Exception:  # pragma: no cover
    _WIN = False


class MediaController:
    """Опрашивает SMTC раз в ~1.2 c и дёргает транспорт плеера."""

    def __init__(self, on_change=None):
        self.on_change = on_change          # callable(dict) — вызывается из фонового потока
        self._thread = None
        self._stop = threading.Event()
        self._last_sig = None
        self.available = False

    # ---------------- lifecycle ----------------
    def start(self):
        if not _WIN:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    # ---------------- polling ----------------
    def _loop(self):
        try:
            CoInitialize()
        except Exception:
            pass
        try:
            while not self._stop.wait(1.2):
                info = self._query_once()
                if info is None:
                    continue
                sig = (info["title"], info["artist"], info["playing"])
                if sig != self._last_sig:
                    self._last_sig = sig
                    if self.on_change:
                        self.on_change(info)
        finally:
            try:
                CoUninitialize()
            except Exception:
                pass

    def _query_once(self):
        try:
            mgr = GSMTCManager.request()
            sess = mgr.get_current_session()
            if sess is None:
                self.available = False
                return None
            self.available = True
            props = sess.get_media_properties()
            status = int(sess.get_playback_status())
            playing = status == 4  # PLAYING
            pos = dur = 0.0
            try:
                tl = sess.get_timeline_properties().timeline
                import datetime as _dt
                p = tl.current_position
                e = tl.end_time
                if isinstance(p, _dt.timedelta):
                    pos = p.total_seconds()
                if isinstance(e, _dt.timedelta):
                    dur = e.total_seconds()
            except Exception:
                pass
            return {
                "title": (props.title or "").strip() or "—",
                "artist": (props.artist or "").strip() or "",
                "album": (props.album_title or "").strip(),
                "playing": playing,
                "position": pos,
                "duration": dur,
            }
        except Exception:
            self.available = False
            return None

    # ---------------- transport ----------------
    def play_pause(self):
        return self._transport("toggle_playpause")

    def next(self):
        return self._transport("skip_next")

    def prev(self):
        return self._transport("skip_previous")

    def _transport(self, name):
        if not _WIN:
            return False

        def run():
            try:
                CoInitialize()
                sess = GSMTCManager.request().get_current_session()
                if sess is not None:
                    getattr(sess, name)()
            except Exception:
                pass
            finally:
                try:
                    CoUninitialize()
                except Exception:
                    pass

        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(timeout=2.0)
        return True


def demo_track(seed: int = 0):
    """Демо-трек для сред без SMTC (офлайн/вне Windows)."""
    tracks = [
        ("Midnight City", "M83", "Hurry Up, We're Dreaming"),
        ("Instant Crush", "Daft Punk · Julian Casablancas", "Random Access Memories"),
        ("Redbone", "Childish Gambino", "Awaken, My Love!"),
    ]
    t = tracks[seed % len(tracks)]
    return {"title": t[0], "artist": t[1], "album": t[2],
            "playing": True, "position": 47.0, "duration": 228.0, "demo": True}
