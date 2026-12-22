"""Schritt 2 (Windows-PC, ohne Internet): Pakete pruefen und in eine eigene Umgebung installieren."""
import hashlib
import os
import shutil
import subprocess
import sys
import venv
import zipfile

from pakete import (GEMEINSAM, JE_VERSION, KIT, KIT_VERSION, PY_VERSIONEN, abbruch, arbeitsordner, liste, paketordner,
                    sage, ueberschrift, venv_python)


def entpacken():
    """pakete_windows.zip suchen (im Kit, daneben oder im Projektordner) und bei Bedarf entpacken."""
    ordner = paketordner()
    orte = [KIT, os.path.dirname(KIT), os.path.dirname(os.path.dirname(KIT))]
    paket = next((p for p in (os.path.join(o, "pakete_windows.zip") for o in orte) if os.path.isfile(p)), None)
    marke = os.path.join(ordner, ".entpackt")
    if paket is None:
        if os.path.isdir(os.path.join(ordner, "wheels")):
            return ordner
        abbruch("Die Pakete fehlen.", "Auf dem Mac 1_mac_pakete_herunterladen.sh ausfuehren und die Datei",
                "pakete_windows.zip in diesen Ordner kopieren:", KIT)
    kennung = "%d" % os.path.getsize(paket)
    if os.path.isfile(marke) and open(marke).read() == kennung:
        return ordner
    sage("Entpacke %s ..." % paket)
    if os.path.isdir(ordner):
        shutil.rmtree(ordner)
    try:
        with zipfile.ZipFile(paket) as z:
            z.extractall(ordner)
    except (zipfile.BadZipFile, EOFError, OSError) as e:
        abbruch("pakete_windows.zip ist unvollstaendig oder beschaedigt (%s)." % e,
                "Groesse hier: %d Bytes - mit der Angabe am Ende von Schritt 1 vergleichen" % os.path.getsize(paket),
                "und die Datei noch einmal kopieren.")
    with open(marke, "w") as f:
        f.write(kennung)
    return ordner


def pruefen(ordner):
    summen = os.path.join(ordner, "PRUEFSUMMEN.txt")
    if not os.path.isfile(summen):
        abbruch("PRUEFSUMMEN.txt fehlt in " + ordner, "Bitte pakete_windows.zip erneut kopieren.")
    sage("Pruefe die Pakete ...")
    schlecht = 0
    zeilen = [z.rstrip("\n").split("  ", 2) for z in open(summen, encoding="utf-8") if z.strip()]
    for soll, gross, rel in zeilen:
        p = os.path.join(ordner, *rel.split("/"))
        if not os.path.isfile(p):
            sage("  FEHLT:          " + rel)
        elif os.path.getsize(p) != int(gross):
            sage("  UNVOLLSTAENDIG: %s (%d statt %s Bytes)" % (rel, os.path.getsize(p), gross))
        else:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            if h.hexdigest() == soll:
                continue
            sage("  BESCHAEDIGT:    " + rel)
        schlecht += 1
    if schlecht:
        abbruch("%d Datei(en) sind nicht in Ordnung." % schlecht, "Bitte pakete_windows.zip noch einmal kopieren",
                "und den Ordner pakete_windows vorher loeschen.")
    sage("  %d Dateien in Ordnung." % len(zeilen))


def main():
    v = "%d.%d" % sys.version_info[:2]
    ueberschrift("Offline-Build-Kit %s - Schritt 2: Pakete installieren" % KIT_VERSION)
    sage("Python %s  (%s)" % (sys.version.split()[0], sys.executable))
    if v not in PY_VERSIONEN or sys.maxsize < 2 ** 32:
        abbruch("Gebraucht wird Python %s, 64 Bit." % " oder ".join(PY_VERSIONEN))
    ordner = entpacken()
    pruefen(ordner)
    raeder = os.path.join(ordner, "wheels")
    name = JE_VERSION[v][0].replace("==", "-")
    if not any(d.startswith(name + "-cp" + v.replace(".", "")) for d in os.listdir(raeder)):
        abbruch("Die Pakete wurden nicht fuer Python %s geladen." % v,
                "Auf dem Mac erneut ausfuehren:  ./1_mac_pakete_herunterladen.sh %s" % v)

    arbeit = arbeitsordner()
    if arbeit != os.path.join(KIT, "arbeit"):
        sage("Der Pfad zum Kit ist sehr lang. Gebaut wird deshalb in " + arbeit)
    ziel = os.path.join(arbeit, "venv")
    sage("Lege die Umgebung an ...")
    if os.path.isdir(ziel):
        shutil.rmtree(ziel)
    os.makedirs(arbeit, exist_ok=True)
    venv.EnvBuilder(with_pip=True).create(ziel)
    sage("Installiere ohne Internet (dauert ein bis zwei Minuten) ...")
    r = subprocess.call([venv_python(), "-m", "pip", "install", "--no-index", "--find-links", raeder,
                         "--disable-pip-version-check", "--no-warn-script-location", *liste(v)])
    if r:
        abbruch("Die Installation ist fehlgeschlagen.", "Bitte die Meldungen oben mitschicken, dazu: Python " + v)
    r = subprocess.call([venv_python(), "-c",
                         "import PySide6.QtWidgets, PySide6.QtOpenGL, numpy, scipy.spatial, scipy.optimize, PyInstaller; "
                         "print('PySide6', PySide6.__version__, '- numpy', numpy.__version__, '- scipy', "
                         "scipy.__version__, '- PyInstaller', PyInstaller.__version__)"])
    if r:
        abbruch("Die Pakete sind installiert, lassen sich aber nicht starten.",
                "Unter Windows fehlt dann meist das 'Microsoft Visual C++ Redistributable 2015-2022 (x64)'.")
    ueberschrift("Fertig. Jetzt 3_win10_exe_bauen.bat starten.")


if __name__ == "__main__":
    assert len(GEMEINSAM) > 5
    main()
