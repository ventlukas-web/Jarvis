"""PC-Werkzeuge: Befehle, Apps, Dateien, Mail-Entwürfe, Bildschirmfoto, Websites, Gedächtnis."""
import asyncio
import base64
import json
import os
import re
import subprocess
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

from .. import config

MEMORY_FILE = config.DATA_DIR / "memory.json"


def _expand(path: str) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_absolute():
        p = config.WORKSPACE / p
    return p.resolve()


def in_workspace(path: str) -> bool:
    try:
        _expand(path).relative_to(config.WORKSPACE.resolve())
        return True
    except ValueError:
        return False


def _clip(text: str, n: int = 8000) -> str:
    return text if len(text) <= n else text[:n] + f"\n…(gekürzt, {len(text)} Zeichen gesamt)"


async def run_command(command: str, cwd: str | None = None, timeout: int = 120) -> str:
    workdir = _expand(cwd) if cwd else config.WORKSPACE
    if config.OS_NAME == "windows":
        args = ["powershell", "-NoProfile", "-Command", command]
    else:
        args = ["/bin/zsh" if Path("/bin/zsh").exists() else "/bin/bash", "-lc", command]

    def _run():
        return subprocess.run(args, cwd=str(workdir), capture_output=True, text=True,
                              timeout=timeout, encoding="utf-8", errors="replace")
    try:
        r = await asyncio.to_thread(_run)
    except subprocess.TimeoutExpired:
        return f"Abgebrochen: Befehl lief länger als {timeout}s."
    out = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr else "")
    return f"Exit-Code {r.returncode}\n{_clip(out.strip() or '(keine Ausgabe)')}"


async def open_target(target: str) -> str:
    """App, Datei, Ordner oder URL mit dem Standardprogramm öffnen."""
    t = target.strip()
    if re.match(r"^(https?|mailto):", t):
        webbrowser.open(t)
        return f"Geöffnet: {t}"
    path = _expand(t)
    try:
        if config.OS_NAME == "windows":
            if path.exists():
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["powershell", "-NoProfile", "-Command", f'Start-Process "{t}"'])
        elif config.OS_NAME == "macos":
            if path.exists():
                subprocess.Popen(["open", str(path)])
            else:
                r = subprocess.run(["open", "-a", t], capture_output=True, text=True)
                if r.returncode != 0:
                    return f"Konnte '{t}' nicht öffnen: {r.stderr.strip()}"
        else:
            subprocess.Popen(["xdg-open", str(path) if path.exists() else t])
    except Exception as e:
        return f"Fehler beim Öffnen: {e}"
    return f"Geöffnet: {t}"


async def list_dir(path: str = ".") -> str:
    p = _expand(path)
    if not p.exists():
        return f"Gibt es nicht: {p}"
    if p.is_file():
        return f"Datei: {p} ({p.stat().st_size} Bytes)"
    lines = []
    for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:300]:
        lines.append(("📁 " if e.is_dir() else "📄 ") + e.name)
    return f"{p}\n" + "\n".join(lines)


async def read_file(path: str) -> str:
    p = _expand(path)
    if not p.is_file():
        return f"Keine Datei: {p}"
    if p.stat().st_size > 2_000_000:
        return "Datei ist zu groß (>2 MB)."
    return _clip(p.read_text(encoding="utf-8", errors="replace"), 20000)


async def write_file(path: str, content: str) -> str:
    p = _expand(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Gespeichert: {p} ({len(content)} Zeichen)"


async def mail_draft(to: str, subject: str, body: str) -> str:
    """Öffnet nur einen ENTWURF im Standard-Mailprogramm. Senden macht der Nutzer selbst."""
    url = f"mailto:{quote(to)}?subject={quote(subject)}&body={quote(body)}"
    webbrowser.open(url)
    return "Mail-Entwurf geöffnet. Der Nutzer prüft und sendet ihn selbst."


async def desktop_screenshot() -> str:
    import mss
    import mss.tools

    def _shot():
        with mss.mss() as s:
            mon = s.monitors[1]
            img = s.grab(mon)
            try:  # auf max. 1600px Breite verkleinern (spart Tokens, bleibt unter dem API-Limit)
                from io import BytesIO
                from PIL import Image
                im = Image.frombytes("RGB", img.size, img.rgb)
                im.thumbnail((1600, 1600))
                buf = BytesIO()
                im.save(buf, format="PNG", optimize=True)
                return buf.getvalue()
            except ImportError:
                return mss.tools.to_png(img.rgb, img.size)
    png = await asyncio.to_thread(_shot)
    return base64.b64encode(png).decode()


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    return s.strip("-") or f"seite-{int(time.time())}"


async def save_website(name: str, html: str, open_preview: bool = True) -> str:
    folder = config.SITES_DIR / _slug(name)
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "index.html"
    f.write_text(html, encoding="utf-8")
    if open_preview:
        from .browser import browser
        await browser.open(f.as_uri())
    return f"Website gespeichert: {f}\nVorschau: {f.as_uri()}"


# ---------- Gedächtnis ----------
def _load_mem() -> list[dict]:
    try:
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def memory_snapshot(limit: int = 60) -> str:
    mem = _load_mem()[-limit:]
    return "\n".join(f"- {m['text']}" for m in mem) or "(noch leer)"


async def remember(text: str) -> str:
    mem = _load_mem()
    mem.append({"text": text.strip(), "time": time.strftime("%Y-%m-%d %H:%M")})
    MEMORY_FILE.write_text(json.dumps(mem, ensure_ascii=False, indent=1), encoding="utf-8")
    return "Gemerkt."


async def forget(search: str) -> str:
    mem = _load_mem()
    keep = [m for m in mem if search.lower() not in m["text"].lower()]
    MEMORY_FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{len(mem) - len(keep)} Einträge gelöscht."
