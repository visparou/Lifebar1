# Top Island (Dynamic Island for Windows)

A calm, minimal dynamic island at the top of the screen, styled after the
Microsoft Store "Top Island": dark matte capsule, vector icons, no noisy
animations (only a short 200 ms size morph; content updates once per second).

## Ready .exe without installing anything

The repo contains `build.yml` GitHub Action. After the code is pushed:

1. Open **Actions** tab -> **Build DynamicIsland.exe** -> **Run workflow**
2. Wait ~3 minutes
3. Download artifact **DynamicIsland-win64** -> run `DynamicIsland.exe`

Or push tag `v1.0` -> the exe appears in **Releases**.

## Push the code to GitHub from your PC (one click)

```bat
push.bat github_pat_XXXXXXXX
```

Token: https://github.com/settings/personal-access-tokens/new
(Fine-grained, Only select repositories -> Lifebar, Contents: Read and write).
`push.bat` commits everything, force-pushes branch `main` and starts the build.

## Run from source

```bat
pip install PyQt6
python dynamic_island.py        # or: run.bat
build_exe.bat                   # builds dist\DynamicIsland.exe locally
```

## Features

- Idle capsule with clock + battery (real WinAPI readings)
- Click: menu with Now Playing / Timer / Battery / Notification demo
- Now Playing card (play/pause/next/prev), countdown timer, notifications
- Tray icon, context menu, Esc to collapse
- Single dependency: PyQt6. No keyboard/pystray/PIL hooks.

## Files

| File | Purpose |
|---|---|
| dynamic_island.py | the app |
| build_exe.bat | local PyInstaller build (ASCII-safe, CRLF) |
| push.bat | push to GitHub + trigger CI build (pass token as arg) |
| run.bat | start without console window |
| .github/workflows/build.yml | CI: builds exe on windows-latest |
| test_states.py / test_island.py | offscreen smoke tests |
