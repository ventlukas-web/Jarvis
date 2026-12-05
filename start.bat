@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe call install.bat

rem Auto-Update vom GitHub-Repo (nur wenn per git clone installiert)
if exist .git (
  where git >nul 2>nul && (
    echo   Suche Updates ...
    git pull --ff-only -q
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt -q --disable-pip-version-check

.venv\Scripts\python.exe main.py
pause
