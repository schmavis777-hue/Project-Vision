#!/usr/bin/env bash
# Vision – Installation für macOS und Linux
set -e
cd "$(dirname "$0")/.."
echo -e "\n  \033[96mVISION – Installation\033[0m\n"
PY=$(command -v python3.12 || command -v python3.11 || command -v python3.13 || command -v python3)
"$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e ".[all]" || .venv/bin/pip install -q -e ".[desktop,docs]"
echo -e "  \033[92m✓ installiert\033[0m"
.venv/bin/python -m vision setup
echo -e "\n  Start:  .venv/bin/vision desktop   (Widget)   oder   .venv/bin/vision   (HUD im Browser)\n"
