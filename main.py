"""Startpunkt: python main.py  –  öffnet Jarvis als eigenes App-Fenster."""
from __future__ import annotations
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

from jarvis import config

URL = f"http://localhost:{config.PORT}"


def _find_browser() -> str | None:
    """Chrome oder Edge – beide können App-Fenster und Spracherkennung."""
    if config.OS_NAME == "windows":
        edge = (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")
        chrome = (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                  r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                  r"%LocalAppData%\Google\Chrome\Application\chrome.exe")
        order = chrome + edge if config.APP_BROWSER == "chrome" else edge + chrome
        for p in order:
            p = os.path.expandvars(p)
            if os.path.exists(p):
                return p
    elif config.OS_NAME == "macos":
        for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
            if os.path.exists(p):
                return p
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            if shutil.which(name):
                return shutil.which(name)
    return None


def open_window():
    exe = _find_browser()
    if not exe:
        print("  Chrome/Edge nicht gefunden – öffne im Standardbrowser (ohne Spracherkennung in Firefox/Safari).")
        webbrowser.open(URL)
        return
    args = [exe, f"--app={URL}", "--window-size=1280,820", "--autoplay-policy=no-user-gesture-required"]
    if config.APP_PROFILE == "separate":
        # eigenes Profil: Mikrofon muss dort extra eingestellt werden
        args += [f"--user-data-dir={config.DATA_DIR / 'app-window'}", "--no-first-run", "--no-default-browser-check"]
    # Standard: normales Browser-Profil → gleiche Mikrofon-Einstellung wie im Browser
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def already_running() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.PORT)) == 0


def auto_update():
    """Holt neue Versionen von GitHub. Nach einem Update startet sich Jarvis mit dem neuen Code neu."""
    if not config.AUTO_UPDATE or "--no-update" in sys.argv:
        return
    from jarvis.updater import check_and_update
    res = check_and_update()
    if not res["updated"]:
        return
    if res["requirements_changed"]:
        print("  Installiere neue Pakete …")
        subprocess.call([sys.executable, "-m", "pip", "install", "-r", str(config.ROOT / "requirements.txt"),
                         "-q", "--disable-pip-version-check"])
    print("  Starte neu mit der neuen Version …\n")
    sys.exit(subprocess.call([sys.executable, str(config.ROOT / "main.py"), "--no-update", *sys.argv[1:]]))


if __name__ == "__main__":
    if already_running():
        print("  Jarvis läuft schon – öffne das Fenster.")
        open_window()
        sys.exit(0)

    auto_update()
    import uvicorn

    print(f"\n  J.A.R.V.I.S. v{config.VERSION}  –  {URL}")
    print("  Fenster schließen = Jarvis beenden.  Dieses Konsolenfenster nicht schließen.\n")
    if "--no-window" not in sys.argv:
        threading.Thread(target=lambda: (time.sleep(1.2), open_window()), daemon=True).start()
    uvicorn.run("jarvis.server:app", host="127.0.0.1", port=config.PORT, log_level="warning")
