"""Hauptfenster von Kiefer-Studio-MK1."""
from __future__ import annotations

import os
import sys
import traceback

import numpy as np
from PySide6.QtCore import QElapsedTimer, QEvent, QProcess, QSettings, QSize, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from . import APP_NAME, __version__
from . import thema as T
from .anatomie import MUSKELN, Anatomie, datenordner, muskel_index
from .ansicht3d import BLICKE, Ansicht3D, Bild, Objekt, hohlschattierung
from .bausteine import (DateiKachel, GelenkDiagramm, Karte, Kennzahl, KontaktBild, LastTabelle, MuskelBalken,
                        WirbelBild, last_farbe, zahl)
from .bewegung import DAUER, LANG, PROGRAMME, Bewegung, kamerafahrt
from .fall import NAME, Fall, Meldung, PlatzierungsFehler
from .mechanik import Lage
from .nacken import KRAFT_KNIRSCHEN, MITSPANNEN, NAMEN, Halskette, befund, seiten, vergroesserung
from .netz import NetzFehler, lade_stl
from .platzierung import art_aus_name
from .rumpf import HALSMUSKELN, ZUNGENBEIN, Rumpf, ZungenbeinKraft
from .schleifen import SPUR, Schliff
from .video import VideoDialog
from .werkbank import Werkbank, wirkungstabelle

HINWEIS = ("Mechanisches Rechenmodell zur Veranschaulichung – kein Medizinprodukt, ersetzt keine zahnärztliche "
           "Untersuchung. Schädel, Gelenke und Muskeln sind ein Durchschnittsmodell, nur die Scans sind individuell.")
MUNDBODEN = {"digast_v", "digast_h", "mylohyoid", "geniohyoid"}
ZAHNFLEISCH = (0.76, 0.46, 0.44)
SLOT = {"ok": "Oberkiefer", "uk": "Unterkiefer", "schiene": "Knirschschiene"}


# --------------------------------------------------------------------------- Farbskalen
def verlauf(x, stufen):
    x = np.clip(np.asarray(x, float), 0, 1)
    s = np.array([a for a, _ in stufen])
    c = np.array([b for _, b in stufen])
    return np.stack([np.interp(x, s, c[:, k]) for k in range(3)], -1)


SPANNUNG = [(0.0, (0.40, 0.20, 0.20)), (0.30, (0.66, 0.20, 0.18)), (0.60, (0.92, 0.33, 0.18)),
            (0.85, (1.0, 0.70, 0.28)), (1.0, (1.0, 0.92, 0.62))]
UNTERSCHIED = [(0.0, (0.13, 0.86, 0.78)), (0.5, (0.45, 0.33, 0.33)), (1.0, (1.0, 0.42, 0.16))]
SPANN_MAX, DEHN_MAX = 0.80, 0.15
# Ansicht „Überlastung“: Knochen durchscheinend, damit Gelenke und innere Muskeln sichtbar sind
SICHT_LAST = {"schaedel": 0.20, "mandibula": 0.36, "zahnfleisch": 0.45, "muskel": 1.0, "schiene": 0.72,
              "mundboden": 0.0, "zaehne": 1.0, "rumpf": 0.0, "hals": 0.0, "nacken": 0.0}
FLEISCH, SEHNE = (0.62, 0.37, 0.34), (0.84, 0.79, 0.72)
# Ansicht „Kiefer → Nacken“: welche Seite zieht stärker?
SEITENZUG = [(0.0, (0.16, 0.74, 0.68)), (0.5, (0.60, 0.22, 0.20)), (0.75, (0.95, 0.42, 0.16)), (1.0, (1.0, 0.68, 0.24))]
KNOCHEN, AUSGEWICHEN = (0.86, 0.80, 0.69), (1.0, 0.62, 0.20)
N_KAU, N_ZB, N_HALS = 2 * len(MUSKELN), 2 * len(ZUNGENBEIN), 2 * len(HALSMUSKELN)    # Reihenfolge der Muskelnummern
RUMPF_LEISTE = [      # Schalter im erweiterten Modell: (Schlüssel, Beschriftung, Zeichengruppen, Hinweis)
    ("skelett", "Skelett", ("rumpf",), "Halswirbelsäule, obere Brustwirbel, Rippen, Brustbein, Schlüsselbeine, Schulterblätter"),
    ("mund", "Mundboden", ("mundboden",), "Digastricus, Mylohyoideus, Geniohyoideus"),
    ("hals", "Zungenbein", ("hals",), "Stylohyoideus, Sternohyoideus, Omohyoideus, Sternothyroideus, Thyrohyoideus – sie "
                                      "halten das Zungenbein, an dem die Mundöffner ziehen"),
    ("nacken", "Hals und Nacken", ("nacken",), "Sternocleidomastoideus, Trapezius, Levator scapulae, Splenius, Semispinalis und "
                                               "die kurzen Nackenmuskeln – sie spannen beim Zubeißen mit"),
]
KURZ = {"Pterygoideus medialis": "Pterygoideus med.", "Masseter, oberflächlich": "Masseter, oberfl."}


def _hex(fw):
    return "#" + "".join(f"{int(round(255 * min(max(c, 0), 1))):02X}" for c in fw)


def _hoehe_fest(*texte):
    """Höhe umbrechender Texte in der rechten Spalte sofort festlegen – in frisch eingeblendeten Karten kommt sie sonst zu spät."""
    for w in texte:
        w.setFixedHeight(w.heightForWidth(290) if w.wordWrap() else w.sizeHint().height())
    for _ in range(4):                                                   # Karte → Spalte → Rollbereich, jeweils ein Durchgang
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)


# --------------------------------------------------------------------------- Hintergrundarbeit
class Arbeiter(QThread):
    fertig = Signal(object)
    fehler = Signal(str)
    fortschritt = Signal(float, str)

    def __init__(self, funktion, eltern=None):
        super().__init__(eltern)
        self.funktion = funktion

    def run(self):
        try:
            self.fertig.emit(self.funktion(lambda x, t="": self.fortschritt.emit(float(x), t)))
        except (NetzFehler, PlatzierungsFehler) as e:
            self.fehler.emit(str(e))
        except MemoryError:
            self.fehler.emit("Der Arbeitsspeicher reicht für diese Datei nicht aus.")
        except Exception as e:                                           # noqa: BLE001
            traceback.print_exc()
            self.fehler.emit(f"Unerwarteter Fehler: {type(e).__name__}: {e}")


def objekte_bauen(fall: Fall):
    """Zeichenobjekte aus dem aktuellen Fall (läuft im Hintergrund)."""
    aus = []
    an = fall.anat
    da = {k: fall.scan[k] is not None for k in ("ok", "uk")}
    farben = {"schaedel": (0.86, 0.80, 0.69), "mandibula": (0.80, 0.76, 0.69), "zahn_ok": (0.93, 0.91, 0.86),
              "zahn_uk": (0.93, 0.91, 0.86), "gum_ok": ZAHNFLEISCH, "gum_uk": ZAHNFLEISCH,
              "zungenbein": (0.80, 0.75, 0.66), "muskel": (0.60, 0.22, 0.20)}
    for t in an.teile:
        # Zähne und Zahnfleisch kommen vom Scan, sobald einer geladen ist
        if t.gruppe.startswith(("zahn_", "gum_")) and da[t.gruppe[-2:]]:
            continue
        gruppe = {"schaedel": "schaedel", "mandibula": "mandibula", "zahn_ok": "zaehne", "zahn_uk": "zaehne",
                  "gum_ok": "zahnfleisch", "gum_uk": "zahnfleisch", "zungenbein": "mundboden",
                  "muskel": "muskel"}[t.gruppe]
        art = "uk" if t.gruppe in ("mandibula", "zahn_uk", "gum_uk") else "muskel" if t.gruppe == "muskel" else "fest"
        muskel = None
        if t.gruppe == "muskel":
            name, seite = t.name[2:-2], t.name[-1]
            if name in MUNDBODEN:
                gruppe = "mundboden"
            teile = [m[0] for m in MUSKELN if m[4] == name]
            if name == "digast_h":                                       # beide Bäuche ziehen gleich stark
                teile = ["digast_v"]
            if teile:
                i = [muskel_index(s, seite) for s in teile]
                muskel = tuple(i if len(i) == 3 else [i[0]] * 3)
        zahn = t.gruppe.startswith("zahn")
        aus.append(Objekt(t.name, gruppe, art, t.V, t.F, t.N, t.ao, t.w, t.p, farben[t.gruppe],
                          0.35 if zahn else 0.08 if t.gruppe != "muskel" else 0.12,
                          {"zahn_ok": 1, "zahn_uk": 2}.get(t.gruppe, 0), muskel, titel=t.titel, info=t.info))
    if fall.rumpf is not None:
        aus += rumpf_objekte(fall)
    aus += scan_objekte(fall)
    return aus


def rumpf_objekte(fall):
    """Zeichenobjekte des erweiterten Modells: Wirbelsäule, Brustkorb, Zungenbein-, Hals- und Nackenmuskeln."""
    aus = []
    for t in fall.rumpf.angepasst(fall.anat):
        name = "rumpf_" + t.name
        if t.p is None:
            aus.append(Objekt(name, "rumpf", "fest", t.V, t.F, t.N, t.ao, glanz=0.08 if t.gruppe == "knochen" else 0.2,
                              farbe=KNOCHEN if t.gruppe == "knochen" else (0.66, 0.74, 0.76), titel=t.titel, h=t.h))
            continue
        i = N_KAU + 2 * (ZUNGENBEIN + HALSMUSKELN).index(t.name[:-2]) + "RL".index(t.name[-1])
        aus.append(Objekt(name, t.gruppe, "muskel", t.V, t.F, t.N, t.ao, None, t.p, FLEISCH, 0.12, 0, (i, None, None),
                          farbe2=SEHNE, sehne=0.0, titel=t.titel, info=t.info, h=t.h))
    return aus


def scan_objekte(fall, neu=True):
    """Scans und Schiene als Zeichenobjekte. neu=False: nur verschoben, Färbung wiederverwenden."""
    aus = []
    merk = fall.__dict__.setdefault("_anzeige", {})
    for k in ("ok", "uk"):
        n = fall.scan[k]
        if n is None:
            continue
        echt = len(n.V)
        if fall.sockel_weg:
            n, echt = fall.anzeigenetz(k)
        m = n.bewegt(fall.matrix(k))
        if neu or merk.get(k, (None,))[0] is not n:
            z = fall.zahnfleisch(k, m.V, m.F, m.N)
            z[echt:] = 1.0
            merk[k] = (n, hohlschattierung(m.V, m.F, m.N), np.stack([1 - z, z, 0 * z], 1))
        _, ao, p = merk[k]
        aus.append(Objekt("scan_" + k, "zaehne", "fest" if k == "ok" else "uk", m.V,
                          m.F, m.N, ao, p=p, farbe=(0.93, 0.90, 0.84),
                          farbe2=ZAHNFLEISCH, glanz=0.32, kontakt=1 if k == "ok" else 2,
                          titel="Scan " + ("Oberkiefer" if k == "ok" else "Unterkiefer")))
    if fall.schiene is not None:
        aus.append(schienen_objekt(fall, fall.schiene_form(), fall.version))
    return aus


def schienen_objekt(fall, n, version):
    """Die Schiene in der Form n; abgeschliffene Stellen sind bernsteinfarben."""
    merk = fall.__dict__.setdefault("_anzeige", {})
    m = n.bewegt(fall.matrix("schiene"))
    if merk.get("schiene", (None,))[0] is not n:
        x = np.zeros(len(n.V)) if version is None else np.clip((version.abtrag - SPUR) / 0.04, 0, 1)
        merk["schiene"] = (n, hohlschattierung(m.V, m.F, m.N) * 0.4 + 0.6, np.stack([1 - x, x, 0 * x], 1))
    _, ao, p = merk["schiene"]
    return Objekt("schiene", "schiene", "schiene", m.V, m.F, m.N, ao, p=p, farbe=(0.36, 0.80, 0.92),
                  farbe2=(1.0, 0.66, 0.26), glanz=0.75, kontakt=1 if fall.schiene_kiefer == "ok" else 2, innen=0.8,
                  titel="Knirschschiene" + ("" if version is None else f" · {version.name}"))


def wirkung(v, k):
    """Kennwerte einer Simulation für den Vergleich der Versionen."""
    schl = k.schliesser
    a, b = v.ohne.muskelkraft[schl].sum(), v.mit.muskelkraft[schl].sum()
    c, d = sum(v.ohne.gelenkdruck), sum(v.mit.gelenkdruck)
    return dict(vorn=v.hebung_front, muskel=(b / a - 1) * 100, gelenk=(d / c - 1) * 100, rechts=v.rechts)


