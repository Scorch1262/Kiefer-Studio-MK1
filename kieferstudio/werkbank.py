"""Bereich „Schiene schleifen“: Schiene bearbeiten, Versionen verwalten, mit dem Original vergleichen, messen."""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import APP_NAME
from . import thema as T
from .ansicht3d import Ansicht3D, Bild, Objekt
from .bausteine import Karte, Kennzahl, zahl
from .netz import eckpunkt_normalen, schreibe_stl
from .schleifen import DICKE_MAX, SPUR, querschnitt

GRUND = (0.60, 0.72, 0.78)                                               # unveränderte Schiene
ABTRAG = [(0.0, (1.00, 0.90, 0.50)), (0.33, (1.00, 0.62, 0.22)), (0.66, (0.94, 0.24, 0.20)), (1.0, (0.52, 0.06, 0.34))]
DICKE = [(0.0, (0.90, 0.16, 0.18)), (0.25, (1.00, 0.48, 0.22)), (0.5, (1.00, 0.84, 0.42)), (0.75, (0.36, 0.80, 0.68)),
         (1.0, (0.36, 0.58, 0.80))]
KONTAKT = [(0.0, (1.00, 0.16, 0.14)), (0.12, (1.00, 0.72, 0.30)), (0.34, (0.21, 0.82, 0.73)), (0.60, GRUND)]
SKALEN = (0.3, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0)

WERKZEUGE = [
    ("ansehen", "Ansehen", "Nur drehen und schauen, nichts verändern"),
    ("messen", "Messen", "Stelle anklicken: zeigt, wie viel dort abgeschliffen werden muss"),
    ("schleifen", "Schleifen", "Material mit weichem Rand abtragen. Ein Strich nimmt überall höchstens den eingestellten "
                               "Abtrag weg, auch wenn man mehrmals über dieselbe Stelle fährt."),
    ("plan", "Plan schleifen", "Alles abtragen, was über einer Ebene liegt. Die Ebene beginnt an der höchsten Stelle "
                               "unter dem Werkzeug, um den Abtrag tiefer. Auf der Kaufläche liegt sie parallel zur "
                               "Bissebene."),
    ("glaetten", "Glätten", "Kanten und Riefen glätten"),
    ("zurueck", "Zurückholen", "Abgetragenes Material bis zum Original wieder auftragen"),
]
SCHLEIFER = {"schleifen", "plan", "glaetten", "zurueck"}


def verlauf(x, stufen):
    x = np.asarray(x, float)
    s = [a for a, _ in stufen]
    return np.stack([np.interp(x, s, [f[k] for _, f in stufen]) for k in range(3)], -1)


