"""Vollzugriff: Maus, Tastatur, Bildschirm, Zwischenablage, Dateisuche, Prozesse, Systeminfo.

Notbremse: Maus in eine Bildschirmecke ziehen → pyautogui bricht die laufende Aktion ab.
"""
from __future__ import annotations
import asyncio
import base64
import fnmatch
import os
import shutil
import time
from io import BytesIO
from pathlib import Path

from .. import config

MAX_SHOT_W = 1600
_scale = 1.0  # Faktor: Screenshot-Pixel / logische Bildschirm-Pixel


def _pg():
    import pyautogui
    pyautogui.FAILSAFE = True   # Maus in die Ecke = Abbruch
    pyautogui.PAUSE = 0.08
    return pyautogui


def _to_screen(x: float, y: float) -> tuple[int, int]:
    return int(round(x / _scale)), int(round(y / _scale))


# ---------------------------------------------------------------- Bildschirm
async def screenshot() -> tuple[str, str]:
    """PNG (base64) + Beschreibung des Koordinatensystems."""
    def _shot():
        global _scale
        import mss
        from PIL import Image
        pg = _pg()
        lw, lh = pg.size()  # logische Größe (auf dem Mac in Punkten, nicht Retina-Pixeln)
        with mss.mss() as s:
            raw = s.grab(s.monitors[1])
            im = Image.frombytes("RGB", raw.size, raw.rgb)
        im = im.resize((lw, lh))
        if lw > MAX_SHOT_W:
            im = im.resize((MAX_SHOT_W, int(lh * MAX_SHOT_W / lw)))
        _scale = im.width / lw
        mx, my = pg.position()
        buf = BytesIO()
        im.save(buf, format="PNG", optimize=True)
        info = (f"Screenshot {im.width}x{im.height}. Koordinaten für Maus-Werkzeuge beziehen sich auf DIESES Bild "
                f"(0,0 = oben links). Mauszeiger gerade bei {int(mx * _scale)},{int(my * _scale)}.")
        return base64.b64encode(buf.getvalue()).decode(), info
    return await asyncio.to_thread(_shot)


# ---------------------------------------------------------------- Maus
async def mouse_click(x: float, y: float, button: str = "left", clicks: int = 1) -> str:
    def _do():
        pg = _pg()
        sx, sy = _to_screen(x, y)
        pg.moveTo(sx, sy, duration=0.15)
        pg.click(sx, sy, clicks=max(1, min(3, clicks)), interval=0.08, button=button)
    await asyncio.to_thread(_do)
    await asyncio.sleep(0.4)
    return f"{'Doppel' if clicks == 2 else ''}Klick ({button}) bei {int(x)},{int(y)}. Mach einen Screenshot, um das Ergebnis zu prüfen."


async def mouse_move(x: float, y: float) -> str:
    await asyncio.to_thread(lambda: _pg().moveTo(*_to_screen(x, y), duration=0.2))
    return f"Maus bei {int(x)},{int(y)}."


async def mouse_drag(x1: float, y1: float, x2: float, y2: float) -> str:
    def _do():
        pg = _pg()
        pg.moveTo(*_to_screen(x1, y1), duration=0.15)
        pg.dragTo(*_to_screen(x2, y2), duration=0.6, button="left")
    await asyncio.to_thread(_do)
    return f"Gezogen von {int(x1)},{int(y1)} nach {int(x2)},{int(y2)}."


async def mouse_scroll(amount: int, x: float | None = None, y: float | None = None) -> str:
    def _do():
        pg = _pg()
        if x is not None and y is not None:
            pg.moveTo(*_to_screen(x, y), duration=0.1)
        pg.scroll(int(amount))
    await asyncio.to_thread(_do)
    return f"Gescrollt ({amount})."


# ---------------------------------------------------------------- Tastatur
async def keyboard_type(text: str, enter: bool = False) -> str:
    """Tippt Text ins aktive Fenster. Umlaute/Sonderzeichen laufen über die Zwischenablage."""
    def _do():
        pg = _pg()
        if text.isascii():
            pg.write(text, interval=0.01)
        else:
            import pyperclip
            old = None
            try:
                old = pyperclip.paste()
            except Exception:
                pass
            pyperclip.copy(text)
            pg.hotkey("command" if config.OS_NAME == "macos" else "ctrl", "v")
            time.sleep(0.25)
            if old is not None:
                try:
                    pyperclip.copy(old)
                except Exception:
                    pass
        if enter:
            pg.press("enter")
    await asyncio.to_thread(_do)
    return f"Getippt: {text[:60]}{'…' if len(text) > 60 else ''}" + (" + Enter" if enter else "")


async def keyboard_keys(keys: list[str]) -> str:
    """Tastenkombination, z.B. ['ctrl','c'] oder ['alt','tab'] oder ['enter']."""
    mapped = []
    for k in keys:
        k = k.lower().strip()
        if k in ("cmd", "command", "meta", "super", "win", "windows"):
            k = "command" if config.OS_NAME == "macos" else "win"
        mapped.append({"strg": "ctrl", "control": "ctrl", "option": "alt", "esc": "escape", "return": "enter",
                       "entf": "delete", "del": "delete"}.get(k, k))
    await asyncio.to_thread(lambda: _pg().hotkey(*mapped) if len(mapped) > 1 else _pg().press(mapped[0]))
    await asyncio.sleep(0.3)
    return "Gedrückt: " + "+".join(mapped)


