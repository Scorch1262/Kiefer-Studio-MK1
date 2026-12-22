"""Schritt 1 (Mac oder Linux, mit Internet): laedt alle Windows-Pakete und packt sie in eine ZIP-Datei."""
import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

from pakete import GEMEINSAM, JE_VERSION, KIT, KIT_VERSION, PY_VERSIONEN, abbruch, liste, paketordner, sage, ueberschrift


def pip(*args, leise=True):
    return subprocess.run([sys.executable, "-m", "pip", *args, "--disable-pip-version-check"],
                          stdout=subprocess.PIPE if leise else None, stderr=subprocess.STDOUT if leise else None,
                          universal_newlines=True)


def ziel(version, plattform):
    t = version.replace(".", "")
    a = []
    for p in plattform:
        a += ["--platform", p]
    return a + ["--python-version", version, "--implementation", "cp", "--abi", "cp" + t, "--abi", "abi3",
                "--abi", "none", "--only-binary=:all:"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("versionen", nargs="*", help="Python-Versionen des Windows-PCs, z. B. 3.11")
    ap.add_argument("--plattform", action="append", help=argparse.SUPPRESS)      # nur zum Testen des Kits
    a = ap.parse_args()
    versionen = a.versionen or list(PY_VERSIONEN)
    plattform = a.plattform or ["win_amd64"]
    for v in versionen:
        if v not in JE_VERSION:
            abbruch("Python %s wird nicht unterstuetzt." % v, "Moeglich sind: " + ", ".join(PY_VERSIONEN))
    ueberschrift("Offline-Build-Kit %s - Schritt 1: Pakete fuer Python %s laden" % (KIT_VERSION, ", ".join(versionen)))
    if pip("--version").returncode:
        abbruch("pip fehlt in diesem Python.", "Bitte Python von python.org installieren und erneut starten.")

    ordner = paketordner()
    raeder = os.path.join(ordner, "wheels")
    if os.path.isdir(raeder):
        shutil.rmtree(raeder)                       # alte Staende nie mit neuen mischen
    os.makedirs(raeder)
    auftraege = [(p, versionen[0]) for p in GEMEINSAM] + [(p, v) for v in versionen for p in JE_VERSION[v]]
    for i, (paket, v) in enumerate(auftraege, 1):
        sage("[%2d/%d] %s%s" % (i, len(auftraege), paket, "" if paket in GEMEINSAM else "  (Python %s)" % v))
        r = pip("download", paket, "--no-deps", "-d", raeder, *ziel(v, plattform))
        if r.returncode:
            sage(r.stdout or "")
            abbruch("%s konnte nicht geladen werden." % paket, "Internetverbindung pruefen und Schritt 1 erneut starten.")

    sage()
    sage("Pruefe die geladenen Dateien ...")
    for f in glob.glob(os.path.join(raeder, "*")):
        try:
            with zipfile.ZipFile(f) as z:
                defekt = z.testzip()
        except zipfile.BadZipFile:
            defekt = "ZIP"
        if defekt:
            abbruch("%s ist beschaedigt." % os.path.basename(f), "Bitte Schritt 1 erneut starten.")
    for v in versionen:
        with tempfile.TemporaryDirectory() as t:
            r = pip("install", "--dry-run", "--no-index", "--find-links", raeder, "--target", t, *ziel(v, plattform),
                    *liste(v))
        if r.returncode:
            sage(r.stdout or "")
            abbruch("Fuer Python %s fehlen Pakete." % v)
        sage("  Python %s: vollstaendig" % v)

    # Python-Installer (vom Shell-Skript geladen) mit pruefen lassen
    zeilen = []
    for wurzel, _o, dateien in os.walk(ordner):
        for d in dateien:
            if d.startswith(".") or d == "PRUEFSUMMEN.txt":
                continue
            p = os.path.join(wurzel, d)
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            rel = os.path.relpath(p, ordner).replace(os.sep, "/")
            zeilen.append("%s  %d  %s" % (h.hexdigest(), os.path.getsize(p), rel))
    with open(os.path.join(ordner, "PRUEFSUMMEN.txt"), "w", newline="\n") as f:
        f.write("\n".join(sorted(zeilen, key=lambda z: z.split("  ")[2])) + "\n")

    paket = os.path.join(KIT, "pakete_windows.zip")
    if os.path.exists(paket):
        os.remove(paket)
    with zipfile.ZipFile(paket, "w", zipfile.ZIP_STORED, allowZip64=True) as z:     # Wheels sind schon gepackt
        for zeile in zeilen + ["  0  PRUEFSUMMEN.txt"]:
            rel = zeile.split("  ")[2] if zeile[0] != " " else "PRUEFSUMMEN.txt"
            z.write(os.path.join(ordner, rel.replace("/", os.sep)), rel)
    ueberschrift("Fertig: %d Dateien geladen" % len(zeilen))
    sage("  pakete_windows.zip   %.1f MB   (%d Bytes)" % (os.path.getsize(paket) / 1e6, os.path.getsize(paket)))
    sage()
    sage("Jetzt den ganzen Projektordner (mit offline_build_kit) auf den Windows-PC kopieren.")
    sage("Der Ordner pakete_windows muss nicht mit, die ZIP-Datei reicht.")
    sage("Dort 2_win10_pakete_installieren.bat und danach 3_win10_exe_bauen.bat starten.")


if __name__ == "__main__":
    main()
