"""Animation als Video speichern: MP4 oder MOV mit H.264, wie es Windows, macOS, Handys und PowerPoint abspielen.

Die Bilder entstehen einzeln in der gewünschten Größe, unabhängig vom Fenster und davon, wie schnell der Rechner ist."""
from __future__ import annotations

import os
import time
from fractions import Fraction

import numpy as np
from PySide6.QtCore import QSettings, QStandardPaths, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout)

from . import APP_NAME
from . import thema as T
from .bewegung import DAUER, LANG, PROGRAMME, kamerafahrt
from .export import name_pruefen, ordner_pruefen, pfad_lesen

GROESSEN = [("1920 × 1080 (Full HD)", 1920, 1080), ("1280 × 720 (klein)", 1280, 720), ("2560 × 1440 (fein)", 2560, 1440),
            ("3840 × 2160 (4K)", 3840, 2160), ("1080 × 1920 (Hochformat, Handy)", 1080, 1920),
            ("1080 × 1080 (quadratisch)", 1080, 1080)]
TEMPI = [("Normal", 1.0), ("Halbes Tempo", 0.5), ("Viertel Tempo", 0.25), ("Doppeltes Tempo", 2.0)]
VARIANTEN = [("Ohne Schiene", "ohne"), ("Mit Schiene", "mit"), ("Vergleich nebeneinander", "geteilt")]
ENDUNGEN = (".mp4", ".mov")


class VideoFehler(Exception):
    """Meldung, die so im Fenster stehen kann."""


class Schreiber:
    """Schreibt Bilder (Höhe × Breite × 4, BGRA) nacheinander in eine Videodatei.

    Geschrieben wird zuerst in eine Datei daneben; erst das fertige Video bekommt den richtigen Namen."""

    def __init__(self, pfad, breite, hoehe, fps=30):
        try:
            import av
        except ImportError as e:
            raise VideoFehler("Der Baustein für Videos (PyAV) fehlt in dieser Installation.") from e
        self.av, self.pfad = av, pfad
        stamm, endung = os.path.splitext(pfad)
        self.zwischen = f"{stamm}.unfertig{endung}"
        self.nr = 0
        self.ziel = None
        try:
            self.ziel = av.open(self.zwischen, "w", format={".mov": "mov"}.get(endung.lower(), "mp4"),
                                options={"movflags": "+faststart"})
            s = self.spur = self.ziel.add_stream("libx264", rate=Fraction(fps), options={"crf": "17", "preset": "medium"})
            s.width, s.height, s.pix_fmt = breite, hoehe, "yuv420p"
            c = s.codec_context
            # BT.709, eingeschränkter Bereich: so deuten alle Abspieler die Farben gleich
            c.color_primaries = c.color_trc = c.colorspace = c.color_range = 1
            self.ziel.start_encoding()                                   # öffnet die Datei – Fehler sollen gleich auffallen
        except (OSError, av.error.FFmpegError) as e:
            self.abbrechen()
            raise VideoFehler(f"Das Video konnte dort nicht angelegt werden ({getattr(e, 'strerror', None) or e}).") from e

    def bild(self, B):
        f = self.av.VideoFrame.from_ndarray(np.ascontiguousarray(B), format="bgra")
        f = f.reformat(format="yuv420p", dst_colorspace="ITU709", dst_color_range="MPEG")
        f.pts = self.nr
        self.nr += 1
        try:
            for p in self.spur.encode(f):
                self.ziel.mux(p)
        except (OSError, self.av.error.FFmpegError) as e:
            self.abbrechen()
            raise VideoFehler(f"Beim Schreiben ist ein Fehler aufgetreten ({getattr(e, 'strerror', None) or e}). "
                              "Ist auf dem Laufwerk noch Platz?") from e

    def fertig(self):
        try:
            for p in self.spur.encode(None):
                self.ziel.mux(p)
            self.ziel.close()
            self.ziel = None
            os.replace(self.zwischen, self.pfad)
        except (OSError, self.av.error.FFmpegError) as e:
            self.abbrechen()
            raise VideoFehler(f"Das Video konnte nicht gespeichert werden ({getattr(e, 'strerror', None) or e}). "
                              "Ist die Datei gerade in einem anderen Programm offen?") from e

    def abbrechen(self):
        if self.ziel is not None:
            try:
                self.ziel.close()
            except Exception:                                            # noqa: BLE001
                pass
            self.ziel = None
        try:
            os.remove(self.zwischen)
        except OSError:
            pass


