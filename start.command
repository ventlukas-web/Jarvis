#!/bin/bash
# Doppelklick startet Jarvis (macOS). Unter Linux: ./start.command
cd "$(dirname "$0")"

[ -x .venv/bin/python ] || bash install.sh

# Auto-Update vom GitHub-Repo (nur wenn per git clone installiert)
if [ -d .git ] && command -v git >/dev/null 2>&1; then
  echo "  Suche Updates ..."
  git pull --ff-only -q || true
fi
.venv/bin/python -m pip install -r requirements.txt -q --disable-pip-version-check

exec .venv/bin/python main.py
