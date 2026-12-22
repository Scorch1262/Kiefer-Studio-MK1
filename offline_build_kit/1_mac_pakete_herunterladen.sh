#!/bin/bash
# Schritt 1 - auf dem Mac (mit Internet): laedt alle Windows-Pakete und packt sie in pakete_windows.zip
# Aufruf:  ./1_mac_pakete_herunterladen.sh          (fuer Python 3.11, 3.12 und 3.13)
#          ./1_mac_pakete_herunterladen.sh 3.11     (nur fuer Python 3.11, kleinere Datei)
if [ -z "$BASH_VERSION" ]; then exec /bin/bash "$0" "$@"; fi
cd "$(dirname "$0")" || exit 1

PY=""
for p in python3 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 \
     && "$p" -m pip --version >/dev/null 2>&1; then
    PY="$p"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "FEHLER: Kein Python 3 mit pip gefunden. Bitte von https://www.python.org installieren."
  exit 1
fi
echo "Benutze: $("$PY" --version 2>&1)  ($(command -v "$PY"))"

# Python-Installer fuer den Windows-PC mitgeben (nur noetig, wenn dort noch kein Python installiert ist)
INSTALLER="pakete_windows/python/python-3.11.9-amd64.exe"
if [ ! -s "$INSTALLER" ]; then
  mkdir -p pakete_windows/python
  echo "Lade den Python-3.11-Installer fuer Windows ..."
  if ! curl -fL --connect-timeout 20 --progress-bar -o "$INSTALLER" \
       "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"; then
    rm -f "$INSTALLER"
    echo "Hinweis: Installer nicht geladen. Nicht schlimm, wenn auf dem Windows-PC schon Python 3.11, 3.12 oder 3.13 ist."
  fi
fi

exec "$PY" skripte/herunterladen.py "$@"