# --------------------------------------------------------------------------- Fenster
class Hauptfenster(QMainWindow):
    _form_gezeigt = _form_karten = None                  # Form der Schiene im 3D-Modell / in den Höhenkarten
    _sperren = False
    _sonder = None                                       # „ueberlastung“ oder „nacken“: eigene Karte und Kamera
    _kam_vorher = None
    _war_kopf = False                                    # „Nacken“ hat das erweiterte Modell nur für sich eingeschaltet

    def __init__(self, mit_3d=True):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} · v{__version__}")
        ico = os.path.join(datenordner(), "assets", "icon.png")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))
        self.fall = Fall(Anatomie.laden())
        self.v = None
        self.bew = None
        self.karten = None
        self.arbeiter = None
        self._wartet = None
        self._beschaeftigt = False
        self.zeit = 0.0
        self.laeuft = True
        self._uhr = QElapsedTimer()
        self._uhr.start()
        self._bild_nr = 0
        self._schliff_fuer = None                        # Schiene, die zuletzt zum Schleifen vorbereitet wurde
        o = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
        self.schliff_ordner = os.path.join(o, "schliffe") if o else None       # None: Versionen nicht aufheben
        self._bauen(mit_3d)
        self.takt = QTimer(self)
        self.takt.setInterval(25)
        self.takt.timeout.connect(self._takt)
        self.sim_verz = QTimer(self)
        self.sim_verz.setSingleShot(True)
        self.sim_verz.setInterval(350)
        self.sim_verz.timeout.connect(lambda: self._simulieren(False))
        self.fein_verz = QTimer(self)
        self.fein_verz.setSingleShot(True)
        self.fein_verz.setInterval(350)
        self.fein_verz.timeout.connect(lambda: self._simulieren(True))
        self.schliff_verz = QTimer(self)
        self.schliff_verz.setSingleShot(True)
        self.schliff_verz.setInterval(700)
        self.schliff_verz.timeout.connect(self._nach_strich)
        self._kacheln()
        self._schalter()
        g = QSettings().value("fenster/geometrie")
        if g:
            self.restoreGeometry(g)
        else:
            fl = QApplication.primaryScreen().availableGeometry().size()
            self.resize(QSize(1560, 960).boundedTo(fl * 0.96))
        QTimer.singleShot(50, self._start)

    def _start(self):
        self._objekte_setzen(objekte_bauen(self.fall))
        self.takt.start()
        self._simulieren(True)
        if self.ansicht.isVisible():
            # Kommt gar kein OpenGL-Kontext zustande, meldet sich die Ansicht nicht von selbst
            QTimer.singleShot(4000, lambda: self.ansicht.bereit or self._grafik_fehler(
                "Die 3D-Darstellung konnte nicht gestartet werden. Bitte den Grafiktreiber aktualisieren."))

    # ------------------------------------------------------------------ Aufbau
    def _bauen(self, mit_3d):
        w = QWidget()
        w.setObjectName("wurzel")
        self.setCentralWidget(w)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._kopf())
        self.seiten = QStackedWidget()
        v.addWidget(self.seiten, 1)
        seite = QWidget()
        self.seiten.addWidget(seite)
        mitte = QHBoxLayout(seite)
        mitte.setContentsMargins(10, 10, 10, 10)
        mitte.setSpacing(10)
        mitte.addWidget(self._links())
        mitte.addLayout(self._zentrum(mit_3d), 1)
        mitte.addWidget(self._rechts())
        self.werk = w = Werkbank(self)
        self.seiten.addWidget(w)
        w.form_neu.connect(self._form_neu)
        w.version_neu.connect(self._version_neu)
        w.liste_neu.connect(self._liste_neu)
        w.probieren.connect(self._probieren)
        w.rechne_alle.connect(self._alle_versionen)
        w.melde.connect(lambda t, f: self._melde(t, f or None))
        w.ansicht.dateien.connect(self._dateien_abgelegt)
        w.ansicht.fehler.connect(self._grafik_fehler, Qt.QueuedConnection)
        if not mit_3d:
            w.ansicht.hide()
        v.addWidget(self._fuss())
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self._abspielen)
        QShortcut(QKeySequence(Qt.Key_M), self, activated=self._muskeln_umschalten)
        QShortcut(QKeySequence(Qt.Key_E), self, activated=self._modell_umschalten)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.bild_speichern)

    def _kopf(self):
        k = QFrame()
        k.setObjectName("kopf")
        h = QHBoxLayout(k)
        h.setContentsMargins(16, 9, 12, 9)
        a = QLabel("KIEFER-STUDIO")
        a.setObjectName("marke")
        h.addWidget(a)
        b = QLabel(f"MK1 · v{__version__}")
        b.setObjectName("version")
        h.addWidget(b, 0, Qt.AlignBottom)
        h.addSpacing(14)
        self.bereich = QButtonGroup(self)
        self.bereich.setExclusive(True)
        self.bereich_knopf = []
        for i, (n, tipp) in enumerate((("Simulation", "Scans, Schiene, Biss, Muskeln und Gelenke im Schädelmodell"),
                                       ("Schiene schleifen", "Schiene virtuell abschleifen, Versionen vergleichen, messen "
                                                             "und als STL speichern"))):
            b = QPushButton(n)
            b.setObjectName("bereich")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip(tipp)
            self.bereich.addButton(b, i)
            self.bereich_knopf.append(b)
            h.addWidget(b)
        self.bereich.idClicked.connect(self.zeige_bereich)
        h.addStretch(1)
        self.b_bild = QPushButton("Bild speichern")
        self.b_bild.setToolTip(f"Aktuelle 3D-Ansicht als PNG speichern ({T.STRG}S)")
        self.b_bild.clicked.connect(self.bild_speichern)
        self.b_video = QPushButton("Video …")
        self.b_video.setToolTip("Die Animation als Video speichern (MP4 oder MOV)")
        self.b_video.clicked.connect(self.video_speichern)
        self.b_csv = QPushButton("Werte speichern")
        self.b_csv.setToolTip("Alle berechneten Werte als CSV-Tabelle für Excel speichern")
        self.b_csv.clicked.connect(self.werte_speichern)
        self.b_info = QPushButton("Info")
        self.b_info.clicked.connect(self._info)
        for x in (self.b_bild, self.b_video, self.b_csv, self.b_info):
            h.addWidget(x)
        return k

    def _fuss(self):
        k = QFrame()
        k.setObjectName("fuss")
        h = QHBoxLayout(k)
        h.setContentsMargins(16, 6, 16, 6)
        h.setSpacing(12)
        self.status = QLabel("Bereit")
        h.addWidget(self.status)
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.balken.setFixedWidth(170)
        self.balken.setRange(0, 1000)
        self.balken.hide()
        h.addWidget(self.balken)
        h.addStretch(1)
        d = QLabel(HINWEIS)
        d.setObjectName("klein")
        d.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        d.setWordWrap(True)
        d.setMinimumWidth(320)
        d.setMaximumWidth(1000)
        d.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        h.addWidget(d, 4)
        return k

    def _spalte(self, breite, karten):
        s = QScrollArea()
        s.setWidgetResizable(True)
        s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        s.setFixedWidth(breite)
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 4, 0)
        l.setSpacing(10)
        for k in karten:
            l.addWidget(k)
        l.addStretch(1)
        s.setWidget(w)
        return s

    @staticmethod
    def _regler(titel, von, bis, wert, fmt, tipp=""):
        """Beschrifteter Schieberegler. Gibt (Layout, Slider) zurück."""
        v = QVBoxLayout()
        v.setSpacing(3)
        h = QHBoxLayout()
        a = QLabel(titel)
        z = QLabel(fmt(wert))
        z.setObjectName("wert")
        h.addWidget(a)
        h.addStretch(1)
        h.addWidget(z)
        s = QSlider(Qt.Horizontal)
        s.setRange(von, bis)
        s.setValue(wert)
        s.setAccessibleName(titel)
        s.valueChanged.connect(lambda x: z.setText(fmt(x)))
        a.setToolTip(tipp)
        s.setToolTip(tipp)
        v.addLayout(h)
        v.addWidget(s)
        return v, s

    def _links(self):
        # ---- Dateien
        k = Karte("Dateien")
        self.kachel = {}
        for s, akz in (("ok", T.TEAL), ("uk", T.TEAL), ("schiene", T.AMBER)):
            d = DateiKachel(SLOT[s], akz)
            d.klick.connect(lambda s=s: self._datei_waehlen(s))
            d.gewaehlt.connect(lambda p, s=s: self.lade({s: p}))
            d.entfernen.connect(lambda s=s: self._entfernen(s))
            self.kachel[s] = d
            k.inhalt.addWidget(d)
        h = QHBoxLayout()
        h.setSpacing(6)
        l = QLabel("Schiene sitzt auf")
        l.setObjectName("gedaempft")
        h.addWidget(l)
        h.addStretch(1)
        self.sitz = QButtonGroup(self)
        self.sitz.setExclusive(True)
        for i, (n, s) in enumerate((("Oben", "ok"), ("Unten", "uk"))):
            b = QPushButton(n)
            b.setObjectName("mini")
            b.setCheckable(True)
            b.setProperty("k", s)
            b.setToolTip(f"Schiene auf den {NAME[s]} setzen")
            b.setChecked(i == 0)
            self.sitz.addButton(b)
            h.addWidget(b)
        self.sitz.buttonClicked.connect(self._sitz_gewechselt)
        k.inhalt.addLayout(h)
        h = QHBoxLayout()
        h.setSpacing(6)
        l = QLabel("Form")
        l.setObjectName("gedaempft")
        h.addWidget(l)
        self.c_version = QComboBox()
        self.c_version.setAccessibleName("Version der Schiene")
        self.c_version.setToolTip("Welche Form der Schiene im Schädelmodell sitzt: das Original oder eine geschliffene Version")
        self.c_version.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.c_version.setMinimumContentsLength(9)
        self.c_version.addItem("Original")
        self.c_version.currentIndexChanged.connect(self._version_gewaehlt)
        h.addWidget(self.c_version, 1)
        self.b_schleifen = QPushButton("Schleifen …")
        self.b_schleifen.setObjectName("mini")
        self.b_schleifen.setToolTip("Zum Bereich „Schiene schleifen“")
        self.b_schleifen.clicked.connect(lambda: self.zeige_bereich(1))
        h.addWidget(self.b_schleifen)
        k.inhalt.addLayout(h)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.b_bsp = QPushButton("Beispiel")
        self.b_bsp.setToolTip("Künstliche Beispiel-Scans mit Knirschschiene laden (keine Patientendaten)")
        m = QMenu(self.b_bsp)
        m.addAction("Gleichmäßiger Biss", lambda: self.beispiel(False))
        m.addAction("Zu hoher Zahn oben links (Überlastung)", lambda: self.beispiel(True))
        m.addAction("Zwei Gipsmodelle mit Sockel, einzeln gescannt", self.beispiel_gips)
        self.b_bsp.setMenu(m)
        self.b_tausch = QPushButton("Ober/Unter tauschen")
        self.b_tausch.clicked.connect(self._tauschen)
        h.addWidget(self.b_bsp, 1)
        h.addWidget(self.b_tausch, 1)
        k.inhalt.addLayout(h)
        dateien = k
        # ---- Platzierung
        k = Karte("Platzierung")
        self.l_platz = QLabel("Noch keine Scans geladen. Angezeigt wird der Modellschädel mit eigenen Zähnen.")
        self.l_platz.setObjectName("gedaempft")
        self.l_platz.setWordWrap(True)
        self.l_platz.setTextFormat(Qt.RichText)
        k.inhalt.addWidget(self.l_platz)
        self.b_neu = QPushButton("Neu automatisch platzieren")
        self.b_neu.clicked.connect(self._neu_platzieren)
        k.inhalt.addWidget(self.b_neu)
        self.c_biss = QComboBox()
        for n, x in (("Biss: automatisch erkennen", "auto"), ("Biss: aus den Scan-Dateien", "datei"),
                     ("Biss: aus den Zahnflächen berechnen", "berechnet")):
            self.c_biss.addItem(n, x)
        self.c_biss.setToolTip("Automatisch: Liegen beide Dateien schon im Schlussbiss, wird er übernommen – sonst "
                               "berechnet.\nAus den Dateien: Lage der Scans zueinander unverändert lassen.\n"
                               "Berechnen: Zahnreihen auf beste Verzahnung setzen (einzeln gescannte Gipsmodelle).")
        self.c_biss.currentIndexChanged.connect(self._biss_gewaehlt)
        k.inhalt.addWidget(self.c_biss)
        self.b_vorschlag = QPushButton("Nächster Bissvorschlag")
        self.b_vorschlag.setToolTip("Sitzt der Biss nicht wie am Gipsmodell? Zeigt die nächstbeste Verzahnung.")
        self.b_vorschlag.clicked.connect(self._biss_vorschlag)
        k.inhalt.addWidget(self.b_vorschlag)
        platz = k
        # ---- Feinjustierung
        k = Karte("Von Hand nachstellen", True, False)
        self.fein_teil = QComboBox()
        for s in SLOT:
            self.fein_teil.addItem(SLOT[s], s)
        self.fein_teil.currentIndexChanged.connect(self._fein_zeigen)
        k.inhalt.addWidget(self.fein_teil)
        g = QGridLayout()
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(5)
        self.fein = []
        for i, (n, einheit) in enumerate((("Nach rechts", " mm"), ("Nach vorn", " mm"), ("Nach oben", " mm"),
                                          ("Vorn hoch", " °"), ("Rechts hoch", " °"), ("Drehen", " °"))):
            f = QDoubleSpinBox()
            f.setRange(-60 if i < 3 else -180, 60 if i < 3 else 180)
            f.setSingleStep(0.1 if i < 3 else 0.5)
            f.setDecimals(1)
            f.setSuffix(einheit)
            f.setButtonSymbols(QDoubleSpinBox.PlusMinus)
            f.valueChanged.connect(self._fein_geaendert)
            l = QLabel(n)
            l.setObjectName("klein")
            sp, z = i // 3, i % 3
            g.addWidget(l, z * 2, sp)
            g.addWidget(f, z * 2 + 1, sp)
            self.fein.append(f)
        k.inhalt.addLayout(g)
        h = QHBoxLayout()
        h.setSpacing(6)
        b = QPushButton("Zurücksetzen")
        b.setObjectName("mini")
        b.clicked.connect(self._fein_null)
        h.addWidget(b)
        self.b_fein0 = b
        b = QPushButton("Biss einrasten")
        b.setObjectName("mini")
        b.setToolTip("Unterkiefer grob richtig hinschieben, dann hier drücken: Er rastet in die nächste gute "
                     "Verzahnung ein.")
        b.clicked.connect(self._biss_einrasten)
        h.addWidget(b)
        h.addStretch(1)
        self.b_einrasten = b
        k.inhalt.addLayout(h)
        fein = k
        # ---- Simulation
        k = Karte("Simulation")
        l, self.r_kraft = self._regler("Beißkraft", 50, 500, 250, lambda x: f"{x} N",
                                       "Gesamtkraft auf allen Zähnen beim Zubeißen. Normales Kauen liegt meist unter 200 N, "
                                       "kräftiges Pressen darüber.")
        k.inhalt.addLayout(l)
        self.c_vergl = QComboBox()
        self.c_vergl.addItems(["Vergleich bei gleicher Beißkraft", "Vergleich bei gleicher Muskelaktivität"])
        self.c_vergl.setToolTip("Gleiche Beißkraft: Wie stark müssen die Muskeln mit Schiene arbeiten?\n"
                                "Gleiche Muskelaktivität: Welche Beißkraft entsteht mit Schiene?")
        k.inhalt.addWidget(self.c_vergl)
        self.c_mat = QComboBox()
        for n, s in (("Schiene hart (PMMA)", "hart"), ("Schiene mittel (hart-weich)", "mittel"),
                     ("Schiene weich (EVA)", "weich")):
            self.c_mat.addItem(n, s)
        k.inhalt.addWidget(self.c_mat)
        l, self.r_ent = self._regler("Angenommene Entspannung", 0, 60, 0, lambda x: f"{x} %",
                                     "Um wie viel weniger mit Schiene gepresst wird. Das lässt sich aus der Form nicht "
                                     "berechnen – 0 % zeigt nur die reine Mechanik.")
        k.inhalt.addLayout(l)
        self.r_kraft.valueChanged.connect(lambda: self.sim_verz.start())
        self.r_ent.valueChanged.connect(lambda: self.sim_verz.start())
        self.c_vergl.currentIndexChanged.connect(lambda: self.sim_verz.start())
        self.c_mat.currentIndexChanged.connect(lambda: self.sim_verz.start())
        return self._spalte(306, [dateien, platz, fein, k])

    def _zentrum(self, mit_3d):
        v = QVBoxLayout()
        v.setSpacing(8)
        # ---- obere Leiste
        h = QHBoxLayout()
        h.setSpacing(5)
        for s, (n, _) in BLICKE.items():
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _=False, s=s: self.ansicht.blick(s))
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        # ---- Modell, Muskeln: Deckkraft und Farbe
        h = QHBoxLayout()
        h.setSpacing(8)
        g = QHBoxLayout()
        g.setSpacing(5)
        self.modell = QButtonGroup(self)
        self.modell.setExclusive(True)
        self.modell_knopf = []
        for i, (n, tipp) in enumerate((("Kopf", "Nur Schädel, Unterkiefer und Kaumuskeln"),
                                       ("Erweitert", "Zusätzlich Wirbelsäule und Brustkorb bis zur Mitte sowie die Muskeln "
                                                     "an Zungenbein, Hals und Nacken, die von der Kieferstellung abhängen"))):
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setFocusPolicy(Qt.TabFocus)
            b.setToolTip(tipp + "\nTaste E wechselt zwischen beiden Modellen")
            self.modell.addButton(b, i)
            self.modell_knopf.append(b)
            g.addWidget(b)
        self.modell.idClicked.connect(self._modell_gewaehlt)
        h.addLayout(g)
        l = QLabel("Muskeln")
        l.setObjectName("gedaempft")
        self.r_muskel = QSlider(Qt.Horizontal)
        self.r_muskel.setRange(0, 100)
        self.r_muskel.setValue(100)
        self.r_muskel.setPageStep(25)
        self.r_muskel.setMinimumWidth(90)
        self.r_muskel.setAccessibleName("Muskeln: Deckkraft")
        self.l_muskel_wert = QLabel("100 %")
        self.l_muskel_wert.setObjectName("wert")
        self.l_muskel_wert.setFixedWidth(44)
        for w in (l, self.r_muskel, self.l_muskel_wert):
            w.setToolTip("Deckkraft der Muskeln: 100 % = fest, 0 % = unsichtbar (Taste M schaltet sie aus und ein)")
        h.addWidget(l)
        h.addWidget(self.r_muskel, 3)
        h.addWidget(self.l_muskel_wert)
        h.addSpacing(8)
        self.c_farbe = QComboBox()
        for n, s in (("Farbe: Anspannung", "spannung"), ("Farbe: Dehnung", "dehnung"),
                     ("Farbe: Veränderung", "delta")):
            self.c_farbe.addItem(n, s)
        self.c_farbe.setAccessibleName("Muskelfarbe")
        self.c_farbe.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.c_farbe.setMinimumContentsLength(13)
        self.c_farbe.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.c_farbe.setMaximumWidth(210)
        self.c_farbe.setToolTip("Was die Muskelfarbe zeigt:\nAnspannung – momentane Kraft\nDehnung – Länge gegenüber dem "
                                "Schlussbiss\nVeränderung – Unterschied mit Schiene zu ohne Schiene")
        self.c_farbe.currentIndexChanged.connect(self._farbe_gewechselt)
        h.addWidget(self.c_farbe, 2)
        v.addLayout(h)
        # ---- nur im erweiterten Modell: was davon zu sehen ist
        self.leiste_weit = QWidget()
        h = QHBoxLayout(self.leiste_weit)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        self.h_weit = {}
        for s, n, _g, tipp in RUMPF_LEISTE:
            c = QCheckBox(n)
            c.setChecked(True)
            c.setToolTip(tipp)
            c.toggled.connect(self._sicht_modell)
            self.h_weit[s] = c
            h.addWidget(c)
        h.addStretch(1)
        self.leiste_weit.hide()
        v.addWidget(self.leiste_weit)
        # ---- 3D
        self.ansicht = Ansicht3D()
        self.ansicht.Rb = self.fall.basis.Rb
        self.ansicht.dateien.connect(self._dateien_abgelegt)
        self.ansicht.fehler.connect(self._grafik_fehler, Qt.QueuedConnection)
        self.ansicht.beruehrt.connect(self._kamera_beruehrt)
        self.ansicht.hinweis = ""
        v.addWidget(self.ansicht, 1)
        if not mit_3d:
            self.ansicht.hide()
        # ---- Animation
        k = QFrame()
        k.setObjectName("karte")
        a = QVBoxLayout(k)
        a.setContentsMargins(12, 9, 12, 9)
        a.setSpacing(8)
        h = QHBoxLayout()
        h.setSpacing(5)
        self.prog = QButtonGroup(self)
        self.prog.setExclusive(True)
        self.prog_knopf = {}
        for s, n, _d in PROGRAMME:
            b = QPushButton(n.replace("&", "&&"))
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setProperty("k", s)
            b.setFocusPolicy(Qt.TabFocus)
            if s == "nacken":
                b.setToolTip("Vom Biss über Kau- und Halsmuskeln bis zu den Halswirbeln")
            self.prog.addButton(b)
            self.prog_knopf[s] = b
            h.addWidget(b)
        self.prog_knopf["pressen"].setChecked(True)
        self.prog.buttonClicked.connect(self._programm_gewechselt)
        h.addStretch(1)
        a.addLayout(h)
        h = QHBoxLayout()
        h.setSpacing(10)
        self.b_play = QPushButton("Pause")
        self.b_play.setFixedWidth(84)
        self.b_play.setFocusPolicy(Qt.TabFocus)
        self.b_play.setToolTip("Abspielen / Pause (Leertaste)")
        self.b_play.clicked.connect(self._abspielen)
        h.addWidget(self.b_play)
        self.r_zeit = QSlider(Qt.Horizontal)
        self.r_zeit.setRange(0, 1000)
        self.r_zeit.setAccessibleName("Zeitleiste")
        self.r_zeit.sliderPressed.connect(self._zeit_ziehen)
        self.r_zeit.sliderMoved.connect(self._zeit_gezogen)
        h.addWidget(self.r_zeit, 1)
        l = QLabel("Tempo")
        l.setObjectName("gedaempft")
        h.addWidget(l)
        self.r_tempo = QSlider(Qt.Horizontal)
        self.r_tempo.setRange(2, 20)
        self.r_tempo.setValue(10)
        self.r_tempo.setFixedWidth(70)
        self.r_tempo.setAccessibleName("Tempo")
        h.addWidget(self.r_tempo)
        h.addSpacing(6)
        self.var = QButtonGroup(self)
        self.var.setExclusive(True)
        self.var_knopf = {}
        for s, n in (("ohne", "Ohne"), ("mit", "Mit Schiene"), ("geteilt", "Vergleich")):
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setProperty("k", s)
            b.setFocusPolicy(Qt.TabFocus)
            self.var.addButton(b)
            self.var_knopf[s] = b
            h.addWidget(b)
        self.var_knopf["ohne"].setChecked(True)
        self.var.buttonClicked.connect(lambda: self._zeichnen(True))
        a.addLayout(h)
        v.addWidget(k)
        return v

    def _rechts(self):
        k = Karte("Ergebnis")
        g = QGridLayout()
        g.setSpacing(7)
        self.kz = {
            "front": Kennzahl("Bisshebung vorn", "So weit steht der Unterkiefer an den Schneidezähnen tiefer als ohne Schiene"),
            "molar": Kennzahl("Bisshebung hinten", "Absenkung an den ersten großen Backenzähnen"),
            "muskel": Kennzahl("Kaumuskelkraft", "Summe der Kräfte aller Schließmuskeln"),
            "gelenk": Kennzahl("Gelenkdruck", "Druck auf beide Kiefergelenke zusammen"),
        }
        for i, w in enumerate(self.kz.values()):
            g.addWidget(w, i // 2, i % 2)
        k.inhalt.addLayout(g)
        self.l_text = QLabel("")
        self.l_text.setWordWrap(True)
        self.l_text.setObjectName("gedaempft")
        k.inhalt.addWidget(self.l_text)
        erg = k
        # ---- Versionen der Schiene (erst sichtbar, wenn es welche gibt)
        k = Karte("Versionen der Schiene im Vergleich")
        self.t_version = wirkungstabelle()
        self.t_version.setAccessibleName("Vergleich der Versionen")
        self.t_version.cellClicked.connect(lambda z, _s: self.c_version.setCurrentIndex(z))
        k.inhalt.addWidget(self.t_version)
        self.b_alle = QPushButton("Alle Versionen durchrechnen")
        self.b_alle.setObjectName("mini")
        self.b_alle.clicked.connect(self._alle_versionen)
        k.inhalt.addWidget(self.b_alle)
        k.setVisible(False)
        self.karte_version = k
        # ---- Lockeres Zubeißen (nur in der Ansicht „Überlastung“)
        k = Karte("Überlastung bei lockerem Zubeißen")
        self.l_last = QLabel("")
        self.l_last.setWordWrap(True)
        self.l_last.setTextFormat(Qt.RichText)
        k.inhalt.addWidget(self.l_last)
        self.lt = LastTabelle()
        k.inhalt.addWidget(self.lt)
        l, self.r_locker = self._regler("Lockere Beißkraft", 15, 100, 40, lambda x: f"{x} N",
                                        "Gesamtkraft auf allen Zähnen beim leichten Schließen")
        self.r_locker.valueChanged.connect(lambda: self.sim_verz.start())
        k.inhalt.addLayout(l)
        l, self.r_schwelle = self._regler("Hervorheben ab", 5, 60, 20, lambda x: f"+{x} %",
                                          "Ab dieser Mehrbelastung wird ein Muskel oder Gelenk eingefärbt")
        self.r_schwelle.valueChanged.connect(self._last_zeigen)
        k.inhalt.addLayout(l)
        h = QLabel("Verglichen wird mit einem gleichmäßigen, gut verzahnten Biss bei derselben Kraft. Das ist ein "
                   "Rechenwert des Modells, kein Befund.")
        h.setObjectName("klein")
        h.setWordWrap(True)
        k.inhalt.addWidget(h)
        k.setVisible(False)
        self.karten_last = k
        # ---- Vom Biss zu den Halswirbeln (nur in der Ansicht „Kiefer → Nacken“)
        k = Karte("Kiefer → Nacken")
        self.l_nacken = QLabel("")
        self.l_nacken.setWordWrap(True)
        self.l_nacken.setTextFormat(Qt.RichText)
        k.inhalt.addWidget(self.l_nacken)
        self.t_nacken = QLabel("")
        self.t_nacken.setTextFormat(Qt.RichText)
        self.t_nacken.setAccessibleName("Werte vom Biss bis zu den Halswirbeln")
        k.inhalt.addWidget(self.t_nacken)
        self.wb = WirbelBild()
        k.inhalt.addWidget(self.wb)
        l, self.r_knirsch = self._regler("Kraft beim Knirschen", 40, 400, int(KRAFT_KNIRSCHEN), lambda x: f"{x} N",
                                         "Beißkraft auf allen Zähnen, mit der hier gerechnet wird")
        self.r_knirsch.valueChanged.connect(lambda: self.sim_verz.start())
        k.inhalt.addLayout(l)
        l, self.r_mit = self._regler("Mitspannen der Halsmuskeln", 5, 35, int(MITSPANNEN * 100), lambda x: f"{x} %",
                                     "Wie stark die Hals- und Nackenmuskeln im Verhältnis zu den Kaumuskeln mitspannen. "
                                     "Gemessen wurden 2 bis 14 % ihrer Höchstkraft bei 50 bis 300 N Beißkraft – das "
                                     "entspricht hier etwa 25 %.")
        self.r_mit.valueChanged.connect(self._nacken_zeigen)
        k.inhalt.addLayout(l)
        l, self.r_gross = self._regler("Bewegung der Wirbel vergrößern", 1, 60, 40, lambda x: f"{x}-fach",
                                       "Die berechneten Bewegungen sind kleiner als 1 mm und wären sonst nicht zu sehen. "
                                       "Bei großen Ausschlägen vergrößert das Programm von selbst weniger.")
        self.r_gross.valueChanged.connect(self._nacken_zeigen)
        k.inhalt.addLayout(l)
        self.h_fahrt = QCheckBox("Kamera fährt mit")
        self.h_fahrt.setChecked(True)
        self.h_fahrt.setToolTip("Zeigt nacheinander Zähne, Kaumuskeln, Nacken und Wirbel. Sobald du den Blick selbst "
                                "änderst, bleibt die Kamera stehen.")
        self.h_fahrt.toggled.connect(lambda: self._zeichnen(True))
        k.inhalt.addWidget(self.h_fahrt)
        h = QLabel("Gemessen ist, dass Hals- und Nackenmuskeln beim Pressen mitspannen. Dass ein schiefer Biss Halswirbel "
                   "dauerhaft verschiebt oder ausrenkt, ist nicht belegt. Dass die stärker beißende Seite auch am Hals "
                   "stärker zieht, nimmt das Modell an. Schon 0,1 bis 0,2 mm an einem Kontaktpunkt können die Seite umkehren.")
        h.setObjectName("klein")
        h.setWordWrap(True)
        k.inhalt.addWidget(h)
        k.setVisible(False)
        self.karte_nacken = k
        k = Karte("Muskeln")
        self.l_muskel = QLabel("")
        self.l_muskel.setObjectName("klein")
        self.l_muskel.setTextFormat(Qt.RichText)
        self.l_muskel.setWordWrap(True)
        k.inhalt.addWidget(self.l_muskel)
        self.mb = MuskelBalken()
        k.inhalt.addWidget(self.mb)
        mus = k
        k = Karte("Kiefergelenk · Lage der Gelenkköpfe", True, True)
        self.gd = GelenkDiagramm()
        k.inhalt.addWidget(self.gd)
        gel = k
        k = Karte("Kontaktkräfte auf den Zähnen", True, True)
        self.kb = KontaktBild()
        k.inhalt.addWidget(self.kb)
        kon = k
        k = Karte("Anzeige", True, True)
        self.r_sicht = {}
        for s, n, w in (("schaedel", "Schädel", 100), ("mandibula", "Unterkieferknochen", 100),
                        ("muskel", "Muskeln", 100), ("schiene", "Schiene", 72)):
            l, r = self._regler(n, 0, 100, w, lambda x: "aus" if x == 0 else f"{x} %", "Deckkraft")
            r.valueChanged.connect(lambda x, s=s: self._sicht(s, x / 100))
            self.r_sicht[s] = r
            k.inhalt.addLayout(l)
        # Der Muskel-Regler über der 3D-Ansicht und dieser hier gehören zusammen
        r, o = self.r_sicht["muskel"], self.r_muskel
        r.valueChanged.connect(o.setValue)
        o.valueChanged.connect(r.setValue)
        o.valueChanged.connect(lambda x: self.l_muskel_wert.setText("aus" if x == 0 else f"{x} %"))
        o.valueChanged.connect(self._sicht_modell)
        self.h_kontakt = QCheckBox("Kontaktfolie auf den Zähnen (rot = Druck)")
        self.h_kontakt.setChecked(True)
        self.h_kontakt.toggled.connect(self._kontakt_an)
        self.h_boden = QCheckBox("Mundboden- und Öffnermuskeln")
        self.h_boden.toggled.connect(self._sicht_modell)
        self.h_werte = QCheckBox("Messwerte im Bild")
        self.h_werte.setChecked(True)
        self.h_werte.toggled.connect(lambda: self._zeichnen(True))
        self.h_geist = QCheckBox("Lage ohne Schiene als Umriss einblenden")
        self.h_geist.toggled.connect(lambda: self._zeichnen(True))
        self.h_sockel = QCheckBox("Sockel der Gipsmodelle ausblenden")
        self.h_sockel.setChecked(True)
        self.h_sockel.toggled.connect(self._sockel)
        self.h_namen = QCheckBox("Namen unter dem Mauszeiger zeigen")
        self.h_namen.setChecked(True)
        self.h_namen.toggled.connect(lambda an: setattr(self.ansicht, "benennen", an))
        for w in (self.h_kontakt, self.h_boden, self.h_werte, self.h_namen, self.h_geist, self.h_sockel):
            k.inhalt.addWidget(w)
        self.karten_biss = [erg, mus, gel, kon]
        return self._spalte(330, [self.karten_last, self.karte_nacken, erg, self.karte_version, mus, gel, kon, k])

    # ------------------------------------------------------------------ Dateien
    def _ordner(self):
        return QSettings().value("ordner", os.path.expanduser("~"))

    def _datei_waehlen(self, slot):
        if self._beschaeftigt:
            return
        p, _ = QFileDialog.getOpenFileName(self, f"{SLOT[slot]} öffnen", self._ordner(), "STL-Dateien (*.stl *.STL)")
        if p:
            self.lade({slot: p})

    def _dateien_abgelegt(self, pfade):
        ziel, frei = {}, []
        for p in pfade:
            a = art_aus_name(os.path.basename(p))
            if a and a not in ziel:
                ziel[a] = p
            else:
                frei.append(p)
        belegt = {k for k in ("ok", "uk") if self.fall.scan[k] is not None} | set(ziel)
        if self.fall.schiene is not None:
            belegt.add("schiene")
        for p in frei:
            s = next((s for s in ("ok", "uk", "schiene") if s not in belegt), None)
            if s is None:
                self._melde(f"{os.path.basename(p)}: Bitte direkt auf das gewünschte Feld links ziehen.", T.AMBER)
                continue
            belegt.add(s)
            ziel[s] = p
        if ziel:
            self.lade(ziel)

    def beispiel(self, fruehkontakt=False):
        o = os.path.join(datenordner(), "beispiele")
        self._sitz_setzen("ok")
        self._nach_laden = "ueberlastung" if fruehkontakt else None
        self.lade({"ok": os.path.join(o, "Beispiel_Oberkiefer_zu_hoher_Zahn.stl" if fruehkontakt
                                      else "Beispiel_Oberkiefer.stl"), "uk": os.path.join(o, "Beispiel_Unterkiefer.stl"),
                   "schiene": os.path.join(o, "Beispiel_Knirschschiene_Oberkiefer.stl")}, merken=False)

    def beispiel_gips(self):
        """Künstliche Gipsmodelle ohne gemeinsamen Biss – Sockel und Biss löst das Programm selbst."""
        if self._beschaeftigt:
            return
        o = os.path.join(datenordner(), "beispiele")
        self._schliff_sichern()
        self.fall.setze_schiene(None)
        self.lade({"ok": os.path.join(o, "Beispiel_Gips_Oberkiefer.stl"),
                   "uk": os.path.join(o, "Beispiel_Gips_Unterkiefer.stl")}, merken=False)

    def lade(self, dateien, merken=True):
        """dateien: {'ok'|'uk'|'schiene': Pfad}"""
        if self._beschaeftigt:
            self._melde("Bitte warten, bis die laufende Berechnung fertig ist.", T.AMBER)
            return
        if merken:
            QSettings().setValue("ordner", os.path.dirname(next(iter(dateien.values()))))
        fall = self.fall
        if "schiene" in dateien:
            a = art_aus_name(os.path.basename(dateien["schiene"]))
            n = os.path.basename(dateien["schiene"]).lower()
            if a == "schiene" and any(x in n for x in ("ober", "upper", "maxill")):
                self._sitz_setzen("ok")
            elif a == "schiene" and any(x in n for x in ("unter", "lower", "mandib")):
                self._sitz_setzen("uk")
        kiefer = self._sitz()
        self._schliff_sichern()

        def arbeit(melden):
            netze = {}
            for i, (s, p) in enumerate(dateien.items()):
                melden(0.02 + 0.1 * i / len(dateien), f"Lese {os.path.basename(p)} …")
                try:
                    netze[s] = lade_stl(p)
                except OSError as e:
                    raise NetzFehler(f"{os.path.basename(p)} konnte nicht gelesen werden ({e.strerror}).") from e
                except NetzFehler as e:
                    raise NetzFehler(f"{os.path.basename(p)}: {e}") from e
            alt = dict(fall.scan), fall.schiene, fall.schiene_kiefer, fall.schliff
            try:
                hin = []
                for s, (n, einheit) in netze.items():
                    if einheit != "mm":
                        hin.append(Meldung("hinweis", f"{SLOT[s]}: Datei ist in {einheit} gespeichert und wurde in mm "
                                                      "umgerechnet."))
                    if s == "schiene":
                        fall.setze_schiene(n)
                    else:
                        fall.setze_scan(s, n)
                fall.schiene_kiefer = kiefer
                return self._alles(melden, fall, bool({"ok", "uk"} & set(netze)), True, hin)
            except PlatzierungsFehler:
                fall.scan, fall.schiene, fall.schiene_kiefer, fall.schliff = alt
                fall._punkte.clear()
                fall.scans_platzieren()
                raise
        self._starte(arbeit, self._uebernehmen)

    def _alles(self, melden, fall, scans, schiene, hinweise=()):
        """Platzieren, rechnen, Zeichenobjekte bauen – läuft im Hintergrund."""
        if scans:
            fall.scans_platzieren(lambda x: melden(0.12 + 0.5 * x, "Platziere die Scans im Schädel …"))
        fall.meldungen += list(hinweise)
        if fall.schiene is not None and (schiene or scans):
            fall.schiene_platzieren(lambda x: melden(0.62 + 0.18 * x, "Setze die Schiene auf …"))
        melden(0.82, "Berechne Biss, Gelenke und Muskeln …")
        karten = fall.karten()
        v = fall.simulieren(karten=karten, **self._sim_werte)
        melden(0.95, "Baue das 3D-Modell …")
        return dict(objekte=objekte_bauen(fall), karten=karten, v=v)

    def _entfernen(self, slot):
        if self._beschaeftigt:
            return
        fall = self.fall
        if slot == "schiene":
            self._schliff_sichern()
            fall.setze_schiene(None)
            fall.meldungen = [m for m in fall.meldungen if not m.text.startswith("Schiene")]
        else:
            fall.setze_scan(slot, None)
        self._starte(lambda m: self._alles(m, fall, slot != "schiene", slot != "schiene"), self._uebernehmen)

    def _tauschen(self):
        fall = self.fall

        def arbeit(m):
            fall.tauschen()
            return self._alles(m, fall, True, True)
        self._starte(arbeit, self._uebernehmen)

    def _neu_platzieren(self):
        fall = self.fall
        for k in fall.fein:
            fall.fein[k][:] = 0
        self._starte(lambda m: self._alles(m, fall, True, True), self._uebernehmen)

    # ------------------------------------------------------------------ Biss
    def _biss_gewaehlt(self):
        self.fall.biss_wahl = self.c_biss.currentData()
        if self.fall.scan["ok"] is not None and self.fall.scan["uk"] is not None:
            if self._beschaeftigt:
                return
            self._neu_platzieren()

    def _biss_vorschlag(self):
        fall = self.fall

        def arbeit(m):
            m(0.2, "Setze den nächsten Bissvorschlag ein …")
            fall.biss_vorschlag()
            return self._alles(m, fall, False, False)
        self._starte(arbeit, self._uebernehmen)

    def _biss_einrasten(self):
        fall = self.fall

        def arbeit(m):
            m(0.05, "Suche die nächste gute Verzahnung …")
            fall.biss_einrasten(lambda x: m(0.05 + 0.6 * x, ""))
            return self._alles(m, fall, False, False)
        self._starte(arbeit, self._uebernehmen)

    # ------------------------------------------------------------------ Sitz/Feinjustierung
    def _sitz(self):
        return self.sitz.checkedButton().property("k")

    def _sitz_setzen(self, k):
        for b in self.sitz.buttons():
            b.setChecked(b.property("k") == k)

    def _sitz_gewechselt(self):
        fall, k = self.fall, self._sitz()
        if fall.schiene is None:
            fall.schiene_kiefer = k
            return
        if self._beschaeftigt or fall.schiene_kiefer == k:
            return
        fall.setze_schiene(fall.schiene, k)
        self._starte(lambda m: self._alles(m, fall, False, True), self._uebernehmen)

    def _fein_zeigen(self):
        s = self.fein_teil.currentData()
        for f, x in zip(self.fein, self.fall.fein[s] * [1, 1, 1, 1, -1, 1]):
            f.blockSignals(True)
            f.setValue(float(x))
            f.blockSignals(False)
        da = self.fall.schiene is not None if s == "schiene" else self.fall.scan[s] is not None
        for f in self.fein + [self.b_fein0]:
            f.setEnabled(da and not self._beschaeftigt)

    def _fein_geaendert(self):
        s = self.fein_teil.currentData()
        self.fall.fein[s][:] = np.array([f.value() for f in self.fein]) * [1, 1, 1, 1, -1, 1]
        self.ansicht.ersetze({"scan_ok", "scan_uk", "schiene"}, scan_objekte(self.fall, False))
        self.werk.setze_schliff()
        self.fein_verz.start()

    def _fein_null(self):
        self.fall.fein[self.fein_teil.currentData()][:] = 0
        self._fein_zeigen()
        self._fein_geaendert()

    # ------------------------------------------------------------------ Berechnung
    @property
    def _sim_werte(self):
        return self.__dict__.get("_sw") or self._lies_sim()

    def _lies_sim(self):
        self._sw = dict(beisskraft=float(self.r_kraft.value()), gleiche_kraft=self.c_vergl.currentIndex() == 0,
                        material=self.c_mat.currentData(), entspannung=self.r_ent.value() / 100,
                        locker_kraft=float(self.r_locker.value()), nacken_kraft=float(self.r_knirsch.value()))
        return self._sw

    def _simulieren(self, karten_neu):
        if self._beschaeftigt:
            self._wartet = karten_neu or bool(self._wartet)
            return
        fall = self.fall
        # Während gerechnet wird, darf weiter geschliffen werden – deshalb mit einer Momentaufnahme arbeiten
        form, version = fall.schiene_form(), fall.version
        rev = None if version is None else version.rev
        alt = None if karten_neu or form is not self._form_karten else self.karten
        zeigen = form is not None and form is not self._form_gezeigt

        def arbeit(melden):
            melden(0.1, "Berechne Biss, Gelenke und Muskeln …")
            k = alt or fall.karten(form)
            e = dict(karten=k, v=fall.simulieren(karten=k, melden=lambda x: melden(x, ""), **self._sim_werte),
                     version=version, rev=rev, form=form)
            if zeigen:
                e["schiene"] = schienen_objekt(fall, form, version)
            return e
        self._starte(arbeit, self._uebernehmen, False)

    def _starte(self, funktion, danach, sperren=True):
        """Startet eine Berechnung im Hintergrund. sperren: Schleifbereich so lange nicht bedienbar."""
        if self._beschaeftigt:
            return
        self._sperren = sperren
        self._lies_sim()
        self._beschaeftigt = True
        self._schalter()
        self.balken.setValue(0)
        self.balken.show()
        a = Arbeiter(funktion, self)
        self.arbeiter = a
        a.fortschritt.connect(self._fortschritt)

        def ende(erfolg, wert):
            self._beschaeftigt = self._sperren = False
            self.balken.hide()
            if erfolg:
                danach(wert)
            else:
                self._melde(wert, T.ROT)
                self._kacheln()
                self._platz_text()
                QMessageBox.warning(self, APP_NAME, wert)
            self._schalter()
            if self._wartet is not None:
                w, self._wartet = self._wartet, None
                self._simulieren(w)
            elif self.seiten.currentIndex() == 1:
                self._schliff_vorbereiten()
        a.fertig.connect(lambda w: ende(True, w))
        a.fehler.connect(lambda t: ende(False, t))
        a.start()

    def _fortschritt(self, x, text):
        self.balken.setValue(int(1000 * x))
        if text:
            self._melde(text)

    def zeige_modell(self, weit, sofort=False):
        """Zwischen dem reinen Kopf und dem erweiterten Modell (bis Mitte Brustkorb) wechseln."""
        self.modell_knopf[1 if weit else 0].setChecked(True)
        if weit == self.ansicht.weit:
            return
        if weit and self.fall.rumpf is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.fall.rumpf = Rumpf.laden()
                if self.ansicht.objekte:
                    self.ansicht.ersetze(set(), rumpf_objekte(self.fall))
            finally:
                QApplication.restoreOverrideCursor()
        self.leiste_weit.setVisible(weit)
        self.h_boden.setEnabled(not weit)
        if self._sonder:                                                 # hat seinen eigenen Blick
            self.ansicht.weit = weit
        else:
            self.ansicht.modell(weit, sofort)
        self._sicht_modell()

    def _modell_gewaehlt(self, i):
        self._war_kopf = False                                           # von Hand gewählt: nach „Nacken“ nicht zurückstellen
        self.zeige_modell(i == 1)

    def _modell_umschalten(self):
        if self.seiten.currentIndex() == 0:
            self._modell_gewaehlt(0 if self.ansicht.weit else 1)

    def _sicht_modell(self, *_):
        """Welche Muskelgruppen und Knochen je nach Modell zu sehen sind."""
        weit, s, m = self.ansicht.weit, self.ansicht.sicht, self.r_muskel.value() / 100
        for k, _n, gruppen, _t in RUMPF_LEISTE:
            for g in gruppen:
                s[g] = (1.0 if g == "rumpf" else m) if weit and self.h_weit[k].isChecked() else 0.0
        if not weit:
            s["mundboden"] = 1.0 if self.h_boden.isChecked() else 0.0
        if self.bew is not None:
            self._zeichnen(True)
        self.ansicht.update()

    def _rumpf_mechanik(self):
        """(Kräfte am Zungenbein, Halswirbelsäule) passend zum aktuellen Kiefermodell oder None."""
        if self.fall.rumpf is None:
            return None
        merk = self.__dict__.get("_rm")
        if merk is None or merk[0] is not self.fall.k:
            r, s = self.fall.rumpf, self.fall.anat.skala
            merk = self._rm = self.fall.k, ZungenbeinKraft(r, self.fall.k, s), Halskette(r, s)
        return merk[1:]

    def _zusatz(self, z):
        """Anspannung der Zungenbein-, Hals- und Nackenmuskeln (nur im erweiterten Modell berechnet, sonst 0)."""
        m = self._rumpf_mechanik() if self.ansicht.weit else None
        if m is None:
            return np.zeros(N_ZB + N_HALS)
        hals = seiten(self.fall.k, z.akt) * self.r_mit.value() / 100
        return np.concatenate([m[0].anspannung(z.kraft), np.tile(hals, len(HALSMUSKELN))])

    def nacken_befunde(self):
        """{'ohne'|'mit': Nackenbefund} – vom Biss bis zu den Halswirbeln."""
        m = self._rumpf_mechanik()
        if m is None or self.v is None:
            return {}
        kennung = self.v, self.r_mit.value()
        merk = self.__dict__.get("_nb")
        if merk is None or merk[0][0] is not kennung[0] or merk[0][1] != kennung[1]:
            merk = self._nb = kennung, {z: befund(m[1], self.fall.k, e, self.fall.kontaktbereich(e), kennung[1] / 100)
                                        for z, e in self.v.nacken.items()}
        return merk[1]

    def _objekte_setzen(self, objekte):
        if self.fall.rumpf is not None and not any(o.name.startswith("rumpf_") for o in objekte):
            objekte = objekte + rumpf_objekte(self.fall)                 # Modell wurde während der Berechnung gewechselt
        self._form_gezeigt = self.fall.schiene_form()
        self.ansicht.zentrum = self.fall.anat.kondylen.mean(0)
        self.ansicht.schiene_kiefer = self.fall.schiene_kiefer
        self.ansicht.setze_objekte(objekte)

    def _uebernehmen(self, e):
        hatte = self.v is not None and self.v.mit is not None
        self.v, self.karten = e["v"], e["karten"]
        self._form_karten = e["form"] if "form" in e else self.fall.schiene_form()
        if "objekte" in e:
            self._objekte_setzen(e["objekte"])
        elif "schiene" in e:
            self._form_gezeigt = e["form"]
            self.ansicht.ersetze({"schiene"}, [e["schiene"]])
        self.ansicht.setze_karten(self.karten)
        self.bew = Bewegung(self.fall.k, self.v)
        self.bew.schiene_oben = self.fall.schiene_kiefer == "ok"
        self.ansicht.geist_lage = self.v.ohne.lage.vektor()
        if "objekte" in e:
            self._kacheln()
            self._platz_text()
            self._fein_zeigen()
        if self.v.mit is not None and not hatte:
            self.prog_knopf["einsetzen"].setChecked(True)
            self.var_knopf["mit"].setChecked(True)
            self.zeit = 0.0
        elif self.v.mit is None:
            if self.prog.checkedButton().property("k") == "einsetzen":
                self.prog_knopf["pressen"].setChecked(True)
            self.var_knopf["ohne"].setChecked(True)
        ziel, self._nach_laden = getattr(self, "_nach_laden", None), None
        if ziel and self.v.mit is not None:
            self.prog_knopf[ziel].setChecked(True)
            self.var_knopf["geteilt"].setChecked(True)
            self.zeit = 0.0
        self._last_ansicht()
        self._ergebnis()
        self._nacken_zeigen()
        self._schalter()
        self._melde("Fertig berechnet")
        self._zeichnen(True)
        # ---- Schleifbereich und Versionen
        S = self.fall.schliff
        if S is not None and self.v.mit is not None:
            v = e.get("version", self.fall.version)
            z = v or S.original
            z.ergebnis = ((e["rev"] if e.get("rev") is not None else z.rev, self.sim_kennung()), wirkung(self.v, self.fall.k))
        if "objekte" in e:
            if S is not None and self.fall.schiene is not None:
                self.fall.zahnseite_merken()
            self.werk.setze_schliff()
            self._liste_neu(False)
        self.werk.setze_simulation(self.v, self.karten, "objekte" in e)
        self.werk.knoepfe()
        self._versionen_zeigen()
        if "objekte" in e and self.fall.schiene is not None and S is None:
            self._schliff_vorbereiten()

    # ------------------------------------------------------------------ Schleifen
    def zeige_bereich(self, i):
        """0 = Simulation, 1 = Schiene schleifen."""
        self.bereich_knopf[i].setChecked(True)
        self.seiten.setCurrentIndex(i)
        self._schalter()
        self._uhr.restart()
        if i == 1:
            self._schliff_fuer = None
            self._schliff_vorbereiten()
            self.werk.knoepfe()

    def _schliff_pfad(self):
        if self.schliff_ordner is None or self.fall.schiene is None:
            return None
        return os.path.join(self.schliff_ordner, Schliff.schluessel(self.fall.schiene) + ".npz")

    def _schliff_vorbereiten(self):
        """Macht die geladene Schiene zum Schleifen bereit – beim Öffnen des Bereichs oder wenn es dazu schon gespeicherte
        Versionen gibt."""
        fall = self.fall
        if fall.schiene is None or fall.schliff is not None or self._beschaeftigt or self._schliff_fuer is fall.schiene:
            return
        pfad = self._schliff_pfad()
        gibt_es = pfad is not None and os.path.exists(pfad)
        if self.seiten.currentIndex() != 1 and not gibt_es:
            return
        self._schliff_fuer = fall.schiene                                # nach einem Fehler nicht endlos wiederholen

        def arbeit(melden):
            melden(0.02, "Bereite die Schiene zum Schleifen vor …")
            S = fall.schliff_vorbereiten(lambda x: melden(x, ""))
            return S.laden(pfad) if gibt_es else 0

        def fertig(zahl_):
            v = fall.schliff.original
            if self.v is not None and self.v.mit is not None:
                v.ergebnis = ((v.rev, self.sim_kennung()), wirkung(self.v, self.fall.k))
            self.werk.setze_schliff()
            self.werk.setze_simulation(self.v, self.karten)
            self._versionen_zeigen()
            if zahl_:
                self._melde(f"{zahl_} gespeicherte Version{'en' if zahl_ > 1 else ''} zu dieser Schiene geladen", T.TEAL)
            else:
                self._melde("Bereit zum Schleifen")
        self._starte(arbeit, fertig)

    def sim_kennung(self):
        """Alles außer der Form der Schiene, wovon das Rechenergebnis abhängt."""
        f = self.fall
        w = self._sim_werte
        lagen = tuple(np.round(f.matrix(k), 4).tobytes() if (f.schiene if k == "schiene" else f.scan[k]) is not None else b""
                      for k in ("ok", "uk", "schiene"))
        return (tuple(sorted(w.items())), lagen, id(f.scan["ok"]), id(f.scan["uk"]), f.schiene_kiefer)

    def _form_neu(self):
        """Nach jedem Strich: sichern und – falls gewünscht – den Biss neu berechnen."""
        self.schliff_verz.start()

    def _nach_strich(self):
        if self.werk.ansicht._strich:
            self.schliff_verz.start()
            return
        self._schliff_sichern()
        if self.werk.h_auto.isChecked():
            self._simulieren(True)

    def _version_neu(self, _v):
        """Andere Version gewählt: im Modell einsetzen und rechnen."""
        self._versionen_zeigen()
        self._simulieren(True)

    def _liste_neu(self, sichern=True):
        self._versionen_zeigen()
        if sichern:
            self._schliff_sichern(True)

    def _version_gewaehlt(self, i):
        S = self.fall.schliff
        if S is not None and 0 <= i <= len(S.versionen):
            self.werk.waehle(None if i == 0 else S.versionen[i - 1])

    def _versionen_zeigen(self):
        S = self.fall.schliff
        c = self.c_version
        c.blockSignals(True)
        c.clear()
        c.addItems(["Original"] + ([v.name for v in S.versionen] if S else []))
        if S is not None and S.aktiv is not None:
            c.setCurrentIndex(S.versionen.index(S.aktiv) + 1)
        c.blockSignals(False)
        n = len(S.versionen) if S else 0
        self.karte_version.setVisible(n > 0)
        if n:
            self.werk.fuelle_wirkung(self.t_version)
            self.t_version.setFixedHeight(min(32 + 23 * (n + 1), 170))

    def _probieren(self):
        self.zeige_bereich(0)
        if self.v is None or self.v.mit is None:
            return
        if self.prog.checkedButton().property("k") == "einsetzen":       # beginnt sonst mit dem Biss ohne Schiene
            self.prog_knopf["pressen"].setChecked(True)
            self.zeit = 0.0
        if self.var_knopf["ohne"].isChecked():
            self.var_knopf["mit"].setChecked(True)
        self._schalter()
        if self._form_gezeigt is not self.fall.schiene_form():
            self._simulieren(True)
        self._zeichnen(True)

    def _alle_versionen(self):
        """Rechnet alle Versionen, deren Ergebnis fehlt oder veraltet ist, nacheinander durch."""
        fall, S = self.fall, self.fall.schliff
        if S is None or self._beschaeftigt:
            return
        self._lies_sim()
        kennung = self.sim_kennung()
        offen = [(v, v.rev, fall.schiene if v is S.original else fall.schiene_form(v)) for v in [S.original] + S.versionen
                 if v.ergebnis is None or v.ergebnis[0] != (v.rev, kennung)]
        if not offen:
            self._melde("Alle Versionen sind bereits berechnet")
            return
        modell, werte = fall.k, self._sim_werte

        def arbeit(melden):
            aus = []
            for i, (v, rev, form) in enumerate(offen):
                melden(i / len(offen), f"Berechne „{v.name}“ …")
                aus.append((v, rev, fall.simulieren(karten=fall.karten(form), mit_knirschen=False, **werte)))
            aus = [(v, rev, wirkung(w, fall.k)) for v, rev, w in aus]
            fall.k = modell                                              # Animation gehört zur aktiven Version
            return aus

        def fertig(aus):
            for v, rev, w in aus:
                v.ergebnis = ((rev, kennung), w)
            self.werk.wirkung_zeigen()
            self._versionen_zeigen()
            self._melde("Alle Versionen berechnet")
        self._starte(arbeit, fertig, False)

    def _schliff_sichern(self, loeschen=False):
        """Versionen im Benutzerordner aufheben, damit sie beim nächsten Laden derselben Schiene wieder da sind."""
        S, p = self.fall.schliff, self._schliff_pfad()
        if S is None or p is None:
            return
        try:
            if S.versionen:
                S.sichern(p)
            elif loeschen and os.path.exists(p):
                os.remove(p)
        except OSError as e:
            self._melde(f"Die Versionen konnten nicht gesichert werden ({e.strerror}).", T.AMBER)

    # ------------------------------------------------------------------ Texte
    def _melde(self, text, farbe=None):
        self.status.setText(text)
        self.status.setStyleSheet(f"color:{farbe or T.TEXT}")

    def _schalter(self):
        frei = not self._beschaeftigt
        scans = any(self.fall.scan.values())
        mit = self.v is not None and self.v.mit is not None
        for b in (self.b_bsp, *self.sitz.buttons()):
            b.setEnabled(frei)
        self.b_tausch.setEnabled(frei and scans)
        beide = self.fall.scan["ok"] is not None and self.fall.scan["uk"] is not None
        self.c_biss.setEnabled(frei)
        n = len(self.fall.biss_liste) if beide else 0
        self.b_vorschlag.setEnabled(frei and n > 1)
        self.b_vorschlag.setText(f"Nächster Bissvorschlag ({self.fall.biss_nr + 1} von {n})" if n > 1 else
                                 "Nächster Bissvorschlag")
        self.b_einrasten.setEnabled(frei and beide)
        self.b_neu.setEnabled(frei and (scans or self.fall.schiene is not None))
        self.prog_knopf["einsetzen"].setEnabled(mit)
        self.prog_knopf["einsetzen"].setToolTip(LANG["einsetzen"] if mit else "Zuerst eine Knirschschiene laden")
        ein = self.prog.checkedButton().property("k") == "einsetzen"
        self.var_knopf["ohne"].setEnabled(not ein)
        self.var_knopf["mit"].setEnabled(mit and not ein)
        self.var_knopf["geteilt"].setEnabled(mit and not ein)
        self.b_csv.setEnabled(self.v is not None)
        self.b_video.setEnabled(frei and self.bew is not None and self.seiten.currentIndex() == 0)
        da = self.fall.schiene is not None
        self.c_version.setEnabled(da and self.fall.schliff is not None and not getattr(self, "_sperren", False))
        self.b_schleifen.setEnabled(da)
        self.b_alle.setEnabled(frei)
        self.werk.setEnabled(frei or not self._sperren)
        self.h_sockel.setEnabled(frei and scans)
        self.h_geist.setEnabled(mit)
        self.ansicht.hinweis = "" if scans or self.fall.schiene is not None else \
            "Ober- und Unterkiefer-Scan (.stl) hierher ziehen – oder links ein „Beispiel“ laden"
        s = self.fein_teil.currentData()
        da = self.fall.schiene is not None if s == "schiene" else self.fall.scan[s] is not None
        for f in self.fein + [self.b_fein0]:
            f.setEnabled(da and frei)

    def _kacheln(self):
        f = self.fall
        for k in ("ok", "uk"):
            n = f.scan[k]
            self.kachel[k].setze(n.name if n else "", f"{len(n.F) // 1000} Tsd. Dreiecke" if n else "",
                                 "ok" if n else "")
        n = f.schiene
        gut = f.guete["schiene"]
        schlecht = gut is not None and (gut[0] < 0.3 or gut[1] > 0.7)
        self.kachel["schiene"].setze(n.name if n else "", f"{len(n.F) // 1000} Tsd. Dreiecke" if n else "",
                                     ("warnung" if schlecht else "ok") if n else "")

    def _platz_text(self):
        f = self.fall
        z = []
        fw = {"ok": T.TEAL, "hinweis": T.GEDAEMPFT, "warnung": T.AMBER}
        for m in f.meldungen:
            z.append(f'<p style="margin:0 0 5px 0"><span style="color:{fw[m.art]}">■</span> '
                     f'<span style="color:{T.AMBER if m.art == "warnung" else T.TEXT}">{m.text}</span></p>')
        if any(f.scan.values()):
            z.append(f'<p style="margin:0;color:{T.GEDAEMPFT}">Schädelgröße an den Zahnbogen angepasst: '
                     f'{zahl((f.anat.skala - 1) * 100, 0, True)} %</p>')
        q = f.biss_guete
        if q is not None and f.biss_quelle != "Scan-Dateien" and any(f.scan.values()):
            z.append(f'<p style="margin:0;color:{T.GEDAEMPFT}">Schneidezähne: {zahl(q.overjet)} mm waagerecht, '
                     f'{zahl(q.ueberbiss)} mm senkrecht überlappt</p>')
        if f.guete["schiene"]:
            z.append(f'<p style="margin:0;color:{T.GEDAEMPFT}">Spalt Schiene–Zähne: '
                     f'{zahl(f.guete["schiene"][1], 2)} mm</p>')
        self.l_platz.setText("".join(z) or "Noch keine Scans geladen. Angezeigt wird der Modellschädel mit "
                                           "eigenen Zähnen.")

    def _ergebnis(self):
        v, k = self.v, self.fall.k
        schl = k.schliesser
        so = v.ohne.muskelkraft[schl].sum()
        go = sum(v.ohne.gelenkdruck)
        mit = v.mit
        if mit is None:
            self.kz["front"].setze("–", "Schiene laden", T.GEDAEMPFT)
            self.kz["molar"].setze("–", "Schiene laden", T.GEDAEMPFT)
            self.kz["muskel"].setze(f"{so:.0f} N", f"für {v.ohne.bisskraft:.0f} N Beißkraft")
            self.kz["gelenk"].setze(f"{go:.0f} N", f"R {v.ohne.gelenkdruck[0]:.0f} · L {v.ohne.gelenkdruck[1]:.0f} N")
            t = f"Ohne Schiene beißen die Zähne mit {v.ohne.bisskraft:.0f} N zusammen."
        else:
            sm = mit.muskelkraft[schl].sum()
            gm = sum(mit.gelenkdruck)
            self.kz["front"].setze(f"{zahl(v.hebung_front)} mm", "an den Schneidezähnen")
            self.kz["molar"].setze(f"{zahl(np.mean(v.hebung_molar))} mm",
                                   f"R {zahl(v.hebung_molar[0])} · L {zahl(v.hebung_molar[1])} mm")
            dm, dg = (sm / so - 1) * 100, (gm / go - 1) * 100
            fw = lambda d: T.TEAL if d < -0.5 else T.ROT if d > 0.5 else T.TEXT    # noqa: E731
            self.kz["muskel"].setze(f"{zahl(dm, 0, True)} %", f"{so:.0f} → {sm:.0f} N", fw(dm))
            self.kz["gelenk"].setze(f"{zahl(dg, 0, True)} %", f"{go:.0f} → {gm:.0f} N", fw(dg))
            wort = lambda d, a, b, n: (n if abs(d) < 1 else f"{abs(d):.0f} % {a if d < 0 else b}")    # noqa: E731
            if v.hebung_front > 0.05:
                t = f"Die Schiene hält den Unterkiefer vorn {zahl(v.hebung_front)} mm tiefer. "
            else:
                t = "Die Schiene verändert die Bisshöhe kaum. "
            if self.c_vergl.currentIndex() == 0 and self.r_ent.value() == 0:
                t += (f"Für {mit.bisskraft:.0f} N Beißkraft brauchen die Kaumuskeln "
                      f"{wort(dm, 'weniger', 'mehr', 'gleich viel')} Kraft, die Kiefergelenke tragen "
                      f"{wort(dg, 'weniger', 'mehr', 'gleich viel')} Druck.")
            else:
                t += (f"Die Beißkraft ändert sich von {v.ohne.bisskraft:.0f} auf {mit.bisskraft:.0f} N, die "
                      f"Kiefergelenke tragen {wort(dg, 'weniger', 'mehr', 'gleich viel')} Druck.")
            y = v.schneide[1]
            if abs(y) >= 0.3:
                t += f" Die unteren Schneidezähne wandern dabei {zahl(abs(y))} mm nach {'hinten' if y < 0 else 'vorn'}."
            if abs(v.schneide[0]) >= 0.3:
                t += f" Die Mitte verschiebt sich {zahl(abs(v.schneide[0]))} mm nach " \
                     f"{'rechts' if v.schneide[0] > 0 else 'links'}."
        if not v.erreicht:
            t += f" Mehr als {v.ohne.bisskraft:.0f} N schafft die Modellmuskulatur in diesem Biss nicht."
        self.l_text.setText(t)
        self._muskel_tabelle()
        self._last_zeigen()
        self.gd.setze(k.gelenk, v.ohne.gelenkweg, mit.gelenkweg if mit else None)
        Rb = k.Rb
        U, _ = self.karten["ohne"][1].punkte(9)
        if len(U):
            U = U[np.abs(U[:, 0] - np.median(U[:, 0])) < 40]
        d = [((e.kontakte @ Rb.T)[:, :2], e.kontaktkraft) if e is not None else None for e in (v.ohne, mit)]
        self.kb.setze(U[:, :2], *d)

    def _reihen(self, werte):
        """Mittelwert rechts/links je Muskel für die ersten acht (Schließer + Pterygoideus lateralis)."""
        return np.asarray(werte)[:16].reshape(8, 2).mean(1)

    def _muskel_tabelle(self):
        v, k = self.v, self.fall.k
        dehn = self.c_farbe.currentData() == "dehnung"
        mit = v.mit
        zeilen = []
        for i in range(8):
            a, b = 2 * i, 2 * i + 2
            name = MUSKELN[i][1]
            fo, lo = v.ohne.muskelkraft[a:b], v.ohne.muskellaenge[a:b]
            fm, lm = (mit.muskelkraft[a:b], mit.muskellaenge[a:b]) if mit else (None, None)
            lr = k.l_ruhe[a:b]
            tipp = [f"<b>{name}</b><br>Ohne Schiene: R {fo[0]:.0f} N / L {fo[1]:.0f} N · Länge R {zahl(lo[0])} / "
                    f"L {zahl(lo[1])} mm · Aktivierung {v.ohne.aktivierung[a:b].mean() * 100:.0f} %"]
            if mit:
                tipp.append(f"Mit Schiene: R {fm[0]:.0f} N / L {fm[1]:.0f} N · Länge R {zahl(lm[0])} / L {zahl(lm[1])} mm"
                            f" · Aktivierung {mit.aktivierung[a:b].mean() * 100:.0f} %")
            fw = None
            if dehn:
                x = abs((lo / lr - 1).mean()) * 100
                y = (lm / lr - 1).mean() * 100 if mit else None
                text = f"{zahl(y if mit else (lo / lr - 1).mean() * 100, 1, True)} %"
                if mit:
                    fw = T.AMBER if y > 0.5 else T.TEAL if y < -0.5 else None
                zeilen.append((name, x, None if y is None else abs(y), text, "<br>".join(tipp), fw))
            else:
                x, y = fo.mean() / k.fmax[a] * 100, fm.mean() / k.fmax[a] * 100 if mit else None
                if fo.mean() < 1:
                    text = "–"
                elif mit:
                    d = (fm.mean() / fo.mean() - 1) * 100
                    text = f"{fo.mean():.0f}→{fm.mean():.0f} N {zahl(d, 0, True).rjust(3)} %"
                    fw = T.TEAL if d < -2.5 else T.ROT if d > 2.5 else None
                else:
                    text = f"{fo.mean():.0f} N"
                zeilen.append((name, x, y, text, "<br>".join(tipp), fw))
        grau, am, te = "#7B8594", T.AMBER, T.TEAL
        leg = f'<span style="color:{grau}">■</span> ohne'
        if mit:
            leg += f' &nbsp;<span style="color:{am}">■</span> mit Schiene'
        leg += f' &nbsp;<span style="color:{te}">|</span> Animation'
        art = "Längenänderung gegenüber dem Schlussbiss" if dehn else "Kraft je Seite in % der Höchstkraft"
        self.l_muskel.setText(f"{art}<br>{leg}")
        self.mb.setze(zeilen, 15.0 if dehn else 100.0)

    # ------------------------------------------------------------------ Animation
    def animation_waehlen(self, prog, var):
        """Animation und Ansicht einstellen, als wären die Knöpfe gedrückt worden."""
        if self.prog.checkedButton().property("k") != prog:
            self.prog_knopf[prog].setChecked(True)
            self._programm_gewechselt()
        if prog != "einsetzen":
            self.var_knopf[var].setChecked(True)
            self._zeichnen(True)

    def _programm_gewechselt(self):
        self.zeit = 0.0
        self._last_ansicht()
        self._schalter()
        self._zeichnen(True)

    def _last_ansicht(self):
        """„Überlastung“ und „Kiefer → Nacken“ haben eine eigene Karte rechts und einen eigenen Blick."""
        prog = self.prog.checkedButton().property("k")
        neu, alt = prog if prog in ("ueberlastung", "nacken") else None, self._sonder
        if neu == alt:
            return
        if alt is None:
            self._kam_vorher = self.ansicht.kam.vektor(), self.ansicht.weit
        self._sonder = neu
        self.karten_last.setVisible(neu == "ueberlastung")
        self.karte_nacken.setVisible(neu == "nacken")
        for k in self.karten_biss:
            k.setVisible(neu is None)
        self.c_farbe.setEnabled(neu is None)
        for s, c in self.h_weit.items():                                 # bei „Überlastung“ zählen nur Gelenke und Kaumuskeln
            c.setEnabled(s == "skelett" or neu != "ueberlastung")
        if alt == "nacken" and self._war_kopf:
            self.zeige_modell(False, True)
        if neu == "ueberlastung":
            self.ansicht.blick("last", True)
        elif neu == "nacken":
            self._war_kopf = not self.ansicht.weit
            self.ansicht.nur_uk = False
            self.zeige_modell(True, True)
            self.h_fahrt.setChecked(True)
            self._nacken_zeigen()
        else:
            self.ansicht.nur_uk = False
            kam, weit = self._kam_vorher
            if weit == self.ansicht.weit:
                self.ansicht.kam.setzen(kam)
            else:
                self.ansicht.blick("schraeg", True)                      # Modell wurde in dieser Ansicht gewechselt

    def _kamera_beruehrt(self):
        if self._sonder == "nacken" and self.h_fahrt.isChecked():
            self.h_fahrt.setChecked(False)

    def _last_zeigen(self):
        """Tabelle und Text der Überlastung füllen."""
        if self.v is None:
            return
        v, s = self.v, self.r_schwelle.value() / 100
        da = [(z, n, v.ueberlastung(z)) for z, n in (("ohne", "Ohne Schiene"), ("mit", "Mit Schiene"))]
        da = [x for x in da if x[2] is not None]
        if not da:
            self.l_last.setText("Für diesen Biss lässt sich kein Vergleich berechnen (zu wenige Seitenzähne).")
            _hoehe_fest(self.l_last)
            self.lt.setze([], [], s)
            return
        zeilen = [("Kiefergelenk", [w for _, _, (_, g) in da for w in g])]
        for i in range(6):
            n = MUSKELN[i][1]
            zeilen.append((KURZ.get(n, n), [w for _, _, (m, _) in da for w in m[2 * i:2 * i + 2]]))
        self.lt.setze(zeilen, [n for _, n, _ in da], s)
        saetze = []
        for z, n, (m, g) in da:
            teile = [(w, f"Kiefergelenk {seite}") for w, seite in zip(g, ("rechts", "links")) if w >= s]
            teile += [(m[2 * i + j], f"{MUSKELN[i][1]} {seite}") for i in range(6)
                      for j, seite in enumerate(("rechts", "links")) if m[2 * i + j] >= s]
            teile.sort(key=lambda t: -t[0])
            if teile:
                liste = ", ".join(f'<span style="color:{T.AMBER}">{t} ({zahl(w * 100, 0, True)} %)</span>' for w, t in teile)
                satz = f"<b>{n}:</b> übermäßig belastet sind {liste}." if len(teile) > 1 else \
                    f"<b>{n}:</b> übermäßig belastet ist {liste}."
                r, ort = self.fall.kontaktbereich(v.locker[z])
                if max(r, 1 - r) > 0.62:
                    satz += f" Die Zähne treffen vor allem {'rechts' if r > 0.5 else 'links'} auf " \
                            f"({zahl(max(r, 1 - r) * 100, 0)} % der Kraft), meist an den {ort}."
            else:
                satz = f'<b>{n}:</b> <span style="color:{T.TEAL}">nichts liegt über der Schwelle.</span>'
            saetze.append(satz)
        self.l_last.setText("<br><br>".join(saetze))
        _hoehe_fest(self.l_last)
        self._zeichnen(True)

    # ------------------------------------------------------------------ Kiefer → Nacken
    def _nacken_zeigen(self, *_):
        """Text, Werte und Wirbelbild der Karte „Kiefer → Nacken“."""
        B = self.nacken_befunde()
        if not B or self._sonder != "nacken":
            return
        saetze, seite = [], lambda x: "rechts" if x > 0 else "links"
        for z, n in (("ohne", "Ohne Schiene"), ("mit", "Mit Schiene")):
            b = B.get(z)
            if b is None:
                continue
            if b.einseitig:
                nr, mm, _n, _d = b.groesste()
                satz = (f'<b>{n}:</b> Die Kaumuskeln ziehen <span style="color:{T.AMBER}">{seite(b.unterschied)} '
                        f'{zahl(2 * abs(b.unterschied) / (1 - abs(b.unterschied)) * 100, 0)} % stärker</span>. Spannt der Hals '
                        f'genauso einseitig mit, weicht er dorthin aus, am meisten {NAMEN[nr]} mit {zahl(mm, 2)} mm.')
            else:
                satz = (f'<b>{n}:</b> <span style="color:{T.TEAL}">Beide Seiten ziehen fast gleich stark</span>, die Halswirbel '
                        "bleiben in der Reihe.")
            saetze.append(satz)
        a, b = B["ohne"], B.get("mit")
        if b is not None and b.einseitig and abs(b.unterschied) > abs(a.unterschied) + 0.01:
            saetze.append(f"Mit Schiene ist der Biss einseitiger als ohne: Sie trifft vor allem {seite(b.kontakt_rechts - 0.5)} auf. "
                          "Im Bereich „Schiene schleifen“ lässt sich ausprobieren, was das ändert.")
        self.l_nacken.setText("<br><br>".join(saetze))
        L = list(B.values())
        paar = lambda x, n, e: f"{zahl(x[0], n)} / {zahl(x[1], n)} {e}"      # noqa: E731
        zeilen = [("Beißkraft R / L", [paar((b.kontakt_rechts * 100, 100 - b.kontakt_rechts * 100), 0, "%") for b in L]),
                  ("Kaumuskeln R / L", [paar(b.kau * 100, 1, "%") for b in L]),
                  ("Halsmuskeln R / L", [paar(b.hals * 100, 1, "%") for b in L]),
                  ("Zug am Hals R / L", [paar(b.zug, 0, "N") for b in L]),
                  ("Druck auf die Wirbel", [f"+{zahl(b.druck, 0)} N" for b in L]),
                  ("Größter Versatz", [f"{NAMEN[b.groesste()[0]]} {zahl(b.groesste()[1], 2)} mm" for b in L]),
                  ("Größte Neigung", [f"{zahl(b.groesste()[2], 2)}°" for b in L])]
        td = f'<td align="right" style="padding:2px 0 2px 10px; font-family:{T.MONO.replace(chr(34), chr(39))}">'
        kopf = "".join(f'<td align="right" style="color:{T.GEDAEMPFT}; padding:0 0 3px 10px">{n}</td>'
                       for n in ("ohne", "mit Schiene")[:len(L)])
        self.t_nacken.setText(f'<table width="100%" cellspacing="0" style="font-size:8.5pt"><tr><td></td>{kopf}</tr>' + "".join(
            f'<tr><td style="padding:2px 0">{n}</td>' + "".join(f"{td}{x}</td>" for x in w) + "</tr>" for n, w in zeilen)
            + "</table>")
        self.t_nacken.setToolTip("Muskelwerte in Prozent der Höchstkraft.\nDruck: was der Muskelzug zusätzlich zum Gewicht des "
                                 "Kopfes (rund 45 N) auf die Halswirbel bringt.\nZum Vergleich: Zur Seite neigen lässt sich "
                                 "der Hals um rund 45°.")
        self.wb.setze(a, b, vergroesserung(L, self.r_gross.value()))
        _hoehe_fest(self.l_nacken, self.t_nacken)
        self._zeichnen(True)

    def _nacken_bilder(self, var, t):
        """(Bilder, Legende) der Ansicht „Kiefer → Nacken“."""
        B, k, v = self.nacken_befunde(), self.fall.k, self.v
        kette, s = self._rumpf_mechanik()[1], self.fall.anat.skala
        faktor = vergroesserung(B.values(), self.r_gross.value())
        grenze = max(0.10, np.ceil(max(abs(b.unterschied) for b in B.values()) * 20 - 1e-6) / 20)
        weit = max(1e-9, max(np.abs(b.weg[1:, 0]).max() for b in B.values()))
        ruhe = verlauf(0.05, SPANNUNG)
        bilder = []
        for vn in (["ohne", "mit"] if var == "geteilt" else [var]):
            z, b, e = self.bew.zustand("nacken", t, vn), B[vn], v.nacken[vn]
            # Farben: Unterschied zur anderen Seite, je Muskelpaar
            d = np.zeros(N_KAU + N_ZB + N_HALS)
            a = e.aktivierung.reshape(-1, 2)
            m = a.mean(1)
            x = np.where(m > 1e-6, (a[:, 0] - a[:, 1]) / np.maximum(2 * m, 1e-6), 0.0) * np.minimum(1.0, m / max(m.max() * 0.3, 1e-6))
            x = x * k.schliesser[::2]
            d[:N_KAU:2], d[1:N_KAU:2] = x, -x
            d[N_KAU + N_ZB::2], d[N_KAU + N_ZB + 1::2] = b.unterschied, -b.unterschied
            p = np.concatenate([np.where(k.schliesser, z.kau, 0.0), np.zeros(N_ZB), np.full(N_HALS, z.hals)])
            farben = ruhe * (1 - p[:, None]) + verlauf(0.5 + 0.5 * d / grenze, SEITENZUG) * p[:, None]
            glut = 0.55 * np.clip(d / grenze, 0, 1) * p
            lam = z.laenge / k.l_ruhe
            bauch = 1.7 * z.akt * k.schliesser + (1 / np.sqrt(np.maximum(lam, 0.5)) - 1) * 7.0
            hals = np.tile(b.hals * z.hals, len(HALSMUSKELN))
            spannung = np.concatenate([self.bew.anspannung(z), self._zusatz(z)[:N_ZB], hals])
            # Halswirbel: bewegen, einfärben, Muskeln davor durchscheinend
            # Jede Stufe zeigt nur, worum es geht: erst die Zähne, dann die Kaumuskeln, dann Hals und Wirbel
            sicht = dict(self.ansicht.sicht)
            sicht["muskel"] *= 0.16 + 0.84 * z.kau
            for g, rest in (("nacken", 0.14), ("hals", 0.20)):
                sicht[g] *= (0.16 + 0.84 * z.hals) * (1 - z.wirbel * (1 - rest))
            M = kette.matrizen(b.weg, faktor * z.wirbel)
            toene = {}
            for i in range(1, 8):
                x = z.wirbel * min(1.0, abs(b.weg[i, 0]) / weit) * (1.0 if b.einseitig else 0.0)
                fw = np.array(KNOCHEN) * (1 - 0.8 * x) + np.array(AUSGEWICHEN) * 0.8 * x
                toene[f"rumpf_C{i}"] = (tuple(fw), 0.35 * x)
            bild = Bild(z, farben, np.append(bauch, np.zeros(N_ZB + N_HALS)), {"ohne": "OHNE SCHIENE", "mit": "MIT SCHIENE"}[vn],
                        [], sicht=sicht, glut=glut, spannung=spannung, wirbel=M, toene=toene)
            self._nacken_text(z, b, e, faktor)
            if self.h_werte.isChecked():
                bild.marken = self._nacken_marken(z, b, e, M, kette, s)
                if z.wirbel > 0.02:                                      # Lot durch die Dornfortsätze und die Linie danach
                    P = kette.zentren[1:] + np.array([0.0, -26.0, -5.0]) * s
                    P = np.vstack([P[0] + [0, 0, 16 * s], P, P[-1] - [0, 0, 16 * s]])
                    n = [1, *range(1, 8), 8]
                    fw = T.AMBER if b.einseitig else T.TEAL
                    bild.linien = [(P, T.TEXT, True), ([(M[i] @ np.append(q, 1.0))[:3] for i, q in zip(n, P)], fw, False)]
            bilder.append(bild)
        g = f"{grenze * 100:.0f} %"
        return bilder, ("Zug im Seitenvergleich", [(tuple(verlauf(x, SEITENZUG)), n) for x, n in
                                                   ((0, "−" + g), (.5, "gleich"), (.75, None), (1, "+" + g))])

    @staticmethod
    def _nacken_text(z, b, e, faktor):
        """Beschriftung der Stufe unten im Bild."""
        s = "rechts" if b.unterschied > 0 else "links"
        r = b.kontakt_rechts
        if z.stufe == 1:
            z.text = "1  Biss trifft beide Seiten" if max(r, 1 - r) < 0.6 else \
                f"1  Biss trifft vor allem {'rechts' if r > 0.5 else 'links'} auf"
        elif z.stufe == 2:
            z.text = f"2  Kaumuskeln ziehen {s} stärker" if b.einseitig else "2  Kaumuskeln ziehen gleich stark"
        elif z.stufe == 3:
            z.text = f"3  Halsmuskeln spannen {s} stärker mit" if b.einseitig else "3  Halsmuskeln spannen gleich stark mit"
        elif z.stufe == 4:
            z.text = f"4  Halswirbel weichen nach {s} aus · {faktor:.0f}-fach vergrößert" if b.einseitig else \
                "4  Halswirbel bleiben in der Reihe"

    def _nacken_marken(self, z, b, e, M, kette, s):
        aus = []
        if z.stufe == 1 and z.kontakt and len(e.kontaktkraft):
            r = b.kontakt_rechts
            i = e.kontakte[:, 0] * (1 if r >= 0.5 else -1) > 0
            if i.any():
                p = np.average(e.kontakte[i], axis=0, weights=e.kontaktkraft[i])
                aus.append((p, f"{zahl(max(r, 1 - r) * 100, 0)} % der Kraft {'rechts' if r >= 0.5 else 'links'}", T.AMBER))
        elif z.stufe == 2 and z.kau > 0.4:                               # von der Seite ist nur eine Hälfte zu sehen
            i = 1 if b.unterschied < 0 else 0
            ort, n = np.array([58.0 - 116 * i, 12.0, -34.0]) * s, ("rechts", "links")
            aus.append((ort, f"{n[i]} {zahl(b.kau[i] * 100)} % · {n[1 - i]} {zahl(b.kau[1 - i] * 100)} %",
                        T.AMBER if b.einseitig else T.TEAL))
        elif z.stufe == 3 and z.hals > 0.4:
            for w, n, vz in zip(b.hals, ("rechts", "links"), (1, -1)):
                fw = T.AMBER if b.einseitig and vz * b.unterschied > 0 else T.TEXT
                hoch = -78.0 if vz * b.unterschied > 0 else -40.0        # versetzt, damit sich die Schilder nicht verdecken
                aus.append((np.array([40.0 * vz, -42.0, hoch]) * s, f"{n} {zahl(w * 100)} %", fw))
        elif z.stufe == 4 and z.wirbel > 0.5:
            for i in (1, 3, 5, 7) if b.einseitig else ():
                p = (M[i] @ np.append(kette.zentren[i] + np.array([0.0, -26.0, -5.0]) * s, 1.0))[:3]
                aus.append((p, f"C{i} {zahl(abs(b.weg[i, 0]), 2)} mm · {zahl(abs(b.weg[i, 1]), 2)}°", T.AMBER))
        return aus

    def _last_bilder(self, var, zeit):
        """Zwei Bilder (rechte/linke Seite) je Zustand mit hervorgehobenen Gelenken und Muskeln."""
        k, v, s = self.fall.k, self.v, self.r_schwelle.value() / 100
        anat = self.fall.anat
        bilder = []
        # Die Deckkraft-Regler wirken auch hier, nur ausgehend von durchscheinenden Knochen
        regler = {g: r.value() / 100 for g, r in self.r_sicht.items() if g != "schiene"}
        sicht = {g: a * regler.get(g, 1.0) for g, a in SICHT_LAST.items()}
        sicht["schiene"] = self.r_sicht["schiene"].value() / 100
        if self.ansicht.weit and self.h_weit["skelett"].isChecked():
            sicht["rumpf"] = 0.22
        for vn in (["ohne", "mit"] if var == "geteilt" else [var]):
            z = self.bew.zustand("ueberlastung", zeit, vn)
            u = v.ueberlastung(vn)
            L = Lage.aus(z.lage)
            n = N_KAU + N_ZB + N_HALS
            for seite, kurz, lang in ((0, "R", "RECHTE SEITE"), (1, "L", "LINKE SEITE")):
                farben = np.tile([0.44, 0.33, 0.34], (n, 1))
                deck, glut, liste = np.zeros(n), np.zeros(n), []
                for i, m in enumerate(k.muskeln):
                    if m.seite != kurz or i >= 12:
                        continue
                    deck[i] = 0.30
                    fw = last_farbe(u[0][i], s) if u is not None else None
                    if fw is not None:
                        x = z.leuchten
                        farben[i] = farben[i] * (1 - x) + np.array(fw) * x
                        deck[i], glut[i] = 0.30 + 0.70 * min(1.0, x * 1.3), 0.9 * x
                        if x > 0.3:
                            p = m.ursprung * 0.55 + L.anwenden(m.ansatz, k.zentrum) * 0.45
                            p = p + np.array([6.0 if kurz == "R" else -6.0, 0, 0])
                            liste.append((p, f"{MUSKELN[i // 2][1]} {zahl(u[0][i] * 100, 0, True)} %", _hex(fw)))
                c = L.anwenden(k.kondylen[seite], k.zentrum)
                gelenk = None
                if u is not None:
                    fw = last_farbe(u[1][seite], s)
                    hell = fw or (0.21, 0.82, 0.73)
                    gelenk = (c, hell, z.leuchten if fw else 0.45 * min(1.0, z.leuchten), 15.0 * anat.skala)
                    if z.leuchten > 0.3:
                        liste.append((c, f"Kiefergelenk {zahl(u[1][seite] * 100, 0, True)} %",
                                      _hex(fw) if fw else T.TEAL))
                    if len(liste) == 1 and fw is None and z.leuchten > 0.3:
                        liste.append((None, "Nichts überlastet", T.TEAL))
                lam = z.laenge / k.l_ruhe
                bauch = 1.7 * z.akt * k.schliesser + (1 / np.sqrt(np.maximum(lam, 0.5)) - 1) * 7.0
                bauch = np.append(bauch, np.zeros(N_ZB + N_HALS))
                titel = lang + {"ohne": " · OHNE SCHIENE", "mit": " · MIT SCHIENE"}[vn]
                bilder.append(Bild(z, farben, bauch, titel, [], spiegeln=seite == 1, sicht=sicht, deckung=deck,
                                   glut=glut, gelenk=gelenk, liste=liste))
        return bilder

    def _abspielen(self):
        if self.seiten.currentIndex() != 0:
            return
        self.laeuft = not self.laeuft
        self.b_play.setText("Pause" if self.laeuft else "Abspielen")
        self._uhr.restart()

    def _zeit_ziehen(self):
        self.laeuft = False
        self.b_play.setText("Abspielen")

    def _zeit_gezogen(self, x):
        self.zeit = x / 1000 * DAUER[self.prog.checkedButton().property("k")] * 0.9999
        self._zeichnen(True)

    def _takt(self):
        dt = min(self._uhr.restart() / 1000, 0.1)
        # Während gerechnet wird, steht die Animation – sonst bremst das Zeichnen die Berechnung aus
        if not self.laeuft or self.bew is None or self._beschaeftigt or not self.isVisible() \
                or self.seiten.currentIndex() != 0:
            return
        self.zeit += dt * self.r_tempo.value() / 10
        self._zeichnen()

    def _farbwerte(self, z, variante):
        """Muskelfarben + Legende je nach gewählter Darstellung."""
        art = self.c_farbe.currentData()
        b = self.bew
        zb = self._zusatz(z)                                             # Muskeln hinter den Kaumuskeln
        d = np.append(b.veraenderung(), 0 * zb)
        grenze = max(0.05, np.ceil(np.abs(d).max() * 20 - 1e-6) / 20)
        delta = verlauf(0.5 + 0.5 * d / grenze, UNTERSCHIED)
        spann = verlauf(np.append(b.anspannung(z), zb) / SPANN_MAX, SPANNUNG)
        leg_s = ("Anspannung", [(tuple(verlauf(x, SPANNUNG)), t) for x, t in
                                ((0, "0 %"), (.3, None), (.6, None), (.85, None), (1, f"{SPANN_MAX * 100:.0f} %"))])
        g = f"{grenze * 100:.0f} %"
        leg_d = ("Kraft mit Schiene", [(tuple(verlauf(x, UNTERSCHIED)), t) for x, t in
                                       ((0, "−" + g), (.5, "gleich"), (1, "+" + g))])
        if art == "dehnung":
            f = verlauf(0.5 + 0.5 * np.append(b.dehnung(z), 0 * zb) / DEHN_MAX, UNTERSCHIED)
            return f, ("Länge des Muskels", [(tuple(verlauf(x, UNTERSCHIED)), t) for x, t in
                                             ((0, "−15 %"), (.5, "wie im Biss"), (1, "+15 %"))])
        if art == "delta":
            if variante == "ohne":
                return verlauf(np.full(len(d), 0.5), UNTERSCHIED), leg_d
            return delta, leg_d
        if z.differenz > 0:
            return spann * (1 - z.differenz) + delta * z.differenz, leg_d if z.differenz > 0.5 else leg_s
        return spann, leg_s

    def szene(self, prog, var, zeit):
        """(Bilder, Legende, Reihen) zu einem Zeitpunkt – für das Fenster und für Videos."""
        if prog == "ueberlastung":
            return self._last_bilder(var, zeit), None, 2 if var == "geteilt" else 1
        if prog == "nacken":
            return *self._nacken_bilder(var, zeit), 1
        if prog == "einsetzen":
            liste = ["mit"]
        else:
            liste = ["ohne", "mit"] if var == "geteilt" else [var]
        bilder, leg = [], None
        k = self.fall.k
        for vn in liste:
            z = self.bew.zustand(prog, zeit, vn)
            if self.h_geist.isChecked() and vn == "mit" and z.schiene > 0.5:
                z.geist = 1.0
            f, leg = self._farbwerte(z, vn)
            lam = z.laenge / k.l_ruhe
            bauch = 1.7 * z.akt * k.schliesser + (1 / np.sqrt(np.maximum(lam, 0.5)) - 1) * 7.0
            zb = self._zusatz(z)
            bauch = np.append(bauch, 0 * zb)
            marken = []
            if self.h_werte.isChecked():
                marken = self._marken(z, prog)
            titel = {"ohne": "OHNE SCHIENE", "mit": "MIT SCHIENE"}[vn] if prog != "einsetzen" else ""
            bilder.append(Bild(z, f, bauch, titel, marken, spannung=np.append(self.bew.anspannung(z), zb)))
        return bilder, leg, 1

    def fahrt_seite(self, var):
        """Welche Kopfseite die Kamerafahrt zeigt: die, auf der die Muskeln stärker ziehen (+1 rechts, -1 links)."""
        B = self.nacken_befunde()
        L = [B[z] for z in (("ohne", "mit") if var == "geteilt" else (var,)) if z in B]
        return -1 if L and max(L, key=lambda b: abs(b.unterschied)).unterschied < 0 else 1

    def _zeichnen(self, sofort=False):
        if self.bew is None:
            return
        prog = self.prog.checkedButton().property("k")
        var = self.var.checkedButton().property("k")
        d = DAUER[prog]
        a = self.ansicht
        if prog == "nacken" and self.h_fahrt.isChecked():
            a.kam.setzen(kamerafahrt(self.zeit, self.fahrt_seite(var)))
        a.bilder, a.legende, a.zeilen = self.szene(prog, var, self.zeit)
        a.update()
        if not self.r_zeit.isSliderDown():
            self.r_zeit.setValue(int(1000 * (self.zeit % d) / d))
        if self._sonder:
            return
        bilder, k = a.bilder, self.fall.k
        self._bild_nr += 1
        if sofort or self._bild_nr % 3 == 0:
            z = bilder[-1].zustand
            if self.c_farbe.currentData() == "dehnung":
                w = np.abs(self._reihen(self.bew.dehnung(z))) * 100
            else:
                w = self._reihen(self.bew.anspannung(z)) * 100
            self.mb.setze_live(w)
            L = Lage.aus(z.lage)
            self.gd.setze_live([L.anwenden(c, k.zentrum) - c for c in k.kondylen])

    def _marken(self, z, prog):
        k, v = self.fall.k, self.v
        L = Lage.aus(z.lage)
        aus = []
        p = L.anwenden(k.inzisal, k.zentrum)
        a = v.ohne.lage.anwenden(k.inzisal, k.zentrum)
        d = k.Rb @ (p - a)
        if prog == "oeffnen" or (prog == "einsetzen" and z.schiene < 0.99 and -d[2] > 6):
            if -d[2] > 1:
                aus.append((p, f"offen {zahl(-d[2], 0)} mm", T.TEXT))
        elif prog in ("knirschen", "vorschub"):
            s = d[0] if prog == "knirschen" else d[1] - (v.schneide[1] if z.schiene > .5 and v.schneide is not None else 0)
            aus.append((p, f"{zahl(abs(s))} mm", T.TEXT))
        elif z.schiene > 0.99 and z.kontakt == "mit":
            aus.append((p, f"↓ {zahl(v.hebung_front)} mm", T.AMBER))
        if z.schiene > 0.99 and z.kontakt == "mit" and self.ansicht.kam.abstand < 330 and prog in ("einsetzen", "pressen"):
            g = self.ansicht.kam.gier % 360
            s = 0 if g < 180 else 1
            w = np.asarray(v.mit.gelenkweg[s]) - np.asarray(v.ohne.gelenkweg[s])
            c = L.anwenden(k.kondylen[s], k.zentrum)
            aus.append((c, f"Gelenk {zahl(float(np.linalg.norm(w)), 2)} mm", T.AMBER))
        return aus

    # ------------------------------------------------------------------ Anzeige
    def _farbe_gewechselt(self):
        if self.v is not None:
            self._muskel_tabelle()
            self._zeichnen(True)

    def _sicht(self, s, x):
        self.ansicht.sicht[s] = x
        if self.prog.checkedButton().property("k") == "ueberlastung":
            self._zeichnen(True)
        self.ansicht.update()

    def _muskeln_umschalten(self):
        """Taste M: Muskeln aus und wieder ein (mit der letzten Deckkraft)."""
        if self.seiten.currentIndex() != 0:
            return
        x = self.r_muskel.value()
        if x > 0:
            self._muskel_vorher = x
        self.r_muskel.setValue(0 if x > 0 else getattr(self, "_muskel_vorher", 100))

    def _sockel(self, an):
        self.fall.sockel_weg = an
        self.ansicht.ersetze({"scan_ok", "scan_uk", "schiene"}, scan_objekte(self.fall, False))

    def _kontakt_an(self, an):
        self.ansicht.kontaktfolie = an
        self.ansicht.update()

    def _grafik_fehler(self, text):
        """Ohne OpenGL 3.3 (z. B. Fernzugriff, alte Treiber): Neustart mit Software-Darstellung anbieten."""
        if self.__dict__.get("_grafik_gemeldet"):
            return
        self._grafik_gemeldet = True
        if sys.platform != "win32" or "--software" in sys.argv:
            QMessageBox.critical(self, APP_NAME, text)
            return
        m = QMessageBox.question(self, APP_NAME, "Die Grafikkarte stellt kein OpenGL 3.3 bereit. Soll das Programm mit "
                                                 "der langsameren Software-Darstellung neu starten?")
        if m == QMessageBox.Yes:
            os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            arg = [] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])]
            QProcess.startDetached(sys.executable, arg + ["--software"])
            self.close()

    # ------------------------------------------------------------------ Speichern
    def bild_speichern(self):
        im = (self.werk.ansicht if self.seiten.currentIndex() == 1 else self.ansicht).grabFramebuffer()
        p, _ = QFileDialog.getSaveFileName(self, "Bild speichern", os.path.join(self._ordner(), "Kiefer-Studio.png"),
                                           "PNG-Bild (*.png)")
        if p:
            if not p.lower().endswith(".png"):
                p += ".png"
            if im.save(p):
                self._melde(f"Bild gespeichert: {os.path.basename(p)}")
            else:
                QMessageBox.warning(self, APP_NAME, "Das Bild konnte dort nicht gespeichert werden.")

    def video_speichern(self):
        """Die gewählte Animation als MP4 oder MOV speichern."""
        if self._beschaeftigt or self.bew is None or self.seiten.currentIndex() != 0:
            return
        lief, self.laeuft = self.laeuft, False
        d = VideoDialog(self)
        d.exec()
        if d.fertig:
            QSettings().setValue("video_ordner", os.path.dirname(d.fertig))
            self._melde(f"Video gespeichert: {d.fertig}", T.TEAL)
        d.deleteLater()
        self.laeuft = lief
        self._uhr.restart()
        self._zeichnen(True)

    def werte_tabelle(self):
        v, k = self.v, self.fall.k
        mit = v.mit
        z = [["Kiefer-Studio-MK1", f"v{__version__}", "", ""], ["Wert", "Einheit", "Ohne Schiene", "Mit Schiene"]]

        def r(name, einheit, a, b, n=1):
            z.append([name, einheit, zahl(a, n).replace("−", "-"), zahl(b, n).replace("−", "-") if b is not None else ""])
        r("Beißkraft", "N", v.ohne.bisskraft, mit and mit.bisskraft)
        if mit:
            r("Bisshebung vorn", "mm", 0, v.hebung_front, 2)
            r("Bisshebung Backenzahn rechts", "mm", 0, v.hebung_molar[0], 2)
            r("Bisshebung Backenzahn links", "mm", 0, v.hebung_molar[1], 2)
            for n, x in zip(("seitlich (rechts +)", "vor (+) / zurück (-)"), v.schneide[:2]):
                r(f"Schneidezahnpunkt {n}", "mm", 0, x, 2)
        for i, s in enumerate(("rechts", "links")):
            r(f"Gelenkdruck {s}", "N", v.ohne.gelenkdruck[i], mit and mit.gelenkdruck[i])
            for j, a in enumerate(("seitlich", "vor/zurück", "hoch/tief")):
                r(f"Gelenkkopf {s} {a}", "mm", v.ohne.gelenkweg[i][j], mit and mit.gelenkweg[i][j], 2)
        for i, m in enumerate(k.muskeln):
            n = f"{m.name} {'rechts' if m.seite == 'R' else 'links'}"
            r(n + ": Kraft", "N", v.ohne.muskelkraft[i], mit and mit.muskelkraft[i])
            r(n + ": Aktivierung", "%", v.ohne.aktivierung[i] * 100, mit and mit.aktivierung[i] * 100)
            r(n + ": Länge", "mm", v.ohne.muskellaenge[i], mit and mit.muskellaenge[i], 2)
        a, b = v.ueberlastung("ohne"), v.ueberlastung("mit")
        if a is not None:
            r("Lockeres Zubeißen: Beißkraft", "N", v.locker_kraft, v.locker_kraft if b else None)
            for i, s in enumerate(("rechts", "links")):
                r(f"Lockeres Zubeißen: Mehrbelastung Kiefergelenk {s}", "%", a[1][i] * 100, b[1][i] * 100 if b else None)
            for i, m in enumerate(k.muskeln[:12]):
                r(f"Lockeres Zubeißen: Mehrbelastung {m.name} {'rechts' if m.seite == 'R' else 'links'}", "%",
                  a[0][i] * 100, b[0][i] * 100 if b else None)
        B = self.nacken_befunde()
        if B:
            a, b = B["ohne"], B.get("mit")
            r("Kiefer und Nacken: Beißkraft", "N", v.nacken_kraft, v.nacken_kraft if b else None)
            for i, s in enumerate(("rechts", "links")):
                r(f"Kiefer und Nacken: Anspannung Kaumuskeln {s}", "%", a.kau[i] * 100, b and b.kau[i] * 100)
                r(f"Kiefer und Nacken: Anspannung Halsmuskeln {s}", "%", a.hals[i] * 100, b and b.hals[i] * 100)
                r(f"Kiefer und Nacken: Zug am Hals {s}", "N", a.zug[i], b and b.zug[i])
            r("Kiefer und Nacken: Druck auf die Halswirbel", "N", a.druck, b and b.druck)
            for i, n in enumerate(NAMEN):
                for j, (was, e) in enumerate((("Versatz (rechts +)", "mm"), ("Neigung (rechts +)", "Grad"),
                                              ("Drehung (rechts +)", "Grad"))):
                    r(f"{n} {was}", e, a.weg[i, j], b and b.weg[i, j], 3)
        S = self.fall.schliff
        if S is not None and S.versionen:
            z[1][3] = f"Mit Schiene ({S.version.name})"
            z += [[]] + self.werk.werte_tabelle()
        return z

    def werte_speichern(self):
        p, _ = QFileDialog.getSaveFileName(self, "Werte speichern", os.path.join(self._ordner(), "Kiefer-Studio.csv"),
                                           "CSV-Tabelle (*.csv)")
        if not p:
            return
        if not p.lower().endswith(".csv"):
            p += ".csv"
        try:
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                f.write("\r\n".join(";".join(z) for z in self.werte_tabelle()) + "\r\n")
            self._melde(f"Werte gespeichert: {os.path.basename(p)}")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Die Datei konnte nicht gespeichert werden ({e.strerror}).")

    def _info(self):
        m = QMessageBox(self)
        m.setWindowTitle(f"{APP_NAME} · v{__version__}")
        m.setTextFormat(Qt.RichText)
        m.setText(f"<b>{APP_NAME}</b> · Version {__version__}<br><br>"
                  "Maus: links drehen · rechts verschieben · Rad zoomen · Doppelklick zurück<br>"
                  f"Leertaste: Animation anhalten/abspielen · M: Muskeln aus/ein · E: Kopf/Erweitert · {T.STRG}S: Bild speichern<br><br>"
                  f"Schiene schleifen: links arbeiten · rechts drehen · Mitte oder Umschalt verschieben · {T.STRG}Rad: "
                  f"Werkzeuggröße · {T.STRG}Z / {T.STRG}Y: rückgängig / wiederholen")
        m.setInformativeText(
            HINWEIS + "<br><br>Ob mit einer Schiene weniger gepresst wird, hängt von der Person ab und lässt sich nicht "
            "aus der Form berechnen. Dafür gibt es den Regler „Angenommene Entspannung“.<br><br>"
            "Kiefer → Nacken zeigt, wie sich einseitiger Muskelzug bis zu den Halswirbeln fortsetzen könnte. Das Mitspannen "
            "der Halsmuskeln ist gemessen, dauerhaft verschobene Halswirbel durch einen schiefen Biss sind nicht belegt.<br><br>"
            "Schädel und Muskeln: BodyParts3D, © The Database Center for Life Science, CC BY 4.0 (bearbeitet). "
            "Quellen der Muskelwerte: siehe README.<br><br>"
            "© 2026 Scorch1262. Freie Software: Du darfst das Programm unter den Bedingungen der "
            "<a href='https://www.gnu.org/licenses/gpl-3.0.html' style='color:%s'>GPL 3</a> nutzen, ändern und weitergeben. Ohne "
            "Gewährleistung. Der Lizenztext liegt als LICENSE bei, die Bausteine stehen in LIZENZEN.md." % T.TEAL)
        m.exec()

    def closeEvent(self, e):
        QSettings().setValue("fenster/geometrie", self.saveGeometry())
        self.takt.stop()
        if self.arbeiter is not None and self.arbeiter.isRunning():
            self.arbeiter.wait(8000)
        self._schliff_sichern()
        self.ansicht.aufraeumen()
        self.werk.ansicht.aufraeumen()
        super().closeEvent(e)


def dunkle_titelleiste(fenster):
    if sys.platform == "win32":
        try:
            import ctypes
            w = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(fenster.winId()), 20, ctypes.byref(w), 4)
        except Exception:                                                # noqa: BLE001
            pass
