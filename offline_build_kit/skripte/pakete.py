"""Gemeinsame Angaben des Offline-Build-Kits: Paketliste, Ordner, kleine Helfer (nur Standardbibliothek)."""
import os
import sys

KIT_VERSION = "1.0.2"
PROGRAMM = "Kiefer-Studio-MK1"
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY_VERSIONEN = ("3.11", "3.12", "3.13")

# Fuer alle Python-Versionen gleich. pefile und pywin32-ctypes braucht PyInstaller nur unter Windows,
# pip auf dem Mac wuerde sie deshalb nicht von selbst laden - daher ausdruecklich aufgefuehrt.
GEMEINSAM = ["PySide6-Essentials==6.12.1", "shiboken6==6.12.1", "av==18.1.1", "pyinstaller==6.22.3",
             "pyinstaller-hooks-contrib==2026.11", "altgraph==0.17.5", "packaging==26.4",
             "setuptools==84.2.1", "pefile==2024.8.26", "pywin32-ctypes==0.2.3"]
# Diese Pakete gibt es je Python-Version einzeln (muss zu requirements.txt im Projekt passen).
JE_VERSION = {
    "3.11": ["numpy==2.4.6", "scipy==1.17.1"],
    "3.12": ["numpy==2.5.3", "scipy==1.18.1"],
    "3.13": ["numpy==2.5.3", "scipy==1.18.1"],
}


def liste(version):
    return GEMEINSAM + JE_VERSION[version]


def paketordner():
    return os.path.join(KIT, "pakete_windows")


def arbeitsordner():
    """Ordner fuer Venv und Build. Bei sehr langen Pfaden weicht das Kit aus (Windows-Grenze 260 Zeichen)."""
    o = os.path.join(KIT, "arbeit")
    if os.name == "nt" and len(o) > 90:
        o = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "KieferStudioKit")
    return o


def venv_python():
    v = os.path.join(arbeitsordner(), "venv")
    return os.path.join(v, "Scripts", "python.exe") if os.name == "nt" else os.path.join(v, "bin", "python")


def sage(text=""):
    """Ausgabe, die auch in alten Windows-Konsolen nicht an Umlauten scheitert."""
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"), flush=True)


def ueberschrift(text):
    sage()
    sage("=" * 70)
    sage(" " + text)
    sage("=" * 70)


def abbruch(*zeilen):
    sage()
    sage("FEHLER: " + zeilen[0])
    for z in zeilen[1:]:
        sage("  " + z)
    sys.exit(1)
