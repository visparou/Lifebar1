@echo off
rem ============================================================
rem  Top Island - build single-file DynamicIsland.exe
rem  Requires: Python 3.10+ (tick "Add python.exe to PATH")
rem  Double-click to run. Result: dist\DynamicIsland.exe
rem ============================================================
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install from https://python.org
    echo         and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

echo [1/3] Installing dependencies...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet PyQt6 pycaw comtypes pyinstaller
if errorlevel 1 (
    echo [ERROR] Dependency install failed. Check internet connection.
    pause
    exit /b 1
)

echo [2/3] Building exe, 1-3 minutes...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name DynamicIsland ^
  --icon app.ico ^
  --add-data "app.ico;." ^
  --collect-submodules pycaw ^
  main.py
if errorlevel 1 (
    echo [ERROR] Build failed. Scroll up for details.
    pause
    exit /b 1
)

echo [3/3] Done!
echo.
echo   EXE is here:  %cd%\dist\DynamicIsland.exe
echo.
start "" explorer "%cd%\dist"
pause
