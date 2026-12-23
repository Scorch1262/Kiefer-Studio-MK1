"""Selbsttest für die fertige exe: rechnet das Beispiel komplett durch und öffnet das Fenster."""
import os
import sys
import tempfile
import time
import traceback


def pruefen(schreibe):
    import numpy as np

    from . import APP_NAME, __version__
    from .anatomie import Anatomie, datenordner
    from .fall import Fall
    from .netz import lade_stl, schreibe_stl

    fehler = []

    def soll(name, ok, wert=""):
        schreibe(f"[{'OK' if ok else 'FEHLER'}] {name} {wert}")
        if not ok:
            fehler.append(name)

    schreibe(f"{APP_NAME} v{__version__} · Python {sys.version.split()[0]} · {sys.platform}")
    t = time.time()
    f = Fall(Anatomie.laden())
    texte = [os.path.join(datenordner(), d) for d in ("LICENSE", "LIZENZEN.md", os.path.join("lizenzen", "LGPL-3.0.txt"))]
    soll("Lizenztexte liegen bei", all(os.path.isfile(p) for p in texte))
    soll("Schädelmodell geladen", len(f.basis.teile) > 60, f"{len(f.basis.teile)} Teile")
    o = os.path.join(datenordner(), "beispiele")
    n = {k: lade_stl(os.path.join(o, d))[0] for k, d in
         (("ok", "Beispiel_Oberkiefer.stl"), ("uk", "Beispiel_Unterkiefer.stl"),
          ("schiene", "Beispiel_Knirschschiene_Oberkiefer.stl"))}
    f.setze_scan("ok", n["ok"])
    f.setze_scan("uk", n["uk"])
    f.scans_platzieren()
    soll("Oberkiefer platziert", f.guete["ok"] < 1.5, f"{f.guete['ok']:.2f} mm")
    soll("Unterkiefer platziert", f.guete["uk"] < 1.5, f"{f.guete['uk']:.2f} mm")
    f.setze_schiene(n["schiene"], "ok")
    f.schiene_platzieren()
    soll("Schiene sitzt", f.guete["schiene"][0] > 0.4 and f.guete["schiene"][1] < 0.5,
         f"{f.guete['schiene'][0] * 100:.0f} % der Kronen, Spalt {f.guete['schiene'][1]:.2f} mm")
    v = f.simulieren(250.0)
    soll("Beißkraft ohne Schiene", abs(v.ohne.bisskraft - 250) < 5, f"{v.ohne.bisskraft:.1f} N")
    soll("Beißkraft mit Schiene", abs(v.mit.bisskraft - 250) < 5, f"{v.mit.bisskraft:.1f} N")
    soll("Bisshebung", 2.5 < v.hebung_front < 6, f"{v.hebung_front:.2f} mm")
    soll("Kräftegleichgewicht", max(v.ohne.rest, v.mit.rest) < 0.5, f"{max(v.ohne.rest, v.mit.rest):.3f} N")
    from . import nacken
    from .rumpf import Rumpf
    kette = nacken.Halskette(Rumpf.laden(), f.anat.skala)
    b = {z: nacken.befund(kette, f.k, e, f.kontaktbereich(e)) for z, e in v.nacken.items()}
    soll("Kiefer und Nacken: gleichmäßiger Biss lässt die Wirbel stehen", not b["ohne"].einseitig and b["ohne"].groesste()[1] < 0.1,
         f"Unterschied {b['ohne'].unterschied * 100:+.1f} %, Versatz {b['ohne'].groesste()[1]:.2f} mm")
    soll("Knirschbewegungen", len(v.knirschen) == 6 and all(np.isfinite(L).all() for _, L in v.knirschen.values()))

    f.setze_scan("ok", lade_stl(os.path.join(o, "Beispiel_Oberkiefer_zu_hoher_Zahn.stl"))[0])
    f.scans_platzieren()
    f.schiene_platzieren()
    v = f.simulieren(250.0, mit_knirschen=False)
    (mu, ge), (mu2, ge2) = v.ueberlastung("ohne"), v.ueberlastung("mit")
    soll("Überlastung: Gelenk gegenüber dem hohen Zahn", ge[0] > 0.25 and ge[1] < 0.1,
         f"rechts {ge[0] * 100:+.0f} %, links {ge[1] * 100:+.0f} %")
    soll("Überlastung: Masseter auf der Seite des hohen Zahns", mu[1] > 0.2 and mu[0] < 0.1,
         f"rechts {mu[0] * 100:+.0f} %, links {mu[1] * 100:+.0f} %")
    soll("Schiene gleicht den hohen Zahn aus", max(ge2.max(), mu2[:12].max()) < 0.2)

    b = nacken.befund(kette, f.k, v.nacken["ohne"], f.kontaktbereich(v.nacken["ohne"]))
    soll("Kiefer und Nacken: hoher Zahn links zieht den Hals nach links", b.einseitig and b.weg[1, 0] < -0.05
         and b.groesste()[1] < 1, f"{nacken.NAMEN[b.groesste()[0]]} {b.groesste()[1]:.2f} mm, {b.groesste()[2]:.2f} Grad")

    S = f.schliff_vorbereiten()
    k, z = S.k, f.schienenrahmen()[2]
    soll("Schleifen: Zahnseite erkannt", 0.15 < k.innen.mean() < 0.55 and (k.N[k.innen] @ z).mean() < -0.2,
         f"{k.innen.mean() * 100:.0f} %")
    S.neu()
    a = f.gegenabstand(k.V, k.N, v, f.karten())
    i = int(np.nanargmin(a))
    V, N = k.V.astype(float), k.N.astype(float)
    S.beginne("schleifen", 3.0, 0.3, 1.0)
    S.bewege(k.V[i], k.N[i], V, N)
    S.beende()
    w = S.kennzahlen()
    soll("Schleifen: Abtrag wie eingestellt", abs(w["max"] - 0.3) < 0.01 and w["volumen"] > 1,
         f"{w['max']:.2f} mm, {w['volumen']:.1f} mm³ an {f.ort_name(k.V[i], k.N[i])}")
    u = f.simulieren(250.0, mit_knirschen=False)
    soll("Schleifen: Version verändert den Biss", v.hebung_front - u.hebung_front > 0.005,
         f"{v.hebung_front:.2f} → {u.hebung_front:.2f} mm")
    with tempfile.TemporaryDirectory() as ordner:
        n = f.schiene_form()
        schreibe_stl(os.path.join(ordner, "v.stl"), n.V, n.F)
        m, _ = lade_stl(os.path.join(ordner, "v.stl"))
        S.sichern(os.path.join(ordner, "v.npz"))
        d = S.aktiv.d.copy()
        soll("Schleifen: STL-Export und Sichern", len(m.F) == len(n.F) and S.laden(os.path.join(ordner, "v.npz")) == 1
             and np.array_equal(S.versionen[0].d, d), f"{len(m.F)} Dreiecke")

    g = Fall(f.basis)
    for k, n in (("ok", "Beispiel_Gips_Oberkiefer.stl"), ("uk", "Beispiel_Gips_Unterkiefer.stl")):
        g.setze_scan(k, lade_stl(os.path.join(o, n))[0])
    g.scans_platzieren()
    q = g.biss_guete
    soll("Gipsmodelle: Biss gefunden", q is not None and 2.5 < q.overjet < 5 and abs(q.mitte) < 1 and
         min(q.rechts, q.links) > 8, f"Schneidezähne {q.overjet:.1f} mm waagerecht, Mitte {q.mitte:+.1f} mm")
    h = [np.ptp(g.zahnbogen(k).bewegt(g.matrix(k)).V @ g.basis.Rb[2]) for k in ("ok", "uk")]
    soll("Gipsmodelle: Sockel ausgeblendet", h[0] < 20 and h[1] < 16, f"Höhe {h[0]:.0f} und {h[1]:.0f} mm")

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QPointF, Qt, QTimer
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from .fenster import Hauptfenster
    from .thema import QSS
    QCoreApplication.setOrganizationName("Kiefer-Studio-Test")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    w = Hauptfenster(mit_3d=False)
    w.schliff_ordner = None
    w.show()

    def warten(ms):
        s = QEventLoop()
        QTimer.singleShot(ms, s.quit)
        s.exec()
    warten(200)
    ende = time.time() + 120
    while (w._beschaeftigt or w.v is None) and time.time() < ende:
        warten(50)
    w.beispiel()
    warten(200)
    while w._beschaeftigt and time.time() < ende:
        warten(50)
    soll("Fenster rechnet das Beispiel", w.v is not None and w.v.mit is not None, w.status.text())
    z = w.werte_tabelle() if w.v is not None else []
    soll("Wertetabelle", len(z) > 60, f"{len(z)} Zeilen")
    for p, d in (("einsetzen", 17), ("knirschen", 6.4), ("vorschub", 4.4), ("oeffnen", 4.6), ("pressen", 3.2),
                 ("ueberlastung", 6.4), ("nacken", 19)):
        w.prog_knopf[p].setChecked(True)
        w._last_ansicht()
        for i in range(12):
            w.zeit = d * i / 12
            w._zeichnen(True)
        if p == "ueberlastung":
            zwei = len(w.ansicht.bilder) == 2 and "Kiefergelenk" in str(w.lt.zeilen)
    soll("Alle Animationen", zwei and w.ansicht.weit and "Halsmuskeln" in w.t_nacken.text())
    w.zeit = 15.0
    w._zeichnen(True)
    M = w.ansicht.bilder[0].wirbel
    soll("Animation Kiefer → Nacken", M.shape == (9, 4, 4) and np.array_equal(M[8], np.eye(4)) and "4  Hals" in
         w.ansicht.bilder[0].zustand.text, w.ansicht.bilder[0].zustand.text)
    w.prog_knopf["pressen"].setChecked(True)
    w._last_ansicht()
    soll("Danach wieder das Kopfmodell", not w.ansicht.weit)
    from PySide6.QtGui import QColor, QImage

    from . import video
    with tempfile.TemporaryDirectory() as ordner:
        for endung in video.ENDUNGEN:
            ziel = os.path.join(ordner, "Probe" + endung)
            s = video.Schreiber(ziel, 640, 360, 30)
            for i in range(15):
                im = QImage(640, 360, QImage.Format_RGB32)
                im.fill(QColor(255, 184, 17 * i))
                s.bild(video.als_feld(im))
            s.fertig()
            with s.av.open(ziel) as d:
                n = sum(1 for _ in d.decode(video=0))
            soll(f"Video als {endung[1:].upper()}", n == 15, f"{n} Bilder, {os.path.getsize(ziel) / 1000:.0f} kB")
    # Ziehen nach rechts muss das Modell nach rechts drehen
    a = w.ansicht
    a.bilder = []
    a.blick("vorn", True)

    def bild_x():
        VP, _ = a.kam.matrix(1.0)
        x = VP @ np.append(w.fall.k.inzisal, 1.0)
        return x[0] / x[3]
    x0, p = bild_x(), QPointF(100, 100)
    a.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    p = QPointF(140, 100)
    a.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, p, p, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    soll("Drehrichtung der Maus", bild_x() > x0 + 0.02)
    w.zeige_bereich(1)
    warten(100)
    while w._beschaeftigt and time.time() < ende:
        warten(50)
    b = w.werk
    b.neu(False)
    b._kontakte_kuerzen()
    b.stellen()
    warten(900)
    while w._beschaeftigt and time.time() < ende:
        warten(50)
    e = w.fall.schliff.aktiv
    soll("Schleifbereich", e is not None and 0.05 < e.abtrag.max() < 0.25 and b.t_mess.rowCount() > 0 and e.ergebnis is not None,
         f"{b.t_mess.rowCount()} Messpunkte, {w.status.text()}")
    b.rueckgaengig()
    soll("Schleifbereich: Rückgängig", e.abtrag.max() == 0)
    b.probieren.emit()
    soll("Version im Modell", w.seiten.currentIndex() == 0 and w.c_version.currentText() == e.name)
    from .export import ExportDialog
    with tempfile.TemporaryDirectory() as ordner:
        d = ExportDialog("Schiene", [("Original", None), (e.name, e)], (e.name, e), ordner, w)
        d.e_ordner.setText(f'"{os.path.join(ordner, "von Hand", "Test.stl")}"')
        d._aufteilen()
        ziel = d.ziele()[0][0]
        soll("Speicherort von Hand", b.speichere(d.ziele()) and os.path.getsize(ziel) > 1e6
             and ziel.endswith(os.path.join("von Hand", "Test.stl")), os.path.basename(ziel))
        d.deleteLater()
    kopf = len(a.objekte)
    w.zeige_modell(True, True)
    w.prog_knopf["oeffnen"].setChecked(True)
    w.zeit = 1.9
    w._zeichnen(True)
    sp = a.bilder[0].spannung
    soll("Erweitertes Modell", len(a.objekte) == kopf and a.sicht["rumpf"] == 1 and len(sp) == 54 and sp[22:32].max() > 0.2,
         f"{len(a.objekte)} Teile, Zungenbeinmuskeln beim Öffnen bis {sp[22:32].max() * 100:.0f} %")
    w.zeige_modell(False, True)
    soll("Zurück zum Kopf", a.sicht["rumpf"] == a.sicht["nacken"] == a.sicht["hals"] == 0 and a.kam.abstand < 700)
    w.r_muskel.setValue(0)
    soll("Muskeln unsichtbar", a.sicht["muskel"] == 0 and w.r_sicht["muskel"].value() == 0)
    w.close()
    schreibe(f"Dauer {time.time() - t:.1f} s · {len(fehler)} Fehler")
    return fehler


def laufen(protokoll=None):
    zeilen = []

    def schreibe(x):
        zeilen.append(x)
        try:
            print(x, flush=True)
        except Exception:                                                # noqa: BLE001
            pass                    # exe ohne Konsole
    try:
        fehler = pruefen(schreibe)
    except Exception:                                                    # noqa: BLE001
        schreibe(traceback.format_exc())
        fehler = ["Abbruch"]
    if protokoll:
        with open(protokoll, "w", encoding="utf-8") as f:
            f.write("\n".join(zeilen) + "\n")
    return 1 if fehler else 0
