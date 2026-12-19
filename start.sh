#!/usr/bin/env sh
# Thymos: one command on Linux / macOS. Makes .venv once, installs requirements when they change, starts Studio
# (Studio starts the core). Ctrl+C stops both.
set -e
cd "$(dirname "$0")"

PY=""
for c in python3.14 python3.13 python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Нужен Python 3.12 или новее."
  echo "  Ubuntu/Debian: sudo apt install python3 python3-venv"
  echo "  Fedora:        sudo dnf install python3"
  echo "  Arch:          sudo pacman -S python"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Создаю окружение .venv ($PY)…"
  "$PY" -m venv .venv || { echo "Не получилось создать .venv. На Ubuntu/Debian: sudo apt install python3-venv"; rm -rf .venv; exit 1; }
fi
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  echo "Ставлю пакеты (numpy, fastembed), один раз…"
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt
  touch .venv/.installed
fi
[ -f core/config.json ] || cp core/config.example.json core/config.json

ARGS=""
if [ -z "$DISPLAY" ] && [ -z "$WAYLAND_DISPLAY" ] && [ "$(uname)" != "Darwin" ]; then ARGS="--no-browser"; fi
echo "Открой http://127.0.0.1:7860"
exec .venv/bin/python studio/ui.py $ARGS
