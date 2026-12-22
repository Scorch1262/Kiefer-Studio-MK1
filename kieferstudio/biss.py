"""Schlussbiss finden: setzt den Unterkiefer in die Lage der besten Verzahnung.

Nötig, wenn Ober- und Unterkiefer einzeln gescannt wurden (z. B. zwei Gipsmodelle).
1. Grobsuche: viele Lagen (seitlich, vor/zurück, Drehung) auf den Höhenkarten der Kronen
2. Feinsuche: die besten Lagen werden unter leichtem Druck zusammengesetzt
3. Bewertung: viel gleichmäßiger Kontakt rechts und links, Frontzähne in üblicher Stellung"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .mechanik import Hoehenkarte, Kiefer, Lage, drehmatrix, drehvektor

DECKE = 2.0         # Luft über 2 mm zählt überall gleich (mm)
KONTAKT = 0.35      # so eng gilt als verzahnt (mm)


def karten(ok, uk, Rb, zelle=0.25, rand=8.0):
    PU = np.vstack([V[::7] for V, _ in uk]) @ Rb.T
    PO = np.vstack([V[::7] for V, _ in ok]) @ Rb.T
    lo = np.maximum(PU[:, :2].min(0), PO[:, :2].min(0)) - rand
    hi = np.minimum(PU[:, :2].max(0), PO[:, :2].max(0)) + rand
    return (Hoehenkarte.aus_flaechen(ok, Rb, False, (lo, hi), zelle),
            Hoehenkarte.aus_flaechen(uk, Rb, True, (lo, hi), zelle))


@dataclass
class Bissguete:
    luft: float             # mittlere Luft zwischen den Kauflächen (mm)
    rechts: float           # verzahnte Fläche rechts/links/vorn (mm²)
    links: float
    vorn: float
    overjet: float          # Schneidekanten: oben vor unten (mm)
    ueberbiss: float        # senkrechte Überdeckung der Schneidezähne (mm)
    mitte: float            # Versatz der Mittellinien vorn (mm, + = Unterkiefer nach rechts)
    mitte_h: float = 0.0    # dasselbe hinten
    wert: float = 0.0       # Gesamtbewertung, klein = gut


def _front(B, vz):
    """Schneidekante: (Mitte x, Vorderkante y, Höhe der Kante) aus Kronenpunkten im Bissrahmen."""
    x0 = 0.5 * (np.quantile(B[:, 0], 0.02) + np.quantile(B[:, 0], 0.98))
    m = np.abs(B[:, 0] - x0) < 5.0
    m &= B[:, 1] > np.quantile(B[m, 1], 0.6) if m.sum() > 20 else True
    Q = B[m] if m.sum() > 20 else B
    kante = np.quantile(Q[:, 2] * vz, 0.985)
    oben = Q[Q[:, 2] * vz > kante - 1.0]
    return x0, float(np.median(oben[:, 1])), float(kante * vz)


def mittelachse(Q):
    """Symmetrieachse eines Zahnbogens (Punkte x, y): liefert (x bei y=0, Steigung dx/dy).

    Der Bogen wird an der Achse gespiegelt und mit sich selbst zur Deckung gebracht; fehlende
    Zähne auf einer Seite stören kaum, weil nur die 70 % besten Paare zählen."""
    Q = Q[np.random.default_rng(3).choice(len(Q), min(len(Q), 1500), replace=False)]
    baum = cKDTree(Q)
    best = None
    x0 = 0.5 * (np.quantile(Q[:, 0], 0.02) + np.quantile(Q[:, 0], 0.98))
    for v in (-3.0, 0.0, 3.0):
        M, t = np.diag([-1.0, 1.0]), np.array([2 * (x0 + v), 0.0])
        for _ in range(40):
            S = Q @ M.T + t
            d, i = baum.query(S)
            k = d <= np.quantile(d, 0.7)
            A, B = Q[k], Q[i[k]]
            ma, mb = A.mean(0), B.mean(0)
            U, _, Vt = np.linalg.svd((B - mb).T @ (A - ma))
            M = U @ np.diag([1.0, -np.sign(np.linalg.det(U @ Vt))]) @ Vt      # Spiegelung erzwingen
            t = mb - M @ ma
        f = float(np.sqrt((d[k] ** 2).mean()))
        if best is None or f < best[0]:
            best = f, M, t
    _, M, t = best
    a = 0.5 * np.arctan2(M[1, 0], M[0, 0])                  # Normale der Achse
    n = np.array([np.cos(a), np.sin(a)])
    if abs(n[0]) < abs(n[1]):
        n = np.array([-n[1], n[0]])
    n = n * np.sign(n[0])
    c = float(n @ t) / 2                                    # Achse: n·p = c
    return c / n[0], -n[1] / n[0]


class Bisssuche:
    def __init__(self, ok, uk, Rb):
        """ok/uk: Listen (V, F) nur der Zahnkronen, Unterkiefer ungefähr passend."""
        self.Rb = Rb
        self.vorgabe = 1.0                  # Gewicht der „üblichen“ Zahnstellung; 0 = nur Kontakt zählt
        self.bleiben = 0.0                  # Abzug je mm Entfernung von der jetzigen Lage (fürs Einrasten)
        self.ho, self.hu = karten(ok, uk, Rb)
        P, _ = self.hu.punkte(4)
        # Der Druck greift dort an, wo sich wirklich Zähne gegenüberstehen – sonst kippt der Kiefer in Zahnlücken
        h, _, _, da = self.ho.abtasten(P[:, 0], P[:, 1])
        d = np.where(da, h - P[:, 2], np.inf)
        if da.sum() > 60:
            nah = d < np.quantile(d[da], 0.02) + 4.0
            P = P[nah] if nah.sum() > 60 else P
        self.mitte = P.mean(0) @ Rb
        k = Kiefer(Rb, np.array([self.mitte, self.mitte]), self.mitte, [])
        k.setze_kontakt(self.ho, self.hu, haerte=40.0, schritt=3)
        self.k = k
        self.B = k.P @ Rb.T
        self.a = float(k.A[0]) if len(k.A) else 0.0
        self.fo = _front(np.vstack([V for V, _ in ok]) @ Rb.T, -1)
        self.fu = _front(np.vstack([V for V, _ in uk]) @ Rb.T, 1)
        self.c = self.mitte @ Rb.T
        # Mittelachsen beider Zahnbögen, vorn und hinten
        ao = mittelachse(self.ho.punkte(3)[0][:, :2])
        au = mittelachse(self.hu.punkte(3)[0][:, :2])
        y = np.quantile(self.B[:, 1], [0.97, 0.10]) if len(self.B) else np.zeros(2)
        self.achse_o = ao
        self.achse_u = np.stack([au[0] + au[1] * y, y, np.full(2, self.c[2])], 1)
        # Zonen: rechts/links hinten, vorn (nach der Tiefe der Zahnreihe)
        y = self.B[:, 1]
        self.vorn = y > np.quantile(y, 0.70) if len(y) else np.zeros(0, bool)
        self.re = ~self.vorn & (self.B[:, 0] > self.c[0])
        self.li = ~self.vorn & (self.B[:, 0] <= self.c[0])

    @property
    def brauchbar(self):
        return len(self.B) >= 80

    # ------------------------------------------------------------------ Grobsuche
    def _grob(self, dx, dy, w):
        """Schnelle Schätzung: ablegen, über drei Auflagen ausrichten, verbleibende Luft messen."""
        X = self.B[:, 0] - self.c[0]
        Y = self.B[:, 1] - self.c[1]
        cw, sw = np.cos(w), np.sin(w)
        x = cw * X - sw * Y + self.c[0] + dx
        y = sw * X + cw * Y + self.c[1] + dy
        h, _, _, da = self.ho.abtasten(x, y)
        if da.sum() < 60:
            return None
        d = (h - self.B[:, 2])[da]
        A = np.c_[x[da], y[da], np.ones(da.sum())]
        e = np.zeros(3)
        zonen = [m[da] for m in (self.re, self.li, self.vorn)]
        if min(m.sum() for m in zonen) > 15:
            r = d
            for _ in range(3):
                T = []
                for m in zonen:
                    i = np.nonzero(m)[0]
                    j = i[np.argsort(r[i])[: max(3, int(0.02 * len(i)))]]
                    T.append(np.r_[A[j].mean(0), d[j].mean()])
                T = np.array(T)
                try:
                    e = np.linalg.solve(T[:, :3], T[:, 3])
                except np.linalg.LinAlgError:
                    e = np.zeros(3)
                    break
                if np.hypot(e[0], e[1]) > 0.14:                # höchstens ~8° kippen
                    e[:2] *= 0.14 / np.hypot(e[0], e[1])
                r = d - A @ e
        r = d - A @ e
        r -= np.partition(r, max(3, int(0.01 * len(r))))[max(3, int(0.01 * len(r)))]
        return float(np.clip(r, 0, DECKE).mean() + 60 / da.sum() + 0.6 * np.hypot(e[0], e[1])), e

    def _mitten(self, X):
        """Seitlicher Versatz der bewegten Unterkiefer-Mittelachse X (2 Punkte, Bissrahmen) zur oberen."""
        return X[:, 0] - (self.achse_o[0] + self.achse_o[1] * X[:, 1])

    def grobsuche(self, dxs, dys, ws):
        aus = []
        for w in ws:
            A = self.achse_u[:, :2] - self.c[:2]
            A = A @ np.array([[np.cos(w), np.sin(w)], [-np.sin(w), np.cos(w)]]) + self.c[:2]
            for dy in dys:
                for dx in dxs:
                    q = self._grob(dx, dy, w)
                    if q is None:
                        continue
                    ueber = self._front_strafe(self.fo[1] - (self.fu[1] + dy), None, self._mitten(A + [dx, dy]))
                    aus.append((q[0] + self.vorgabe * ueber + self.bleiben * (np.hypot(dx, dy) + 25 * abs(w)),
                                dx, dy, w, q[1]))
        aus.sort(key=lambda q: q[0])
        return aus

    @staticmethod
    def _front_strafe(overjet, ueberbiss, mitte):
        """Übliche Stellung bevorzugen, ohne echte Abweichungen zu verbieten. mitte: Versatz vorn, hinten."""
        s = min(0.03 * max(0.0, overjet - 2.5, 1.0 - overjet) ** 1.5, 0.25)
        s += sum(0.045 * min(max(0.0, abs(m) - 0.4), 4.0) ** 1.5 for m in mitte)
        s += 0.05 * max(0.0, abs(mitte[0] - mitte[1]) - 0.4)            # Bögen gegeneinander verdreht
        if ueberbiss is not None:
            s += 0.03 * max(0.0, abs(ueberbiss - 2.0) - 3.0)
        return s

    # ------------------------------------------------------------------ Feinsuche
    def _setzen(self, start, kraft=80.0):
        """Unter leichtem Druck zusammensetzen; weich geführt, damit nichts wegrutscht oder kippt."""
        X = start.anwenden(self.k.P, self.mitte) @ self.Rb.T
        h, _, _, da = self.ho.abtasten(X[:, 0], X[:, 1])
        if da.sum() < 60:
            return None
        start.t = start.t + self.Rb[2] * float(np.min((h - X[:, 2])[da]) - 0.02)
        fuehrung = (self.mitte, self.Rb[2] * kraft, 3000.0, 6.0, drehmatrix(start.w), start.t.copy())
        lage, _, _ = self.k.loesen(None, start, frei=True, kraft_frei=fuehrung, max_it=80)
        if np.degrees(np.linalg.norm(lage.w)) > 14:            # umgekippt: kein brauchbarer Biss
            return None
        return lage

    def guete(self, lage):
        X = lage.anwenden(self.k.P, self.mitte) @ self.Rb.T
        h, _, _, da = self.ho.abtasten(X[:, 0], X[:, 1])
        if da.sum() < 60:
            return None
        d = (h - X[:, 2])
        eng = da & (d < KONTAKT)
        fu = lage.anwenden(np.array([[self.fu[0], self.fu[1], self.fu[2]]]) @ self.Rb, self.mitte)[0] @ self.Rb.T
        mv, mh = self._mitten(lage.anwenden(self.achse_u @ self.Rb, self.mitte) @ self.Rb.T)
        g = Bissguete(float(np.clip(d[da], 0, DECKE).mean()),
                      *(float((eng & m).sum() * self.a) for m in (self.re, self.li, self.vorn)),
                      overjet=self.fo[1] - fu[1], ueberbiss=fu[2] - self.fo[2], mitte=float(mv), mitte_h=float(mh))
        seiten = min(g.rechts, g.links)
        kipp = np.degrees(np.linalg.norm(lage.w))
        g.wert = (g.luft + 60 / da.sum()
                  - 0.45 * (1 - np.exp(-(g.rechts + g.links) / 60)) - 0.35 * (1 - np.exp(-seiten / 25))
                  + 0.15 * abs(g.rechts - g.links) / max(g.rechts + g.links, 10.0)
                  + 0.004 * max(0.0, kipp - 3) ** 1.5 + self.vorgabe * self._front_strafe(g.overjet, g.ueberbiss, (mv, mh)))
        if self.bleiben:
            E = self.k.P[::25]
            D = ((lage.anwenden(E, self.mitte) - E) @ self.Rb.T)[:, :2]
            g.wert += self.bleiben * float(np.linalg.norm(D, axis=1).mean())
        return g

    def _lage(self, dx, dy, w, e=None):
        """Lage aus Verschiebung/Drehung in der Bissebene; e: Ausgleichsebene der Grobsuche."""
        c, s = np.cos(w), np.sin(w)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        if e is not None:
            n = np.array([-e[0], -e[1], 1.0])
            n /= np.linalg.norm(n)
            v = np.cross([0, 0, 1.0], n)
            K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
            R = (np.eye(3) + K + K @ K / (1 + n[2])) @ R
        return Lage(self.Rb.T @ np.array([dx, dy, 0.0]), drehvektor(self.Rb.T @ R @ self.Rb))

    def suchen(self, weit=True, zahl=12, melden=None):
        """Beste Lage (Lage, Bissguete) oder None. weit=False: nur in der Nähe der jetzigen Lage."""
        if not self.brauchbar:
            return None
        if weit:
            # Fronten in übliche Stellung bringen, von dort aus großzügig suchen
            y0 = np.clip(self.fo[1] - 2.5 - self.fu[1], -6, 6)
            x0 = float(np.clip(-self._mitten(self.achse_u).mean(), -4, 4))
            G = self.grobsuche(x0 + np.arange(-3, 3.1, 1.0), y0 + np.arange(-6, 6.1, 1.0), np.radians([-3, 0, 3]))
            G += self.grobsuche(np.arange(-2, 2.1, 1.0), np.arange(-4, 4.1, 1.0), np.radians([0]))
            G.sort(key=lambda q: q[0])
        else:
            G = self.grobsuche(np.arange(-1.5, 1.6, 0.5), np.arange(-1.5, 1.6, 0.5), np.radians([-1, 0, 1]))
        if not G:
            return None
        if melden:
            melden(0.35)
        # rund um die besten Rasterlagen verfeinern, dann zusammensetzen
        best, orte = [], []
        abst = 0.9 if weit else 0.35
        for q in G:
            o = np.array([q[1], q[2], q[3] * 25])
            if all(np.linalg.norm(o - p) > abst for p in orte):
                orte.append(o)
                best.append(q)
            if len(best) == zahl:
                break
        aus = []
        for i, (_, dx, dy, w, _) in enumerate(best):
            st = 0.4 if weit else 0.2
            lok = self.grobsuche(dx + np.array([-st, 0, st]), dy + np.array([-st, 0, st]),
                                 w + np.radians([-1.0, 0, 1.0]))
            _, dx, dy, w, e = lok[0]
            lage = self._setzen(self._lage(dx, dy, w, e))
            g = self.guete(lage) if lage is not None else None
            if g is not None:
                aus.append((g.wert, i, lage, g))
            if melden:
                melden(0.35 + 0.6 * (i + 1) / len(best))
        if not aus:
            return None
        aus.sort(key=lambda q: q[0])
        self.alle = aus
        return aus[0][2], aus[0][3]

    def vorschlaege(self, abstand=0.8, zahl=5):
        """Deutlich verschiedene Lagen der letzten Suche, beste zuerst: [(Lage, Bissguete)]."""
        E = self.k.P[::25]
        X, aus = [], []
        for _, _, lage, g in self.alle:
            x = lage.anwenden(E, self.mitte)
            if all(np.linalg.norm(x - y, axis=1).mean() > abstand for y in X):
                X.append(x)
                aus.append((lage, g))
            if len(aus) == zahl:
                break
        return aus
