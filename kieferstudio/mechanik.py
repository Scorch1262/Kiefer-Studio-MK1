"""Mechanik: Höhenkarten der Kauflächen, Kiefergelenk, Muskeln, Kräftegleichgewicht.

Koordinaten (Schädel): x = rechts (vom Patienten aus), y = vorn, z = oben, Einheit mm.
Der Unterkiefer ist ein starrer Körper. Seine Lage ist eine Drehung R um den Mittelpunkt
der beiden Kondylen plus eine Verschiebung t. Gesucht wird die Lage, in der sich
Muskelkräfte, Zahnkontakte und Kiefergelenke im Gleichgewicht befinden.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from .netz import flaechenpunkte

LEER = 1e3
STUETZE = 12.0      # Nachgiebigkeit der Zähne im Vergleichsbiss (N/mm³)
HOECKER = 0.15      # Krümmung der Höcker im Vergleichsbiss (1/mm), entspricht rund 30° Höckerneigung
MITAKTIV = 1.2      # Gewicht der gemeinsamen Aktivierung aller Schließmuskeln beim lockeren Biss


# --------------------------------------------------------------------------- Drehungen
def drehmatrix(w):
    w = np.asarray(w, float)
    a = float(np.sqrt(w @ w))
    K = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    if a < 1e-9:
        return np.eye(3) + K
    return np.eye(3) + np.sin(a) / a * K + (1 - np.cos(a)) / a ** 2 * (K @ K)


def drehvektor(R):
    c = np.clip((np.trace(R) - 1) / 2, -1, 1)
    a = np.arccos(c)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    if a < 1e-7:
        return v / 2
    return v * a / (2 * np.sin(a))


@dataclass
class Lage:
    """Lage des Unterkiefers relativ zur Ausgangslage (t in mm, w = Drehvektor in rad)."""
    t: np.ndarray = field(default_factory=lambda: np.zeros(3))
    w: np.ndarray = field(default_factory=lambda: np.zeros(3))

    def vektor(self):
        return np.concatenate([self.t, self.w])

    @staticmethod
    def aus(v):
        v = np.asarray(v, float)
        return Lage(v[:3].copy(), v[3:].copy())

    def anwenden(self, P, zentrum):
        return (np.asarray(P, float) - zentrum) @ drehmatrix(self.w).T + zentrum + self.t

    def matrix(self, zentrum):
        M = np.eye(4)
        M[:3, :3] = drehmatrix(self.w)
        M[:3, 3] = zentrum + self.t - M[:3, :3] @ zentrum
        return M


# --------------------------------------------------------------------------- Höhenkarten
class Hoehenkarte:
    """Kaufläche als Höhenfeld über der Bissebene (Bissrahmen: Zeilen von Rb)."""

    def __init__(self, x0, y0, zelle, H, oben):
        self.x0, self.y0, self.zelle, self.H, self.oben = x0, y0, zelle, H, oben

    @staticmethod
    def rahmen(P):
        lo = P[:, :2].min(0) - 6
        hi = P[:, :2].max(0) + 6
        return lo, hi

    @classmethod
    def aus_flaechen(cls, teile, Rb, oben, grenzen, zelle=0.25):
        """teile: Liste (V,F) in Schädelkoordinaten. oben=True -> höchster Punkt je Zelle
        (Unterkiefer), sonst tiefster (Oberkiefer)."""
        (x0, y0), (x1, y1) = grenzen
        nx, ny = int((x1 - x0) / zelle) + 2, int((y1 - y0) / zelle) + 2
        H = np.full(nx * ny, -LEER if oben else LEER, np.float64)
        for V, F in teile:
            Vb = np.asarray(V, float) @ Rb.T
            tri = Vb[F]
            drin = ((tri[:, :, 0].max(1) > x0) & (tri[:, :, 0].min(1) < x1)
                    & (tri[:, :, 1].max(1) > y0) & (tri[:, :, 1].min(1) < y1))
            if not drin.any():
                continue
            P, _ = flaechenpunkte(Vb, F[drin], zelle * 0.8)
            ix = np.round((P[:, 0] - x0) / zelle).astype(np.int64)
            iy = np.round((P[:, 1] - y0) / zelle).astype(np.int64)
            ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
            k, z = iy[ok] * nx + ix[ok], P[ok, 2]
            if oben:
                np.maximum.at(H, k, z)
            else:
                np.minimum.at(H, k, z)
        H = H.reshape(ny, nx)
        # einzelne Löcher schließen, ganz leicht glätten (nur innerhalb gültiger Zellen)
        gut = np.abs(H) < LEER / 2
        f = ndimage.maximum_filter if oben else ndimage.minimum_filter
        Hf = f(H, 3)
        loch = ~gut & ndimage.binary_closing(gut, np.ones((3, 3)))
        H = np.where(loch, Hf, H)
        gut = np.abs(H) < LEER / 2
        g = ndimage.gaussian_filter(gut.astype(float), 0.7)
        w = ndimage.gaussian_filter(np.where(gut, H, 0.0), 0.7)
        H = np.where(gut, w / np.maximum(g, 1e-6), H)
        return cls(x0, y0, zelle, H, oben)

    def gueltig(self):
        return np.abs(self.H) < LEER / 2

    def abtasten(self, x, y):
        """Höhe und Steigung (bilinear). Außerhalb: ungültig (LEER, Steigung 0)."""
        ny, nx = self.H.shape
        u = (x - self.x0) / self.zelle
        v = (y - self.y0) / self.zelle
        i = np.floor(u).astype(np.int64)
        j = np.floor(v).astype(np.int64)
        drin = (i >= 0) & (j >= 0) & (i < nx - 1) & (j < ny - 1)
        i = np.where(drin, i, 0)
        j = np.where(drin, j, 0)
        a, b = u - i, v - j
        flach = self.H.ravel()
        k = j * nx + i
        h00, h10, h01, h11 = flach[k], flach[k + 1], flach[k + nx], flach[k + nx + 1]
        h = (h00 * (1 - a) + h10 * a) * (1 - b) + (h01 * (1 - a) + h11 * a) * b
        gx = ((h10 - h00) * (1 - b) + (h11 - h01) * b) / self.zelle
        gy = ((h01 - h00) * (1 - a) + (h11 - h10) * a) / self.zelle
        m = np.maximum.reduce([np.abs(h00), np.abs(h10), np.abs(h01), np.abs(h11)])
        ok = drin & (m < LEER / 2)
        return h, gx, gy, ok

    def punkte(self, schritt=2):
        """Rasterpunkte der Kaufläche samt Grundfläche je Punkt (für die Kontaktprüfung)."""
        ny, nx = self.H.shape
        J, I = np.mgrid[0:ny:schritt, 0:nx:schritt]
        z = self.H[J, I]
        ok = np.abs(z) < LEER / 2
        P = np.stack([self.x0 + I[ok] * self.zelle, self.y0 + J[ok] * self.zelle, z[ok]], 1)
        return P, (schritt * self.zelle) ** 2


# --------------------------------------------------------------------------- Kiefergelenk
@dataclass
class Gelenk:
    """Federmodell des Kiefergelenks (je Seite), Kräfte in N, Wege in mm."""
    druck: float = 400.0        # Kondylus gegen Diskus/Gelenkpfanne
    zug: float = 15.0           # Kapsel und Bänder beim Absinken
    hinten: float = 100.0       # Weg nach hinten
    vorn: float = 1.5           # Weg nach vorn entlang der Gelenkbahn
    seitlich: float = 100.0
    neigung: float = np.radians(35.0)   # Kondylenbahnneigung
    weich: float = 1.5

    def bahn(self, dy):
        """Höhe der Gelenkbahn bei Vorschub dy und ihre Steigung."""
        T = np.tan(self.neigung)
        if dy <= 0:
            return 0.0, 0.0
        s = np.sqrt(dy * dy + self.weich ** 2)
        return -T * (s - self.weich), -T * dy / s

    def auswerten(self, d):
        """Energie, Kraft-Gradient, Steifigkeit und Gelenkdruck für Kondylenversatz d."""
        dx, dy, dz = d
        zs, st = self.bahn(dy)
        g = dz - zs
        k = self.druck if g > 0 else self.zug
        ky = self.hinten if dy < 0 else self.vorn
        E = 0.5 * k * g * g + 0.5 * ky * dy * dy + 0.5 * self.seitlich * dx * dx
        n = np.array([0.0, -st, 1.0])
        G = k * g * n + np.array([self.seitlich * dx, ky * dy, 0.0])
        H = k * np.outer(n, n) + np.diag([self.seitlich, ky, 0.0])
        druck = np.linalg.norm(k * g * n) if g > 0 else 0.0
        if dy < 0:
            druck = float(np.hypot(druck, self.hinten * dy))
        return E, G, H, float(druck)


# --------------------------------------------------------------------------- Muskeln
@dataclass
class Muskel:
    schluessel: str
    name: str
    seite: str            # "R" / "L"
    fmax: float           # größte Kraft in N
    ursprung: np.ndarray  # am Schädel
    ansatz: np.ndarray    # am Unterkiefer (Ausgangslage)
    schliesser: bool = True
    l_opt: float = 0.0    # Länge mit größter Kraft
    l_faser: float = 0.0  # Faseranteil der Länge


def kraft_laenge(l, l_opt, l_faser):
    """Aktive Kraft-Längen-Kurve (Thelen 2003, Breite 0,45): Anteil der Höchstkraft."""
    e = (l - l_opt) / l_faser
    return np.exp(-(e ** 2) / 0.45)


def passiv(l, l_opt, l_faser):
    """Passive Dehnungskraft: beginnt an der optimalen Länge, exponentiell steigend."""
    e = np.maximum(0.0, (l - l_opt) / l_faser)
    return (np.exp(4.0 * e / 0.6) - 1) / (np.exp(4.0) - 1)


# --------------------------------------------------------------------------- Gleichgewicht
@dataclass
class Ergebnis:
    lage: Lage
    bisskraft: float
    kontakte: np.ndarray          # Punkte (Schädel), an denen Kraft übertragen wird
    kontaktkraft: np.ndarray      # N je Punkt
    gelenkdruck: tuple            # (rechts, links) in N
    gelenkweg: tuple              # Kondylenversatz (rechts, links) in mm
    aktivierung: np.ndarray
    muskelkraft: np.ndarray
    muskellaenge: np.ndarray
    iterationen: int = 0
    rest: float = 0.0


class Kiefer:
    """Mechanisches Modell: Kauflächen + Gelenke + Muskeln."""

    def __init__(self, Rb, kondylen, inzisal, muskeln, gelenk=None):
        self.Rb = np.asarray(Rb, float)
        self.kondylen = np.asarray(kondylen, float)       # [rechts, links]
        self.zentrum = self.kondylen.mean(0)
        self.inzisal = np.asarray(inzisal, float)
        self.muskeln = list(muskeln)
        self.gelenk = gelenk or Gelenk()
        self.O = np.array([m.ursprung for m in self.muskeln], float).reshape(-1, 3)
        self.I = np.array([m.ansatz for m in self.muskeln], float).reshape(-1, 3)
        self.fmax = np.array([m.fmax for m in self.muskeln], float)
        self.schliesser = np.array([m.schliesser for m in self.muskeln], bool)
        self._opt()
        self.karte = None
        self.P = np.zeros((0, 3))
        self.A = np.zeros(0)
        self.K = np.zeros(0)

    # -- Öffnungsbewegung ----------------------------------------------------
    def oeffnung(self, mm, breite=None):
        """Lage bei Mundöffnung um `mm` (Schneidekante): Drehung + Vorgleiten."""
        r = np.linalg.norm((self.inzisal - self.zentrum)[1:])
        anteil = np.clip(mm / 45.0, 0, 1)
        vor = 12.0 * anteil ** 1.25
        zs, _ = self.gelenk.bahn(vor)
        # Rest der Öffnung kommt aus der Drehung
        dreh = max(mm + zs * 0.6, 0.0) / r
        return Lage(np.array([0.0, vor, zs]), np.array([-dreh, 0.0, 0.0]))

    def _opt(self):
        if not self.muskeln:
            self.l_opt = self.l_faser = np.zeros(0)
            return
        l0 = np.linalg.norm(self.O - self.I, axis=1)
        q = self.oeffnung(17.0)
        lo = np.linalg.norm(self.O - q.anwenden(self.I, self.zentrum), axis=1)
        self.l_opt = np.where(self.schliesser, lo, l0)
        self.l_faser = 0.5 * l0
        self.l_ruhe = l0

    def laengen(self, lage):
        return np.linalg.norm(self.O - lage.anwenden(self.I, self.zentrum), axis=1)

    def kraefte(self, akt, l):
        return self.fmax * (akt * kraft_laenge(l, self.l_opt, self.l_faser)
                            + 0.5 * passiv(l, self.l_opt, self.l_faser))

    # -- Kontaktflächen --------------------------------------------------------
    def setze_kontakt(self, karte_ok, karte_uk, haerte=250.0, schritt=2):
        """Kauflächen setzen. karte_uk liefert die Prüfpunkte des Unterkiefers."""
        self.karte = karte_ok
        Pb, a = karte_uk.punkte(schritt)
        # nur Punkte, die die Gegenseite überhaupt erreichen können
        h, _, _, ok = karte_ok.abtasten(Pb[:, 0], Pb[:, 1])
        nah = ndimage.binary_dilation(karte_ok.gueltig(), iterations=int(8 / karte_ok.zelle))
        i = np.clip(((Pb[:, 0] - karte_ok.x0) / karte_ok.zelle).astype(int), 0, nah.shape[1] - 1)
        j = np.clip(((Pb[:, 1] - karte_ok.y0) / karte_ok.zelle).astype(int), 0, nah.shape[0] - 1)
        m = nah[j, i] & ~(ok & (h - Pb[:, 2] > 14))
        self.P = Pb[m] @ self.Rb              # zurück in Schädelkoordinaten
        self.A = np.full(m.sum(), a)
        self.K = np.full(m.sum(), haerte)

    def kontakt(self, R, t):
        """Eindringtiefe d, Ableitung n (Schädelkoordinaten) und bewegte Punkte."""
        X = (self.P - self.zentrum) @ R.T + self.zentrum + t
        B = X @ self.Rb.T
        h, gx, gy, ok = self.karte.abtasten(B[:, 0], B[:, 1])
        d = np.where(ok, B[:, 2] - h, -9.0)
        aktiv = (d > 0) & (d < 3.0)
        i = np.nonzero(aktiv)[0]
        n = np.stack([-gx[i], -gy[i], np.ones(len(i))], 1) @ self.Rb
        return i, d[i], n, X[i]

    # -- Löser -------------------------------------------------------------------
    def loesen(self, akt, start=None, ziel=None, frei=False, kraft_frei=None, max_it=60, haerte=1.0):
        """Gleichgewicht für feste Muskelaktivierung.

        ziel: Liste (Richtung, Sollweg, Steifigkeit) am Schneidezahnpunkt (Knirschbewegung).
        frei=True: ohne Gelenk und Muskeln, nur Zusammendrücken der Zahnreihen mit
        kraft_frei am Punkt der Zahnreihenmitte (zum Finden des Bisses); wahlweise mit
        weicher Führung um eine Bezugslage: (Punkt, Kraft, Nmm/rad, N/mm, R0, t0)."""
        L = start or Lage()
        R, t = drehmatrix(L.w), np.array(L.t, float)
        C = self.zentrum
        skal = 1 / 45.0
        S = np.diag([1, 1, 1, skal, skal, skal])
        mu = 1e-3
        f = None
        runden = 3 if (not frei and len(self.muskeln)) else 1
        it = 0
        for _runde in range(runden):
            if not frei and len(self.muskeln):
                l = np.linalg.norm(self.O - ((self.I - C) @ R.T + C + t), axis=1)
                f = self.kraefte(akt, l)
            E, g, H = self._energie(R, t, f, ziel, frei, kraft_frei, haerte)
            for _ in range(max_it):
                it += 1
                gs, Hs = S @ g, S @ H @ S
                if np.linalg.norm(gs) < 0.02:
                    break
                ok = False
                for _v in range(12):
                    D = Hs + np.eye(6) * (mu * (1 + np.trace(Hs) / 6))
                    s = -np.linalg.solve(D, gs)
                    gr = np.linalg.norm(s)
                    if gr > 1.5:
                        s *= 1.5 / gr
                    q = S @ s
                    R2, t2 = drehmatrix(q[3:]) @ R, t + q[:3]
                    E2, g2, H2 = self._energie(R2, t2, f, ziel, frei, kraft_frei, haerte)
                    if E2 <= E + 1e-9:
                        ok = True
                        break
                    mu = min(mu * 6 + 1e-6, 1e6)
                if not ok:
                    break
                klein = E - E2 < 1e-7 * (1 + abs(E)) and gr < 1e-4
                R, t, E, g, H = R2, t2, E2, g2, H2
                mu = max(mu * 0.25, 1e-9)
                if klein:
                    break
        # Rundungsfehler der aufmultiplizierten Drehung entfernen
        U, _, Vt = np.linalg.svd(R)
        R = U @ Vt
        self._letzte = (R, t, H, g)
        return Lage(t, drehvektor(R)), it, float(np.linalg.norm(S @ g))

    def _energie(self, R, t, f, ziel, frei, kraft_frei, haerte):
        C = self.zentrum
        c2 = C + t
        E, g, H = 0.0, np.zeros(6), np.zeros((6, 6))

        def punkt(X, G, HH=None):
            """Gradient/Steifigkeit eines Punktes auf (t, Drehung um c2) umrechnen."""
            r = X - c2
            g[:3] += G
            g[3:] += np.cross(r, G)
            if HH is not None:
                Kx = np.array([[0, r[2], -r[1]], [-r[2], 0, r[0]], [r[1], -r[0], 0]])  # -[r]x
                J = np.hstack([np.eye(3), Kx])
                H[:] += J.T @ HH @ J

        if self.karte is not None and len(self.P):
            i, d, n, X = self.kontakt(R, t)
            if len(i):
                k = self.K[i] * self.A[i] * haerte
                E += 0.5 * float((k * d * d).sum())
                J = np.hstack([n, np.cross(X - c2, n)])
                g += J.T @ (k * d)
                H += (J * k[:, None]).T @ J
        if frei:
            X0, F, kr, kt, R0, t0 = kraft_frei if len(kraft_frei) == 6 else (*kraft_frei, 0.0, 0.0, None, None)
            X = R @ (X0 - C) + c2
            E -= float(F @ X)
            punkt(X, -F)
            H += np.diag([1e-3] * 3 + [1.0] * 3)
            if kr:                                  # weiche Führung gegen Umkippen (Nmm/rad)
                w = drehvektor(R @ R0.T)
                E += 0.5 * kr * float(w @ w)
                g[3:] += kr * w
                H[3:, 3:] += kr * np.eye(3)
            if kt:                                  # und gegen seitliches Wegrutschen (N/mm, in der Bissebene)
                Q = kt * (np.eye(3) - np.outer(self.Rb[2], self.Rb[2]))
                E += 0.5 * float((t - t0) @ Q @ (t - t0))
                g[:3] += Q @ (t - t0)
                H[:3, :3] += Q
            return E, g, H
        for s in range(2):
            X = R @ (self.kondylen[s] - C) + c2
            e, G, HH, _ = self.gelenk.auswerten(X - self.kondylen[s])
            E += e
            punkt(X, G, HH)
        if f is not None:
            X = (self.I - C) @ R.T + c2
            D = X - self.O
            l = np.linalg.norm(D, axis=1)
            u = D / l[:, None]
            E += float((f * l).sum())
            G = f[:, None] * u
            g[:3] += G.sum(0)
            g[3:] += np.cross(X - c2, G).sum(0)
        if ziel:
            X = R @ (self.inzisal - C) + c2
            for richtung, soll, k in ziel:
                a = float(richtung @ (X - self.inzisal)) - soll
                E += 0.5 * k * a * a
                punkt(X, k * a * richtung, k * np.outer(richtung, richtung))
        return E, g, H

    def auswerten(self, lage, akt, it=0, rest=0.0):
        R, t = drehmatrix(lage.w), lage.t
        if self.karte is not None and len(self.P):
            i, d, n, X = self.kontakt(R, t)
            fk = self.K[i] * self.A[i] * d
        else:
            X, fk = np.zeros((0, 3)), np.zeros(0)
        wege, druck = [], []
        for s in range(2):
            d = lage.anwenden(self.kondylen[s], self.zentrum) - self.kondylen[s]
            wege.append(d)
            druck.append(self.gelenk.auswerten(d)[3])
        l = self.laengen(lage)
        return Ergebnis(lage, float(fk.sum()), X, fk, tuple(druck), tuple(wege), np.array(akt),
                        self.kraefte(akt, l), l, it, rest)

    # -- Muskelverteilung ----------------------------------------------------------
    def pressen(self, bisskraft, start=None, akt0=None):
        """Sucht die Aktivierung der Schließmuskeln für eine gewünschte Gesamt-Beißkraft.

        Verteilung: zur Hälfte statische Optimierung (kleinste Summe Fmax·a² – Muskeln, die in
        dieser Lage wirksamer beißen, übernehmen mehr), zur Hälfte gleichmäßige Mitaktivierung,
        wie sie beim Pressen im EMG zu sehen ist."""
        akt = np.where(self.schliesser, 0.25, 0.0) if akt0 is None else np.array(akt0, float)
        lage = start or Lage()
        erg = None
        for runde in range(14):
            lage, it, rest = self.loesen(akt, lage)
            erg = self.auswerten(lage, akt, it, rest)
            if runde >= 3 and abs(erg.bisskraft - bisskraft) < 0.004 * bisskraft + 0.2:
                break
            g = self._wirkung(lage)
            # a_m ~ Wirkung je Newton Muskelkraft; negative Beiträge fallen weg
            a = np.where(self.schliesser, np.maximum(g / self.fmax, 0.0), 0.0)
            if a.max() <= 0:
                break
            mittel = float((a * self.fmax).sum() / self.fmax[self.schliesser].sum())
            a = np.where(self.schliesser, 0.5 * a + 0.5 * mittel, 0.0)
            if runde < 4:
                neu = a * (bisskraft / max(float((a * g).sum()), 1e-6))
                m = 0.6 if runde else 1.0
                akt = np.clip((1 - m) * akt + m * neu, 0, 1.0)
            else:
                akt = np.clip(akt * np.clip(bisskraft / max(erg.bisskraft, 1.0), 0.6, 1.6), 0, 1.0)
            if runde >= 5 and akt[self.schliesser].min() >= 1.0:
                break
        return erg

    def locker(self, bisskraft, start=None, gelenkschutz=0.6):
        """Lockeres Zubeißen: Wer hält den Kiefer, wenn nur leicht gebissen wird?

        Gesucht ist die Aktivierung mit der kleinsten Summe aus Muskelanstrengung und
        Gelenkbelastung (die beiden in Kiefermodellen üblichen Ziele „kleinste Muskelarbeit“
        und „kleinste Gelenklast“), die genau die gewünschte Beißkraft ergibt. Stören einzelne
        Zahnkontakte das Gleichgewicht, müssen dadurch bestimmte Muskeln oder ein Gelenk mehr tragen."""
        from scipy.optimize import nnls
        S = np.nonzero(self.schliesser)[0]
        summe = self.fmax[S].sum()
        a_n, p_n = 2.5 * bisskraft / summe, 0.42 * bisskraft
        phi = np.sqrt(self.fmax[S] / summe) / a_n
        g = np.sqrt(gelenkschutz / 2) / p_n
        mit = np.full(len(S), MITAKTIV / np.sqrt(len(S)) / a_n)     # alle Schließer ziehen ähnlich stark mit
        akt = np.where(self.schliesser, a_n, 0.0)
        lage = start or Lage()
        letzte = []
        for runde in range(26):
            lage, _, _ = self.loesen(akt, lage)
            e = self.auswerten(lage, akt)
            dq = self._antwort(lage)                       # 6 x Muskeln: Lageänderung je Aktivierung
            dB = (self._dkraft(lage) @ dq)[S]
            dP = (self._dgelenk(lage) @ dq)[:, S]
            w = 300.0 / bisskraft
            A = np.vstack([np.diag(mit), np.diag(phi), g * dP, w * dB[None]])
            b = np.concatenate([mit * a_n, 0 * phi, -g * (np.array(e.gelenkdruck) - dP @ akt[S]),
                                [w * (bisskraft - e.bisskraft + dB @ akt[S])]])
            neu = np.zeros_like(akt)
            neu[S] = np.minimum(nnls(A, b)[0], 1.0)
            schritt = float(np.abs(neu - akt).max())
            akt = akt + (0.6 if runde < 5 else 0.25) * (neu - akt)
            if runde >= 10:
                letzte.append(akt)
            if runde > 3 and schritt < 0.02 * a_n:
                letzte = [akt]
                break
        # Wechselnde Kontaktpunkte lassen die Lösung leicht pendeln – Mittel nehmen, Kraft genau einstellen
        akt = np.mean(letzte, 0)
        for _ in range(12):
            lage, it, rest = self.loesen(akt, lage)
            e = self.auswerten(lage, akt, it, rest)
            if abs(e.bisskraft - bisskraft) < 0.01 * bisskraft:
                break
            akt = np.minimum(akt * np.clip(bisskraft / max(e.bisskraft, 0.1 * bisskraft), 0.7, 1.4), 1.0)
        return e

    def gleichmaessig(self, karte_uk, zahnmitten, bisskraft):
        """Vergleichsbiss: gleiche Kraft, aber alle Seitenzähne tragen rechts und links gleichmäßig.

        Dazu sitzt jeder Seitenzahn mit einem Höcker in einer passenden, etwas nachgiebigen Grube
        (Neigung wie bei echten Höckern), der Biss ist also gut verzahnt und seitengleich."""
        merk = self.karte, self.P, self.A, self.K
        B = np.asarray(zahnmitten) @ self.Rb.T
        X, Y = np.meshgrid(karte_uk.x0 + np.arange(karte_uk.H.shape[1]) * karte_uk.zelle,
                           karte_uk.y0 + np.arange(karte_uk.H.shape[0]) * karte_uk.zelle)
        H = np.full(karte_uk.H.shape, LEER)
        P = []
        for x, y, _ in B:
            r = np.hypot(X - x, Y - y)
            m = (r < 3.4) & karte_uk.gueltig()
            if m.sum() < 40:
                continue
            z = float(np.quantile(karte_uk.H[m], 0.95))
            H[r < 3.4] = z - HOECKER * r[r < 3.4] ** 2
            q = r < 2.0
            P.append(np.stack([X[q], Y[q], z - HOECKER * r[q] ** 2], 1))
        if len(P) < 4:
            return None
        P = np.vstack(P)
        self.karte = Hoehenkarte(karte_uk.x0, karte_uk.y0, karte_uk.zelle, H, False)
        self.P = P @ self.Rb
        self.A = np.full(len(P), karte_uk.zelle ** 2)
        self.K = np.full(len(P), STUETZE)
        try:
            return self.locker(bisskraft)
        finally:
            self.karte, self.P, self.A, self.K = merk

    def _antwort(self, lage):
        """Lageänderung (6) je Einheit Aktivierung für alle Muskeln."""
        R, t = drehmatrix(lage.w), lage.t
        _, _, H = self._energie(R, t, None, None, False, None, 1.0)
        c2 = self.zentrum + t
        XI = (self.I - self.zentrum) @ R.T + c2
        D = XI - self.O
        l = np.linalg.norm(D, axis=1)
        u = D / l[:, None]
        G = np.hstack([u, np.cross(XI - c2, u)]) * (self.fmax * kraft_laenge(l, self.l_opt, self.l_faser))[:, None]
        S = np.diag([1, 1, 1, 1 / 45, 1 / 45, 1 / 45])
        return -S @ np.linalg.solve(S @ H @ S + np.eye(6) * 0.05, S @ G.T)

    def _dkraft(self, lage):
        """Ableitung der Beißkraft nach der Lage."""
        R, t = drehmatrix(lage.w), lage.t
        i, _, n, X = self.kontakt(R, t)
        k = self.K[i] * self.A[i]
        return (np.hstack([n, np.cross(X - self.zentrum - t, n)]) * k[:, None]).sum(0)

    def _dgelenk(self, lage):
        """Ableitung des Gelenkdrucks (rechts, links) nach der Lage, numerisch."""
        R, t = drehmatrix(lage.w), lage.t

        def druck(q):
            R2 = drehmatrix(q[3:]) @ R
            return np.array([self.gelenk.auswerten(R2 @ (c - self.zentrum) + self.zentrum + t + q[:3] - c)[3]
                             for c in self.kondylen])
        h = np.array([1e-4] * 3 + [2e-6] * 3)
        return np.stack([(druck(h[i] * np.eye(6)[i]) - druck(-h[i] * np.eye(6)[i])) / (2 * h[i]) for i in range(6)], 1)

    def _wirkung(self, lage):
        """dBisskraft/dAktivierung je Muskel im aktuellen Gleichgewicht."""
        return self._dkraft(lage) @ self._antwort(lage)
