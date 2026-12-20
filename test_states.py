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
    pm.save(f"preview_{name}.png")
    print(name, int(isl._w), int(isl._h))

def go_idle():
    isl.set_state(di.Island.STATE_IDLE, 0); isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.IDLE_W, di.IDLE_H; isl._place(); snap("idle"); step(1)
def go_menu():
    isl.set_state(di.Island.STATE_MENU, 0); isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.MENU_W, di.MENU_H; isl._place(); snap("menu")
    assert isl._menu_hit(QPointF(100, 70)) is not None
    step(2)
def go_np_row():
    isl.show_now_playing(expand=False); isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.NP_ROW_W, di.NP_ROW_H; isl._place(); snap("np_row"); step(3)
def go_np_card():
    isl.np_expanded = True; isl.set_state(di.Island.STATE_NOW_PLAYING, 0)
    isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.NP_CARD_W, di.NP_CARD_H; isl._place(); snap("np_card")
    r = isl._np_button_rects(); assert r["play"].contains(r["play"].center())
    step(4)
def go_timer():
    isl.start_timer(150); isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.TIMER_W, di.TIMER_H; isl._place(); snap("timer"); step(5)
def go_battery():
    isl.show_battery(); isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.BATTERY_W, di.BATTERY_H; isl._place(); snap("battery"); step(6)
def go_notify():
    isl.show_notification("Привет", "Тест уведомлений на острове")
    isl.anim_w.stop(); isl.anim_h.stop()
    isl._w, isl._h = di.NOTIFY_W, di.NOTIFY_H; isl._place(); snap("notify")
    # логика кликов/кнопок
    isl._handle_click(QPointF(100, 100))       # notify -> idle
    isl.toggle_play(); isl.next_track(); isl.prev_track()
    isl.stop_timer(); isl.read_battery()
    print("logic OK, battery:", isl.battery_pct, "| states:", isl.state)
    app.quit()

STEPS = [go_idle, go_menu, go_np_row, go_np_card, go_timer, go_battery, go_notify]
def step(i):
    if i < len(STEPS):
        QTimer.singleShot(60, STEPS[i])

QTimer.singleShot(60, go_idle)
QTimer.singleShot(9000, app.quit)
app.exec()
print("ALL STATES OK")
