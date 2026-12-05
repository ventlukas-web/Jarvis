@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   === J.A.R.V.I.S. Installation (Windows) ===
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
rem Der Microsoft-Store-Platzhalter "python" zaehlt nicht – nur ein echtes Python, das antwortet
if defined PY (
  %PY% --version >nul 2>nul || set "PY="
)
if not defined PY (
  echo   Python fehlt. Installiere Python 3.11+ von python.org ^(Haken bei "Add to PATH"^) und starte das hier neu.
  start https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist .venv\Scripts\python.exe (
  echo   Erstelle virtuelle Umgebung ...
  %PY% -m venv .venv || (echo   venv fehlgeschlagen & pause & exit /b 1)
)

echo   Installiere Pakete ...
.venv\Scripts\python.exe -m pip install --upgrade pip -q --disable-pip-version-check
.venv\Scripts\python.exe -m pip install -r requirements.txt -q --disable-pip-version-check || (echo   pip fehlgeschlagen & pause & exit /b 1)

echo   Lade Browser fuer die Steuerung ...
.venv\Scripts\python.exe -m playwright install chromium

if not exist .env (
  copy .env.example .env >nul
  echo.
  echo   Trag jetzt deinen Claude API-Key in .env ein, speichern, Editor schliessen.
  notepad .env
)

echo.
echo   Fertig! Starte Jarvis mit start.bat
echo.
pause
