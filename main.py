# -*- coding: utf-8 -*-
"""Top Island — Dynamic Island для Windows, как Top Island из Microsoft Store.

Единая точка входа и для исходников (python main.py), и для PyInstaller.
Архитектура: пакет island/ (app.py — окно и рендер, icons.py — векторные
иконки Fluent, media.py — реальный Now Playing через SMTC).
"""
from __future__ import annotations

import os
import sys

if getattr(sys, "frozen", False):  # собран .exe
    BASE = os.path.dirname(sys.executable)
else:
    BASE = os.path.dirname(os.path.abspath(__file__))

# импорт пакета независимо от способа запуска
if BASE not in sys.path:
    sys.path.insert(0, BASE)


def _dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            except Exception:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def run() -> int:
    _dpi_aware()
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setApplicationName("Top Island")
    app.setApplicationDisplayName("Top Island")
    app.setQuitOnLastWindowClosed(False)  # закрытие окна не убивает приложение (трей)

    ico = os.path.join(BASE, "app.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))

    from island.app import Island
    island = Island()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
