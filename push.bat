@echo off
rem ============================================================
rem  Push code to GitHub (visparou/Lifebar) and trigger exe build
rem  Usage: push.bat github_pat_xxxxxxxxxxxxxxxx
rem  Token needs: repo visparou/Lifebar, Contents Read+write
rem ============================================================
set REPO=https://github.com/visparou/Lifebar.git

where git >nul 2>nul
if errorlevel 1 (
    echo [ERROR] git not found. Install Git for Windows: https://git-scm.com/download/win
    pause & exit /b 1
)

if "%~1"=="" (
    echo Usage: push.bat ^<YOUR_GITHUB_TOKEN^>
    echo Get a token at: https://github.com/settings/personal-access-tokens/new
    echo   - Repository access: Only select repositories -^> Lifebar
    echo   - Permissions: Contents = Read and write
    pause & exit /b 1
)

git init -q
git checkout -q -b main 2>nul || git branch -f main
git add -A
git -c user.name="visparou" -c user.email="visparou@users.noreply.github.com" commit -q -m "Top Island app + clean bat scripts" || echo (nothing new to commit)
git remote remove origin >nul 2>nul
git remote add origin %REPO%
git push -f https://x-access-token:%~1@github.com/visparou/Lifebar.git main:main
if errorlevel 1 (
    echo.
    echo [ERROR] Push failed. Most likely the token lacks write permission.
    pause & exit /b 1
)

echo.
echo ============================================================
echo  CODE IS ON GITHUB NOW. Next: build the exe automatically.
echo ============================================================
curl -s -X POST -H "Authorization: Bearer %~1" ^
  -H "Accept: application/vnd.github+json" ^
  https://api.github.com/repos/visparou/Lifebar/actions/workflows/build.yml/dispatches ^
  -d "{\"ref\":\"main\"}" >nul
echo A workflow run has been started.
echo Open https://github.com/visparou/Lifebar/actions
echo Wait ~3 minutes, then download artifact "DynamicIsland-win64".
pause
