# -*- coding: utf-8 -*-
"""python -m island — запуск Top Island."""
from __future__ import annotations

import os
import sys


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)

    if sys.platform == "win32":
        try:  # crisp rendering на HiDPI
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setApplicationName("Top Island")
    app.setQuitOnLastWindowClosed(False)  # живём в трее

    icon_path = os.path.join(here, "..", "app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    from .app import Island  # noqa: E402
    island = Island()

    if "--demo" in sys.argv:
        from PyQt6.QtCore import QTimer
        states = ["menu", "media", "timer", "battery", "flight", "notify"]
        idx = {"i": 0}

        def cycle():
            island.set_state(states[idx["i"] % len(states)])
            if states[idx["i"] % len(states)] == "timer":
                island.timer_start(600)
            idx["i"] += 1

        t = QTimer(interval=2500, timeout=cycle)
        t.start()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
