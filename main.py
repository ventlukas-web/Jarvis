"""Startpunkt: python main.py"""
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn

from jarvis import config


def open_ui():
    time.sleep(1.5)
    url = f"http://localhost:{config.PORT}"
    # Spracherkennung braucht Chrome oder Edge – die bevorzugt öffnen
    if config.OS_NAME == "macos":
        for app in ("Google Chrome", "Microsoft Edge"):
            if subprocess.run(["open", "-Ra", app], capture_output=True).returncode == 0:
                subprocess.Popen(["open", "-a", app, url])
                return
    elif config.OS_NAME == "windows":
        import os
        candidates = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ]
        for path in candidates:
            if os.path.exists(path):
                subprocess.Popen([path, url])
                return
        try:  # Edge ist auf jedem Windows 10/11 dabei
            subprocess.Popen(["cmd", "/c", "start", "", "msedge", url])
            return
        except Exception:
            pass
    webbrowser.open(url)


if __name__ == "__main__":
    print(f"\n  J.A.R.V.I.S. v{config.VERSION}  –  http://localhost:{config.PORT}  –  Modell: {config.MODEL}\n")
    if not config.API_KEY:
        print("  ⚠  Kein ANTHROPIC_API_KEY in .env – trag ihn ein und starte neu.\n")
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_ui, daemon=True).start()
    uvicorn.run("jarvis.server:app", host="127.0.0.1", port=config.PORT, log_level="warning")
