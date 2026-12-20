@echo off
rem Сборка .exe для Windows (одиночный файл, без консоли, со своей иконкой)
python -m pip install --upgrade pyinstaller pillow
python make_icon.py
pyinstaller --noconfirm --onefile --windowed ^
  --name DynamicIsland ^
  --icon app.ico ^
  --collect-submodules PyQt6 ^
  dynamic_island.py
echo.
echo Готово: dist\DynamicIsland.exe
pause