# ---------------------------------------------------------------- Zwischenablage
async def clipboard_get() -> str:
    import pyperclip
    txt = await asyncio.to_thread(pyperclip.paste)
    return txt[:8000] if txt else "(Zwischenablage leer oder kein Text)"


async def clipboard_set(text: str) -> str:
    import pyperclip
    await asyncio.to_thread(pyperclip.copy, text)
    return "In die Zwischenablage kopiert."


# ---------------------------------------------------------------- Dateien
_SKIP = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData", "Library", "$Recycle.Bin", ".Trash", ".cache"}


def _p(path: str) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    return (p if p.is_absolute() else config.WORKSPACE / p).resolve()


async def search_files(pattern: str, root: str = "~", max_results: int = 50, contains: str | None = None) -> str:
    """Sucht Dateien/Ordner nach Namensmuster (z.B. '*.pdf', '*rechnung*'), optional mit Textinhalt."""
    def _do():
        base = _p(root)
        pat = pattern.lower() if any(c in pattern for c in "*?[") else f"*{pattern.lower()}*"
        hits, start = [], time.time()
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in _SKIP and not d.startswith(".")]
            for name in dirnames + filenames:
                if fnmatch.fnmatch(name.lower(), pat):
                    full = os.path.join(dirpath, name)
                    if contains and os.path.isfile(full):
                        try:
                            if os.path.getsize(full) > 5_000_000:
                                continue
                            with open(full, encoding="utf-8", errors="ignore") as f:
                                if contains.lower() not in f.read().lower():
                                    continue
                        except Exception:
                            continue
                    hits.append(full)
                    if len(hits) >= max_results:
                        return hits, False
            if time.time() - start > 25:
                return hits, True
        return hits, False
    hits, timeout = await asyncio.to_thread(_do)
    note = "\n(Suche nach 25 s abgebrochen – engeren Ordner angeben)" if timeout else ""
    return (f"{len(hits)} Treffer:\n" + "\n".join(hits) if hits else "Nichts gefunden.") + note


async def move_path(src: str, dst: str) -> str:
    s, d = _p(src), _p(dst)
    if not s.exists():
        return f"Gibt es nicht: {s}"
    d.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(shutil.move, str(s), str(d))
    return f"Verschoben: {s} → {d}"


async def copy_path(src: str, dst: str) -> str:
    s, d = _p(src), _p(dst)
    if not s.exists():
        return f"Gibt es nicht: {s}"
    d.parent.mkdir(parents=True, exist_ok=True)
    if s.is_dir():
        await asyncio.to_thread(shutil.copytree, str(s), str(d), dirs_exist_ok=True)
    else:
        await asyncio.to_thread(shutil.copy2, str(s), str(d))
    return f"Kopiert: {s} → {d}"


async def trash_path(path: str) -> str:
    """Verschiebt in den Papierkorb (wiederherstellbar), löscht nie endgültig."""
    from send2trash import send2trash
    p = _p(path)
    if not p.exists():
        return f"Gibt es nicht: {p}"
    await asyncio.to_thread(send2trash, str(p))
    return f"In den Papierkorb verschoben: {p}"


# ---------------------------------------------------------------- Prozesse & System
async def list_processes(filter: str = "") -> str:
    import psutil
    def _do():
        rows = []
        for pr in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                name = pr.info["name"] or ""
                if filter and filter.lower() not in name.lower():
                    continue
                mem = (pr.info["memory_info"].rss if pr.info["memory_info"] else 0) / 1e6
                rows.append((mem, pr.info["pid"], name))
            except Exception:
                continue
        rows.sort(reverse=True)
        return "\n".join(f"{pid:>7}  {mem:7.0f} MB  {name}" for mem, pid, name in rows[:60]) or "Keine Prozesse gefunden."
    return "    PID      RAM   Name\n" + await asyncio.to_thread(_do)


async def kill_process(target: str) -> str:
    import psutil
    killed = []
    for pr in psutil.process_iter(["pid", "name"]):
        try:
            if (target.isdigit() and pr.info["pid"] == int(target)) or (not target.isdigit() and (pr.info["name"] or "").lower() == target.lower()):
                pr.terminate()
                killed.append(f"{pr.info['name']} ({pr.info['pid']})")
        except Exception:
            continue
    return "Beendet: " + ", ".join(killed) if killed else f"Kein Prozess '{target}' gefunden."


async def system_info() -> str:
    import platform
    import psutil
    vm = psutil.virtual_memory()
    du = psutil.disk_usage(str(Path.home().anchor or "/"))
    lines = [
        f"System: {platform.system()} {platform.release()} ({platform.machine()})",
        f"Rechnername: {platform.node()}",
        f"Benutzerordner: {Path.home()}",
        f"CPU: {psutil.cpu_count()} Kerne, Auslastung {psutil.cpu_percent(interval=0.5)} %",
        f"RAM: {vm.used / 1e9:.1f} / {vm.total / 1e9:.1f} GB ({vm.percent} %)",
        f"Festplatte: {du.free / 1e9:.0f} GB frei von {du.total / 1e9:.0f} GB",
    ]
    try:
        b = psutil.sensors_battery()
        if b:
            lines.append(f"Akku: {b.percent:.0f} %{' (lädt)' if b.power_plugged else ''}")
    except Exception:
        pass
    return "\n".join(lines)
