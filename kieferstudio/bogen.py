"""Zahnbogen erkennen: trennt Zahnkronen von Zahnfleisch, Gaumen, Mundboden und Gipssockel.

Gipsmodelle haben einen großen Sockel, der bei der Einpassung sonst mehr zählt als die Zähne.
Erkannt werden die Kronen als schmaler Wall, der über seine Umgebung hinausragt."""
from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from .netz import ausduennen, eckpunkt_normalen, flaechenpunkte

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
        # Zellen, in denen zufällig nur die Unterseite getroffen wurde, sind keine Löcher
        med = ndimage.median_filter(E, 3)
        E = np.where((E < med - 1.5) & (med > -1e8), med, E)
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
        m &= (self.E > eb - 4.2) & (self.E < eb + 4.0)         # höher ragt nur der aufsteigende Kieferast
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
TIEFE = 11.5        # so weit unter die Kaufläche bleibt der Scan stehen: Backenzähne ... (mm)
TIEFE_VORN = 14.5   # ... und Schneidezähne, deren Kronen höher sind (mm)
SEITE = 3.5         # und so weit neben die Zahnkronen (mm)
GAUMEN = 24.0       # Gaumen im Oberkiefer bleibt bis zu dieser Tiefe erhalten (mm)


def _aussenabstand(m):
    """Vorzeichenbehafteter Abstand zum Rand einer Maske (innen negativ, mm)."""
    return (ndimage.distance_transform_edt(~m) - ndimage.distance_transform_edt(m)) * ZELLE


