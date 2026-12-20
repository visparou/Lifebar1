# -*- coding: utf-8 -*-
"""Автотест: проход по всем состояниям острова + скриншоты. Запуск: python test_states.py"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication  # noqa: E402
from PyQt6.QtCore import QTimer  # noqa: E402

app = QApplication(sys.argv)
from island.app import Island  # noqa: E402

w = Island()
shots = []


def grab(name):
    pm = w.grab()
    fn = f"shot_{name}.png"
    pm.save(fn)
    shots.append((fn, pm.width(), pm.height()))


seq = ["menu", "media", "timer", "battery", "flight", "notify"]
i = {"n": 0}


def step():
    if i["n"] < len(seq):
        st = seq[i["n"]]
        if st == "timer":
            w.timer_start(600)
        elif st == "media":
            w._row_media()
        else:
            w.set_state(st)
        QTimer.singleShot(500, lambda s=st: grab(s))
        i["n"] += 1
        QTimer.singleShot(700, step)
    else:
        w.set_state("idle")
        QTimer.singleShot(500, finish)


def finish():
    ok = all(h > 30 for _, _, h in shots) and len(shots) == len(seq)
    print("SHOTS:", shots)
    print("ALL STATES OK" if ok else "FAIL")
    app.quit()


QTimer.singleShot(900, step)   # дождаться boot-анимации
app.exec()
