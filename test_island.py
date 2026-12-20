# -*- coding: utf-8 -*-
"""Автотест: все состояния рисуются, переходы работают (offscreen Qt)."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
import dynamic_island as di

app = QApplication(sys.argv)
w = di.Island()
w.show()

shots = []
def snap(name):
    pm = w.grab()
    assert not pm.isNull(), f"{name}: пустой pixmap"
    pm.save(f"shot_{name}.png")
    shots.append(name)

snap("idle")
w.set_state(w.MENU, animate=False);  app.processEvents(); snap("menu")
w.set_state(w.NP, animate=False);    app.processEvents(); snap("np")
w.toggle_play();                      app.processEvents(); assert w.playing is False
w.next_track();                       app.processEvents(); assert w.track == "Resonance"
w.set_state(w.TIMER, animate=False); app.processEvents(); snap("timer")
w.timer_end = 0; w.set_state(w.BATTERY, animate=False); app.processEvents(); snap("battery")
w.show_notification("Тест", "Проверка уведомления"); w.set_state(w.NOTIFY, animate=False)
app.processEvents(); snap("notify")

# хиттест меню
w.set_state(w.MENU, animate=False); app.processEvents()
rects = w._menu_row_rects(w.width(), w.height())
assert len(rects) == 4 and rects[0].height() == 42

# анимация размера не падает
w.set_state(w.IDLE, animate=True)
for _ in range(30):
    app.processEvents()
print("TESTS OK:", ", ".join(shots))
