"""PC-Werkzeuge: Befehle, Apps, Dateien, Mail-Entwürfe, Bildschirmfoto, Websites, Gedächtnis."""
from __future__ import annotations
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


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    return s.strip("-") or f"seite-{int(time.time())}"


def _visible_dir() -> Path:
    """Sichtbarer Ordner im Finder/Explorer: ~/Dokumente/Jarvis."""
    d = Path.home() / "Documents" / "Jarvis"
    try:
        d.mkdir(parents=True, exist_ok=True)
        return d
    except Exception:
        config.SITES_DIR.mkdir(parents=True, exist_ok=True)
        return config.SITES_DIR


async def reveal_in_finder(path: str) -> str:
    """Öffnet den Finder/Explorer und markiert die Datei."""
    p = _expand(path)
    try:
        if config.OS_NAME == "macos":
            subprocess.Popen(["open", "-R", str(p)])
        elif config.OS_NAME == "windows":
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p.parent)])
        return f"Im Finder geöffnet: {p}"
    except Exception as e:
        return f"Konnte den Finder nicht öffnen: {e}"


def _clean_site_name(name: str, html: str) -> str:
    """Sorgt für einen sinnvollen Namen, auch wenn das Modell None/leer schickt."""
    n = (name or "").strip()
    if n.lower() in ("", "none", "null", "undefined", "website", "webseite", "site", "index", "seite"):
        m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
        n = (m.group(1).strip() if m and m.group(1).strip() else "")
    if not n:
        n = "website-" + time.strftime("%Y-%m-%d-%H%M")
    return n


async def save_website(name: str, html: str, open_preview: bool = True) -> str:
    name = _clean_site_name(name, html)
    folder = _visible_dir() / _slug(name)
    note = ""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        f = folder / "index.html"
        f.write_text(html, encoding="utf-8")
    except PermissionError:
        # Finder-Ordner gesperrt (Terminal braucht Festplattenvollzugriff) → sicherer Ordner
        folder = config.SITES_DIR / _slug(name)
        folder.mkdir(parents=True, exist_ok=True)
        f = folder / "index.html"
        f.write_text(html, encoding="utf-8")
        note = ("\nHinweis: In den Dokumente-Ordner durfte ich nicht schreiben. Gib Terminal in "
                "Systemeinstellungen → Datenschutz & Sicherheit → Festplattenvollzugriff die Erlaubnis, "
                "dann landet es direkt in Dokumente/Jarvis.")
    if open_preview:
        from .browser import browser
        await browser.open(f.as_uri())
        await reveal_in_finder(str(f))
    return f"Website gespeichert: {f}{note}"


# ---------- Programmieren: Projekte anlegen ----------
PROJECTS = config.WORKSPACE / "projects"


async def new_project(name: str, kind: str = "python", open_editor: bool = True) -> str:
    """Legt ein neues Code-Projekt an. kind: fabric_mod | python | web | node | empty.
    Überschreibt nie einen bestehenden Ordner."""
    PROJECTS.mkdir(parents=True, exist_ok=True)
    slug = _slug(name)
    folder = PROJECTS / slug
    if folder.exists():
        folder = PROJECTS / f"{slug}-{int(time.time())}"
    folder.mkdir(parents=True)

    note = ""
    if kind == "fabric_mod":
        # Offizielle Fabric-Vorlage klonen (richtige Versionen, nichts erfunden)
        r = subprocess.run(["git", "clone", "--depth", "1",
                            "https://github.com/FabricMC/fabric-example-mod", str(folder)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return (f"Konnte die Fabric-Vorlage nicht klonen: {r.stderr.strip()[:200]}\n"
                    "Ist Git installiert und bist du online?")
        gitdir = folder / ".git"
        if gitdir.exists():
            shutil.rmtree(gitdir, ignore_errors=True)
        note = ("Offizielle Fabric-Beispiel-Mod geklont. Als Nächstes: in gradle.properties den mod-Namen/ID "
                "und die Minecraft-Version anpassen, in src/ die Klassen umbenennen. Zum Bauen: gradlew build "
                "(das fertige JAR liegt dann in build/libs). Lies die Dateien, bevor du Versionen änderst.")
    elif kind == "python":
        (folder / "main.py").write_text(
            '"""{}"""\n\n\ndef main():\n    print("Hallo von {}")\n\n\nif __name__ == "__main__":\n    main()\n'.format(name, name),
            encoding="utf-8")
        (folder / "README.md").write_text(f"# {name}\n\nStart: `python main.py`\n", encoding="utf-8")
        note = "Python-Projekt angelegt. Start: python main.py"
    elif kind == "web":
        (folder / "index.html").write_text(
            f'<!DOCTYPE html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{name}</title>\n<link rel="stylesheet" href="style.css">\n</head>\n'
            f'<body>\n<h1>{name}</h1>\n<script src="app.js"></script>\n</body>\n</html>\n', encoding="utf-8")
        (folder / "style.css").write_text("body { font-family: system-ui; margin: 2rem; }\n", encoding="utf-8")
        (folder / "app.js").write_text("// Dein Code hier\n", encoding="utf-8")
        note = "Web-Projekt angelegt (index.html, style.css, app.js)."
    elif kind == "node":
        (folder / "package.json").write_text(
            '{\n  "name": "%s",\n  "version": "0.1.0",\n  "type": "module",\n'
            '  "scripts": { "start": "node index.js" }\n}\n' % slug, encoding="utf-8")
        (folder / "index.js").write_text(f'console.log("Hallo von {name}");\n', encoding="utf-8")
        note = "Node-Projekt angelegt. Start: npm start"
    else:
        (folder / "README.md").write_text(f"# {name}\n", encoding="utf-8")
        note = "Leeres Projekt angelegt."

    if open_editor:
        await open_in_editor(str(folder))
    return f"Projekt: {folder}\n{note}"


async def open_in_editor(path: str) -> str:
    """Öffnet Ordner oder Datei in VS Code, sonst im Datei-Explorer."""
    p = _expand(path)
    code = shutil.which("code") or shutil.which("code-insiders")
    try:
        if code:
            subprocess.Popen([code, str(p)], shell=(config.OS_NAME == "windows"))
            return f"In VS Code geöffnet: {p}"
    except Exception:
        pass
    return await open_target(str(p))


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
