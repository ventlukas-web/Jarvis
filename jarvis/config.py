"""Zentrale Einstellungen – gelesen aus .env im Projektordner."""
import os
import platform
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
WORKSPACE = ROOT / "workspace"
SITES_DIR = WORKSPACE / "sites"
WEB_DIR = ROOT / "web"
for d in (DATA_DIR, WORKSPACE, SITES_DIR):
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
WEB_SEARCH = _bool("JARVIS_WEB_SEARCH", True)
COMPUTER_CONTROL = _bool("JARVIS_COMPUTER_CONTROL", True)

OS_NAME = {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev"

MAX_TOKENS = 16000
MAX_TOOL_ROUNDS = 40
