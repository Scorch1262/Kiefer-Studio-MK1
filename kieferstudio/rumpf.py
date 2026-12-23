"""Erweitertes Modell: Wirbelsäule und oberer Brustkorb, Zungenbein-, Hals- und Nackenmuskeln, Kräfte am Zungenbein.

3D-Daten: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0 (bearbeitet)."""
from __future__ import annotations

import itertools
import os

import numpy as np

from .anatomie import SEITEN, Teil, datenordner, muskel_index
from .netz import eckpunkt_normalen

SPANNUNG_MAX = 0.40        # Muskelkraft je Querschnitt in N/mm² (= 40 N/cm²), übliche Annahme

# Muskeln am Zungenbein, deren Kraft aus dem Gleichgewicht folgt. Reihenfolge = Farbnummern hinter den Kaumuskeln.
ZUNGENBEIN = ["stylohyoid", "sternohyoid", "omohyoid", "thyrohyoid", "sternothyroid"]
VORN_HINTEN, GLEICHMASS = 0.15, 5.0
OEFFNER = ("digast_v", "geniohyoid", "mylohyoid")      # ziehen das Zungenbein zum Unterkiefer


# Hals- und Nackenmuskeln, die beim Zubeißen mitspannen. Reihenfolge wie in rumpf.npz, Farbnummern hinter dem Zungenbein.
HALSMUSKELN = ["scm", "trapezius", "levator", "splenius_cap", "splenius_cerv", "semisp_cap", "semisp_cerv", "rectus_maj",
               "rectus_min", "obliquus_sup", "obliquus_inf"]


class Rumpf:
    """Teile, Wirklinien und Rechendaten der Halswirbelsäule in Schädelkoordinaten, unskaliert."""

    @classmethod
    def laden(cls, pfad=None):
        pfad = pfad or os.path.join(datenordner(), "assets", "rumpf.npz")
        self = cls()
        with np.load(pfad) as D:
            self.teile = []
            for eintrag in D["teile"]:
                name, gruppe, titel, info = str(eintrag).split("|")
                lo, hi = D[name + "_g"].astype(np.float64)
                V = (D[name + "_v"] / 65535.0 * (hi - lo) + lo).astype(np.float32)
                F = D[name + "_f"].astype(np.int32)
                p = None
                if name + "_s" in D:
                    s = D[name + "_s"] / 255.0                       # Sehnenanteil
                    p = np.stack([1 - s, s, 0 * s], 1)
                t = Teil(name, gruppe, V, F, eckpunkt_normalen(V, F), D[name + "_a"] / 255.0, None, p)
                t.titel, t.info = titel, info
                t.h = (D[name + "_h"] / 31.0).astype(np.float32)     # 0 = Kopf, 1–7 = Halswirbel, 8 = steht still
                self.teile.append(t)
            namen = [str(n) for n in D["linien_namen"]]
            self.linien = dict(zip(namen, D["linien"].astype(float)))
            self.querschnitt = dict(zip(namen, D["querschnitt"].astype(float)))
            assert [str(n) for n in D["nk_namen"]] == HALSMUSKELN
            self.quer, self.strang = D["nk_quer"].astype(float), D["nk_strang"].astype(float)
            self.gelenke, self.zentren = D["nk_gelenke"].astype(float), D["nk_zentren"].astype(float)
        return self

    def angepasst(self, anat):
        """Teile in der Größe des (an die Scans angepassten) Schädels."""
        aus = []
        for t in self.teile:
            n = Teil(t.name, t.gruppe, t.V * np.float32(anat.skala), t.F, t.N, t.ao, None, t.p)
            n.titel, n.info, n.h = t.titel, t.info, t.h
            aus.append(n)
        return aus


