"""Zahnbogen erkennen: trennt Zahnkronen von Zahnfleisch, Gaumen, Mundboden und Gipssockel.

Gipsmodelle haben einen großen Sockel, der bei der Einpassung sonst mehr zählt als die Zähne.
Erkannt werden die Kronen als schmaler Wall, der über seine Umgebung hinausragt."""
from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from .netz import ausduennen, flaechenpunkte

ZELLE = 0.5
WALL = 7.5          # halbe Breite, ab der eine Erhebung kein Zahnbogen mehr ist (mm)


def _scheibe(r):
    n = int(np.ceil(r / ZELLE))
    y, x = np.mgrid[-n:n + 1, -n:n + 1] * ZELLE
    return x * x + y * y <= r * r + 1e-9


class Bogen:
    """Karte der Kaufläche. Koordinaten im Bissrahmen; „hoch“ zeigt immer aus dem Zahnfleisch heraus."""

    def __init__(self, P, vz, ort=None, umkreis=6.5):
        """P: dichte Oberflächenpunkte im Bissrahmen, vz: −1 Oberkiefer (Kaufläche unten), +1 Unterkiefer.
        ort: ungefähre Lage der Zähne (x, y) aus der Vorlage – weiter weg wird nicht gesucht."""
        self.vz = vz
        self.ort, self.umkreis = ort, umkreis
        h = P[:, 2] * vz
        self.lo = P[:, :2].min(0) - 4
        n = np.ceil((P[:, :2].max(0) + 4 - self.lo) / ZELLE).astype(int) + 1
        self.n = n
        i = np.round((P[:, :2] - self.lo) / ZELLE).astype(int)
        E = np.full(n[0] * n[1], -1e9)
        np.maximum.at(E, i[:, 0] * n[1] + i[:, 1], h)
        E = E.reshape(n)
        gut = E > -1e8
        gut2 = ndimage.binary_closing(np.pad(gut, 4), iterations=2)[4:-4, 4:-4] | gut
        k = ndimage.distance_transform_edt(~gut, return_distances=False, return_indices=True)
        E = np.where(gut, E, E[tuple(k)])
        # Außen nicht die Schneidekante, sondern das niedrigste Umfeld fortsetzen
        tief = ndimage.minimum_filter(np.where(gut, E, 1e9), footprint=_scheibe(5.0))
        tief = np.where(tief > 1e8, np.nan, tief)
        k = ndimage.distance_transform_edt(np.isnan(tief), return_distances=False, return_indices=True)
        E = np.where(gut2, E, tief[tuple(k)])
        self.E, self.gut = E, gut2
        grund = ndimage.grey_opening(np.pad(E, 20, mode="edge"), footprint=_scheibe(WALL))[20:-20, 20:-20]
        self.wall = E - grund
        self._kronen()

    def _kronen(self):
        """Kronen = Wall, der bis nahe an die Kauebene reicht (schließt Kieferkamm hinter den Molaren aus)."""
        x, y = np.meshgrid(self.lo[0] + np.arange(self.n[0]) * ZELLE, self.lo[1] + np.arange(self.n[1]) * ZELLE,
                           indexing="ij")
        self.X, self.Y = x, y
        m = self.gut & (self.wall > 2.5)
        if self.ort is not None:
            d, _ = cKDTree(self.ort[:, :2]).query(np.c_[x[m], y[m]])
            m[m] = d < self.umkreis
        spitze = ndimage.maximum_filter(self.E, footprint=_scheibe(4.0))
        kamm = m & (self.E > spitze - 0.6)
        if kamm.sum() < 30:
            # hier ist kein Zahnbogen: nichts gilt als Krone
            self.maske = np.zeros_like(m)
            self.spitze, self.weit = np.full(m.shape, np.nan), np.full(m.shape, 1e3)
            return
        A = np.c_[x[kamm], y[kamm], np.ones(kamm.sum())]
        b = self.E[kamm]
        w = np.ones(len(b))
        zug = np.array([[1.0, 0, 0], [0, 1.0, 0]]) * 25 * np.sqrt(len(b))      # Ebene nicht beliebig kippen lassen
        for _ in range(25):
            ab = np.linalg.lstsq(np.vstack([A * w[:, None], zug]), np.r_[b * w, 0, 0], rcond=None)[0]
            r = b - A @ ab
            # Ebene soll oben auf den Zähnen liegen: Punkte darunter zählen wenig
            w = np.where(r > 0, 1.0, 1 / (1 + (r / 1.2) ** 2))
        self.ebene = ab
        eb = ab[0] * x + ab[1] * y + ab[2]
        m &= self.E > eb - 4.2
        # nur das größte zusammenhängende Stück (Zahnlücken bis ~10 mm überbrücken)
        lab, zahl = ndimage.label(ndimage.binary_dilation(m, _scheibe(5.0)))
        if zahl > 1:
            gr = np.bincount(lab[m], minlength=zahl + 1)
            gr[0] = 0
            m &= np.isin(lab, np.nonzero(gr > 0.12 * gr.max())[0])
        self.maske = m
        sp = np.where(m, self.E, -1e9)
        sp = ndimage.maximum_filter(sp, footprint=_scheibe(4.0))
        self.spitze = np.where(sp > -1e8, sp, np.nan)
        self.weit = ndimage.distance_transform_edt(~m) * ZELLE       # waagerechter Abstand zur Krone

    def _zelle(self, B):
        i = np.round((B[:, :2] - self.lo) / ZELLE).astype(int)
        ok = ((i >= 0) & (i < self.n)).all(1)
        i = np.clip(i, 0, self.n - 1)
        return i[:, 0], i[:, 1], ok

    def tiefe(self, B):
        """Tiefe unter der örtlichen Kaufläche und waagerechter Abstand zur Zahnkrone."""
        i, j, ok = self._zelle(B)
        t = self.spitze[i, j] - B[:, 2] * self.vz
        return np.where(ok, t, np.nan), np.where(ok, self.weit[i, j], 1e3)

    def ist_krone(self, B, tief=6.0, rand=1.0):
        t, w = self.tiefe(B)
        return (w <= rand) & (t < tief)

    def flaeche(self):
        return float(self.maske.sum() * ZELLE ** 2)


