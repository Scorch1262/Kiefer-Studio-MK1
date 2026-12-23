"""Erzeugt die Bilder für das README aus den Beispieldaten (docs/). Nötig: Pillow und ein Bildschirm (oder xvfb)."""
import os
import sys
import time

import numpy as np
from PIL import Image
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtWidgets import QApplication

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
from kieferstudio.ansicht3d import oberflaechenformat     # noqa: E402
from kieferstudio.bewegung import kamerafahrt             # noqa: E402
from kieferstudio.fenster import Hauptfenster             # noqa: E402
from kieferstudio.thema import QSS                         # noqa: E402

QSurfaceFormat.setDefaultFormat(oberflaechenformat())
QCoreApplication.setOrganizationName("Kiefer-Studio-Bilder")
app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(QSS)
AUS = os.path.join(HIER, "docs")


def warte(ms):
    s = QEventLoop()
    QTimer.singleShot(ms, s.quit)
    s.exec()


def fertig():
    warte(200)
    while w._beschaeftigt:
        warte(50)
    warte(200)


def bei(t):
    w.laeuft = False
    w.zeit = t
    w._zeichnen(True)


def fenster(name):
    w.ansicht.update()
    warte(300)
    app.primaryScreen().grabWindow(w.winId()).save(os.path.join(AUS, name + ".png"))


def bild(name=None):
    w.ansicht.update()
    warte(60)
    p = os.path.join(AUS, name + ".png") if name else "/tmp/_bild.png"
    w.ansicht.grabFramebuffer().save(p)
    return Image.open(p).convert("RGB")


os.makedirs(AUS, exist_ok=True)
w = Hauptfenster()
w.schliff_ordner = None                     # keine Versionen auf diesem Rechner ablegen
w.resize(1560, 1000)
w.show()
fertig()
w.beispiel()
fertig()
w.b_play.setText("Pause")
bei(13.2)
fenster("uebersicht")
w.prog_knopf["pressen"].click()
w.var_knopf["geteilt"].click()
w.ansicht.blick("zaehne", True)
bei(1.3)
bild("vergleich")
w.ansicht.blick("kauflaeche", True)
w.h_werte.setChecked(False)
bei(1.3)
bild("kaufflaeche")
w.h_werte.setChecked(True)
w.var_knopf["mit"].click()
w.ansicht.blick("rechts", True)
w.r_sicht["schaedel"].setValue(25)
w.r_sicht["mandibula"].setValue(45)
w.c_farbe.setCurrentIndex(2)
bei(1.3)
bild("muskeln")
# kurze Animation „Schiene einsetzen“
w.c_farbe.setCurrentIndex(0)
w.r_sicht["schaedel"].setValue(100)
w.r_sicht["mandibula"].setValue(100)
w.prog_knopf["einsetzen"].click()
w.ansicht.blick("schraeg", True)
w.ansicht.kam.abstand = 560
w.resize(1290, 860)
warte(300)
w.beispiel(True)
fertig()
w.resize(1560, 1000)
w.var_knopf["ohne"].click()
bei(2.9)
fenster("ueberlastung")
# Kiefer → Nacken: Fenster im Vergleich und die vier Stufen als Bildreihe
w.prog_knopf["nacken"].click()
w.var_knopf["geteilt"].click()
bei(15.5)
warte(600)
fenster("nacken")
w.var_knopf["ohne"].click()
stufen = []
for t in (2.9, 6.6, 10.4, 15.5):
    b, leg, _n = w.szene("nacken", "ohne", t)
    w.ansicht.standbild(1000, 1000, 1.45, b, leg, 1, kamerafahrt(t, w.fahrt_seite("ohne"))).save("/tmp/_bild.png")
    stufen.append(Image.open("/tmp/_bild.png").convert("RGB").resize((560, 560), Image.LANCZOS))
r = Image.new("RGB", (560 * 4 + 30, 560), (24, 29, 36))
for i, im in enumerate(stufen):
    r.paste(im, (i * 570, 0))
r.save(os.path.join(AUS, "nacken_stufen.png"))
# Erweitertes Modell: Übersicht und Muskeln beim Öffnen
w.prog_knopf["oeffnen"].click()
w.zeige_modell(True, True)
w.var_knopf["mit"].click()
w.ansicht.blick("schraeg", True)
bei(1.2)
fenster("erweitert")
w.ansicht.kam.setzen([0, 4, -70, 660, 62, 0])
bei(1.7)
bild("kiefermuskeln")
w.zeige_modell(False, True)
w.prog_knopf["pressen"].click()
# Bereich „Schiene schleifen“: zwei Versionen zur Schiene mit Frühkontakt
w.zeige_bereich(1)
fertig()
b, S = w.werk, w.fall.schliff
A = w.fall.schienenrahmen()
B = S.k.V @ A.T
flach = np.nonzero(~S.k.innen & (S.k.N @ A[2] > 0.85))[0]
mx, y0 = 0.5 * (B[:, 0].min() + B[:, 0].max()), B[:, 1].min()