def als_feld(im):
    """QImage (RGB32) als Feld Höhe × Breite × 4 in der Reihenfolge Blau, Grün, Rot, leer."""
    h, b = im.height(), im.width()
    return np.frombuffer(im.constBits(), np.uint8).reshape(h, im.bytesPerLine())[:, :4 * b].reshape(h, b, 4)


class Aufnahme:
    """Rechnet die Bilder einer Animation aus. einstellung: siehe VideoDialog.einstellung()."""

    def __init__(self, fenster, e):
        self.w, self.e = fenster, e
        dauer = DAUER[e["programm"]]
        self.laenge = dauer * e["laeufe"] / e["tempo"]
        self.zahl = max(1, int(round(self.laenge * e["fps"])))
        self.seite = fenster.fahrt_seite(e["variante"])
        # Schrift so groß wie im Fenster, aber mindestens auf eine 760 Einheiten hohe (bzw. breite) Fläche gerechnet
        self.skala = min(e["breite"], e["hoehe"]) / 760.0

    def bild(self, i):
        w, e = self.w, self.e
        t = i / e["fps"] * e["tempo"]
        a = w.ansicht
        kam = None
        if e["kamera"] == "fahrt":
            kam = kamerafahrt(t, self.seite)
        elif e["kamera"] == "drehen":
            kam = a.kam.vektor()
            kam[4] += 360.0 * i / self.zahl
        bilder, leg, zeilen = w.szene(e["programm"], e["variante"], t)
        im = a.standbild(e["breite"], e["hoehe"], self.skala, bilder, leg, zeilen, kam, e["schrift"])
        if im is None:
            raise VideoFehler("Die Grafikkarte kann Bilder in dieser Größe nicht zeichnen. Bitte eine kleinere Größe wählen.")
        return im