class ZungenbeinKraft:
    """Was die Zungenbeinmuskeln halten müssen, wenn die Mundöffner am Zungenbein ziehen.

    Beim Öffnen ziehen vorderer Digastricus, Geniohyoideus und Mylohyoideus am Unterkiefer – und genauso stark am
    Zungenbein. Damit es stehen bleibt, müssen die Muskeln darunter und dahinter gegenhalten. Gesucht ist die gleichmäßigste
    Verteilung (kleinste Summe der Quadrate der Anspannung). Senkrecht müssen die Muskeln die Last ganz tragen; nach hinten
    halten auch Bänder und Schlundmuskeln mit, deshalb zählt diese Richtung nur schwach (VORN_HINTEN). Links und rechts werden gleich angenommen, weil die Öffner es
    im Modell auch sind. Das Zungenbein steht im Modell still, in Wirklichkeit weicht es beim weiten Öffnen mit dem Kinn nach
    unten aus; die Zugrichtung wird deshalb aus der geschlossenen Stellung genommen."""

    def __init__(self, rumpf, k, skala):
        self.k = k
        richtung = {}
        for n in ("stylohyoid", "sternohyoid", "omohyoid", "thyrohyoid", "digast_h"):
            a, b = rumpf.linien[n + "_R"]
            d = a - b if n == "stylohyoid" else b - a                # vom Zungenbein weg
            richtung[n] = (d / np.linalg.norm(d))[1:]                # Seitenanteile heben sich auf
        self.digast_h = richtung["digast_h"]
        self.unbekannt = ["stylohyoid", "sternohyoid", "omohyoid", "thyrohyoid"]
        fm = np.array([rumpf.querschnitt[n + "_R"] for n in self.unbekannt]) * skala ** 2 * SPANNUNG_MAX
        self.fmax = dict(zip(self.unbekannt, fm))
        self.fmax["sternothyroid"] = rumpf.querschnitt["sternothyroid_R"] * skala ** 2 * SPANNUNG_MAX
        A = np.stack([richtung[n] for n in self.unbekannt], 1) * fm            # N je volle Anspannung
        self.gewicht = np.diag([VORN_HINTEN, 1.0])
        self.loesungen = []
        for z in range(1, len(self.unbekannt) + 1):                  # alle Teilmengen: klein genug zum Durchprobieren
            for i in itertools.combinations(range(len(self.unbekannt)), z):
                B = self.gewicht @ A[:, i]
                M = B.T @ B + np.eye(z) * GLEICHMASS
                self.loesungen.append((list(i), np.linalg.solve(M, B.T)))
        self.A = A
        self.zug = {}
        for n in OEFFNER:
            m = k.muskeln[muskel_index(n, "R")]
            d = m.ansatz - m.ursprung
            self.zug[n] = (d / np.linalg.norm(d))[1:]
            if n == "digast_v":
                self.zug[n] = self.zug[n] + self.digast_h            # beide Bäuche ziehen gleich stark

    def last(self, kraft):
        """Zug der Öffner einer Seite am Zungenbein (vorn, oben) in N."""
        F = np.zeros(2)
        for n in OEFFNER:
            i = muskel_index(n, "R")
            F += 0.5 * (kraft[i] + kraft[i + 1]) * self.zug[n]
        return F

    def anspannung(self, kraft):
        """Anteil der Höchstkraft je Muskel: (stylohyoid R, L, sternohyoid R, L, ...)."""
        b = -self.gewicht @ self.last(kraft)
        aus = dict.fromkeys(ZUNGENBEIN, 0.0)
        if np.abs(b).max() > 0.05:
            best = None
            for i, G in self.loesungen:
                x = G @ b
                if x.min() < 0:
                    continue
                e = np.sum((self.gewicht @ self.A[:, i] @ x - b) ** 2) + GLEICHMASS * np.sum(x * x)
                if best is None or e < best[0]:
                    best = e, i, x
            if best is not None:
                for j, x in zip(best[1], best[2]):
                    aus[self.unbekannt[j]] = float(min(x, 1.0))
        # Der Schildknorpel hängt zwischen Thyrohyoideus und Sternothyroideus: gleiche Kraft
        aus["sternothyroid"] = min(1.0, aus["thyrohyoid"] * self.fmax["thyrohyoid"] / self.fmax["sternothyroid"])
        return np.repeat([aus[n] for n in ZUNGENBEIN], len(SEITEN))