def strich(werkzeug, orte, radius, tiefe):
    a = b.ansicht
    S.beginne(werkzeug, radius, tiefe, 1.0, True, A[2])
    for x, y in orte:
        j = flach[np.argmin((B[flach, 0] - x) ** 2 + (B[flach, 1] - y) ** 2)]
        i = S.bewege(a.E[j], a.EN[j], a.E, a.EN)
        if len(i):
            S.k.normalen_an(a.E, a.EN, i)
    S.beende()
    a.version_neu()
    b._form_geaendert()


b.neu(False)
for _ in range(3):                          # Frühkontakt schrittweise wegnehmen, wie mit Kontaktfolie
    fertig()
    b._kontakte_kuerzen()
    w._nach_strich()
fertig()
S.aktiv.name = "Links entlastet"
b.neu(True)
strich("plan", [(mx + 24, y0 + y) for y in np.linspace(6, 24, 30)], 3.6, 0.55)
strich("glaetten", [(mx + 24, y0 + y) for y in np.linspace(6, 24, 30)], 4.5, 0.3)
S.aktiv.name = "Beide Seiten plan"
b.aktualisieren()
fertig()
w._alle_versionen()
fertig()
b.stellen()
b.c_modus.setCurrentIndex(2)
b.ansicht.blick("kauflaeche", True)
warte(500)
fenster("schleifen")
b.c_modus.setCurrentIndex(0)
w._probieren()
fertig()
w.prog_knopf["pressen"].click()
w.var_knopf["mit"].click()
w.ansicht.blick("unten", True)
w.r_sicht["schiene"].setValue(100)
w.h_kontakt.setChecked(False)
w.r_sicht["mandibula"].setValue(0)
bei(1.3)
fenster("versionen")
for k, x in (("schiene", 72), ("mandibula", 100)):
    w.r_sicht[k].setValue(x)
w.h_kontakt.setChecked(True)
w.beispiel(False)
fertig()
w.prog_knopf["einsetzen"].click()
w.ansicht.blick("schraeg", True)
w.ansicht.kam.abstand = 560
w.resize(1290, 860)
warte(300)
fps, bilder = 8, []
t0 = time.time()
for i in range(int(17 * fps)):
    bei(i / fps)
    im = bild()
    bilder.append(im.resize((560, round(im.height * 560 / im.width)), Image.LANCZOS))
probe = [bilder[int(x * fps)] for x in (1.5, 5.4, 10.5, 13.5)]
bogen = Image.new("RGB", (560, probe[0].height * 4))
for i, b in enumerate(probe):
    bogen.paste(b, (0, i * b.height))
pal = bogen.quantize(255, method=Image.Quantize.MAXCOVERAGE)
gif = [b.quantize(palette=pal, dither=Image.Dither.NONE) for b in bilder]
gif[0].save(os.path.join(AUS, "animation.gif"), save_all=True, append_images=gif[1:], duration=1000 // fps, loop=0)
print("GIF", round(os.path.getsize(os.path.join(AUS, "animation.gif")) / 1e6, 1), "MB", round(time.time() - t0), "s")
# Gipsmodelle: Dateien mit Sockel und das Ergebnis im Schädel
w.beispiel_gips()
fertig()
w.prog_knopf["pressen"].click()
w.var_knopf["ohne"].click()
w.h_werte.setChecked(False)
w.h_kontakt.setChecked(False)
w.resize(1307, 900)
w.ansicht.blick("zaehne", True)
w.ansicht.kam.abstand = 300
paar = []
for sockel, muskel in ((True, 0), (False, 0), (False, 35)):
    w.h_sockel.setChecked(not sockel)
    w.r_muskel.setValue(muskel)
    bei(1.3)
    w.ansicht.legende = None
    paar.append(bild())
b, h = paar[0].size
r = Image.new("RGB", (b * 3 + 20, h - 70), (24, 29, 36))
for i, im in enumerate(paar):
    r.paste(im.crop((0, 0, b, h - 70)), (i * (b + 10), 0))
r.resize((1500, round(r.height * 1500 / r.width)), Image.LANCZOS).save(os.path.join(AUS, "gips.png"))
print("Mindestbreite", w.minimumSizeHint())
w.close()
