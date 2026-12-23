"""Schritt 3 (Windows-PC, ohne Internet): exe bauen, pruefen und als ZIP ablegen."""
import glob
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

from pakete import KIT, KIT_VERSION, PROGRAMM, abbruch, arbeitsordner, sage, ueberschrift, venv_python

SPEC = PROGRAMM + ".spec"
NICHT = {".git", "build", "dist", "paket", "offline_build_kit", "__pycache__", ".venv"}


def projekt_holen(ziel):
    """Projekt aus dem umgebenden Ordner oder aus der neuesten Projekt-ZIP nach arbeit/projekt kopieren."""
    if os.path.isdir(ziel):
        shutil.rmtree(ziel)
    eltern = os.path.dirname(KIT)
    if os.path.isfile(os.path.join(eltern, SPEC)):
        sage("Projekt: " + eltern)
        shutil.copytree(eltern, ziel, ignore=lambda o, n: [x for x in n if x in NICHT])
        return ziel
    zips = [z for o in (KIT, eltern) for z in glob.glob(os.path.join(o, "[Kk]iefer-[Ss]tudio*.zip"))
            if not z.lower().endswith("-windows.zip")]
    if not zips:
        abbruch("Das Projekt wurde nicht gefunden.", "Entweder den ganzen Projektordner mit dem Kit darin kopieren",
                "oder die Projekt-ZIP (%s-v...zip) neben das Kit legen." % PROGRAMM)
    quelle = max(zips, key=os.path.getmtime)
    sage("Projekt: " + quelle)
    with zipfile.ZipFile(quelle) as z:
        z.extractall(ziel)
    for wurzel, ordner, dateien in os.walk(ziel):
        if SPEC in dateien:
            return wurzel
    abbruch("In der ZIP-Datei fehlt %s - ist es die Projekt-ZIP?" % SPEC)


def ablauf(text, befehl, ordner, protokoll, zeitlimit=1800, umgebung=None):
    sage()
    sage(text + " ...")
    t = time.time()
    with open(protokoll, "ab") as f:
        f.write(("\n===== %s =====\n" % text).encode())
        f.flush()
        try:
            r = subprocess.run(befehl, cwd=ordner, stdout=f, stderr=subprocess.STDOUT, timeout=zeitlimit,
                               env=umgebung).returncode
        except subprocess.TimeoutExpired:
            r = "Zeitlimit"
    sage("  %s (%.0f s)" % ("in Ordnung" if r == 0 else "FEHLGESCHLAGEN: %s" % r, time.time() - t))
    return r


def ende(datei, n=25):
    try:
        with open(datei, encoding="utf-8", errors="replace") as f:
            for z in f.read().splitlines()[-n:]:
                sage("  | " + z)
    except OSError:
        pass


def main():
    ueberschrift("Offline-Build-Kit %s - Schritt 3: exe bauen" % KIT_VERSION)
    py = venv_python()
    if not os.path.isfile(py):
        abbruch("Die Umgebung fehlt.", "Bitte zuerst 2_win10_pakete_installieren.bat ausfuehren.")
    arbeit = arbeitsordner()
    protokoll = os.path.join(arbeit, "build.log")
    if os.path.exists(protokoll):
        os.remove(protokoll)
    projekt = projekt_holen(os.path.join(arbeit, "projekt"))
    with open(os.path.join(projekt, "kieferstudio", "__init__.py"), encoding="utf-8") as f:
        version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)
    sage("Version: " + version)

    umg = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    test = os.path.join(arbeit, "selbsttest.log")
    if ablauf("Teste das Programm vor dem Bauen", [py, PROGRAMM + ".py", "--selbsttest", test], projekt, protokoll, 900, umg):
        ende(test)
        ende(protokoll)
        abbruch("Der Selbsttest ist fehlgeschlagen.", "Protokoll: " + protokoll)
    if ablauf("Baue die exe (dauert einige Minuten)", [py, "-m", "PyInstaller", "--noconfirm", "--clean", SPEC], projekt,
              protokoll):
        ende(protokoll)
        abbruch("PyInstaller ist fehlgeschlagen.", "Protokoll: " + protokoll)
    exe = os.path.join(projekt, "dist", PROGRAMM + (".exe" if os.name == "nt" else ""))
    if not os.path.isfile(exe):
        abbruch("Die exe fehlt nach dem Bauen.", "Oft hat ein Virenscanner sie geloescht. Den Ordner",
                arbeit, "als Ausnahme eintragen und Schritt 3 erneut starten.")
    if os.path.exists(test):
        os.remove(test)
    if ablauf("Teste die fertige exe", [exe, "--selbsttest", test], arbeit, protokoll, 900, umg):
        ende(test)
        abbruch("Die exe startet nicht richtig.", "Protokoll: " + protokoll)
    ende(test, 3)

    aus = os.path.join(KIT, "ausgabe")
    os.makedirs(aus, exist_ok=True)
    shutil.copy2(exe, aus)
    name = "%s-v%s-Windows" % (PROGRAMM, version)
    ziel = os.path.join(aus, name + ".zip")
    if os.path.exists(ziel):
        os.remove(ziel)
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, name + "/" + os.path.basename(exe))
        for d in ("README.md", "LIZENZEN.md"):
            z.write(os.path.join(projekt, d), name + "/" + d)
        z.write(os.path.join(projekt, "LICENSE"), name + "/LICENSE.txt")
        for o in ("beispiele", "docs", "lizenzen"):
            for d in sorted(os.listdir(os.path.join(projekt, o))):
                z.write(os.path.join(projekt, o, d), "%s/%s/%s" % (name, o, d))
    ueberschrift("Fertig")
    sage("  exe: " + os.path.join(aus, os.path.basename(exe)) + "  (%.0f MB)" % (os.path.getsize(exe) / 1e6))
    sage("  ZIP: " + ziel)


if __name__ == "__main__":
    sys.exit(main())
