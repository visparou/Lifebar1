import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer, QPointF
import dynamic_island as di

app = QApplication([])
isl = di.Island()


def snap(name):
    isl.repaint()
    pm = isl.grab()
    pm.save(f"/tmp/preview_{name}.png")
    print(name, isl.width(), isl.height())


def go_idle():
    isl.set_state(isl.IDLE, animate=False)
    snap("idle")
    step(1)


def go_menu():
    isl.set_state(isl.MENU, animate=False)
    snap("menu")
    assert isl._menu_row_rects(isl.width(), isl.height())
    step(2)


def go_np():
    isl.toggle_play()
    isl.set_state(isl.NP, animate=False)
    snap("np")
    isl.toggle_play(); isl.next_track(); isl.prev_track()
    assert isl._np_buttons(isl.width(), isl.height())
    step(3)


def go_timer():
    isl.start_timer(150)
    isl.set_state(isl.TIMER, animate=False)
    snap("timer")
    isl.stop_timer()
    step(4)


def go_battery():
    isl.show_battery()
    isl.set_state(isl.BATTERY, animate=False)
    snap("battery")
    step(5)


def go_notify():
    isl.show_notification("Привет", "Тест уведомлений на острове")
    isl.set_state(isl.NOTIFY, animate=False)
    snap("notify")
    isl._click(QPointF(180, 42))   # notify -> idle
    print("logic OK | state:", isl.state)
    app.quit()


STEPS = [go_idle, go_menu, go_np, go_timer, go_battery, go_notify]


def step(i):
    if i < len(STEPS):
        QTimer.singleShot(60, STEPS[i])


QTimer.singleShot(60, go_idle)
QTimer.singleShot(9000, app.quit)
app.exec()
print("ALL STATES OK")
