#!/bin/bash
# Baut die Mac-App auf dem eigenen Mac mit Apple-Chip (alternativ zu GitHub Actions). Braucht Python 3.12 und macOS 14.
set -e
cd "$(dirname "$0")"
if [ "$(uname -m)" != "arm64" ]; then
  echo "Dieses Skript braucht einen Mac mit Apple-Chip (M1 oder neuer)."
  exit 1
fi
PY="$(command -v python3.12 || command -v python3)"
"$PY" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pyinstaller==6.22.3
.venv/bin/python -m PyInstaller --noconfirm --clean Kiefer-Studio-MK1.spec
echo
echo "Fertig: dist/Kiefer-Studio-MK1.app"
