@echo off
setlocal enabledelayedexpansion
rem ================================================================
rem  Build DynamicIsland.exe  (Windows x64, Python 3.10+)
rem  Result: dist\DynamicIsland.exe - single file, no console window
rem ================================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found in PATH.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

echo [1/3] Installing dependencies (PyQt6 + pyinstaller)...
python -m pip install --disable-pip-version-check -q PyQt6 pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies. Check your internet connection.
    pause
    exit /b 1
)

echo [2/3] Building exe with PyInstaller...
pyinstaller --noconfirm --onefile --windowed ^
  --name DynamicIsland ^
  --icon app.ico ^
  dynamic_island.py
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed. See messages above.
    pause
    exit /b 1
)

echo [3/3] Done.
if not exist release mkdir release
copy /y dist\DynamicIsland.exe release\DynamicIsland.exe >nul
echo.
echo   OK:  dist\DynamicIsland.exe   (copy: release\DynamicIsland.exe)
echo.
pause
