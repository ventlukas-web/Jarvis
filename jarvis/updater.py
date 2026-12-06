"""Auto-Update ohne Git: holt beim Start den neuesten Stand von GitHub (nur Standardbibliothek).

- Vergleicht den neuesten Commit auf GitHub mit dem installierten (data/installed_commit.txt).
- Lädt bei Bedarf die ZIP, ersetzt nur geänderte Dateien.
- Lässt .env, data/, workspace/ und .venv/ immer in Ruhe.
- start.bat wird nicht im laufenden Betrieb überschrieben, sondern als start.bat.new abgelegt
  und beim nächsten Start übernommen.
"""
from __future__ import annotations
import io
import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

REPO = "ventlukas-web/Jarvis"
ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "installed_commit.txt"
SKIP_TOP = {".env", "data", "workspace", ".venv", ".git"}
RUNNING_FILES = {"start.bat"}


def _get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def check_and_update() -> dict:
    """Gibt {'updated': bool, 'requirements_changed': bool, 'commit': str} zurück. Fehler → kein Update."""
    result = {"updated": False, "requirements_changed": False, "commit": ""}
    if (ROOT / ".git").exists():
        return result  # git-Installation: start.bat macht git pull
    try:
        latest = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/main"))["sha"]
    except Exception as e:
        print(f"  Update-Check nicht möglich ({type(e).__name__}) – starte ohne Update.")
        return result
    result["commit"] = latest
    installed = STATE.read_text().strip() if STATE.exists() else ""
    if installed == latest:
        return result

    print("  Neue Version gefunden – lade Update …")
    try:
        data = _get(f"https://github.com/{REPO}/archive/{latest}.zip", timeout=60)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            changed = 0
            for info in z.infolist():
                if info.is_dir():
                    continue
                rel = Path(*Path(info.filename).parts[1:])  # Ordner "Jarvis-<sha>/" abschneiden
                if not rel.parts or rel.parts[0] in SKIP_TOP:
                    continue
                new = z.read(info)
                target = ROOT / rel
                if target.exists() and target.read_bytes() == new:
                    continue
                if str(rel) == "requirements.txt":
                    result["requirements_changed"] = True
                if str(rel) in RUNNING_FILES:
                    target = target.with_name(target.name + ".new")
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".tmp")
                tmp.write_bytes(new)
                shutil.move(str(tmp), str(target))
                changed += 1
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(latest)
        result["updated"] = changed > 0
        print(f"  Update installiert ({changed} Dateien).")
    except Exception as e:
        print(f"  Update fehlgeschlagen ({type(e).__name__}: {e}) – starte die alte Version.")
    return result
