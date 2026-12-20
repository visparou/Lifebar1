@echo off
rem One-click deploy: creates GitHub repo "Lifebar" and pushes code, then builds EXE via Actions.
rem Requires GitHub CLI (https://cli.github.com) - if missing, script installs it automatically.

where gh >nul 2>nul
if errorlevel 1 (
    echo GitHub CLI not found, installing with winget...
    winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo Automatic install failed. Install manually from https://github.com/cli/cli/releases
        pause
        exit /b 1
    )
    set "PATH=%PATH%;C:\Program Files\GitHub CLI"
)

gh auth status >nul 2>nul
if errorlevel 1 (
    echo Please finish login in the browser window that opens...
    gh auth login --web --git-protocol https --hostname github.com
)

echo Creating repository Lifebar (skip if exists)...
gh repo view visparou/Lifebar >nul 2>nul || gh repo create Lifebar --public --confirm-push=false

echo Pushing code to main...
git remote remove origin >nul 2>nul
git remote add origin https://github.com/visparou/Lifebar.git
git push -f origin main
if errorlevel 1 (
    echo Push failed. Check your login account: run "gh api user --jq .login"
    pause
    exit /b 1
)

echo Setting default branch to main...
gh api -X PATCH repos/visparou/Lifebar -f default_branch=main >nul 2>nul

echo Waiting for CI runner to pick up the workflow...
timeout /t 20 /nobreak >nul

echo Starting EXE build (workflow Build DynamicIsland.exe)...
gh workflow run build.yml -R visparou/Lifebar -f manual=1 2>nul
if errorlevel 1 gh workflow run build.yml -R visparou/Lifebar

echo Publishing release v1.0...
git tag -f v1.0
git push -f origin refs/tags/v1.0:refs/tags/v1.0

echo.
echo DONE! Watch the build here:
echo   https://github.com/visparou/Lifebar/actions
echo After the run turns green, download DynamicIsland-win64.zip in Artifacts,
echo or grab DynamicIsland.exe directly in Releases.
pause