# --------------------------------------------------------------------------- 3D-Ansicht zum Bearbeiten
class SchleifAnsicht(Ansicht3D):
    braucht_version = Signal()              # Strich auf dem Original begonnen
    strich_fertig = Signal()
    gemessen = Signal(int)                  # Eckpunkt
    schwebt = Signal(object)                # Treffer unter dem Mauszeiger oder None
    groesse = Signal(int)                   # Strg + Mausrad
    ABSTAND = 25, 420

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setAccessibleName("3D-Ansicht der Schiene")
        self.setMouseTracking(True)
        self.schliff = None
        self.M, self.rahmen = np.eye(4), np.eye(3)
        self.E = self.EN = None             # jetzige Ecken und Normalen (Dateikoordinaten)
        self.werkzeug = "schleifen"
        self.radius, self.tiefe, self.dicke, self.schutz = 2.0, 0.2, 0.5, True
        self.modus, self.farbart = "version", "abtrag"
        self.skala = SKALEN[0]
        self.kontaktwert = None             # Funktion (Ecken, Normalen, Nummern) -> Abstand zu den Gegenzähnen
        self.punkt_wahl = -1
        self._werk = self._orig = self._gegen = None
        self._rest = None
        self._ueber = None
        self._strich = False
        self.sicht = {"werkstueck": 1.0, "original": 0.62, "gegenkiefer": 0.0}
        self.bilder = [Bild()]

    # ------------------------------------------------------------------ Inhalt
    def setze(self, schliff, M, rahmen, gegen=None):
        """gegen: (Netz der Gegenzähne in Schädelkoordinaten, Lage 4x4) oder None."""
        self.schliff, self.M, self.rahmen = schliff, M, rahmen
        self._ueber = None
        if schliff is None:
            self._werk = self._orig = self._gegen = None
            self.setze_objekte([])
            self.legende = None
            return
        k = schliff.k
        weiss = dict(farbe=(1.0, 0, 0), farbe2=(0, 1.0, 0), farbe3=(0, 0, 1.0))      # p enthält die Farbe selbst
        self._werk = Objekt("werkstueck", "werkstueck", "fest", k.V.copy(), k.F, k.N.copy(), None,
                            p=np.tile(np.float32(GRUND), (k.n, 1)), glanz=0.45, innen=0.8, eigen=0.22, M=M, **weiss)
        self._orig = Objekt("original", "original", "fest", k.V, np.zeros((0, 3), np.int32), k.N, None,
                            p=np.tile(np.float32(ABTRAG[0][1]), (k.n, 1)), glanz=0.3, innen=0.9, eigen=0.7, M=M, **weiss)
        o = [self._werk, self._orig]
        self._gegen = None
        if gegen is not None:
            n, L = gegen
            self._gegen = Objekt("gegenkiefer", "gegenkiefer", "fest", n.V, n.F, n.N, None, farbe=(0.93, 0.90, 0.84),
                                 glanz=0.3, M=L)
            o.append(self._gegen)
        self.setze_objekte(o)
        self.version_neu()

    def setze_lage(self, M, rahmen):
        self.M, self.rahmen = M, rahmen
        for o in (self._werk, self._orig):
            if o is not None:
                o.M = M
        self.update()

    def version_neu(self):
        """Andere Version gewählt oder viele Stellen geändert: alles neu einfärben."""
        if self.schliff is None:
            return
        k, v = self.schliff.k, self.schliff.version
        self.E = k.V.astype(np.float64) + v.d
        self.EN = eckpunkt_normalen(self.E, k.F).astype(np.float64)
        self.neu_einfaerben(True)

    def neu_einfaerben(self, form=False):
        if self.schliff is None:
            return
        k, v = self.schliff.k, self.schliff.version
        self.skala = next((s for s in SKALEN if v.abtrag.max() <= s * 1.02), SKALEN[-1])
        self._rest = self.schliff.restdicke() if self.farbart == "dicke" else None
        ort = normale = None
        if form:
            ort, normale = (k.V, k.N) if self.modus == "original" else (self.E, self.EN)
        self.auffrischen(self._werk, None, ort, normale, self._farben())
        if self.modus == "beide":
            self.auffrischen(self._orig, farbe=self._schicht())
        self._huelle()
        self._legende_setzen()

    def _farben(self, i=None):
        v, k = self.schliff.version, self.schliff.k
        i = np.arange(k.n) if i is None else i
        aus = np.tile(GRUND, (len(i), 1))
        if self.farbart == "abtrag" and self.modus != "beide":
            a = v.abtrag[i]
            m = a > SPUR
            # die ersten Hundertstel weich einblenden
            t = np.clip(a[m] / 0.03, 0, 1)[:, None]
            aus[m] = aus[m] * (1 - t) + verlauf(a[m] / self.skala, ABTRAG) * t
        elif self.farbart == "dicke" and self._rest is not None:
            aus = verlauf(self._rest[i] / 4.0, DICKE)
        elif self.farbart == "kontakt" and self.kontaktwert is not None:
            g = self.kontaktwert(self.E[i], self.EN[i])
            m = np.isfinite(g)
            aus[m] = verlauf(np.maximum(g[m], 0), KONTAKT)
        return aus.astype(np.float32)

    def _schicht(self, i=None):
        """Farbe der Schicht, die weg muss (Original über der Version): nach ihrer Dicke."""
        a = self.schliff.version.abtrag
        return verlauf((a if i is None else a[i]) / self.skala, ABTRAG).astype(np.float32)

    def _huelle(self):
        """Original als durchscheinende Hülle – nur dort, wo Material fehlt."""
        if self.modus == "beide":
            k = self.schliff.k
            F = k.F[(self.schliff.version.abtrag > SPUR)[k.F].any(1)]
        else:
            F = np.zeros((0, 3), np.int32)
        if len(F) or len(self._orig.F):
            self.auffrischen(self._orig, dreiecke=F)

    def _legende_setzen(self):
        if self.farbart == "abtrag":
            s = self.skala
            self.legende = ("Abzuschleifen", [(verlauf(x, ABTRAG), t) for x, t in
                                              ((0, "0"), (.33, None), (.5, f"{zahl(s / 2, 2 if s < 1 else 1)}"), (.66, None),
                                               (1, f"{zahl(s)} mm"))])
        elif self.farbart == "dicke":
            self.legende = ("Materialdicke", [(verlauf(x, DICKE), t) for x, t in
                                              ((0, "0"), (.25, None), (.5, "2 mm"), (.75, None), (1, "4 mm"))])
        elif self.farbart == "kontakt":
            self.legende = ("Abstand zu Gegenzähnen", [(verlauf(x * 0.6, KONTAKT), t) for x, t in
                                                       ((0, "Kontakt"), (.2, None), (.4, None), (.6, None), (1, "0,6 mm"))])
        else:
            self.legende = None

    # ------------------------------------------------------------------ Treffer unter der Maus
    def treffer(self, pos):
        """Stelle der Schiene unter dem Mauszeiger (dict) oder None."""
        if self.schliff is None or not getattr(self, "_teile", None):
            return None
        k = self.schliff.k
        P = k.V if self.modus == "original" else self.E
        VP = self._teile[0][4] @ self.M
        W, H = self.width(), self.height()
        w = P @ VP[3, :3] + VP[3, 3]
        x = ((P @ VP[0, :3] + VP[0, 3]) / w * 0.5 + 0.5) * W - pos.x()
        y = (0.5 - (P @ VP[1, :3] + VP[1, 3]) / w * 0.5) * H - pos.y()
        r = 2.5 * H / (2 * np.tan(np.radians(12)) * w.min()) + 2
        nah = np.nonzero((np.abs(x) < r) & (np.abs(y) < r))[0]
        if not len(nah):
            return None
        t = k.dreiecke_an(nah)
        f = k.F[t]
        ax, ay, bx, by, cx, cy = x[f[:, 0]], y[f[:, 0]], x[f[:, 1]], y[f[:, 1]], x[f[:, 2]], y[f[:, 2]]
        n = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        n = np.where(np.abs(n) > 1e-12, n, np.inf)
        l1 = (bx * cy - cx * by) / n
        l2 = (cx * ay - ax * cy) / n
        L = np.stack([l1, l2, 1 - l1 - l2], 1)
        drin = np.isfinite(n) & (L.min(1) >= -1e-6)
        if not drin.any():
            return None
        f, L = f[drin], L[drin] / w[f[drin]]
        tiefe = 1 / L.sum(1)
        j = int(np.argmin(tiefe))
        l, f = L[j] * tiefe[j], f[j]
        nn = l @ self.EN[f]
        return dict(ecke=int(f[np.argmax(l)]), ecken=f, l=l, ort=l @ self.E[f], normale=nn / (np.linalg.norm(nn) + 1e-12),
                    abtrag=float(l @ self.schliff.version.abtrag[f]))

    # ------------------------------------------------------------------ Maus
    def mousePressEvent(self, e):
        self._maus = e.position()
        self._vz = 1
        self._kamtimer.stop()
        if e.button() != Qt.LeftButton or e.modifiers() & Qt.ShiftModifier or self.werkzeug == "ansehen":
            return
        t = self.treffer(e.position())
        if t is None:
            return
        self._maus = None
        if self.werkzeug == "messen":
            self.gemessen.emit(t["ecke"])
            return
        if self.schliff.aktiv is None:
            self.braucht_version.emit()
            if self.schliff.aktiv is None:
                return
        self._strich = True
        self.schliff.beginne(self.werkzeug, self.radius, self.tiefe, self.dicke, self.schutz, self.rahmen[2])
        self._werkzeug_an(t)

    def _werkzeug_an(self, t):
        k = self.schliff.k
        i = self.schliff.bewege(t["ort"], t["normale"], self.E, self.EN)
        if not len(i):
            return
        b = k.normalen_an(self.E, self.EN, i)
        if self._rest is not None:
            self._rest[i] = self.schliff.restdicke(i)
        form = self.modus != "original"
        self.auffrischen(self._werk, b, self.E[b] if form else None, self.EN[b] if form else None, self._farben(b))
        if self.modus == "beide":
            self.auffrischen(self._orig, b, farbe=self._schicht(b))
        self._huelle()

    def mouseMoveEvent(self, e):
        if self._strich:
            t = self.treffer(e.position())
            if t is not None:
                self._werkzeug_an(t)
                t["abtrag"] = float(t["l"] @ self.schliff.version.abtrag[t["ecken"]])
            self._setze_ueber(t, e.position())
            return
        if e.buttons() and self._maus is not None:
            d = e.position() - self._maus
            self._maus = e.position()
            if e.buttons() & Qt.MiddleButton or e.modifiers() & Qt.ShiftModifier:
                _, r, o = self.kam.achsen()
                k = self.kam.abstand * 2 * np.tan(np.radians(12)) / max(self.height(), 1)
                self.kam.ziel += (-r * d.x() + o * d.y()) * k
            else:
                self.kam.gier += d.x() * 0.35
                self.kam.nick = float(np.clip(self.kam.nick + d.y() * 0.35, -89, 89))
            self._ueber = None
            self.update()
            return
        self._setze_ueber(self.treffer(e.position()), e.position())

    def _setze_ueber(self, t, pos):
        vorher, self._ueber = self._ueber, None if t is None else dict(t, pos=pos)
        self.schwebt.emit(self._ueber)
        if t is not None or vorher is not None:
            self.update()

    def mouseReleaseEvent(self, e):
        self._maus = None
        if self._strich and e.button() == Qt.LeftButton:
            self._strich = False
            if len(self.schliff.beende()):
                self.neu_einfaerben()
                self.strich_fertig.emit()

    def mouseDoubleClickEvent(self, e):
        if self.werkzeug == "ansehen" and e.button() == Qt.LeftButton:
            self.blick("kauflaeche")
        else:
            self.mousePressEvent(e)

    def leaveEvent(self, e):
        if not self._strich:
            self._setze_ueber(None, None)
        super().leaveEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.groesse.emit(1 if e.angleDelta().y() > 0 else -1)
        else:
            super().wheelEvent(e)

    # ------------------------------------------------------------------ Kamera
    def _mitte(self):
        k = self.schliff.k
        p = 0.5 * (k.V.min(0) + k.V.max(0)).astype(float)
        return self.M[:3, :3] @ p + self.M[:3, 3]

    def blick(self, schluessel, sofort=False):
        if self.schliff is None:
            return
        unten = self.M[:3, :3] @ self.rahmen[2] @ np.array([0, 0, 1.0]) < 0          # Kaufläche schaut nach unten
        von_oben, von_unten = (180, 80), (0, -80)
        g, n = {"kauflaeche": von_unten if unten else von_oben, "zahnseite": von_oben if unten else von_unten,
                "vorn": (0, 0), "rechts": (90, 0), "links": (-90, 0), "hinten": (180, 0),
                "schraeg": (40, -38 if unten else 38)}[schluessel]
        self._fahre(np.array([*self._mitte(), 175.0, g, n]), sofort)

    def zeige_punkt(self, i):
        """Kamera auf einen Eckpunkt richten."""
        k = self.schliff.k
        p = self.M[:3, :3] @ k.V[i] + self.M[:3, 3]
        n = self.M[:3, :3] @ k.glatt[i]
        g = np.degrees(np.arctan2(n[0], n[1])) if np.hypot(n[0], n[1]) > 0.25 else self.kam.gier
        nick = float(np.clip(np.degrees(np.arcsin(np.clip(n[2], -1, 1))), -80, 80))
        self._fahre(np.array([*p, min(self.kam.abstand, 110.0), g, nick]), False)

    def _fahre(self, v, sofort):
        a = self.kam.vektor()
        v[4] = a[4] + (v[4] - a[4] + 180) % 360 - 180                    # kürzester Weg
        self._ueber = None
        if sofort:
            self.kam.setzen(v)
            self.update()
            return
        self._von, self._ziel = a, v
        self._uhr.start()
        self._kamtimer.start()

    # ------------------------------------------------------------------ Überlagerung
    def _ueberlagern(self, p):
        S = self.schliff
        if S is not None and self._teile:
            zu = self.kam.achsen()[0] @ self.M[:3, :3]
            marken = []
            for nr, i in enumerate(S.messpunkte):
                if self.EN[i] @ zu < 0.05:
                    continue                                             # liegt auf der abgewandten Seite
                P = S.k.V if self.modus == "original" else self.E
                q = self.M[:3, :3] @ P[i] + self.M[:3, 3]
                fw = T.AMBER if nr == self.punkt_wahl else T.TEXT
                marken.append((q, f"{nr + 1}: {zahl(S.version.abtrag[i], 2)} mm", fw))
            self.bilder[0].marken = marken
        super()._ueberlagern(p)
        t = self._ueber
        if S is None or t is None or not self._teile or self._kamtimer.isActive():
            return
        ring = self.werkzeug in SCHLEIFER
        if ring:
            n = t["normale"]
            a = np.cross(n, [1.0, 0, 0] if abs(n[0]) < 0.8 else [0, 1.0, 0])
            a /= np.linalg.norm(a)
            b = np.cross(n, a)
            w = np.linspace(0, 2 * np.pi, 49)
            K = t["ort"] + self.radius * (np.cos(w)[:, None] * a + np.sin(w)[:, None] * b) + n * 0.05
            K = np.hstack([K, np.ones((49, 1))]) @ (self._teile[0][4] @ self.M).T
            pkt = QPolygonF([QPointF((x / q * .5 + .5) * self.width(), (.5 - y / q * .5) * self.height())
                             for x, y, _, q in K])
            p.setBrush(Qt.NoBrush)
            for fw, br in ((T.farbe(T.FELD, 150), 3.4), (QColor(T.AMBER if self._strich else T.TEXT), 1.5)):
                p.setPen(QPen(fw, br))
                p.drawPolyline(pkt)
        self._schild(p, t)

    def _schild(self, p, t):
        """Kleines Schild neben dem Mauszeiger mit Abtrag und Restdicke."""
        rest = float(self.schliff.restdicke([t["ecke"]])[0])
        zeilen = [(f"{zahl(t['abtrag'], 2)} mm abschleifen" if t["abtrag"] > SPUR else "unverändert",
                   T.AMBER if t["abtrag"] > SPUR else T.TEXT),
                  (f"Material {zahl(rest, 2) if rest < DICKE_MAX else 'über 12'} mm", T.GEDAEMPFT)]
        if self.werkzeug in SCHLEIFER and self.schutz and self.schliff.k.innen[t["ecke"]]:
            zeilen.append(("Zahnseite – geschützt", T.TEAL))
        elif self._strich and self.schliff.an_grenze:
            zeilen.append(("Mindestdicke erreicht", T.ROT))
        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        b = max(fm.horizontalAdvance(z) for z, _ in zeilen) + 20
        h = 18 * len(zeilen) + 8
        x, y = t["pos"].x() + 26, t["pos"].y() + 22
        if x + b > self.width() - 12:
            x = t["pos"].x() - 26 - b
        if y + h > self.height() - 12:
            y = t["pos"].y() - 22 - h
        p.setPen(QPen(QColor(T.LINIE2), 1))
        p.setBrush(T.farbe(T.KARTE, 235))
        p.drawRoundedRect(QRectF(x, y, b, h), 5, 5)
        for i, (z, fw) in enumerate(zeilen):
            p.setPen(QColor(fw))
            p.drawText(QRectF(x + 10, y + 4 + 18 * i, b, 18), Qt.AlignLeft | Qt.AlignVCenter, z)


