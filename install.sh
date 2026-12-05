#!/bin/bash
# J.A.R.V.I.S. Installation (macOS / Linux)
set -e
cd "$(dirname "$0")"
echo
echo "  === J.A.R.V.I.S. Installation ==="
echo

PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "  Python 3.11+ fehlt. Installiere es von python.org oder mit: brew install python"
  open "https://www.python.org/downloads/" 2>/dev/null || true
  exit 1
fi

[ -x .venv/bin/python ] || { echo "  Erstelle virtuelle Umgebung ..."; "$PY" -m venv .venv; }

echo "  Installiere Pakete ..."
.venv/bin/python -m pip install --upgrade pip -q --disable-pip-version-check
.venv/bin/python -m pip install -r requirements.txt -q --disable-pip-version-check

echo "  Lade Browser für die Steuerung ..."
.venv/bin/python -m playwright install chromium

if [ ! -f .env ]; then
  cp .env.example .env
  echo
  echo "  Trag jetzt deinen Claude API-Key in .env ein und speichere."
  open -e .env 2>/dev/null || ${EDITOR:-nano} .env
fi

chmod +x start.command install.sh 2>/dev/null || true
echo
echo "  Fertig! Starte Jarvis mit Doppelklick auf start.command"
echo
