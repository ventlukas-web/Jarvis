@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Wartendes Update fuer diese Datei uebernehmen und neu starten
if exist start.bat.new (
  move /y start.bat.new start.bat >nul & start "" "%~dp0start.bat" & exit /b
)

if not exist .venv\Scripts\python.exe call install.bat

rem Auto-Update vom GitHub-Repo (nur wenn per git clone installiert)
if exist .git (
  where git >nul 2>nul && (
    echo   Suche Updates ...
    git pull --ff-only -q
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt -q --disable-pip-version-check

rem Desktop-Verknuepfung "Jarvis" anlegen (falls noch nicht da)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $l=Join-Path $d 'Jarvis.lnk'; if(-not (Test-Path $l)){ $s=(New-Object -ComObject WScript.Shell).CreateShortcut($l); $s.TargetPath='%~dp0start.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0web\icon.ico'; $s.WindowStyle=7; $s.Description='J.A.R.V.I.S.'; $s.Save() }" >nul 2>nul

.venv\Scripts\python.exe main.py
if errorlevel 1 pause