class Schnitt:
    """Trennfläche zwischen Zahnbogen (samt Zahnfleischsaum) und Sockel: wert(B) <= 0 bleibt stehen."""

    def __init__(self, bogen: Bogen, gaumen: bool, P, N):
        """P, N: dichte Oberflächenpunkte des Scans im Bissrahmen der Bogen-Erkennung."""
        b = self.b = bogen
        r = 24                                                  # Rand, damit außerhalb etwas steht (12 mm)
        m = np.pad(b.maske, r)
        E = np.pad(np.where(b.maske, b.spitze, np.nan), r, constant_values=np.nan)
        k = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
        self.S = ndimage.gaussian_filter(E[tuple(k)], 6.0)      # Höhe der Kaufläche, nach außen fortgesetzt
        self.b_maske, self._a, self._g = m, None, None
        self.W = self.abstand = ndimage.gaussian_filter(_aussenabstand(m), 4.0)
        self.lo = b.lo - r * ZELLE
        y = self.lo[1] + np.arange(m.shape[1]) * ZELLE
        vorn = y[m.any(0)].max() if m.any() else 0.0
        x = np.clip((y - (vorn - 24.0)) / 16.0, 0, 1)
        self.T = np.broadcast_to(TIEFE + (TIEFE_VORN - TIEFE) * x * x * (3 - 2 * x), m.shape)
        # oberste Fläche, von der Kaufläche her gesehen; an steilen Wänden zählt die tiefste Stelle im Umkreis von 1 mm
        self.K = ndimage.minimum_filter(np.pad(b.E, r, mode="edge"), 5)
        self.H = None
        if gaumen:
            from scipy.spatial import Delaunay
            i = np.argwhere(m)
            h = Delaunay(i[:: max(1, len(i) // 1500)]).find_simplex(
                np.stack(np.meshgrid(*map(np.arange, m.shape), indexing="ij"), -1).reshape(-1, 2)) >= 0
            self.H = ndimage.gaussian_filter(_aussenabstand(h.reshape(m.shape)), 2.0)
        self._falte(P, N)

    def _falte(self, P, N):
        """Umschlagfalte: tief neben den Zähnen dreht die Fläche wieder zur Kaufläche hin – dort beginnt der Sockel.

        Gesucht wird auf der Oberfläche selbst, damit auch Falten unter vorstehenden Zähnen gefunden werden."""
        t = self._bei(self.S, P) - P[:, 2] * self.b.vz
        w = self._bei(self.abstand, P)
        k = (N[:, 2] * self.b.vz > 0.5) & (t > 6.5) & (t < 26) & (w < 9)
        if self.H is not None:                                  # Gaumen ist keine Falte
            k &= ~((self._bei(self.H, P) < -1.0) & (self._bei(self.K, P) - P[:, 2] * self.b.vz < 2.0))
        form = self.W.shape
        i = np.round((P[k, :2] - self.lo) / ZELLE).astype(int)
        ok = ((i >= 0) & (i < form)).all(1)
        i, t = i[ok], t[k][ok]
        tief = np.full(form, 1e3)
        np.minimum.at(tief, (i[:, 0], i[:, 1]), t)
        # schmale Stufen am Zahnfleischrand zählen nicht, erst Flächen ab rund 2 mm Breite
        f = ndimage.binary_opening(ndimage.binary_closing(tief < 1e2), _scheibe(1.0)) & (tief < 1e2)

        def grenze(wert, wo, weich, sonst):
            """Kleinster Wert in der Umgebung, entlang des Bogens geglättet; ohne Falte: sonst."""
            g = np.where(wo, np.exp(-np.clip(wert, -30, 60) / weich), 0.0)
            v = np.where(wo, wert, 0.0)
            a, z = (ndimage.gaussian_filter(x, 9.0) for x in (g, g * v))
            e = 1e-3 * np.exp(-sonst / weich)
            return (z + e * sonst) / (a + e)
        self.W = self.abstand - np.minimum(grenze(self.abstand, f & (self.abstand > 0.5), 0.6, SEITE), SEITE)
        self.T = np.clip(grenze(tief, f, 0.8, TIEFE_VORN) - 0.8, 7.5, self.T)

    def _bei(self, K, B):
        return ndimage.map_coordinates(K, ((B[:, :2] - self.lo) / ZELLE).T, order=1, mode="nearest")

    def wert(self, B):
        h = B[:, 2] * self.b.vz
        t = self._bei(self.S, B) - h
        w = np.maximum(np.maximum(t - self._bei(self.T, B), self._bei(self.W, B)), -t - 3.0)
        if self.H is not None:
            # Gaumen: innerhalb des Bogens und von unten sichtbar. Flächen, die über den Zähnen zurückspringen
            # (Unterschnitt an der Lippenseite, Umschlagfalte, Sockel), gehören nicht dazu.
            verdeckt = self._bei(self.K, B) - h - 2.0
            w = np.minimum(w, np.maximum(np.maximum(t - GAUMEN, self._bei(self.H, B) + 1.0), verdeckt))
        return w

    def nach_aussen(self, B):
        """Waagerechte Richtung quer zum Zahnbogen zur Lippe/Wange hin, auf beiden Seiten der Zahnreihe."""
        if self._a is None:
            self._a = np.gradient(ndimage.gaussian_filter(_aussenabstand(_nach_hinten_offen(self.b_maske)), 5.0))
        q = np.stack([self._bei(g, B) for g in self._a], 1)
        return q / (np.linalg.norm(q, axis=1, keepdims=True) + 1e-9)

    def nach_innen(self, B):
        """Waagerechte Richtung zur Mitte der Zahnreihe; dort läuft ihre Länge gegen 0."""
        if self._g is None:
            self._g = np.gradient(self.abstand, ZELLE)
        q = -np.stack([self._bei(g, B) for g in self._g], 1)
        return q / np.maximum(1.0, np.linalg.norm(q, axis=1))[:, None]


def unterteilen(V, F, laenge, wert):
    """Teilt Dreiecke mit Kanten über laenge, solange die Trennfläche wert = 0 durch sie hindurchläuft."""
    def wo(D, g):
        X = np.concatenate([D, 0.5 * (D + np.roll(D, 1, axis=1)), D.mean(1, keepdims=True)], 1)
        w = wert(X.reshape(-1, 3)).reshape(-1, 7)
        gemischt = (w.min(1) <= 0) & (w.max(1) > 0)
        return gemischt | ((g > 6.0) & (np.abs(w).min(1) < g / 3))
    for _ in range(9):
        D = V[F]
        l = np.linalg.norm(D - np.roll(D, -1, axis=1), axis=2)            # Kanten 01, 12, 20
        g = l.max(1)
        t = np.nonzero(g > laenge)[0]
        if len(t):
            t = t[wo(D[t], g[t])]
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


def _nach_hinten_offen(m):
    """Hülle des Zahnbogens, nach hinten verlängert (als Maske)."""
    from scipy.spatial import Delaunay
    i = np.argwhere(m)
    i = i[:: max(1, len(i) // 1500)]
    i = np.vstack([i, i - [0, 200]])
    alle = np.stack(np.meshgrid(*map(np.arange, m.shape), indexing="ij"), -1).reshape(-1, 2)
    return (Delaunay(i).find_simplex(alle) >= 0).reshape(m.shape)


def _stuecke(F, zahl):
    """Nummer des zusammenhängenden Stücks je Eckpunkt (Kanten oder Dreiecke)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    k = np.vstack([F[:, i:i + 2] for i in range(F.shape[1] - 1)])
    return connected_components(coo_matrix((np.ones(len(k)), (k[:, 0], k[:, 1])), shape=(zahl,) * 2),
                                directed=False)[1]


def randkanten(F, zahl):
    """Offene Kanten (a, b) in der Umlaufrichtung ihres Dreiecks."""
    K = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    key = K.min(1) * zahl + K.max(1)
    _, inv, wie_oft = np.unique(key, return_inverse=True, return_counts=True)
    return K[wie_oft[inv.ravel()] == 1]


def _raender(V, F):
    """Offene Ränder: Kanten, Randnummer je Kante, Länge je Rand (mm) und ob es der Außenrand seines Stücks ist."""
    K = randkanten(F, len(V))
    if not len(K):
        return K, np.zeros(0, int), np.zeros(0), np.zeros(0, bool)
    l = _stuecke(K, len(V))[K[:, 0]]
    _, erste, l = np.unique(l, return_index=True, return_inverse=True)
    l = l.ravel()
    lang = np.bincount(l, np.linalg.norm(V[K[:, 0]] - V[K[:, 1]], axis=1))
    stueck = _stuecke(F, len(V))[K[erste, 0]]
    groesst = np.zeros(stueck.max() + 1)
    np.maximum.at(groesst, stueck, lang)
    return K, l, lang, lang >= groesst[stueck] - 1e-9


def loecher_schliessen(V, F, umfang=14.0, aussen=True):
    """Schließt Scanlöcher (Rand bis umfang mm) mit einem Fächer zur Lochmitte.
    aussen=False: der längste Rand jedes Stücks bleibt offen, weil er kein Loch ist."""
    K, l, lang, rand = _raender(V, F)
    if not len(K):
        return V, F
    n = np.bincount(l)
    mitte = np.stack([np.bincount(l, V[K[:, 0], i]) for i in range(3)], 1) / n[:, None]
    zu = (lang < umfang) & (n >= 3) & (aussen | ~rand)
    k = zu[l]
    if not k.any():
        return V, F
    return np.vstack([V, mitte]), np.vstack([F, np.stack([K[k, 1], K[k, 0], len(V) + l[k]], 1)])


def ohne_sockel(V, F, bogen, gaumen):
    """Zahnbogen eines Scans ohne Sockel. V im Bissrahmen der Bogen-Erkennung. Liefert (V, F, Schnitt)."""
    V, F = loecher_schliessen(np.asarray(V, float), np.asarray(F))
    s = Schnitt(bogen, gaumen, *flaechenpunkte(V, F, 0.4))
    V, F = unterteilen(V, F, 1.2, s.wert)
    V, F = zuschneiden(V, F, s.wert)
    if len(F) < 100:
        return V, F, s
    # lose Reste (Sockelkanten, Splitter) entfernen
    l = _stuecke(F, len(V))
    D = V[F]
    fl = np.bincount(l[F[:, 0]], np.linalg.norm(np.cross(D[:, 1] - D[:, 0], D[:, 2] - D[:, 0]), axis=1))
    F = F[fl[l[F[:, 0]]] > 0.04 * fl.max()]
    nutz, F = np.unique(F, return_inverse=True)
    return V[nutz], F.reshape(-1, 3), s


def _nachbarn(P, umkreis):
    """Dünn besetzte Nachbarschaft (Zeile, Spalte, Abstand) aller Punkte im Umkreis."""
    q = cKDTree(P).query_pairs(umkreis, output_type="ndarray")
    i = np.concatenate([q[:, 0], q[:, 1], np.arange(len(P))])
    j = np.concatenate([q[:, 1], q[:, 0], np.arange(len(P))])
    return i, j, np.linalg.norm(P[i] - P[j], axis=1)


def mit_saum(V, F, schnitt, knochen=None, hoehe=7.0, ringe=10, abstand=0.7):
    """Führt das Zahnfleisch vom Scanrand weiter über den Knochen, bis es sanft in ihm verschwindet.

    Ohne Saum endet der Scan als offene, scharfe Kante, und die leeren Zahnfächer des Modellknochens sind zu sehen.
    knochen: Punkte der Knochenoberfläche im selben Rahmen. Liefert (V, F, Zahl der Eckpunkte vor dem Saum)."""
    V, F = loecher_schliessen(V, F, 16.0, False)
    echt = len(V)
    K, l, lang, rand = _raender(V, F)
    K = K[((lang > 16.0) | rand & (lang > 12.0))[l]] if len(K) else K
    if not len(K):
        return V, F, echt
    # hintere Gaumenkante liegt weitab der Zähne: dort gibt es keinen Knochenrand zum Anschließen
    K = K[(schnitt._bei(schnitt.abstand, V[K[:, 0]]) < 7.0) & (schnitt._bei(schnitt.abstand, V[K[:, 1]]) < 7.0)]
    if len(K) < 10:
        return V, F, echt
    # Nur Ränder, unter denen Zahnfleisch fehlt. Am unteren Rand eines Lochs im Zahnfleisch ist nichts anzusetzen.
    kante = V[K[:, 1]] - V[K[:, 0]]
    fehlt = np.cross(kante, eckpunkt_normalen(V, F)[K].mean(1))
    fehlt = -float(schnitt.b.vz) * fehlt[:, 2] / (np.linalg.norm(fehlt, axis=1) + 1e-9)
    q, kq = np.unique(K, return_inverse=True)
    kq = kq.reshape(-1, 2)
    grad = np.maximum(np.bincount(kq.ravel(), minlength=len(q)), 1)
    for _ in range(12):
        e = (np.bincount(kq[:, 0], fehlt, len(q)) + np.bincount(kq[:, 1], fehlt, len(q))) / grad
        fehlt = 0.5 * fehlt + 0.25 * e[kq].sum(1)
    K = K[fehlt > -0.6]
    if len(K) < 10:
        return V, F, echt
    r, k = np.unique(K, return_inverse=True)
    k = k.reshape(-1, 2)
    n = len(r)
    R = V[r]
    from scipy.sparse import csr_matrix
    # Waagerecht vom Kiefer weg, quer zum Zahnbogen: zur Lippe/Wange (+1) oder zur Zunge (−1). Die Lage zur Zahnreihe
    # allein genügt nicht, weil die Lippenseite über vorstehenden Schneidezähnen weit zurückspringt.
    eben = np.c_[R[:, :2], np.zeros(n)]
    i, j, d = _nachbarn(eben, 5.0)
    w = np.exp(-0.5 * (d / 2.0) ** 2)
    A = csr_matrix((w, (i, j)), shape=(n, n))
    As = np.asarray(A.sum(1)).ravel()[:, None]
    quer = schnitt.nach_aussen(R)
    seite = ((2.5 * eckpunkt_normalen(V, F)[r, :2] - schnitt.nach_innen(R)) * quer).sum(1)
    # entlang des Randes mitteln (rund 5 mm): die Seite wechselt nur an den Enden der Zahnreihe
    zahl = np.maximum(np.bincount(k.ravel(), minlength=n), 1)
    for _ in range(200):
        seite = 0.4 * seite + 0.6 * (np.bincount(k[:, 0], seite[k[:, 1]], n)
                                     + np.bincount(k[:, 1], seite[k[:, 0]], n)) / zahl
    seite = seite[:, None]
    # am Bogenende geht es nach hinten, sonst eindeutig zur einen oder anderen Seite
    hinten = np.clip(1 - (R[:, 1:2] - R[:, 1].min()) / 6.0, 0, 1)
    seite = np.clip(seite * np.where(hinten > 0, 1.5, 1e6), -1, 1)
    aus = seite * quer + hinten * (1 - np.abs(seite)) * [0.0, -1.0]
    # ab hier zählen nur Nachbarn auf derselben Seite der Zahnreihe
    gleich = (aus[i] * aus[j]).sum(1) > 0.2
    gleich |= i == j
    i, j, d, w = i[gleich], j[gleich], d[gleich], w[gleich]
    A = csr_matrix((w, (i, j)), shape=(n, n))
    As = np.asarray(A.sum(1)).ravel()[:, None]

    def glatt(x):
        return (A @ x.reshape(n, -1) / As).reshape(x.shape)
    aus = glatt(aus)
    aus /= np.linalg.norm(aus, axis=1, keepdims=True) + 1e-6
    aus = np.concatenate([aus, np.zeros((n, 1))], 1)
    # Der Scanrand läuft oft in Zacken. Der Saum endet dagegen auf einer ruhigen Linie: gleiche Tiefe für alle
    # Punkte an derselben Stelle des Bogens, unterhalb der tiefsten Zacke.
    vz = float(schnitt.b.vz)
    t0 = -R[:, 2] * vz                                                      # wächst von der Kaufläche weg
    ende = t0.copy()
    np.maximum.at(ende, i, t0[j])
    ende = glatt(glatt(ende)) + hoehe
    ende = np.maximum(ende, t0 + 0.6 * hoehe)
    kurve = np.c_[glatt(R[:, :2]), np.zeros(n)]
    # Wie weit steht der Knochen auf jeder Höhe vor? Suche von außen nach innen.
    x = np.linspace(0, 1, ringe + 1)[1:]
    baum = cKDTree(knochen) if knochen is not None and len(knochen) else None
    stufen = np.arange(5.0, -6.1, -0.4)
    nah = d < 3.0
    neu, vor = [], np.zeros(n)
    for q in range(ringe):
        t = t0 + (ende - t0) * x[q]
        X = kurve + np.c_[np.zeros((n, 2)), -vz * t]
        u = np.full(n, -99.0)
        offen = np.ones(n, bool)
        for v in stufen if baum is not None else ():
            m = np.nonzero(offen)[0]
            if not len(m):
                break
            m = m[baum.query(X[m] + aus[m] * v, distance_upper_bound=0.7)[0] < 0.7]
            u[m], offen[m] = v, False
        # Zahnfächer überbrücken: der am weitesten vorstehende Knochen in 3 mm Umkreis gilt
        g = np.full(n, -99.0)
        np.maximum.at(g, i[nah], u[j[nah]])
        g = glatt(np.where(g < -90, -3.5 * x[q] ** 2, g + abstand))         # ohne Knochen: nach innen gerundet
        g = np.maximum(g, np.where(u > -90, u + 0.6 * abstand, -99.0))
        g = glatt(np.clip(g, vor - 1.0, vor + 1.2))                         # keine Stufen von Ring zu Ring
        vor = g
        auslauf = max(0.0, (x[q] - 0.75) / 0.25)
        misch = min(1.0, (q + 1) / 3)
        Y = R + (kurve - R) * misch + aus * (g * misch - 2.0 * auslauf ** 2)[:, None]
        Y[:, 2] = -vz * t
        for _ in range(2 + 3 * q):                              # Falten zwischen Nachbarn am Rand glätten
            Y = 0.5 * Y + 0.5 * np.stack([np.bincount(k[:, 0], Y[k[:, 1], c], n)
                                          + np.bincount(k[:, 1], Y[k[:, 0], c], n) for c in range(3)], 1) / zahl[:, None]
        neu.append(Y)
    nr = np.vstack([r[None], len(V) + np.arange(ringe * n).reshape(ringe, n)])
    D = []
    for q in range(ringe):
        a, b, c, e = nr[q][k[:, 0]], nr[q][k[:, 1]], nr[q + 1][k[:, 0]], nr[q + 1][k[:, 1]]
        D += [np.stack([b, a, c], 1), np.stack([b, c, e], 1)]
    return np.vstack([V] + neu), np.vstack([F] + D), echt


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