# --------------------------------------------------------------------------- Sockel abschneiden
TIEFE = 11.0        # so weit unter die Kaufläche bleibt der Scan stehen (mm)
SEITE = 4.5         # und so weit neben die Zahnkronen (mm)
GAUMEN = 24.0       # Gaumen im Oberkiefer bleibt bis zu dieser Tiefe erhalten (mm)


def _aussenabstand(m):
    """Vorzeichenbehafteter Abstand zum Rand einer Maske (innen negativ, mm)."""
    return (ndimage.distance_transform_edt(~m) - ndimage.distance_transform_edt(m)) * ZELLE


class Schnitt:
    """Trennfläche zwischen Zahnbogen (samt Zahnfleischsaum) und Sockel: wert(B) <= 0 bleibt stehen."""

    def __init__(self, bogen: Bogen, gaumen: bool):
        b = self.b = bogen
        r = 24                                                  # Rand, damit außerhalb etwas steht (12 mm)
        m = np.pad(b.maske, r)
        E = np.pad(np.where(b.maske, b.spitze, np.nan), r, constant_values=np.nan)
        k = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
        self.S = ndimage.gaussian_filter(E[tuple(k)], 6.0)      # Höhe der Kaufläche, nach außen fortgesetzt
        self.W = ndimage.gaussian_filter(_aussenabstand(m), 4.0)
        self.lo = b.lo - r * ZELLE
        self.H = None
        # Umschlagfalte: wo die Fläche tief neben den Zähnen flach wird, beginnt der Sockel
        G = ndimage.gaussian_filter(np.pad(b.E, r, mode="edge"), 1.0)
        gx, gy = np.gradient(G, ZELLE)
        flach = (np.hypot(gx, gy) < 0.9) & (self.S - G > 5.5) & (self.W > 1.0) & np.pad(b.gut, r)
        if gaumen:
            from scipy.spatial import Delaunay
            i = np.argwhere(m)
            h = Delaunay(i[:: max(1, len(i) // 1500)]).find_simplex(
                np.stack(np.meshgrid(*map(np.arange, m.shape), indexing="ij"), -1).reshape(-1, 2)) >= 0
            h = h.reshape(m.shape)
            self.H = ndimage.gaussian_filter(_aussenabstand(h), 2.0)
            flach &= ~h
        flach = ndimage.binary_opening(flach, _scheibe(1.0))
        # Abstand der Falte von den Kronen, entlang des Bogens geglättet, damit die Schnittkante ruhig läuft
        g = np.where(flach, np.exp(-np.minimum(self.W, 30.0) / 0.6), 0.0)
        a, z = ndimage.gaussian_filter(g, 7.0), ndimage.gaussian_filter(g * np.minimum(self.W, SEITE), 7.0)
        self.W = self.W - (z + 1e-4 * SEITE) / (a + 1e-4)

    def wert(self, B):
        c = ((B[:, :2] - self.lo) / ZELLE).T
        f = [ndimage.map_coordinates(K, c, order=1, mode="nearest") for K in (self.S, self.W, self.H) if K is not None]
        t = f[0] - B[:, 2] * self.b.vz
        w = np.maximum(t - TIEFE, f[1])
        if self.H is not None:
            w = np.minimum(w, np.maximum(t - GAUMEN, f[2] + 1.0))
        return w


def unterteilen(V, F, laenge, wo):
    """Teilt Dreiecke mit Kanten über laenge, solange wo(Mittelpunkt, Größe) wahr ist."""
    for _ in range(9):
        D = V[F]
        l = np.linalg.norm(D - np.roll(D, -1, axis=1), axis=2)            # Kanten 01, 12, 20
        g = l.max(1)
        t = np.nonzero(g > laenge)[0]
        if len(t):
            t = t[wo(D[t].mean(1), g[t])]
        if not len(t):
            break
        # längste Kante halbieren – gemeinsame Kanten werden in beiden Nachbarn geteilt
        j = l[t].argmax(1)
        a, b, c = F[t, j], F[t, (j + 1) % 3], F[t, (j + 2) % 3]
        key = np.minimum(a, b).astype(np.int64) * len(V) + np.maximum(a, b)
        u, inv = np.unique(key, return_inverse=True)
        inv = inv.ravel()
        neu = 0.5 * (V[u // len(V)] + V[u % len(V)])
        m = len(V) + inv
        rest = np.ones(len(F), bool)
        rest[t] = False
        V = np.vstack([V, neu])
        F = np.vstack([F[rest], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
    return V, F


def zuschneiden(V, F, wert):
    """Schneidet das Netz an der Fläche wert(V) = 0 sauber durch; behalten wird wert <= 0."""
    w = wert(V)
    innen = w <= 0
    n = innen[F].sum(1)
    ganz = F[n == 3]
    teil = F[(n == 1) | (n == 2)]
    if not len(teil):
        return V, ganz
    # einzelne Ecke (innen bei n=1, außen bei n=2) an die erste Stelle drehen
    e = innen[teil]
    allein = np.where(e.sum(1) == 1, e.argmax(1), (~e).argmax(1))
    i = np.arange(len(teil))
    a, b, c = teil[i, allein], teil[i, (allein + 1) % 3], teil[i, (allein + 2) % 3]
    kanten = np.concatenate([np.stack([a, b], 1), np.stack([a, c], 1)])
    kanten.sort(axis=1)
    u, inv = np.unique(kanten[:, 0].astype(np.int64) * len(V) + kanten[:, 1], return_inverse=True)
    inv = inv.ravel()
    p, q = u // len(V), u % len(V)
    f = (w[p] / (w[p] - w[q]))[:, None]
    neu = V[p] * (1 - f) + V[q] * f
    ab, ac = len(V) + inv[:len(teil)], len(V) + inv[len(teil):]
    eins = innen[a]
    F2 = [ganz, np.stack([a, ab, ac], 1)[eins], np.stack([ab, b, c], 1)[~eins], np.stack([ab, c, ac], 1)[~eins]]
    return np.vstack([V, neu]), np.vstack(F2)


def ohne_sockel(V, F, bogen, gaumen):
    """Zahnbogen eines Scans ohne Sockel. V im Bissrahmen der Bogen-Erkennung. Liefert (V, F)."""
    s = Schnitt(bogen, gaumen)
    V = np.asarray(V, float)
    V, F = unterteilen(V, np.asarray(F), 1.2, lambda M, g: np.abs(s.wert(M)) < g)
    V, F = zuschneiden(V, F, s.wert)
    if len(F) < 100:
        return V, F
    # lose Reste (Sockelkanten, Splitter) entfernen
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    k = np.vstack([F[:, :2], F[:, 1:]])
    _, l = connected_components(coo_matrix((np.ones(len(k)), (k[:, 0], k[:, 1])), shape=(len(V),) * 2), directed=False)
    D = V[F]
    fl = np.bincount(l[F[:, 0]], np.linalg.norm(np.cross(D[:, 1] - D[:, 0], D[:, 2] - D[:, 0]), axis=1))
    F = F[fl[l[F[:, 0]]] > 0.01 * fl.max()]
    nutz, F = np.unique(F, return_inverse=True)
    return V[nutz], F.reshape(-1, 3)


def dichte_punkte(V, F, abstand=0.45):
    p, n = flaechenpunkte(V, F, abstand)
    return ausduennen(p, n, abstand)


def vorlage_kronen(anatomie, k, tief=6.0):
    """Sichtbare Kronenpunkte des Modellgebisses: (Punkte, Normalen, Zahnnummern)."""
    vz = -1 if k == "ok" else 1
    P, N, Z = anatomie.vorlage(k, 0.7)
    m = Z > 0
    P, N, Z = P[m], N[m], Z[m]
    h = P @ anatomie.Rb[2] * vz
    g = np.zeros(len(P), bool)
    for z in np.unique(Z):
        i = Z == z
        g[i] = h[i] > h[i].max() - tief
    return P[g], N[g], Z[g]


NEIGUNGEN = (0.0, -6.0, 6.0, -12.0, 12.0)
GROESSEN = (0.82, 0.90, 0.98, 1.06, 1.14)


def _gekippt(r, P, Rb, grad):
    """Lage r um die Querachse (Bissrahmen) gekippt, Drehpunkt = Scanmitte."""
    from .platzierung import Passung
    w = np.radians(grad)
    D = Rb.T @ np.array([[1, 0, 0], [0, np.cos(w), -np.sin(w)], [0, np.sin(w), np.cos(w)]]) @ Rb
    c = r.s * r.R @ P.mean(0) + r.t
    return Passung(D @ r.R, D @ (r.t - c) + c, r.s, r.fehler)


def _starts(P, r, zP, Rb):
    """Startlagen in verschiedenen Größen, Zahnbogen vorn angelegt. zP im Bissrahmen."""
    X = P @ r.R.T @ Rb.T
    v = np.array([np.median(X[:, 0]), np.quantile(X[:, 1], 0.985), np.median(X[:, 2])])
    z = np.array([np.median(zP[:, 0]), np.quantile(zP[:, 1], 0.985), np.median(zP[:, 2])])
    return [(r.R, Rb.T @ (z - s * v), s) for s in GROESSEN]


def kronen_einpassen(P, N, start, vorlage, Rb, vz, skala=True, runden=4):
    """Passt den Scan nur über die Zahnkronen ein. Liefert (Passung, Maske der Kronenpunkte, Bogen).

    Die Grobpassung darf durch einen Sockel um einige Grad und Millimeter verfälscht sein."""
    from . import platzierung as pl
    zP, zN, _ = vorlage
    zB = zP @ Rb.T
    ziel = pl.Punktwolke(zP, zN)
    cP, cN = pl.auswahl(zP, zN, 2500, 4)
    dP, dN = pl.auswahl(zP, zN, 700, 7)

    def bogen(r, umkreis):
        B = (r.s * P @ r.R.T + r.t) @ Rb.T
        b = Bogen(B, vz, zB[:, :2], umkreis)
        return b, b.ist_krone(B)

    def verfeinern(m, lagen, frei):
        scan = pl.Punktwolke(P[m], N[m])
        sP, sN = pl.auswahl(P[m], N[m], 2500, 5)
        return min((pl.icp(scan, ziel, sP, sN, cP, cN, *q[:3], frei, 40, 0.8, 0.8, 1e-4) for q in lagen),
                   key=lambda q: q[3])

    r = start
    if skala:
        kand = []
        for grad in NEIGUNGEN:
            q = _gekippt(start, P, Rb, grad)
            b, m = bogen(q, 10.0)
            if m.sum() < 200:
                continue
            scan = pl.Punktwolke(P[m], N[m])
            eP, eN = pl.auswahl(P[m], N[m], 700, 8)
            for u in [(q.R, q.t, q.s)] + _starts(eP, q, zB, Rb):
                kand.append((pl.icp(scan, ziel, eP, eN, dP, dN, *u, True, 12, 0.8, 0.8, 1e-3), m))
        if not kand:
            return start, np.zeros(len(P), bool), None
        kand.sort(key=lambda q: q[0][3])
        r = pl.Passung(*min((verfeinern(m, [q], True) for q, m in kand[:3]), key=lambda q: q[3]))
    for i in range(runden):
        b, m = bogen(r, 7.0 if i == 0 else 6.0)
        if m.sum() < 200:
            break
        neu = pl.Passung(*verfeinern(m, [(r.R, r.t, r.s)], skala))
        weg = np.linalg.norm((r.s * P[m] @ r.R.T + r.t) - (neu.s * P[m] @ neu.R.T + neu.t), axis=1).max()
        r = neu
        if weg < 0.15:
            break
    b, m = bogen(r, 6.0)
    return r, m, b
