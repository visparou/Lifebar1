@echo off
chcp 65001 >nul
rem ================================================================
rem  Сборка DynamicIsland.exe  (Windows x64, Python 3.10+)
rem  Результат: dist\DynamicIsland.exe — один файл, без консоли
rem ================================================================
where python >nul 2>nul || (echo Не найден Python. Установите с python.org и поставьте галочку "Add python.exe to PATH" & pause & exit /b 1)

python -m pip install --upgrade pip >nul 2>nul
python -m pip install PyQt6 pyinstaller || (echo Не удалось установить зависимости. Проверьте интернет. & pause & exit /b 1)

python make_icon.py || (echo Ошибка генерации иконки & pause & exit /b 1)

pyinstaller --noconfirm --onefile --windowed ^
  --name DynamicIsland ^
  --icon app.ico ^
  dynamic_island.py
if errorlevel 1 (echo Ошибка сборки & pause & exit /b 1)

if not exist release mkdir release
copy /y dist\DynamicIsland.exe release\DynamicIsland.exe >nul
echo.
echo Готово: dist\DynamicIsland.exe  (копия в release\)
pause
