# Lifebar — Dynamic Island для Windows

Остров в стиле Top Island (Microsoft Store) поверх всех окон: плеер, таймер, батарея, уведомления.
Спокойный UI без лишних движений, только PyQt6.

## Самый быстрый способ получить .exe (2 минуты, без GitHub)

1. Установите Python 3.11+ с python.org (галочка "Add to PATH").
2. Скачайте архив `Lifebar.zip` из этого репозитория (Code -> Download ZIP).
3. Распакуйте и дважды кликните **build_exe.bat**.
4. Готово: в папке `dist` появится **DynamicIsland.exe** — запускайте двойным кликом.

## Файлы
- dynamic_island.py - приложение
- build_exe.bat - сборка exe (PyInstaller, one-file)
- run.bat - запуск без сборки
- release/Lifebar.zip - снимок проекта
- .github/workflows/build.yml - автосборка exe на GitHub Actions (вкладка Actions -> Artifacts)