# --------------------------------------------------------------------------- Querschnitt
class SchnittBild(QWidget):
    """Querschnitt durch die Schiene an einer Stelle: Original und Version übereinander."""

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setFixedHeight(196)
        self.setAccessibleName("Querschnitt")
        self.leeren()

    def leeren(self):
        self.o = self.v = self.weg = None
        self.titel = ""
        self.update()

    def setze(self, original, version, weg, titel):
        """original/version: Strecken (n, 2, 2) in mm um die Stelle, weg: Strecken Original -> Version."""
        self.o, self.v, self.weg, self.titel = original, version, weg, titel
        # Schnitt mittig zeigen, die Messstelle bleibt dabei immer im Bild
        q = original.reshape(-1, 2)
        q = q[np.linalg.norm(q, axis=1) < 12]
        m = 0.5 * (q.min(0) + q.max(0)) if len(q) else np.zeros(2)
        self.mitte = np.clip(m, [-7.0, -3.0], [7.0, 3.0])
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        p.setPen(QPen(QColor(T.LINIE), 1))
        p.setBrush(QColor(T.FELD))
        p.drawRoundedRect(QRectF(.5, .5, W - 1, H - 1), 5, 5)
        f = QFont(self.font())
        f.setPointSizeF(8)
        p.setFont(f)
        if self.o is None:
            p.setPen(QColor(T.GEDAEMPFT))
            p.drawText(QRectF(14, 0, W - 28, H), Qt.AlignCenter | Qt.TextWordWrap,
                       "Mit „Messen“ eine Stelle anklicken oder eine Zeile der Tabelle wählen")
            return
        p.setClipRect(QRectF(1, 1, W - 2, H - 2))
        k = 14.0                                                         # Pixel je mm
        x0, y0 = W / 2 - self.mitte[0] * k, H / 2 + self.mitte[1] * k
        ort = lambda q: QPointF(x0 + q[0] * k, y0 - q[1] * k)             # noqa: E731
        for i in range(-20, 21):
            p.setPen(QPen(QColor(T.LINIE if i % 5 else T.LINIE2), 0.6))
            p.drawLine(QPointF(x0 + i * k, 0), QPointF(x0 + i * k, H))
            p.drawLine(QPointF(0, y0 + i * k), QPointF(W, y0 + i * k))
        p.setPen(QPen(T.farbe(T.ROT, 95), 4, Qt.SolidLine, Qt.FlatCap))
        for a, b in self.weg:
            p.drawLine(ort(a), ort(b))
        for s, fw, br in ((self.o, T.AMBER, 1.3), (self.v, T.TEAL, 2.0)):
            p.setPen(QPen(QColor(fw), br))
            for a, b in s:
                p.drawLine(ort(a), ort(b))
        p.setPen(QPen(QColor(T.TEXT), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ort((0, 0)), 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(T.farbe(T.FELD, 215))
        p.drawRect(QRectF(1, 1, W - 2, 22))
        p.drawRect(QRectF(1, H - 23, W - 2, 22))
        p.setClipping(False)
        p.setPen(QColor(T.TEXT))
        p.drawText(QRectF(8, 4, W - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, self.titel)
        x = 8
        for t, fw in (("Original", T.AMBER), ("Version", T.TEAL), ("Abtrag", T.ROT)):
            p.setPen(QColor(fw))
            p.drawText(QRectF(x, H - 20, 80, 16), Qt.AlignLeft | Qt.AlignVCenter, t)
            x += p.fontMetrics().horizontalAdvance(t) + 12
        p.setPen(QColor(T.GEDAEMPFT))
        p.drawText(QRectF(W - 150, H - 20, 142, 16), Qt.AlignRight | Qt.AlignVCenter, "Kästchen = 1 mm")


def tabelle(spalten, breiten, tipp=""):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(spalten)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(23)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.setToolTip(tipp)
    h = t.horizontalHeader()
    h.setHighlightSections(False)
    h.setMinimumSectionSize(20)
    for i, b in enumerate(breiten):
        h.setSectionResizeMode(i, QHeaderView.Stretch if b is None else QHeaderView.Fixed)
        if b is not None:
            t.setColumnWidth(i, b)
        t.horizontalHeaderItem(i).setTextAlignment(Qt.AlignVCenter | (Qt.AlignLeft if i == 0 or b is None else Qt.AlignRight))
    return t


def zelle(text, rechts=True, farbe=None):
    z = QTableWidgetItem(text)
    z.setTextAlignment(Qt.AlignVCenter | (Qt.AlignRight if rechts else Qt.AlignLeft))
    if farbe:
        z.setForeground(QColor(farbe))
    return z


def wirkungstabelle():
    """Vergleich aller Versionen im Schädelmodell. Klick auf eine Zeile wählt die Version."""
    return tabelle(["Version", "Biss mm", "Muskeln", "Gelenke", "R | L"], [None, 51, 52, 51, 54],
                   "Wirkung im Schädelmodell gegenüber „ohne Schiene“:\nBiss – so weit hält die Schiene den Biss "
                   "vorn offen\nMuskeln, Gelenke – Änderung von Muskelkraft und Gelenkdruck\nR | L – Verteilung der Beißkraft "
                   "auf rechte und linke Seite\n\nZeile anklicken: Version im Modell zeigen")


# --------------------------------------------------------------------------- Bereich
class Werkbank(QWidget):
    form_neu = Signal()                     # Form der aktiven Version geändert
    version_neu = Signal(object)            # andere Version gewählt (None = Original)
    liste_neu = Signal()                    # Versionen angelegt, gelöscht oder umbenannt
    probieren = Signal()
    rechne_alle = Signal()
    melde = Signal(str, str)

    def __init__(self, fenster):
        super().__init__(fenster)
        self.fenster = fenster              # für Spalten, Regler und Ordner des Hauptfensters
        self.fall = fenster.fall
        self.v = self.karten = None
        self._still = False
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 10, 10, 10)
        h.setSpacing(10)
        h.addWidget(self._links())
        h.addLayout(self._zentrum(), 1)
        h.addWidget(self._rechts())
        for t, f in (("Ctrl+Z", self.rueckgaengig), ("Ctrl+Y", self.wiederholen), ("Ctrl+Shift+Z", self.wiederholen)):
            QShortcut(QKeySequence(t), self, activated=f)                # nur wirksam, solange der Bereich sichtbar ist
        self.aktualisieren()

    @property
    def schliff(self):
        return self.fall.schliff

    # ------------------------------------------------------------------ Aufbau
    def _links(self):
        k = Karte("Versionen")
        self.liste = QListWidget()
        self.liste.setFixedHeight(142)
        self.liste.setAccessibleName("Versionen der Schiene")
        self.liste.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.liste.currentRowChanged.connect(self._gewaehlt)
        self.liste.itemChanged.connect(self._umbenannt)
        k.inhalt.addWidget(self.liste)
        g = QGridLayout()
        g.setSpacing(6)
        self.b = {}
        for i, (s, n, tipp, f) in enumerate((
                ("neu", "Neu", "Neue Version, ausgehend vom Original", lambda: self.neu(False)),
                ("kopie", "Kopie", "Neue Version, ausgehend von der gewählten", lambda: self.neu(True)),
                ("name", "Umbenennen", "Name ändern (auch per Doppelklick)", self._umbenennen),
                ("weg", "Löschen", "Gewählte Version löschen", self._loeschen))):
            b = QPushButton(n)
            b.setObjectName("mini")
            b.setToolTip(tipp)
            b.clicked.connect(f)
            self.b[s] = b
            g.addWidget(b, i // 2, i % 2)
        k.inhalt.addLayout(g)
        b = QPushButton("Im Schädelmodell probieren")
        b.setObjectName("haupt")
        b.setToolTip("Setzt die gewählte Version ins Schädelmodell ein und zeigt Biss, Muskeln und Gelenke")
        b.clicked.connect(self.probieren)
        self.b["probieren"] = b
        k.inhalt.addWidget(b)
        b = QPushButton("Als STL speichern")
        m = QMenu(b)
        m.addAction("Gewählte Version …", self.export)
        m.addAction("Alle Versionen in einen Ordner …", self.export_alle)
        b.setMenu(m)
        self.b["export"] = b
        k.inhalt.addWidget(b)
        versionen = k
        # ---- Werkzeug
        k = Karte("Werkzeug")
        g = QGridLayout()
        g.setSpacing(6)
        self.werkzeuge = QButtonGroup(self)
        self.werkzeuge.setExclusive(True)
        self.wz = {}
        for i, (s, n, tipp) in enumerate(WERKZEUGE):
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setProperty("k", s)
            b.setToolTip(tipp)
            self.werkzeuge.addButton(b)
            self.wz[s] = b
            g.addWidget(b, i // 2, i % 2)
        self.wz["schleifen"].setChecked(True)
        self.werkzeuge.buttonClicked.connect(self._werkzeug)
        k.inhalt.addLayout(g)
        R = self.fenster._regler
        l, self.r_gross = R("Werkzeug-Durchmesser", 10, 120, 40, lambda x: f"{zahl(x / 10)} mm",
                            "Auch mit Strg + Mausrad")
        k.inhalt.addLayout(l)
        l, self.r_tief = R("Abtrag je Strich", 1, 20, 4, lambda x: f"{zahl(x * 0.05, 2)} mm",
                           "So viel nimmt ein Strich höchstens weg")
        k.inhalt.addLayout(l)
        l, self.r_dicke = R("Mindestdicke der Schiene", 0, 30, 10, lambda x: "aus" if x == 0 else f"{zahl(x / 10)} mm",
                            "Dünner lässt das Programm die Schiene beim Schleifen nicht werden")
        k.inhalt.addLayout(l)
        for r in (self.r_gross, self.r_tief, self.r_dicke):
            r.valueChanged.connect(self._werkzeug)
        self.h_schutz = QCheckBox("Zahnseite (Innenseite) schützen")
        self.h_schutz.setChecked(True)
        self.h_schutz.setToolTip("Lässt die Seite unverändert, mit der die Schiene auf den Zähnen sitzt")
        self.h_schutz.toggled.connect(self._werkzeug)
        k.inhalt.addWidget(self.h_schutz)
        g = QGridLayout()
        g.setSpacing(6)
        for i, (s, n, tipp, f) in enumerate((
                ("zurueck", "Rückgängig", "Strg+Z", self.rueckgaengig), ("vor", "Wiederholen", "Strg+Y", self.wiederholen),
                ("null", "Alles zurücksetzen", "Version wieder auf die Form des Originals bringen", self._zuruecksetzen),
                ("kontakt", "Kontakte kürzen", "Trägt an allen Stellen, an denen die Gegenzähne bei lockerem Zubeißen "
                                               "aufliegen, den eingestellten Abtrag ab", self._kontakte_kuerzen))):
            b = QPushButton(n)
            b.setObjectName("mini")
            b.setToolTip(tipp)
            b.clicked.connect(f)
            self.b[s] = b
            g.addWidget(b, i // 2, i % 2)
        k.inhalt.addLayout(g)
        return self.fenster._spalte(306, [versionen, k])

    def _zentrum(self):
        v = QVBoxLayout()
        v.setSpacing(8)
        h = QHBoxLayout()
        h.setSpacing(5)
        for s, n in (("kauflaeche", "Kaufläche"), ("zahnseite", "Zahnseite"), ("vorn", "Vorn"), ("rechts", "Rechts"),
                     ("links", "Links"), ("hinten", "Hinten"), ("schraeg", "Schräg")):
            b = QPushButton(n)
            b.setObjectName("chip")
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _=False, s=s: self.ansicht.blick(s))
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        h = QHBoxLayout()
        h.setSpacing(8)
        self.c_modus = QComboBox()
        for n, s, tipp in (("Zeige: geschliffene Schiene", "version", "Form nach dem Schleifen"),
                           ("Zeige: Original mit Schleifplan", "original", "Unveränderte Schiene, eingefärbt nach dem, "
                                                                           "was dort weg muss"),
                           ("Zeige: beide überlagert", "beide", "Geschliffene Schiene und darüber durchscheinend die Schicht "
                                                                  "des Originals, die weg muss")):
            self.c_modus.addItem(n, s)
            self.c_modus.setItemData(self.c_modus.count() - 1, tipp, Qt.ToolTipRole)
        self.c_modus.setAccessibleName("Anzeige")
        self.c_modus.currentIndexChanged.connect(self._anzeige)
        self.c_farbe = QComboBox()
        for n, s in (("Farbe: Abtrag in mm", "abtrag"), ("Farbe: Materialdicke", "dicke"),
                     ("Farbe: Zahnkontakte", "kontakt"), ("Farbe: keine", "keine")):
            self.c_farbe.addItem(n, s)
        self.c_farbe.setAccessibleName("Farbe")
        self.c_farbe.setToolTip("Abtrag – Unterschied zum Original\nMaterialdicke – was an der Stelle noch übrig ist\n"
                                "Zahnkontakte – wo die Gegenzähne bei lockerem Zubeißen aufliegen (wie Kontaktfolie)")
        self.c_farbe.currentIndexChanged.connect(self._anzeige)
        for c, n in ((self.c_modus, 26), (self.c_farbe, 19)):
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            c.setMinimumContentsLength(12)
            c.setMaximumWidth(n * 10)
            h.addWidget(c, n)
        self.h_gegen = QCheckBox("Gegenzähne")
        self.h_gegen.setToolTip("Gegenzähne im Biss durchscheinend einblenden")
        self.h_gegen.toggled.connect(self._anzeige)
        h.addWidget(self.h_gegen)
        h.addStretch(1)
        v.addLayout(h)
        self.ansicht = a = SchleifAnsicht()
        a.braucht_version.connect(self._version_fuer_strich, Qt.DirectConnection)
        a.strich_fertig.connect(self._form_geaendert)
        a.gemessen.connect(self.messpunkt)
        a.schwebt.connect(self._schwebt)
        a.groesse.connect(lambda x: self.r_gross.setValue(self.r_gross.value() + 5 * x))
        v.addWidget(a, 1)
        k = QFrame()
        k.setObjectName("karte")
        l = QVBoxLayout(k)
        l.setContentsMargins(12, 8, 12, 8)
        l.setSpacing(4)
        self.l_stelle = QLabel(" ")
        self.l_stelle.setObjectName("wert")
        self.l_stelle.setMinimumWidth(10)
        l.addWidget(self.l_stelle)
        self.l_maus = QLabel("")
        self.l_maus.setObjectName("klein")
        self.l_maus.setWordWrap(True)
        l.addWidget(self.l_maus)
        v.addWidget(k)
        return v

    def _rechts(self):
        k = Karte("Unterschied zum Original")
        g = QGridLayout()
        g.setSpacing(7)
        self.kz = {
            "max": Kennzahl("Größter Abtrag", "Tiefste Stelle, gemessen als kürzester Abstand zur Originalfläche"),
            "rest": Kennzahl("Dünnste Stelle", "Kleinste Materialdicke im geschliffenen Bereich"),
            "flaeche": Kennzahl("Geschliffene Fläche", "Fläche des Originals, die sich verändert"),
            "volumen": Kennzahl("Abgetragen", "Volumen des entfernten Materials"),
        }
        for i, w in enumerate(self.kz.values()):
            g.addWidget(w, i // 2, i % 2)
        k.inhalt.addLayout(g)
        unterschied = k
        k = Karte("Messpunkte")
        self.t_mess = tabelle(["Nr.", "Stelle", "Abtrag", "Material"], [26, None, 50, 56],
                              "Abtrag – so viel muss an der Stelle abgeschliffen werden (mm)\nMaterial – Dicke danach (mm)")
        self.t_mess.setFixedHeight(172)
        self.t_mess.setAccessibleName("Messpunkte")
        self.t_mess.itemSelectionChanged.connect(self._punkt_gewaehlt)
        k.inhalt.addWidget(self.t_mess)
        h = QHBoxLayout()
        h.setSpacing(6)
        for s, n, tipp, f in (("stellen", "Größte Stellen", "Trägt die Stellen mit dem größten Abtrag ein", self.stellen),
                              ("p_weg", "Löschen", "Gewählten Messpunkt löschen (ohne Auswahl: alle)", self._punkt_weg)):
            b = QPushButton(n)
            b.setObjectName("mini")
            b.setToolTip(tipp)
            b.clicked.connect(f)
            self.b[s] = b
            h.addWidget(b)
        h.addStretch(1)
        k.inhalt.addLayout(h)
        self.schnitt = SchnittBild()
        k.inhalt.addWidget(self.schnitt)
        mess = k
        k = Karte("Wirkung im Schädelmodell")
        self.t_wirkung = wirkungstabelle()
        self.t_wirkung.setFixedHeight(146)
        self.t_wirkung.setAccessibleName("Vergleich der Versionen")
        self.t_wirkung.cellClicked.connect(lambda z, _s: self.waehle(self._alle()[z]))
        k.inhalt.addWidget(self.t_wirkung)
        b = QPushButton("Alle Versionen durchrechnen")
        b.setObjectName("mini")
        b.clicked.connect(self.rechne_alle)
        self.b["alle"] = b
        k.inhalt.addWidget(b)
        self.h_auto = QCheckBox("Biss nach jedem Strich neu berechnen")
        self.h_auto.setChecked(True)
        k.inhalt.addWidget(self.h_auto)
        l = QLabel("Zum Ausprobieren gedacht. Schleifen an der echten Schiene bitte mit der Zahnarztpraxis absprechen.")
        l.setObjectName("klein")
        l.setWordWrap(True)
        k.inhalt.addWidget(l)
        return self.fenster._spalte(330, [unterschied, mess, k])

    # ------------------------------------------------------------------ Zustand
    def _alle(self):
        """None (Original) und alle Versionen, in der Reihenfolge der Liste."""
        return [None] + (list(self.schliff.versionen) if self.schliff else [])

    def setze_schliff(self):
        """Neue Schiene oder neue Lage im Schädel übernehmen."""
        S, f = self.schliff, self.fall
        a = self.ansicht
        if S is None or f.schiene is None:
            a.setze(None, np.eye(4), np.eye(3))
        else:
            erst = a.schliff is not S
            if erst:
                a.setze(S, f.matrix("schiene"), f.schienenrahmen(), self._gegenkiefer())
                a.blick("kauflaeche", True)
            else:
                a.setze_lage(f.matrix("schiene"), f.schienenrahmen())
        self.aktualisieren()

    def _gegenkiefer(self):
        f = self.fall
        if self.v is None or self.v.mit is None:
            return None
        g = "uk" if f.schiene_kiefer == "ok" else "ok"
        from .netz import Netz
        if f.scan[g] is not None:
            n = f.anzeigenetz(g)[0] if f.sockel_weg else f.scan[g]
            n = n.bewegt(f.matrix(g))
        else:
            V, F, z = [], [], 0
            for v, t in f.anat.zahnreihe(g):
                V.append(v)
                F.append(np.asarray(t) + z)
                z += len(v)
            n = Netz(np.vstack(V), np.vstack(F).astype(np.int32))
        return n, self._gegenlage()

    def _gegenlage(self):
        """Lage der Gegenzähne zur Schiene bei lockerem Zubeißen."""
        f, v = self.fall, self.v
        L = (v.locker.get("mit") or v.mit).lage.matrix(f.k.zentrum)
        return L if f.schiene_kiefer == "ok" else np.linalg.inv(L)

    def setze_simulation(self, v, karten, objekte_neu=False):
        """Ergebnis der letzten Berechnung: für Kontakte, Gegenzähne und Vergleichstabelle."""
        self.v, self.karten = v, karten
        a = self.ansicht
        if v is None or v.mit is None:
            a.kontaktwert = None
        else:
            a.kontaktwert = lambda E, N: self.fall.gegenabstand(E, N, v, karten)
        if a.schliff is not None and a.schliff is self.schliff:
            if a._strich:
                return                                                   # gleich nach dem Strich wird ohnehin neu gerechnet
            g = a._gegen
            if objekte_neu or (g is None and v.mit is not None):
                neu = self._gegenkiefer()
                if neu is not None:
                    a._gegen = Objekt("gegenkiefer", "gegenkiefer", "fest", neu[0].V, neu[0].F, neu[0].N, None,
                                      farbe=(0.93, 0.90, 0.84), glanz=0.3, M=neu[1])
                    a.ersetze({"gegenkiefer"}, [a._gegen])
            elif g is not None and v.mit is not None:
                g.M = self._gegenlage()
            if a.farbart == "kontakt":
                a.neu_einfaerben()
            a.update()
        self.wirkung_zeigen()

    def aktualisieren(self):
        """Liste, Knöpfe, Tabellen und Texte an den Zustand anpassen."""
        S = self.schliff
        da = S is not None
        self._still = True
        self.liste.clear()
        for v in self._alle():
            i = QListWidgetItem("Original" if v is None else v.name)
            if v is not None:
                i.setFlags(i.flags() | Qt.ItemIsEditable)
            self.liste.addItem(i)
        self.liste.setCurrentRow(self._alle().index(S.aktiv) if da else 0)
        self._still = False
        self.knoepfe()
        self._werte()
        self.wirkung_zeigen()

    def knoepfe(self):
        S = self.schliff
        da = S is not None
        v = S.aktiv if da else None
        self.liste.setEnabled(da)
        for s in ("neu", "kopie", "probieren", "export", "stellen", "p_weg"):
            self.b[s].setEnabled(da)
        self.b["alle"].setEnabled(da and self.v is not None and self.v.mit is not None)
        for s in ("name", "weg"):
            self.b[s].setEnabled(v is not None)
        self.b["zurueck"].setEnabled(v is not None and bool(v.zurueck))
        self.b["vor"].setEnabled(v is not None and bool(v.vor))
        self.b["null"].setEnabled(v is not None and bool(v.abtrag.any()))
        self.b["kontakt"].setEnabled(da and self.ansicht.kontaktwert is not None)
        self.ansicht.hinweis = "" if da else "Die Schiene wird zum Schleifen vorbereitet …" \
            if self.fall.schiene is not None else "Knirschschiene (.stl) hierher ziehen oder unter „Simulation“ laden"
        self._werkzeug()

    def _werkzeug(self, *_):
        a = self.ansicht
        a.werkzeug = self.werkzeuge.checkedButton().property("k")
        a.radius = self.r_gross.value() / 20
        a.tiefe = self.r_tief.value() * 0.05
        a.dicke = self.r_dicke.value() / 10
        a.schutz = self.h_schutz.isChecked()
        a.setCursor(Qt.CrossCursor if a.werkzeug != "ansehen" and self.schliff is not None else Qt.ArrowCursor)
        links = {"ansehen": "links drehen", "messen": "links messen"}.get(a.werkzeug, "links schleifen")
        if a.werkzeug in ("glaetten", "zurueck"):
            links = "links " + ("glätten" if a.werkzeug == "glaetten" else "zurückholen")
        self.l_maus.setText(f"Maus: {links} · rechts drehen · Mitte oder Umschalt schieben · Rad zoomen · "
                            "Strg + Rad Werkzeuggröße")
        a.update()

    def _anzeige(self, *_):
        a = self.ansicht
        modus, farbe = self.c_modus.currentData(), self.c_farbe.currentData()
        form = (modus == "original") != (a.modus == "original")
        a.modus, a.farbart = modus, farbe
        a.sicht["gegenkiefer"] = 0.34 if self.h_gegen.isChecked() else 0.0
        a.neu_einfaerben(form)
        a.update()

    # ------------------------------------------------------------------ Versionen
    def waehle(self, v):
        """Version aktiv setzen (None = Original) und überall anzeigen."""
        S = self.schliff
        if S is None or S.aktiv is v:
            return
        S.aktiv = v
        self.ansicht.version_neu()
        self.aktualisieren()
        self.version_neu.emit(v)

    def _gewaehlt(self, zeile):
        if not self._still and 0 <= zeile < len(self._alle()):
            self.waehle(self._alle()[zeile])

    def neu(self, kopie):
        S = self.schliff
        S.neu(S.aktiv if kopie else None)
        self.ansicht.version_neu()
        self.aktualisieren()
        self.liste_neu.emit()
        self.version_neu.emit(S.aktiv)

    def _version_fuer_strich(self):
        """Das Original bleibt unverändert: Der erste Strich darauf legt eine neue Version an."""
        v = self.schliff.neu(None)
        self.aktualisieren()
        self.liste_neu.emit()
        self.melde.emit(f"Das Original bleibt unverändert – „{v.name}“ angelegt", T.TEAL)

    def _umbenennen(self):
        i = self.liste.currentItem()
        if i is not None and self.schliff.aktiv is not None:
            self.liste.setFocus()
            self.liste.editItem(i)

    def _umbenannt(self, i):
        if self._still:
            return
        z = self.liste.row(i)
        v = self._alle()[z]
        if v is None:
            return
        v.name = self.schliff.eindeutig(i.text(), v)
        v.__dict__.pop("_netz", None)
        QTimer.singleShot(0, self.aktualisieren)                         # Liste nicht mitten im Bearbeiten neu füllen
        self.liste_neu.emit()

    def _loeschen(self):
        S = self.schliff
        v = S.aktiv
        if v is None:
            return
        if v.abtrag.any() and QMessageBox.question(
                self, APP_NAME, f"„{v.name}“ löschen? Das lässt sich nicht rückgängig machen.") != QMessageBox.Yes:
            return
        S.loesche(v)
        self.ansicht.version_neu()
        self.aktualisieren()
        self.liste_neu.emit()
        self.version_neu.emit(S.aktiv)

    # ------------------------------------------------------------------ Bearbeiten
    def _form_geaendert(self):
        self.knoepfe()
        self._werte()
        self.wirkung_zeigen()
        self.form_neu.emit()

    def _schritt(self, vor):
        S = self.schliff
        if S is None or S.aktiv is None or self.ansicht._strich:
            return
        if len(S.rueckgaengig(vor)):
            self.ansicht.version_neu()
            self._form_geaendert()

    def rueckgaengig(self):
        self._schritt(False)

    def wiederholen(self):
        self._schritt(True)

    def _zuruecksetzen(self):
        if self.schliff.aktiv is not None and len(self.schliff.zuruecksetzen()):
            self.ansicht.version_neu()
            self._form_geaendert()

    def _kontakte_kuerzen(self):
        S, a = self.schliff, self.ansicht
        if a.kontaktwert is None:
            return
        g = np.nan_to_num(a.kontaktwert(a.E, a.EN), nan=9.0)
        x = np.clip((0.12 - g) / 0.12, 0, 1)
        x = x * x * (3 - 2 * x)
        for _ in range(3):                                               # weiche Ränder
            x = np.maximum(x, 0.9 * (S.k.nach @ x) / S.k.grad)
        if S.aktiv is None:
            self._version_fuer_strich()
        if len(S.flaeche_abtragen(x, a.tiefe, a.dicke, a.schutz)):
            a.version_neu()
            self._form_geaendert()
        else:
            self.melde.emit("Hier lässt sich nichts kürzen: keine Kontakte oder Mindestdicke erreicht", T.AMBER)

    # ------------------------------------------------------------------ Messen
    def _schwebt(self, t):
        if t is None:
            self.l_stelle.setText(" ")
            return
        S, i = self.schliff, t["ecke"]
        rest, vorher = float(S.restdicke([i])[0]), float(S.k.dicke[i])
        mm = lambda x: zahl(x, 2) if x < DICKE_MAX else "über 12"         # noqa: E731
        text = f"{self.fall.ort_name(S.k.V[i], S.k.N[i])}   "
        text += f"{zahl(t['abtrag'], 2)} mm abschleifen   Material {mm(vorher)} → {mm(rest)} mm" if t["abtrag"] > SPUR \
            else f"unverändert   Material {mm(vorher)} mm"
        self.l_stelle.setText(text)

    def messpunkt(self, i):
        S = self.schliff
        S.messpunkte.append(int(i))
        self.ansicht.punkt_wahl = len(S.messpunkte) - 1
        self._werte()
        self.liste_neu.emit()

    def stellen(self):
        """Stellen mit dem größten Abtrag der aktiven Version als Messpunkte eintragen."""
        S = self.schliff
        neu = S.groesste_stellen()
        if not neu:
            self.melde.emit("Diese Version unterscheidet sich noch nicht vom Original", T.AMBER)
            return
        S.messpunkte[:] = neu
        self.ansicht.punkt_wahl = 0
        self._werte()
        self.liste_neu.emit()

    def _punkt_weg(self):
        S, z = self.schliff, self.ansicht.punkt_wahl
        if 0 <= z < len(S.messpunkte):
            del S.messpunkte[z]
        else:
            S.messpunkte.clear()
        self.ansicht.punkt_wahl = -1
        self._werte()
        self.liste_neu.emit()

    def _punkt_gewaehlt(self):
        if self._still:
            return
        z = self.t_mess.currentRow() if self.t_mess.selectedItems() else -1
        self.ansicht.punkt_wahl = z
        if z >= 0:
            self.ansicht.zeige_punkt(self.schliff.messpunkte[z])
        self._schneiden()
        self.ansicht.update()

    def _werte(self):
        """Kennzahlen, Messpunkte und Querschnitt neu füllen."""
        S = self.schliff
        self._still = True
        self.t_mess.setRowCount(0)
        if S is None:
            for w in self.kz.values():
                w.setze("–", "", T.GEDAEMPFT)
            self.schnitt.leeren()
            self._still = False
            return
        z = S.kennzahlen()
        etwas = z["max"] > SPUR
        self.kz["max"].setze(f"{zahl(z['max'], 2)} mm" if etwas else "–", "muss dort weg" if etwas else "noch unverändert",
                             None if etwas else T.GEDAEMPFT)
        r = z["rest"]
        duenn = r is not None and r < max(self.r_dicke.value() / 10, 0.5) - 0.02
        self.kz["rest"].setze(f"{zahl(r, 2)} mm" if r is not None else "–", "Material übrig" if etwas else "",
                              T.ROT if duenn else None if etwas else T.GEDAEMPFT)
        self.kz["flaeche"].setze(f"{zahl(z['flaeche'], 0)} mm²" if etwas else "–", "", None if etwas else T.GEDAEMPFT)
        self.kz["volumen"].setze(f"{zahl(z['volumen'])} mm³" if etwas else "–", "", None if etwas else T.GEDAEMPFT)
        rest = S.restdicke(S.messpunkte) if S.messpunkte else []
        for nr, (i, r) in enumerate(zip(S.messpunkte, rest)):
            self.t_mess.insertRow(nr)
            a = float(S.version.abtrag[i])
            for s, c in enumerate((zelle(str(nr + 1), False), zelle(self.fall.ort_name(S.k.V[i], S.k.N[i]), False),
                                   zelle(zahl(a, 2), farbe=T.AMBER if a > SPUR else None),
                                   zelle(zahl(r, 2) if r < DICKE_MAX else "> 12"))):
                self.t_mess.setItem(nr, s, c)
        if 0 <= self.ansicht.punkt_wahl < len(S.messpunkte):
            self.t_mess.selectRow(self.ansicht.punkt_wahl)
        else:
            self.ansicht.punkt_wahl = -1
        self._still = False
        self._schneiden()
        self.ansicht.update()

    def _schneiden(self):
        """Querschnitt am gewählten Messpunkt, quer zum Zahnbogen."""
        S, z = self.schliff, self.ansicht.punkt_wahl
        if S is None or not 0 <= z < len(S.messpunkte):
            self.schnitt.leeren()
            return
        i = S.messpunkte[z]
        k, v = S.k, S.version
        p = k.V[i].astype(float)
        n = self.fall.bogenrichtung(p)
        hoch = self.fall.basis.Rb[2] @ self.fall.matrix("schiene")[:3, :3]
        hoch = hoch - n * (hoch @ n)
        hoch /= np.linalg.norm(hoch)
        q = np.cross(hoch, n)
        if q @ (p - k.V.mean(0)) < 0:
            q = -q                                                       # rechts im Bild = außen
        A = np.stack([q, hoch], 1)
        nah = (np.abs(k.V - p) < 16).all(1)
        F = k.F[nah[k.F].any(1)]
        schnitt = [(querschnitt(E, F, p, n) - p) @ A for E in (k.V.astype(float), k.V.astype(float) + v.d)]
        m = nah & (np.abs((k.V - p) @ n) < 0.35) & (v.abtrag > SPUR)
        weg = np.stack([(k.V[m] - p) @ A, (k.V[m] + v.d[m] - p) @ A], 1)
        self.schnitt.setze(*schnitt, weg, f"Punkt {z + 1} · {self.fall.ort_name(k.V[i], k.N[i])} · "
                                          f"{zahl(v.abtrag[i], 2)} mm")

    # ------------------------------------------------------------------ Wirkung
    def wirkung_zeigen(self):
        self.fuelle_wirkung(self.t_wirkung)

    def fuelle_wirkung(self, t):
        S = self.schliff
        t.blockSignals(True)
        t.setRowCount(0)
        if S is not None:
            kennung = self.fenster.sim_kennung()
            for z, v in enumerate(self._alle()):
                e = (v or S.original).ergebnis
                t.insertRow(z)
                name = zelle("Original" if v is None else v.name, False)
                name.setToolTip(name.text())
                t.setItem(z, 0, name)
                if e is None or e[0] != ((v or S.original).rev, kennung):
                    werte = [("–", None)] * 4
                else:
                    w = e[1]
                    fw = lambda x: T.TEAL if x < -0.5 else T.ROT if x > 0.5 else None    # noqa: E731
                    werte = [(zahl(w["vorn"], 2), None), (f"{zahl(w['muskel'], 0, True)} %", fw(w["muskel"])),
                             (f"{zahl(w['gelenk'], 0, True)} %", fw(w["gelenk"])),
                             (f"{w['rechts'] * 100:.0f} | {100 - round(w['rechts'] * 100):.0f}", None)]
                for s, (text, f) in enumerate(werte):
                    t.setItem(z, s + 1, zelle(text, farbe=f))
            t.selectRow(self._alle().index(S.aktiv))
        t.blockSignals(False)

    # ------------------------------------------------------------------ Speichern
    def _dateiname(self, v):
        basis = os.path.splitext(self.fall.schiene.name or "Schiene")[0]
        return f"{basis}_{'Original' if v is None else v.name}.stl".replace(" ", "_")

    def _schreibe(self, pfad, v):
        n = self.fall.schiene_form(v)
        schreibe_stl(pfad, n.V, n.F, f"{APP_NAME} {'Original' if v is None else v.name}")

    def export(self):
        v = self.schliff.aktiv
        p, _ = QFileDialog.getSaveFileName(self, "Version als STL speichern",
                                           os.path.join(self.fenster._ordner(), self._dateiname(v)), "STL-Datei (*.stl)")
        if not p:
            return
        if not p.lower().endswith(".stl"):
            p += ".stl"
        try:
            self._schreibe(p, v)
            self.melde.emit(f"Gespeichert: {os.path.basename(p)}", "")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Die Datei konnte nicht gespeichert werden ({e.strerror}).")

    def export_alle(self):
        if not self.schliff.versionen:
            self.melde.emit("Es gibt noch keine geschliffene Version", T.AMBER)
            return
        o = QFileDialog.getExistingDirectory(self, "Ordner für die STL-Dateien wählen", self.fenster._ordner())
        if not o:
            return
        ziele = [(os.path.join(o, self._dateiname(v)), v) for v in self.schliff.versionen]
        da = [os.path.basename(p) for p, _ in ziele if os.path.exists(p)]
        if da and QMessageBox.question(self, APP_NAME, "Diese Dateien gibt es dort schon und werden ersetzt:\n\n"
                                       + "\n".join(da) + "\n\nFortfahren?") != QMessageBox.Yes:
            return
        try:
            for p, v in ziele:
                self._schreibe(p, v)
            self.melde.emit(f"{len(ziele)} STL-Dateien gespeichert", "")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Die Dateien konnten nicht gespeichert werden ({e.strerror}).")

    def werte_tabelle(self):
        """Schleifwerte als Zeilen für die CSV-Datei: je Version Kennzahlen, je Messpunkt Abtrag und Material."""
        S = self.schliff
        n = lambda x, k=2: zahl(x, k).replace("−", "-")                   # noqa: E731
        z = [["Schleifen: Version", "Größter Abtrag (mm)", "Dünnste Stelle (mm)", "Fläche (mm²)", "Volumen (mm³)"]]
        for v in S.versionen:
            k = S.kennzahlen(v)
            z.append([v.name, n(k["max"]), "" if k["rest"] is None else n(k["rest"]), n(k["flaeche"], 1), n(k["volumen"], 1)])
        z.append([])
        punkte = S.messpunkte or S.groesste_stellen()
        kopf = ["Messpunkt", "Stelle", "x (mm)", "y (mm)", "z (mm)", "Material Original (mm)"]
        for v in S.versionen:
            kopf += [f"{v.name}: Abtrag (mm)", f"{v.name}: Material (mm)"]
        z.append(kopf)
        rest = [S.restdicke(punkte, v) if punkte else [] for v in S.versionen]
        for nr, i in enumerate(punkte):
            zeile = [str(nr + 1), self.fall.ort_name(S.k.V[i], S.k.N[i]), *(n(x) for x in S.k.V[i]), n(S.k.dicke[i])]
            for v, r in zip(S.versionen, rest):
                zeile += [n(v.abtrag[i]), n(r[nr])]
            z.append(zeile)
        return z
