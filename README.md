# Top Island

Dynamic-Island для Windows в стиле **Top Island** (Microsoft Store):
тёмная капсула сверху экрана поверх всех окон, с плавным морфингом форм.

## Возможности
- **Idle** — компактная капсула: статус-иконка + часы
- **Меню** — клик по острову разворачивает список Live Activities
- **Now Playing** — реальный плеер из Windows (SMTC): обложка, прогресс,
  play/pause/next/prev управляют Spotify/Browser/VideoPlayer и т.д.
  Вне Windows — аккуратное демо.
- **Таймер** — реальный обратный отсчёт, кольцо прогресса, уведомление по концу
- **Батарея** — реальный заряд (WinAPI GetSystemPowerStatus) + зарядка
- **Live Activity** — демо полёта с летящим самолётиком по маршруту
- **Уведомления** — автоскрытие через 5 c
- Треей-иконка, контекстное меню (ПКМ), Esc — свернуть

## Как запустить (.exe)
1. Установите Python 3.10+ с https://python.org (галочка **Add python.exe to PATH**)
2. Дважды кликните **build_exe.bat**
3. Через 1–3 минуты откроется папка `dist` → запускайте **DynamicIsland.exe**

Из исходников: `pip install -r requirements.txt && python main.py`

## Структура
```
main.py            точка входа (исходники и PyInstaller)
island/app.py      окно, анимации, рендер
island/icons.py    векторные Fluent-иконки (QPainter)
island/media.py    SMTC Now Playing (Windows)
test_states.py     автотест всех состояний
build_exe.bat      сборка одного .exe
run.bat            запуск без сборки
```