class VideoDialog(QDialog):
    """Einstellungen, Fortschritt und Abbrechen. Nach dem Schließen steht in .fertig der Pfad des Videos oder None."""

    def __init__(self, fenster):
        super().__init__(fenster)
        self.w = fenster
        self.fertig = None
        self.schreiber = self.aufnahme = None
        self.setWindowTitle(f"{APP_NAME} · Als Video speichern")
        self.setMinimumWidth(640)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(12)
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(9)
        g.setColumnStretch(1, 1)
        mit = fenster.v is not None and fenster.v.mit is not None
        self.c_prog = QComboBox()
        for s, n, _d in PROGRAMME:
            if s != "einsetzen" or mit:
                self.c_prog.addItem(LANG.get(s, n), s)
        self.c_prog.setCurrentIndex(max(0, self.c_prog.findData(fenster.prog.checkedButton().property("k"))))
        self.c_var = QComboBox()
        for n, s in VARIANTEN:
            if s == "ohne" or mit:
                self.c_var.addItem(n, s)
        self.c_var.setCurrentIndex(max(0, self.c_var.findData(fenster.var.checkedButton().property("k"))))
        self.c_kam = QComboBox()
        self.c_groesse = QComboBox()
        for n, b, h in GROESSEN:
            self.c_groesse.addItem(n, (b, h))
        self.c_tempo = QComboBox()
        for n, x in TEMPI:
            self.c_tempo.addItem(n, x)
        self.s_lauf = QSpinBox()
        self.s_lauf.setRange(1, 20)
        self.s_lauf.setButtonSymbols(QSpinBox.PlusMinus)
        self.s_lauf.setAccessibleName("Wiederholungen")
        self.c_fps = QComboBox()
        for n in (30, 60, 25):
            self.c_fps.addItem(f"{n} Bilder je Sekunde", n)
        self.h_schrift = QCheckBox("Beschriftung und Farbskala im Video zeigen")
        self.h_schrift.setChecked(True)
        for z, (n, w) in enumerate((("Animation", self.c_prog), ("Ansicht", self.c_var), ("Kamera", self.c_kam),
                                    ("Größe", self.c_groesse))):
            l = QLabel(n)
            l.setObjectName("gedaempft")
            w.setAccessibleName(n)
            g.addWidget(l, z, 0)
            g.addWidget(w, z, 1, 1, 2)
        l = QLabel("Ablauf")
        l.setObjectName("gedaempft")
        g.addWidget(l, 4, 0)
        h = QHBoxLayout()
        h.setSpacing(8)
        h.addWidget(self.s_lauf)
        l = QLabel("Durchläufe")
        h.addWidget(l)
        h.addWidget(self.c_tempo, 1)
        h.addWidget(self.c_fps, 1)
        g.addLayout(h, 4, 1, 1, 2)
        g.addWidget(self.h_schrift, 5, 1, 1, 2)
        l = QLabel("Format")
        l.setObjectName("gedaempft")
        g.addWidget(l, 6, 0)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.art = QButtonGroup(self)
        self.art.setExclusive(True)
        endung = QSettings().value("video_endung", ".mp4")
        for i, (n, tipp) in enumerate((("MP4", "Läuft überall: Windows, macOS, Handy, Browser, PowerPoint"),
                                       ("MOV", "QuickTime-Datei, gleiche Bildqualität"))):
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(ENDUNGEN[i] == endung)
            b.setAutoDefault(False)
            b.setToolTip(tipp)
            self.art.addButton(b, i)
            h.addWidget(b)
        if self.art.checkedId() < 0:
            self.art.button(0).setChecked(True)
        self.art.idClicked.connect(self._geaendert)
        h.addStretch(1)
        g.addLayout(h, 6, 1, 1, 2)
        l = QLabel("Speicherort")
        l.setObjectName("gedaempft")
        g.addWidget(l, 7, 0)
        o = QSettings().value("video_ordner", "")
        if not o or not os.path.isdir(o):
            o = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation) or os.path.expanduser("~")
            o = o if os.path.isdir(o) else os.path.expanduser("~")
        self.e_ordner = QLineEdit(os.path.normpath(o))
        self.e_ordner.setObjectName("eingabe")
        self.e_ordner.setAccessibleName("Speicherort")
        self.e_ordner.setToolTip("Der Pfad lässt sich frei eintippen oder einfügen, auch mit Dateinamen.")
        self.e_ordner.textChanged.connect(self._geaendert)
        self.e_ordner.editingFinished.connect(self._aufteilen)
        g.addWidget(self.e_ordner, 7, 1)
        self.b_ordner = QPushButton("Durchsuchen …")
        self.b_ordner.setAutoDefault(False)
        self.b_ordner.clicked.connect(self._durchsuchen)
        g.addWidget(self.b_ordner, 7, 2)
        l = QLabel("Dateiname")
        l.setObjectName("gedaempft")
        g.addWidget(l, 8, 0)
        self.e_name = QLineEdit()
        self.e_name.setObjectName("eingabe")
        self.e_name.setAccessibleName("Dateiname")
        self.e_name.textEdited.connect(lambda: setattr(self, "_von_hand", True))
        self.e_name.textChanged.connect(self._geaendert)
        g.addWidget(self.e_name, 8, 1)
        self.l_endung = QLabel(endung)
        self.l_endung.setObjectName("wert")
        g.addWidget(self.l_endung, 8, 2)
        v.addLayout(g)
        self.l_hinweis = QLabel()
        self.l_hinweis.setWordWrap(True)
        self.l_hinweis.setMinimumHeight(20)
        v.addWidget(self.l_hinweis)
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.balken.setRange(0, 1000)
        v.addWidget(self.balken)
        h = QHBoxLayout()
        h.addStretch(1)
        self.b_ab = QPushButton("Abbrechen")
        self.b_ab.setAutoDefault(False)
        self.b_ab.clicked.connect(self.reject)
        h.addWidget(self.b_ab)
        self.b_ok = QPushButton("Video speichern")
        self.b_ok.setObjectName("haupt")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self._los)
        h.addWidget(self.b_ok)
        v.addLayout(h)
        self.felder = [self.c_prog, self.c_var, self.c_kam, self.c_groesse, self.c_tempo, self.s_lauf, self.c_fps,
                       self.h_schrift, *self.art.buttons(), self.e_ordner, self.b_ordner, self.e_name, self.b_ok]
        self._von_hand = False
        self.c_prog.currentIndexChanged.connect(self._programm)
        for c in (self.c_var, self.c_kam, self.c_groesse, self.c_tempo, self.c_fps):
            c.currentIndexChanged.connect(self._geaendert)
        self.s_lauf.valueChanged.connect(self._geaendert)
        self.takt = QTimer(self)
        self.takt.setInterval(0)
        self.takt.timeout.connect(self._schritt)
        self._programm()

    # ------------------------------------------------------------------ Eingaben
    def _programm(self, *_):
        p = self.c_prog.currentData()
        self.c_var.setEnabled(p != "einsetzen")
        self.c_kam.blockSignals(True)
        self.c_kam.clear()
        if p == "nacken":
            self.c_kam.addItem("Fahrt: Zähne, Kaumuskeln, Nacken, Wirbel", "fahrt")
        self.c_kam.addItem("Beide Seiten von der Seite" if p == "ueberlastung" else "Wie jetzt im Fenster", "fest")
        self.c_kam.addItem("Eine Runde um das Modell", "drehen")
        if p == "nacken" and not self.w.h_fahrt.isChecked():
            self.c_kam.setCurrentIndex(1)
        self.c_kam.blockSignals(False)
        self._geaendert()

    def einstellung(self):
        b, h = self.c_groesse.currentData()
        return dict(programm=self.c_prog.currentData(), variante=self.c_var.currentData(), kamera=self.c_kam.currentData(),
                    breite=b, hoehe=h, tempo=self.c_tempo.currentData(), laeufe=self.s_lauf.value(),
                    fps=self.c_fps.currentData(), schrift=self.h_schrift.isChecked())

    def endung(self):
        return ENDUNGEN[max(self.art.checkedId(), 0)]

    def pfad(self):
        o, n = pfad_lesen(self.e_ordner.text()), self.e_name.text().strip()
        if n.lower().endswith(ENDUNGEN):
            n = n[:-4]
        if o.lower().endswith(ENDUNGEN) and not os.path.isdir(o):        # noch nicht aufgeteilt
            o, d = os.path.split(o)
            n = d[:-4]
        return o, n

    def _aufteilen(self):
        """Ein eingefügter Pfad mit Dateinamen (….mp4) wird auf die Felder verteilt."""
        p = pfad_lesen(self.e_ordner.text())
        if p.lower().endswith(ENDUNGEN) and not os.path.isdir(p):
            ordner, name = os.path.split(p)
            self.art.button(ENDUNGEN.index(p[-4:].lower())).setChecked(True)
            self._von_hand = True
            self.e_name.setText(name[:-4])
            self.e_ordner.setText(ordner)

    def _durchsuchen(self):
        start = self.pfad()[0]
        while start and not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        o = QFileDialog.getExistingDirectory(self, "Speicherort wählen", start)
        if o:
            self.e_ordner.setText(os.path.normpath(o))

    def _geaendert(self, *_):
        e = self.einstellung()
        self.l_endung.setText(self.endung())
        if not self._von_hand:
            n = self.c_prog.currentText().replace(" → ", "_").replace(" ", "_")
            if e["programm"] != "einsetzen":
                n += {"ohne": "_ohne_Schiene", "mit": "_mit_Schiene", "geteilt": "_Vergleich"}[e["variante"]]
            self.e_name.blockSignals(True)
            self.e_name.setText(n)
            self.e_name.blockSignals(False)
        o, n = self.pfad()
        fehler, hinweis = ordner_pruefen(o)
        fehler = fehler or name_pruefen(n)
        s = DAUER[e["programm"]] * e["laeufe"] / e["tempo"]
        text = f"Länge {s:.0f} Sekunden." if s >= 10 else f"Länge {s:.1f} Sekunden.".replace(".", ",", 1)
        if not fehler and os.path.exists(os.path.join(o, n + self.endung())):
            hinweis = "Diese Datei gibt es schon, sie wird ersetzt."
        self.l_hinweis.setText(fehler or f"{text} {hinweis}")
        self.l_hinweis.setStyleSheet(f"color: {T.ROT if fehler else T.AMBER if hinweis else T.GEDAEMPFT};")
        self.b_ok.setEnabled(not fehler)

    # ------------------------------------------------------------------ Aufnehmen
    def _los(self):
        self._aufteilen()
        self._geaendert()
        if not self.b_ok.isEnabled():
            return
        o, n = self.pfad()
        try:
            os.makedirs(o, exist_ok=True)
            e = self.einstellung()
            self.w.animation_waehlen(e["programm"], e["variante"])       # Fenster und Video zeigen dasselbe
            self.aufnahme = Aufnahme(self.w, e)
            self.schreiber = Schreiber(os.path.join(o, n + self.endung()), e["breite"], e["hoehe"], e["fps"])
        except (OSError, VideoFehler) as x:
            self._ende(str(x) if isinstance(x, VideoFehler) else f"Der Ordner konnte nicht angelegt werden ({x.strerror}).")
            return
        QSettings().setValue("video_endung", self.endung())
        for f in self.felder:
            f.setEnabled(False)
        self.nr, self.start = 0, time.time()
        self.l_hinweis.setStyleSheet(f"color: {T.TEXT};")
        self.takt.start()

    def _schritt(self):
        """Ein Bild je Durchgang, damit das Fenster bedienbar bleibt."""
        a = self.aufnahme
        try:
            self.schreiber.bild(als_feld(a.bild(self.nr)))
            self.nr += 1
            if self.nr >= a.zahl:
                self.takt.stop()
                self.schreiber.fertig()
                self.fertig, self.schreiber = self.schreiber.pfad, None
                self.accept()
                return
        except VideoFehler as e:
            self._ende(str(e))
            return
        self.balken.setValue(int(1000 * self.nr / a.zahl))
        if self.nr % 5 == 0:
            rest = (time.time() - self.start) / self.nr * (a.zahl - self.nr)
            self.l_hinweis.setText(f"Bild {self.nr} von {a.zahl} · noch etwa "
                                   + (f"{rest / 60:.0f} min" if rest > 90 else f"{max(1, rest):.0f} s"))

    def _ende(self, fehler):
        self.takt.stop()
        if self.schreiber is not None:
            self.schreiber.abbrechen()
            self.schreiber = None
        self.w.ansicht.video_ende()
        for f in self.felder:
            f.setEnabled(True)
        self.c_var.setEnabled(self.c_prog.currentData() != "einsetzen")
        self.balken.setValue(0)
        self._geaendert()
        if fehler:
            self.l_hinweis.setText(fehler)
            self.l_hinweis.setStyleSheet(f"color: {T.ROT};")

    def done(self, r):
        """Auch beim Schließen mitten in der Aufnahme: angefangene Datei entfernen."""
        self.takt.stop()
        if self.schreiber is not None:
            self.schreiber.abbrechen()
            self.schreiber = None
        self.w.ansicht.video_ende()
        super().done(r)
