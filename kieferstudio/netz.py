"""STL-Dateien lesen/schreiben und einfache Netz-Werkzeuge (nur numpy/scipy)."""
from __future__ import annotations

import os
import re

import numpy as np


class NetzFehler(Exception):
    """Datei ist keine lesbare STL-Datei."""


class Netz:
    """Dreiecksnetz mit gemeinsamen Eckpunkten."""

    __slots__ = ("V", "F", "_N", "name")

    def __init__(self, V, F, N=None, name=""):
        self.V = np.asarray(V, np.float32)
        self.F = np.asarray(F, np.int32)
        self._N = None if N is None else np.asarray(N, np.float32)
        self.name = name

    @property
    def N(self):
        if self._N is None:
            self._N = eckpunkt_normalen(self.V, self.F)
        return self._N

    def bewegt(self, M):
        """Kopie, mit 4x4-Matrix (Drehung/Verschiebung/gleichmäßige Skalierung) bewegt."""
        M = np.asarray(M, float)
        R = M[:3, :3]
        s = np.cbrt(np.linalg.det(R))
        return Netz(self.V @ R.T.astype(np.float32) + M[:3, 3].astype(np.float32), self.F,
                    self.N @ (R / s).T.astype(np.float32), self.name)


def eckpunkt_normalen(V, F):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(b - a, c - a).astype(np.float64)
    N = np.zeros((len(V), 3))
    for k in range(3):
        for i in range(3):
            N[:, k] += np.bincount(F[:, i], fn[:, k], minlength=len(V))
    l = np.linalg.norm(N, axis=1, keepdims=True)
    return (N / np.where(l > 1e-20, l, 1)).astype(np.float32)


def verschweissen(T):
    """Dreiecksliste (m,3,3) -> gemeinsame Eckpunkte. Entartete Dreiecke entfallen."""
    P = T.reshape(-1, 3).astype(np.float64)
    lo = P.min(0)
    spann = max(float((P.max(0) - lo).max()), 1e-12)
    q = np.round((P - lo) / spann * (2 ** 20 - 1)).astype(np.int64)
    key = (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]
    _, idx, inv = np.unique(key, return_index=True, return_inverse=True)
    F = inv.reshape(-1, 3)
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return P[idx].astype(np.float32), F[ok].astype(np.int32)


_STL = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


