@echo off
rem Автозапуск Top Island при старте Windows:
rem  Win+R -> shell:startup -> ярлык на DynamicIsland.exe (или этот файл)
if exist "%~dp0dist\DynamicIsland.exe" (
  start "" "%~dp0dist\DynamicIsland.exe"
) else (
  pythonw dynamic_island.py
)
