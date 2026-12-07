"""Zentrale Einstellungen – gelesen aus .env im Projektordner."""
from __future__ import annotations
import os
import platform
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

WEB_DIR = ROOT / "web"


def _user_base() -> Path:
    """Beschreibbarer Ordner, den das Betriebssystem immer erlaubt.
    Wichtig auf dem Mac: Downloads/Schreibtisch/Dokumente sind gesperrt,
    ~/Library/Application Support dagegen nicht."""
    env = os.getenv("JARVIS_DATA_DIR")
    if env:
        return Path(os.path.expanduser(env))
    sys = platform.system()
    if sys == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Jarvis"
    if sys == "Windows":
        return Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Jarvis"
    return Path(os.getenv("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "jarvis"


BASE = _user_base()
DATA_DIR = BASE / "data"
WORKSPACE = BASE / "workspace"
SITES_DIR = WORKSPACE / "sites"
for d in (BASE, DATA_DIR, WORKSPACE, SITES_DIR):
    d.mkdir(parents=True, exist_ok=True)


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "ja", "on")


API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODEL = os.getenv("JARVIS_MODEL", "claude-sonnet-5-5").strip()
USER_NAME = os.getenv("JARVIS_USER_NAME", "Sir").strip()
PORT = int(os.getenv("JARVIS_PORT", "8765"))
CONFIRM_DANGEROUS = _bool("JARVIS_CONFIRM_DANGEROUS", True)


def confirm_dangerous() -> bool:
    """Nachfragen vor riskanten Aktionen – in der App im Zahnrad umschaltbar."""
    s = load_settings()
    return bool(s.get("confirm", CONFIRM_DANGEROUS)) if "confirm" in s else CONFIRM_DANGEROUS
WEB_SEARCH = _bool("JARVIS_WEB_SEARCH", True)
COMPUTER_CONTROL = _bool("JARVIS_COMPUTER_CONTROL", True)

# Lokale KI über Ollama
PROVIDER = os.getenv("JARVIS_PROVIDER", "auto").strip().lower()   # auto | ollama | claude
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:12b").strip()
OLLAMA_CTX = int(os.getenv("OLLAMA_CTX", "8192"))
OLLAMA_TOOLS = _bool("OLLAMA_TOOLS", True)
OLLAMA_NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "-1"))  # -1 = keine Grenze; 400 war zu kurz für ganze Webseiten

# App-Fenster schließen = Jarvis beendet sich
EXIT_ON_CLOSE = _bool("JARVIS_EXIT_ON_CLOSE", True)

# App-Fenster: Browser (edge | chrome) und Profil (shared = gleiche Einstellungen wie dein Browser | separate)
APP_BROWSER = os.getenv("JARVIS_APP_BROWSER", "edge").strip().lower()
APP_PROFILE = os.getenv("JARVIS_APP_PROFILE", "shared").strip().lower()

# Beim Start automatisch die neueste Version von GitHub holen
AUTO_UPDATE = _bool("JARVIS_AUTO_UPDATE", True)

HAS_CLAUDE_KEY = API_KEY.startswith("sk-ant-") and "..." not in API_KEY

# In der App gewählte Einstellungen (KI, Modell) – überschreiben die .env
SETTINGS_FILE = DATA_DIR / "settings.json"


def load_settings() -> dict:
    import json
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(**kw) -> dict:
    import json
    s = load_settings()
    s.update(kw)
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s

OS_NAME = {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev"

MAX_TOKENS = 16000
MAX_TOOL_ROUNDS = 40