def lade_stl(pfad):
    """Liest binäre und ASCII-STL-Dateien. Einheiten werden nach mm umgerechnet."""
    groesse = os.path.getsize(pfad)
    if groesse < 84:
        raise NetzFehler("Die Datei ist leer oder keine STL-Datei.")
    with open(pfad, "rb") as f:
        kopf = f.read(84)
        n = int(np.frombuffer(kopf[80:84], "<u4")[0])
        # Manche Programme hängen Zusatzbytes an, deshalb >= statt ==
        if n > 0 and groesse >= 84 + 50 * n and not (
                kopf[:5].lower() == b"solid" and groesse != 84 + 50 * n):
            T = np.frombuffer(f.read(50 * n), _STL)["v"].astype(np.float32)
        else:
            f.seek(0)
            roh = f.read()
            if b"vertex" not in roh[:20000].lower():
                raise NetzFehler("Die Datei ist keine gültige STL-Datei.")
            tr = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", roh, re.I)
            try:
                P = np.array(tr, dtype="S32").astype(np.float64)
            except ValueError as e:
                raise NetzFehler("Die ASCII-STL-Datei enthält unlesbare Zahlen.") from e
            T = P[: len(P) // 3 * 3].reshape(-1, 3, 3).astype(np.float32)
    T = T[np.isfinite(T).all(axis=(1, 2))]
    if len(T) < 200:
        raise NetzFehler("Die STL-Datei enthält zu wenige Dreiecke für einen Kiefer-Scan.")
    V, F = verschweissen(T)
    faktor, einheit = einheit_erraten(V)
    netz = Netz(V * faktor, F, name=os.path.basename(pfad))
    return netz, einheit


def einheit_erraten(V):
    """Zahnbögen sind rund 45–110 mm groß – daraus lässt sich die Einheit ableiten."""
    g = float(np.ptp(V, axis=0).max())
    if g < 0.2:
        return 1000.0, "m"
    if 1.6 <= g < 4.4:
        return 25.4, "Zoll"
    if 4.4 <= g < 13:
        return 10.0, "cm"
    return 1.0, "mm"


def schreibe_stl(pfad, V, F, titel="Kiefer-Studio-MK1"):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    n = np.cross(b - a, c - a)
    l = np.linalg.norm(n, axis=1, keepdims=True)
    d = np.zeros(len(F), _STL)
    d["n"] = n / np.where(l > 0, l, 1)
    d["v"] = np.stack([a, b, c], 1)
    with open(pfad, "wb") as f:
        f.write(titel.encode("ascii", "replace")[:80].ljust(80, b" "))
        f.write(np.uint32(len(F)).tobytes())
        f.write(d.tobytes())


def flaechenpunkte(V, F, abstand, N=None):
    """Tastet die Oberfläche so dicht ab, dass Punkte höchstens ~abstand auseinanderliegen.

    Gibt Punkte und zugehörige Dreiecksnormalen zurück."""
    A, B, C = V[F[:, 0]].astype(np.float64), V[F[:, 1]].astype(np.float64), V[F[:, 2]].astype(np.float64)
    fn = np.cross(B - A, C - A)
    l = np.linalg.norm(fn, axis=1)
    ok = l > 1e-14
    A, B, C, fn = A[ok], B[ok], C[ok], fn[ok] / l[ok, None]
    kante = np.sqrt(np.maximum.reduce([((A - B) ** 2).sum(1), ((B - C) ** 2).sum(1), ((A - C) ** 2).sum(1)]))
    stufen = np.clip(np.ceil(kante / abstand).astype(int), 1, 400)
    P, NN = [], []
    for s in np.unique(stufen):
        m = stufen == s
        i, j = np.meshgrid(np.arange(s + 1), np.arange(s + 1), indexing="ij")
        k = (i + j) <= s
        u, v = i[k] / s, j[k] / s
        w = 1 - u - v
        # große Dreiecke stückweise, damit der Speicher klein bleibt
        idx = np.nonzero(m)[0]
        for teil in np.array_split(idx, max(1, len(idx) * len(u) // 2_000_000 + 1)):
            if len(teil) == 0:
                continue
            p = (A[teil, None] * w[None, :, None] + B[teil, None] * u[None, :, None]
                 + C[teil, None] * v[None, :, None])
            P.append(p.reshape(-1, 3))
            NN.append(np.repeat(fn[teil], len(u), axis=0))
    return np.vstack(P), np.vstack(NN)


def ausduennen(P, N, zelle):
    """Ein Punkt je Würfelzelle (Mittelwert), Normalen gemittelt."""
    q = np.floor((P - P.min(0)) / zelle).astype(np.int64)
    key = (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]
    _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    Q = np.stack([np.bincount(inv, P[:, k]) for k in range(3)], 1) / cnt[:, None]
    M = np.stack([np.bincount(inv, N[:, k]) for k in range(3)], 1)
    l = np.linalg.norm(M, axis=1)
    ok = l > 0.3 * cnt      # gegenläufige Flächen in einer Zelle verwerfen
    return Q[ok], M[ok] / l[ok, None]


def groesstes_stueck(V, F, anteil=0.02):
    """Entfernt lose Splitter (kleiner als `anteil` des größten Stücks)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    i = np.concatenate([F[:, 0], F[:, 1]])
    j = np.concatenate([F[:, 1], F[:, 2]])
    g = coo_matrix((np.ones(len(i), np.int8), (i, j)), shape=(len(V), len(V)))
    n, lab = connected_components(g, directed=False)
    if n == 1:
        return V, F
    zahl = np.bincount(lab[F[:, 0]], minlength=n)
    gut = zahl >= max(1, anteil * zahl.max())
    F = F[gut[lab[F[:, 0]]]]
    nutz = np.unique(F)
    neu = np.full(len(V), -1, np.int64)
    neu[nutz] = np.arange(len(nutz))
    return V[nutz], neu[F].astype(np.int32)
