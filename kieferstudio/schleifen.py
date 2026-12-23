"""Schiene virtuell abschleifen: Werkzeuge, Versionen, Messen, Vergleich mit dem Original.

Das Original wird fein unterteilt und bleibt unverändert. Eine Version speichert je Eckpunkt nur, wie weit er ins
Material hinein verschoben wurde. Dadurch ist an jeder Stelle bekannt, was gegenüber dem Original fehlt, und jede
Änderung lässt sich zurücknehmen."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from .netz import Netz, eckpunkt_normalen

KANTE = 0.5             # feinste nötige Kantenlänge zum Schleifen (mm)
DICKE_MAX = 12.0        # größte angezeigte Materialdicke (mm)
SPUR = 0.005            # Abtrag darunter gilt als nichts (mm)
SCHRITT = 0.8           # größte Bewegung eines Punktes je Werkzeugberührung (mm)


class SchleifFehler(Exception):
    """Datei passt nicht zur geladenen Schiene o. ä. (Text für die Anzeige)."""


def verfeinern(V, F, laenge=KANTE, hoechstens=700_000):
    """Teilt alle Kanten über laenge, ohne Risse: gemeinsame Kanten werden in beiden Dreiecken gleich geteilt."""
    V, F = np.asarray(V, np.float64), np.asarray(F, np.int64)
    for _ in range(12):
        K = np.stack([F, np.roll(F, -1, axis=1)], 2)                 # Kanten 01, 12, 20
        l = np.linalg.norm(V[K[:, :, 0]] - V[K[:, :, 1]], axis=2)
        teilen = l > laenge
        if not teilen.any() or len(F) + teilen.sum() > hoechstens:
            break
        # Pro Durchgang nur Kanten teilen, die in ihrem Dreieck zu den längeren gehören – das hält die Form gut
        teilen &= l > 0.7 * l.max(1, keepdims=True)
        lo, hi = K.min(2), K.max(2)
        key = lo * len(V) + hi
        u = np.unique(key[teilen])
        i = np.searchsorted(u, key)
        i = np.minimum(i, len(u) - 1)
        da = u[i] == key
        mitte = np.where(da, len(V) + i, -1)
        V = np.vstack([V, 0.5 * (V[u // len(V)] + V[u % len(V)])])
        n = da.sum(1)
        neu = [F[n == 0]]
        # eine Kante geteilt
        m = np.nonzero(n == 1)[0]
        if len(m):
            j = da[m].argmax(1)
            a, b, c = F[m, j], F[m, (j + 1) % 3], F[m, (j + 2) % 3]
            x = mitte[m, j]
            neu += [np.stack([a, x, c], 1), np.stack([x, b, c], 1)]
        # zwei Kanten geteilt: an der gemeinsamen Ecke b
        m = np.nonzero(n == 2)[0]
        if len(m):
            j = (~da[m]).argmax(1)                                   # ungeteilte Kante j: c->a
            c, a, b = F[m, j], F[m, (j + 1) % 3], F[m, (j + 2) % 3]
            x, y = mitte[m, (j + 1) % 3], mitte[m, (j + 2) % 3]      # a-b und b-c
            neu.append(np.stack([x, b, y], 1))
            kurz = np.linalg.norm(V[a] - V[y], axis=1) < np.linalg.norm(V[x] - V[c], axis=1)
            neu += [np.where(kurz[:, None], np.stack([a, x, y], 1), np.stack([a, x, c], 1)),
                    np.where(kurz[:, None], np.stack([a, y, c], 1), np.stack([x, y, c], 1))]
        m = np.nonzero(n == 3)[0]
        if len(m):
            a, b, c = F[m].T
            x, y, z = mitte[m].T
            neu += [np.stack(q, 1) for q in ((a, x, z), (x, b, y), (z, y, c), (x, y, z))]
        F = np.vstack(neu)
    return V, F


def abstand_dreieck(P, A, B, C):
    """Kürzester Abstand je Zeile zwischen Punkt P und Dreieck ABC."""
    ab, ac, ap = B - A, C - A, P - A
    pkt = lambda x, y: np.einsum("ij,ij->i", x, y)                       # noqa: E731
    d1, d2 = pkt(ab, ap), pkt(ac, ap)
    d3, d4 = d1 - pkt(ab, ab), d2 - pkt(ab, ac)
    d5, d6 = d1 - pkt(ab, ac), d2 - pkt(ac, ac)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    durch = lambda x, y: x / np.where(np.abs(y) > 1e-30, y, 1e-30)        # noqa: E731
    n = va + vb + vc
    v, w = durch(vb, n), durch(vc, n)                                    # im Inneren
    t = np.clip(durch(d4 - d3, (d4 - d3) + (d5 - d6)), 0, 1)
    m = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)
    v, w = np.where(m, 1 - t, v), np.where(m, t, w)
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    v, w = np.where(m, 0, v), np.where(m, np.clip(durch(d2, d2 - d6), 0, 1), w)
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    v, w = np.where(m, np.clip(durch(d1, d1 - d3), 0, 1), v), np.where(m, 0, w)
    m = (d6 >= 0) & (d5 <= d6)
    v, w = np.where(m, 0, v), np.where(m, 1, w)
    m = (d3 >= 0) & (d4 <= d3)
    v, w = np.where(m, 1, v), np.where(m, 0, w)
    m = (d1 <= 0) & (d2 <= 0)
    v, w = np.where(m, 0, v), np.where(m, 0, w)
    return np.linalg.norm(ap - ab * v[:, None] - ac * w[:, None], axis=1)


def _proben(E, F, welche, abstand=0.3):
    """Punkte auf den Dreiecken `welche`, höchstens etwa `abstand` auseinander. Gibt (Punkte, Dreieck) zurück."""
    A, B, C = E[F[welche, 0]], E[F[welche, 1]], E[F[welche, 2]]
    l = np.sqrt(np.maximum.reduce([((A - B) ** 2).sum(1), ((B - C) ** 2).sum(1), ((A - C) ** 2).sum(1)]))
    stufen = np.clip(np.ceil(l / abstand).astype(int), 1, 60)
    P, T = [], []
    for s in np.unique(stufen):
        m = np.nonzero(stufen == s)[0]
        i, j = np.meshgrid(np.arange(s), np.arange(s), indexing="ij")
        k = i + j < s
        u, v = (i[k] + 1 / 3) / s, (j[k] + 1 / 3) / s
        P.append((A[m, None] * (1 - u - v)[None, :, None] + B[m, None] * u[None, :, None]
                  + C[m, None] * v[None, :, None]).reshape(-1, 3))
        T.append(np.repeat(welche[m], len(u)))
    return np.vstack(P), np.concatenate(T)


class Koerper:
    """Unveränderliche Grundlage: Original-Schiene in Dateikoordinaten, fein unterteilt."""

    def __init__(self, netz: Netz, melden=lambda x: None):
        self.name = netz.name
        V, F = verfeinern(netz.V, netz.F)
        self.V = V.astype(np.float32)
        self.F = F.astype(np.int32)
        self.n = n = len(V)
        self.N = eckpunkt_normalen(self.V, self.F).astype(np.float32)
        melden(0.4)
        # Nachbarschaften: Punkt -> Punkte und Punkt -> Dreiecke
        k = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        k = np.vstack([k, k[:, ::-1]])
        A = csr_matrix((np.ones(len(k), np.float32), (k[:, 0], k[:, 1])), shape=(n, n))
        A.data[:] = 1
        self.nach = A
        self.grad = np.maximum(np.asarray(A.sum(1)).ravel(), 1).astype(np.float32)
        o = np.argsort(self.F.ravel(), kind="stable")
        self._pf_i = (o // 3).astype(np.int64)
        self._pf_p = np.concatenate([[0], np.cumsum(np.bincount(self.F.ravel(), minlength=n))])
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        fl = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        self.flaeche = (np.bincount(self.F.ravel(), np.repeat(fl, 3), minlength=n) / 3).astype(np.float32)
        D = self.N.copy()
        for _ in range(30):
            D = 0.4 * D + 0.6 * (A @ D) / self.grad[:, None]
        self.glatt = D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-9)      # geglättete Normalen
        self.baum = cKDTree(self.V)
        melden(0.6)
        # Gegenseite suchen: je Normalenrichtung ein Suchbaum mit allen Punkten, die entgegengesetzt schauen
        r = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z], float)
        r /= np.linalg.norm(r, axis=1, keepdims=True)
        S = self.N @ r.T
        self._fach = S.argmax(1)
        self._gegen = []
        for q in range(len(r)):
            j = np.nonzero(S[:, q] < -0.35)[0]
            self._gegen.append((j, cKDTree(self.V[j]) if len(j) > 8 else None))
        melden(0.8)
        self.innen = np.zeros(n, bool)                               # Zahnseite, siehe setze_zahnseite
        self._aussen = None
        self._dicke0 = self.materialdicke(self.V, np.arange(n))
        self.dicke = self._dicke0
        melden(1.0)

    def materialdicke(self, P, i, abtrag=None):
        """Materialdicke (mm) an den Orten P, die aus den Eckpunkten i entstanden sind: kürzester Weg zur Gegenseite."""
        P, i = np.asarray(P, float), np.asarray(i)
        aus = np.full(len(i), DICKE_MAX)
        fach = np.where(self.innen[i], -1, self._fach[i])
        for q in np.unique(fach):
            if q < 0:                                                # Zahnseite: Weg zur Außenseite
                j, baum = self._aussen
                m = np.nonzero(fach < 0)[0]
                d, z = baum.query(P[m], workers=-1)
                aus[m] = np.clip(d - (0 if abtrag is None else abtrag[j[z]]), 0, DICKE_MAX)
                continue
            j, baum = self._gegen[q]
            if baum is None:
                continue
            m = np.nonzero(fach == q)[0]
            d, z = baum.query(P[m], k=5, workers=-1)
            j = j[z]
            w = self.V[j] - P[m, None]
            tief = np.einsum("ijk,ijk->ij", w, self.N[j])            # > 0: Ort liegt vor der Gegenseite im Material
            seit = np.sqrt(np.maximum(d * d - tief * tief, 0))
            # Gegenseite liegt in Richtung des Materials (nicht über einen Spalt hinweg)
            gut = (np.einsum("ijk,ik->ij", w, self.N[i[m]]) < 0.1 * d) | (seit < 0.5)
            wert = np.where(seit < 0.5, np.maximum(tief, 0.0), d)
            if abtrag is not None:
                wert = np.maximum(wert - abtrag[j], 0.0)
            wert = np.where(gut, wert, np.inf)
            e = wert[np.arange(len(m)), gut.argmax(1)]
            aus[m] = np.where(np.isfinite(e), np.minimum(e, DICKE_MAX), DICKE_MAX)
        return aus.astype(np.float32)

    def setze_zahnseite(self, P, N):
        """Merkt sich die Seite, die auf den Zähnen liegt. P, N: Punkte der Zahnreihe in Dateikoordinaten."""
        d, j = cKDTree(P).query(self.V, distance_upper_bound=2.5, workers=-1)
        da = np.isfinite(d)
        m = np.zeros(self.n, np.float32)
        m[da] = ((N[j[da]] * self.N[da]).sum(1) < -0.25) & (d[da] < 1.6)
        for _ in range(6):
            m = 0.4 * m + 0.6 * (self.nach @ m) / self.grad
        self.innen = m > 0.5
        a = np.nonzero(~self.innen)[0]
        self._aussen = a, cKDTree(self.V[a])
        self.dicke = self._dicke0.copy()
        i = np.nonzero(self.innen)[0]
        if len(i):
            self.dicke[i] = self.materialdicke(self.V[i], i)

    # ------------------------------------------------------------------ Hilfen
    def dreiecke_an(self, i):
        """Alle Dreiecke, die einen der Punkte i berühren."""
        return np.unique(self._dreiecke(i)[1])

    def _dreiecke(self, i):
        """(Stelle in i, Dreieck) für alle Paare."""
        i = np.asarray(i, np.int64)
        a = self._pf_p[i]
        z = self._pf_p[i + 1] - a
        if z.sum() == 0:
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        lauf = np.arange(z.sum()) - np.repeat(np.cumsum(z) - z, z)
        return np.repeat(np.arange(len(i)), z), self._pf_i[np.repeat(a, z) + lauf]

    def normalen_an(self, V, N, i):
        """Rechnet die Normalen rund um die geänderten Punkte i neu (in N). Gibt die betroffenen Punkte zurück."""
        betroffen = np.unique(self.F[self.dreiecke_an(i)])
        f = self.F[self.dreiecke_an(betroffen)]
        a = V[f[:, 0]]
        fn = np.cross(V[f[:, 1]] - a, V[f[:, 2]] - a)
        k = np.minimum(np.searchsorted(betroffen, f), len(betroffen) - 1)
        da = betroffen[k] == f
        S = np.zeros((len(betroffen), 3))
        for c in range(3):
            for e in range(3):
                S[:, c] += np.bincount(k[da[:, e], e], fn[da[:, e], c], minlength=len(betroffen))
        l = np.linalg.norm(S, axis=1, keepdims=True)
        N[betroffen] = np.where(l > 1e-12, S / np.maximum(l, 1e-12), N[betroffen])
        return betroffen

    def netz(self, d, name=None):
        """Netz der Schiene mit den Verschiebungen d."""
        return Netz(self.V + d, self.F, name=name or self.name)

    def volumen(self, d):
        """Abgetragenes Volumen in mm³ (Differenz der eingeschlossenen Volumen)."""
        i = np.nonzero(np.any(d != 0, axis=1))[0]
        if not len(i):
            return 0.0
        f = self.F[self.dreiecke_an(i)]
        m = self.V[i].mean(0).astype(float)

        def v(E):
            a, b, c = E[f[:, 0]] - m, E[f[:, 1]] - m, E[f[:, 2]] - m
            return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
        return max(v(self.V) - v(self.V + d), 0.0)

    def abtrag_an(self, i, d):
        """Kürzester Abstand der Original-Eckpunkte i zur geschliffenen Oberfläche (mm)."""
        if not len(i):
            return np.zeros(0, np.float32)
        E = (self.V + d).astype(np.float64)
        P = self.V[i].astype(np.float64)
        # Suchraum: alles in der Nähe der geänderten Stelle
        r = float(np.linalg.norm(d[i], axis=1).max()) + 1.0
        lo, hi = P.min(0) - r, P.max(0) + r
        nah = ((E > lo) & (E < hi)).all(1)
        X, t = _proben(E, self.F, np.nonzero(nah[self.F].any(1))[0])
        _, q = cKDTree(X).query(P, k=6, workers=-1)
        aus = np.full(len(P), np.inf)
        for s in range(6):
            f = self.F[t[q[:, s]]]
            aus = np.minimum(aus, abstand_dreieck(P, E[f[:, 0]], E[f[:, 1]], E[f[:, 2]]))
        aus[~np.any(d[i] != 0, axis=1)] = 0.0
        return aus.astype(np.float32)


@dataclass
class Version:
    name: str
    d: np.ndarray                                   # Verschiebung je Eckpunkt (mm)
    abtrag: np.ndarray                              # Abstand zum Original je Eckpunkt (mm)
    rev: int = 0                                    # zählt Änderungen, für zwischengespeicherte Ergebnisse
    zurueck: list = field(default_factory=list)
    vor: list = field(default_factory=list)
    ergebnis: tuple = None                          # (Schlüssel, dict) der letzten Simulation


class Schliff:
    """Alle Versionen einer Schiene. aktiv = None bedeutet Original."""

    def __init__(self, koerper: Koerper):
        self.k = koerper
        self.versionen: list[Version] = []
        self.aktiv: Version | None = None
        self.messpunkte: list[int] = []                              # Eckpunkt-Nummern, für alle Versionen gemeinsam
        self.original = Version("Original", np.zeros((koerper.n, 3), np.float32), np.zeros(koerper.n, np.float32))
        self._strich = None

    @property
    def version(self):
        return self.aktiv or self.original

    # ------------------------------------------------------------------ Versionen
    def _name(self):
        belegt = {v.name for v in self.versionen}
        i = 1
        while f"Version {i}" in belegt:
            i += 1
        return f"Version {i}"

    def neu(self, vorlage=None, name=None):
        """Neue Version als Kopie der Vorlage (oder des Originals)."""
        q = vorlage or self.original
        v = Version(name or self._name(), q.d.copy(), q.abtrag.copy())
        self.versionen.append(v)
        self.aktiv = v
        return v

    def loesche(self, v):
        i = self.versionen.index(v)
        self.versionen.remove(v)
        if self.aktiv is v:
            self.aktiv = self.versionen[min(i, len(self.versionen) - 1)] if self.versionen else None

    def eindeutig(self, name, ausser=None):
        """Name ohne Dopplung und ohne Zeichen, die in Dateinamen stören."""
        name = " ".join("".join(c for c in name if c.isprintable() and c not in '<>:"/\\|?*').split())[:40].strip(". ")
        name = name or self._name()
        belegt = {v.name.lower() for v in self.versionen if v is not ausser} | {"original"}
        basis, i = name, 2
        while name.lower() in belegt:
            name = f"{basis} ({i})"
            i += 1
        return name

    # ------------------------------------------------------------------ Schleifen
    def beginne(self, werkzeug, radius, tiefe, mindestdicke=0.0, schutz=True, ebene=None):
        """Beginnt einen Strich: 'schleifen', 'plan', 'glaetten' oder 'zurueck'.

        ebene: feste Richtung für 'plan' (sonst die Fläche unter dem Werkzeug)."""
        v, n = self.aktiv, self.k.n
        self._strich = dict(w=werkzeug, r=float(radius), tiefe=float(tiefe), d0=v.d.copy(), a0=v.abtrag.copy(),
                            f=np.zeros(n, np.float32), weg=np.zeros((n, 3), np.float32),
                            dicke=float(mindestdicke), frei=~(self.k.innen & schutz), ebene=ebene, plan=None, ort=None,
                            grenze=False)

    @property
    def an_grenze(self):
        """Wurde im laufenden Strich die Mindestdicke erreicht?"""
        return self._strich is not None and self._strich["grenze"]

    def bewege(self, punkt, normale, E, N):
        """Führt das Werkzeug zu einem Punkt der jetzigen Oberfläche (Dateikoordinaten).

        normale: Flächennormale dort. E, N: aktuelle Ecken und Normalen – E wird mitgeführt, N nicht.
        Gibt die geänderten Eckpunkte zurück."""
        s = self._strich
        leer = np.zeros(0, np.int64)
        if s is None:
            return leer
        punkt = np.asarray(punkt, float)
        # dazwischenliegende Orte mitnehmen, damit schnelle Bewegungen keine Lücken lassen
        orte = [punkt]
        if s["ort"] is not None:
            weg = punkt - s["ort"]
            l = float(np.linalg.norm(weg))
            if l < 0.12 * s["r"]:
                return leer
            if l < 6 * s["r"]:
                m = max(1, int(np.ceil(l / (0.3 * s["r"]))))
                orte = [s["ort"] + weg * ((q + 1) / m) for q in range(m)]
        s["ort"] = punkt
        alle = [self._tupfer(o, np.asarray(normale, float), E, N) for o in orte]
        return np.unique(np.concatenate(alle))

    def _tupfer(self, ort, normale, E, N):
        s, k, v = self._strich, self.k, self.aktiv
        # Kandidaten über das Original suchen; die Oberfläche liegt höchstens so tief wie der bisherige Abtrag darunter
        reichweite = s["r"] + min(float(np.linalg.norm(v.d[k.baum.query(ort)[1]])) + 1.5, 8.0)
        i = np.asarray(k.baum.query_ball_point(ort, reichweite), np.int64)
        if not len(i):
            return i
        richtung = normale
        if s["w"] == "plan" and s["plan"] is not None:
            richtung = s["plan"][0]
        w = E[i] - ort
        ab = w @ richtung
        x = np.sqrt(np.maximum((w * w).sum(1) - ab * ab, 0)) / s["r"]        # Abstand von der Werkzeugachse
        hoehe = 1.2 * s["r"] + 1.0
        m = s["frei"][i] & (x < 1) & (np.abs(ab) < hoehe) & (N[i] @ richtung > 0.1)
        i, x = i[m], x[m]
        if not len(i):
            return i
        rand = np.clip((1 - x) / 0.6, 0, 1)
        f = (rand * rand * (3 - 2 * rand)).astype(np.float32)                # innen voll, zum Rand weich
        alt = v.d[i].copy()
        if s["w"] == "schleifen":
            r = -(N[i] * f[:, None]).sum(0) - 1e-6 * normale
            r /= np.linalg.norm(r)
            mehr = f > s["f"][i]
            i, f, alt = i[mehr], f[mehr], alt[mehr]
            dazu = r[None] * (s["tiefe"] * (f - s["f"][i]))[:, None]
            s["f"][i] = f
            neu = self._begrenze(i, alt, alt + dazu)
        elif s["w"] == "plan":
            if s["plan"] is None:
                n = normale
                if s["ebene"] is not None and n @ s["ebene"] > 0.75:
                    n = np.asarray(s["ebene"], float)
                nah = i[x < 0.4]
                s["plan"] = n, float((E[nah if len(nah) else i] @ n).max()) - s["tiefe"]    # höchste Stelle darunter
            n, h = s["plan"]
            ueber = E[i] @ n - h
            m = ueber > 1e-4
            i, x, alt, ueber = i[m], x[m], alt[m], ueber[m]
            hart = np.clip((1 - x) / 0.25, 0, 1)
            neu = self._begrenze(i, alt, alt - n[None] * np.minimum(ueber * hart, SCHRITT)[:, None])
        elif s["w"] == "zurueck":
            s["f"][i] = np.maximum(s["f"][i], f)
            l = np.linalg.norm(s["d0"][i], axis=1)
            neu = s["d0"][i] * np.clip(1 - s["tiefe"] * s["f"][i] / np.maximum(l, 1e-6), 0, 1)[:, None]
            kleiner = np.linalg.norm(neu, axis=1) < np.linalg.norm(alt, axis=1)
            neu = np.where(kleiner[:, None], neu, alt)
        else:                                                                # glätten
            M = (k.nach[i] @ E) / k.grad[i, None]
            neu = alt + N[i] * (0.6 * f * ((M - E[i]) * N[i]).sum(1))[:, None]
            aussen = np.maximum((neu * k.N[i]).sum(1), 0)                    # nie über das Original hinaus
            neu = self._begrenze(i, alt, neu - k.N[i] * aussen[:, None])
        neu = neu.astype(np.float32)
        ge = np.abs(neu - alt).max(1) > 1e-6 if len(i) else np.zeros(0, bool)
        i = i[ge]
        v.d[i] = neu[ge]
        v.abtrag[i] = np.maximum(-(v.d[i] * k.N[i]).sum(1), 0)               # vorläufig, genau nach dem Strich
        E[i] = k.V[i] + v.d[i]
        return i

    def _begrenze(self, i, alt, neu):
        """Hält die Mindestdicke ein: kürzt Verschiebungen, die zu nah an die Gegenseite führen."""
        grenze = self._strich["dicke"] if self._strich else 0.0
        if not len(i):
            return neu
        k, a = self.k, self.aktiv.abtrag
        P = k.V[i].astype(float)
        zu = np.nonzero(k.materialdicke(P + neu, i, a) < max(grenze, 0.02))[0]
        if not len(zu):
            return neu
        if self._strich:
            self._strich["grenze"] = True
        lo, hi = np.zeros(len(zu)), np.ones(len(zu))
        weg = neu[zu] - alt[zu]
        for _ in range(6):
            m = 0.5 * (lo + hi)
            ok = k.materialdicke(P[zu] + alt[zu] + weg * m[:, None], i[zu], a) >= max(grenze, 0.02)
            lo, hi = np.where(ok, m, lo), np.where(ok, hi, m)
        neu = np.array(neu, float)
        neu[zu] = alt[zu] + weg * lo[:, None]
        return neu

    def beende(self):
        """Schließt den Strich ab und merkt ihn für „Rückgängig“. Gibt die geänderten Eckpunkte zurück."""
        s, self._strich = self._strich, None
        if s is None:
            return np.zeros(0, np.int64)
        return self._merke(s["d0"], s["a0"])

    def _merke(self, d0, a0):
        v, k = self.aktiv, self.k
        i = np.nonzero(np.any(v.d != d0, axis=1))[0]
        if not len(i):
            return i
        # Abstand zum Original genau bestimmen – auch für Nachbarn, deren nächste Fläche sich geändert hat
        lo, hi = k.V[i].min(0) - 2, k.V[i].max(0) + 2
        nah = np.any(v.d != 0, axis=1) & ((k.V > lo) & (k.V < hi)).all(1)
        nah[i] = True
        i = np.nonzero(nah)[0]
        v.abtrag[i] = k.abtrag_an(i, v.d)
        v.zurueck.append((i.astype(np.int32), d0[i].copy(), a0[i].copy(), v.d[i].copy(), v.abtrag[i].copy()))
        del v.zurueck[:-200]
        v.vor.clear()
        v.rev += 1
        return i

    def rueckgaengig(self, vor=False):
        """Letzten Schritt zurücknehmen (oder wiederholen). Gibt die geänderten Eckpunkte zurück."""
        v = self.aktiv
        a, b = (v.vor, v.zurueck) if vor else (v.zurueck, v.vor)
        if not a:
            return np.zeros(0, np.int64)
        q = a.pop()
        v.d[q[0]], v.abtrag[q[0]] = (q[3], q[4]) if vor else (q[1], q[2])
        b.append(q)
        v.rev += 1
        return q[0].astype(np.int64)

    def zuruecksetzen(self):
        v = self.aktiv
        d0, a0 = v.d.copy(), v.abtrag.copy()
        v.d[:], v.abtrag[:] = 0, 0
        return self._merke(d0, a0)

    def flaeche_abtragen(self, staerke, tiefe, mindestdicke=0.0, schutz=True):
        """Trägt je Punkt staerke (0..1) · tiefe ab, z. B. an den Kontaktstellen."""
        k, v = self.k, self.aktiv
        d0, a0 = v.d.copy(), v.abtrag.copy()
        i = np.nonzero((np.asarray(staerke) > 1e-3) & ~(k.innen & schutz))[0]
        if not len(i):
            return i
        self._strich = dict(dicke=float(mindestdicke), grenze=False)
        weg = -k.glatt[i] * (tiefe * np.asarray(staerke)[i])[:, None]
        v.d[i] = self._begrenze(i, d0[i], d0[i] + weg)
        self._strich = None
        return self._merke(d0, a0)

    # ------------------------------------------------------------------ Messen
    def restdicke(self, i=None, v=None):
        """Materialdicke der Version (mm) an den Eckpunkten i (ohne Angabe: überall)."""
        v, k = v or self.version, self.k
        alle = i is None
        i = np.arange(k.n) if alle else np.atleast_1d(i)
        aus = k.dicke[i].copy()
        m = v.abtrag[i] > 0 if not k.innen.any() or not (v.abtrag[k.innen] > 0).any() else np.ones(len(i), bool)
        if m.any():
            aus[m] = k.materialdicke(k.V[i[m]] + v.d[i[m]], i[m], v.abtrag)
        return aus

    def kennzahlen(self, v=None):
        v = v or self.version
        i = np.nonzero(v.abtrag > SPUR)[0]
        return dict(max=float(v.abtrag.max()), volumen=self.k.volumen(v.d), flaeche=float(self.k.flaeche[i].sum()),
                    rest=float(self.restdicke(i, v).min()) if len(i) else None)

    def groesste_stellen(self, zahl=6, abstand=5.0, v=None):
        """Eckpunkte mit dem größten Abtrag, mindestens abstand mm auseinander."""
        a = (v or self.version).abtrag
        aus = []
        o = np.argsort(-a)[:40000]
        o = o[a[o] > max(0.03, 0.15 * float(a.max()))]
        P = self.k.V
        while len(o) and len(aus) < zahl:
            aus.append(int(o[0]))
            o = o[np.linalg.norm(P[o] - P[o[0]], axis=1) > abstand]
        return aus

    # ------------------------------------------------------------------ Sichern
    @staticmethod
    def schluessel(netz):
        """Kennung der Original-Schiene, unabhängig vom Dateinamen."""
        h = hashlib.sha1()
        h.update(np.ascontiguousarray(np.round(netz.V, 3), np.float32).tobytes())
        h.update(np.ascontiguousarray(netz.F, np.int32).tobytes())
        return h.hexdigest()[:20]

    def sichern(self, pfad):
        kopf = dict(format=1, versionen=[v.name for v in self.versionen], punkte=[int(p) for p in self.messpunkte])
        d = {"n": np.array([self.k.n]), "kopf": np.array(json.dumps(kopf))}
        for q, v in enumerate(self.versionen):
            i = np.nonzero(np.any(v.d != 0, axis=1))[0].astype(np.int32)
            d[f"i{q}"], d[f"d{q}"], d[f"a{q}"] = i, v.d[i], v.abtrag[i]
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        neu = pfad + ".neu"
        with open(neu, "wb") as f:
            np.savez_compressed(f, **d)
        os.replace(neu, pfad)

    def laden(self, pfad):
        """Übernimmt gesicherte Versionen, aktiv bleibt das Original. Gibt ihre Zahl zurück (0: fehlt/passt nicht)."""
        try:
            with np.load(pfad, allow_pickle=False) as d:
                kopf = json.loads(str(d["kopf"]))
                if int(d["n"][0]) != self.k.n or kopf["format"] != 1:
                    return 0
                vs = []
                for q, name in enumerate(kopf["versionen"]):
                    v = Version(str(name), np.zeros((self.k.n, 3), np.float32), np.zeros(self.k.n, np.float32))
                    i = d[f"i{q}"]
                    v.d[i], v.abtrag[i] = np.nan_to_num(d[f"d{q}"]), np.nan_to_num(d[f"a{q}"])
                    vs.append(v)
                punkte = [int(p) for p in kopf["punkte"] if 0 <= int(p) < self.k.n]
        except Exception:                                                # noqa: BLE001  (fehlende oder beschädigte Datei)
            return 0
        self.versionen, self.aktiv, self.messpunkte = vs, None, punkte
        return len(vs)


# --------------------------------------------------------------------------- Querschnitt
def querschnitt(V, F, ort, normale):
    """Schnittlinien eines Netzes mit einer Ebene: Strecken (n, 2, 3)."""
    h = (V - ort) @ normale
    s = h[F]
    m = (s.min(1) < 0) & (s.max(1) >= 0)
    F, s = F[m], s[m]
    if not len(F):
        return np.zeros((0, 2, 3))
    aus = np.zeros((len(F), 2, 3))
    n = np.zeros(len(F), int)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        k = np.nonzero(((s[:, a] < 0) != (s[:, b] < 0)) & (n < 2))[0]
        f = (s[k, a] / (s[k, a] - s[k, b]))[:, None]
        aus[k, n[k]] = V[F[k, a]] * (1 - f) + V[F[k, b]] * f
        n[k] += 1
    return aus[n == 2]
