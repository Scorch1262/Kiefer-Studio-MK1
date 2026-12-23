"""Erweitertes Modell: Wirbelsäule und oberer Brustkorb, alle Muskeln am Kiefer, Kräfte am Zungenbein.

3D-Daten: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0 (bearbeitet)."""
from __future__ import annotations

import itertools
import os

import numpy as np
from scipy import ndimage

from .anatomie import SEITEN, Teil, datenordner, muskel_index, verformung
from .netz import eckpunkt_normalen

SPANNUNG_MAX = 0.40        # Muskelkraft je Querschnitt in N/mm² (= 40 N/cm²), übliche Annahme

# Muskeln am Zungenbein, deren Kraft aus dem Gleichgewicht folgt. Reihenfolge = Farbnummern hinter den Kaumuskeln.
ZUNGENBEIN = ["stylohyoid", "sternohyoid", "omohyoid", "thyrohyoid", "sternothyroid"]
VORN_HINTEN, GLEICHMASS = 0.15, 5.0
OEFFNER = ("digast_v", "geniohyoid", "mylohyoid")      # ziehen das Zungenbein zum Unterkiefer


class Rumpf:
    """Teile und Wirklinien in Schädelkoordinaten, unskaliert."""

    def __init__(self, teile, linien, querschnitt):
        self.teile, self.linien, self.querschnitt = teile, linien, querschnitt

    @classmethod
    def laden(cls, pfad=None):
        pfad = pfad or os.path.join(datenordner(), "assets", "rumpf.npz")
        with np.load(pfad) as D:
            teile = []
            for eintrag in D["teile"]:
                name, gruppe, titel, info = str(eintrag).split("|")
                lo, hi = D[name + "_g"].astype(np.float64)
                V = (D[name + "_v"] / 65535.0 * (hi - lo) + lo).astype(np.float32)
                F = D[name + "_f"].astype(np.int32)
                w = p = None
                if name + "_w" in D:
                    w = D[name + "_w"] / 255.0
                    s = D[name + "_s"] / 255.0                       # Sehnenanteil
                    p = np.stack([1 - s, s, 0 * s], 1)
                t = Teil(name, gruppe, V, F, eckpunkt_normalen(V, F), D[name + "_a"] / 255.0, w, p)
                t.titel, t.info = titel, info
                teile.append(t)
            namen = [str(n) for n in D["linien_namen"]]
            return cls(teile, dict(zip(namen, D["linien"].astype(float))), dict(zip(namen, D["querschnitt"].astype(float))))

    def angepasst(self, anat, scans=None):
        """Teile passend zum (an die Scans angepassten) Schädel: gleiche Größe, Gesichtsmuskeln folgen den Zahnreihen und
        liegen außen auf den Scans. scans: deren Punkte in Schädelkoordinaten."""
        aus = []
        ok, uk = anat.versatz
        for t in self.teile:
            V, N = t.V * np.float32(anat.skala), t.N
            if t.gruppe == "mimik":
                w = t.w[:, None].astype(np.float32)
                for vs, g in ((ok, 1 - w), (uk, w)):
                    if vs is not None and len(vs[0]):
                        V = V + verformung(V, *vs).astype(np.float32) * g
                if V.shape and (ok is not None or uk is not None):
                    N = eckpunkt_normalen(V, t.F)
            n = Teil(t.name, t.gruppe, V, t.F, N, t.ao, t.w, t.p)
            n.titel, n.info = t.titel, t.info
            aus.append(n)
        if scans is not None and len(scans):
            gesicht = [t for t in aus if t.gruppe == "mimik"]
            for t, V in zip(gesicht, freilegen([t.V for t in gesicht], scans, anat.skala)):
                if V is not t.V:
                    t.V, t.N = V, eckpunkt_normalen(V, t.F)
        return aus


def freilegen(muskeln, scan, skala, luft=0.8, hoechstens=12.0):
    """Schiebt Gesichtsmuskeln nach außen, wo der Scan (Zahnfleisch, Umschlagfalte) sonst durch sie hindurchragt.

    Gerechnet wird von der Mitte des Zahnbogens aus: je Richtung und Höhe die Ausdehnung des Scans und der innersten
    Muskelschicht. Alle Schichten an einer Stelle wandern gleich weit, damit ihre Reihenfolge bleibt."""
    mitte = np.array([0.0, 24.0 * skala])
    zelle_w, zelle_z = np.radians(2.0), 1.5
    alle = np.vstack(muskeln)
    z0 = alle[:, 2].min() - 6
    nw, nz = int(np.pi / zelle_w) + 1, int((np.ptp(alle[:, 2]) + 12) / zelle_z) + 1

    def polar(P):
        d = P[:, :2] - mitte
        w = np.arctan2(d[:, 0], d[:, 1])                             # 0 = nach vorn
        return np.linalg.norm(d, axis=1), (w + np.pi / 2) / zelle_w, (P[:, 2] - z0) / zelle_z

    def feld(P, groesstes):
        rr, a, b = polar(P)
        i, j = np.round(a).astype(int), np.round(b).astype(int)
        m = (i >= 0) & (i < nw) & (j >= 0) & (j < nz)
        H = np.full((nw, nz), -np.inf if groesstes else np.inf)
        (np.maximum if groesstes else np.minimum).at(H, (i[m], j[m]), rr[m])
        return H

    fehlt = feld(scan, True) + luft - feld(alle, False)
    fehlt = np.where(np.isfinite(fehlt), np.clip(fehlt, 0, hoechstens), 0.0)
    if fehlt.max() < 0.05:
        return muskeln
    fehlt = ndimage.gaussian_filter(ndimage.maximum_filter(fehlt, 5), 1.2, mode="nearest")
    aus = []
    for V in muskeln:
        rr, a, b = polar(V)
        s = ndimage.map_coordinates(fehlt, [a, b], order=1, mode="constant")
        if s.max() < 0.02:
            aus.append(V)
            continue
        W = V.copy()
        W[:, :2] += ((V[:, :2] - mitte) / np.maximum(rr, 1.0)[:, None] * s[:, None]).astype(np.float32)
        aus.append(W)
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
