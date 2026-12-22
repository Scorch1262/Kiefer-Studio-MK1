"""Erzeugt künstliche Gipsmodelle mit Sockel: zwei Dateien ohne gemeinsamen Biss, Lage bekannt.

Aus Zähnen und Kiefer des Modellschädels (keine Patientendaten) entsteht eine andere Kieferform mit Gaumen,
Umschlagfalte, Unterschnitten und getrimmtem Sockel. Jeder Kiefer liegt in einem eigenen, verdrehten Koordinatensystem.
fall(seed) liefert beliebig viele Testfälle; direkt gestartet schreibt das Skript die Beispieldateien.
Zusätzlich nötig: fast-simplification, scikit-image"""
import json
import os
import sys

import fast_simplification
import numpy as np
from scipy import ndimage
from scipy.spatial import Delaunay
from skimage import measure

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, WURZEL)
from kieferstudio import platzierung as pl                             # noqa: E402
from kieferstudio.anatomie import Anatomie                             # noqa: E402
from kieferstudio.mechanik import Hoehenkarte, drehmatrix              # noqa: E402
from kieferstudio.netz import Netz, flaechenpunkte, groesstes_stueck, schreibe_stl  # noqa: E402

BSP = os.path.join(WURZEL, "beispiele")
AN = Anatomie.laden()
Rb = AN.Rb


def verformt(n, a):
    Y = n.V.astype(float) @ Rb.T - [0, 60, -40.0]
    Y = Y * [a["sx"], a["sy"], a["sz"]]
    Y[:, 1] += a["quer"] * (Y[:, 0] / 30) ** 2
    Y[:, 0] *= 1 + a["kegel"] * Y[:, 1] / 30
    Y[:, 2] += a["spee"] * (Y[:, 1] / 25) ** 2
    return Netz((Y + [0, 60, -40.0]) @ Rb, n.F)


def form(rng):
    return dict(sx=rng.uniform(.92, 1.10), sy=rng.uniform(.93, 1.10), sz=rng.uniform(.9, 1.05),
                quer=rng.uniform(-2, 2), kegel=rng.uniform(-.06, .06), spee=rng.uniform(-1.2, 1.2))


def abgenutzt(o, u, weit=0.7, rest=0.3):
    """Natürlich abgenutzte Zähne: Spalten unter 0,7 mm im Schlussbiss schließen sich zu 70 %."""
    X = u.V @ Rb.T
    hu = Hoehenkarte.aus_flaechen([(u.V, u.F)], Rb, True, (X[:, :2].min(0) - 6, X[:, :2].max(0) + 6), 0.25)
    B = o.V.astype(float) @ Rb.T
    h, _, _, ok = hu.abtasten(B[:, 0], B[:, 1])
    d = np.where(ok, B[:, 2] - h, 9)
    m = (d > -0.3) & (d < weit)
    B[m, 2] -= (d * np.clip((weit - d) / 0.25, 0, 1) * (1 - rest))[m]
    return Netz(B @ Rb, o.F)


def gipsmodell(k, rng, falte=15.0, zelle=0.35):
    """Kiefer aus Zähnen, Zahnfleisch und Knochen des Modellschädels als Gipsblock, mit echten Unterschnitten.

    Gerechnet wird in einem Voxelraster: Von der Kaufläche her Unerreichbares ist Gips, dazu kommen Umschlagfalte,
    Gaumen/Mundboden und ein getrimmter Sockel. k: „ok“ oder „uk“."""
    vz = -1 if k == "ok" else 1                              # vz·z wächst zur Kaufläche hin
    Z = np.vstack([t.V for t in AN.gruppe("zahn_" + k)]) @ Rb.T
    lo, hi = Z.min(0) - [11, 8, 0], Z.max(0) + [11, 11, 0]
    kau = (Z[:, 2] * vz).max()
    lo[2], hi[2] = sorted((vz * (kau + 3), vz * (kau - 42)))
    n = np.ceil((hi - lo) / zelle).astype(int)
    S = np.zeros(n, bool)
    for t in AN.gruppe("zahn_" + k, "gum_" + k, "schaedel" if k == "ok" else "mandibula"):
        B = t.V @ Rb.T
        if (B.max(0) < lo).any() or (B.min(0) > hi).any():
            continue
        P, _ = flaechenpunkte(B, t.F, 0.22)
        i = np.floor((P - lo) / zelle).astype(int)
        S[tuple(i[((i >= 0) & (i < n)).all(1)].T)] = True
    S = ndimage.binary_dilation(S, iterations=2)
    L, _ = ndimage.label(~S)
    S = ndimage.binary_erosion(L != L[n[0] // 2, n[1] - 1, -1 if vz > 0 else 0], iterations=2)
    x, y = np.meshgrid(lo[0] + (np.arange(n[0]) + 0.5) * zelle, lo[1] + (np.arange(n[1]) + 0.5) * zelle, indexing="ij")
    t = kau - (lo[2] + (np.arange(n[2]) + 0.5) * zelle) * vz                 # Tiefe unter der Kaufläche
    if k == "uk":                                            # aufsteigender Kieferast ist auf keinem Gipsmodell
        S &= ~((y < Z[:, 1].min() - 1.5)[:, :, None] & (t < 6.0))
    krone = S[:, :, (t > 0) & (t < 7)].any(2)
    p = np.argwhere(krone)[::9]
    innen = (Delaunay(p).find_simplex(np.argwhere(np.ones(krone.shape, bool))) >= 0).reshape(krone.shape) & ~krone
    d = ndimage.distance_transform_edt(~krone) * zelle
    aussen = falte - 3 * np.clip((y.max() - 14 - y) / 35, 0, 1) + 1.5 - np.minimum(np.abs(d - 2.2) * 0.8, 3.5)
    aussen += ndimage.gaussian_filter(rng.normal(size=d.shape), 12) * 20
    boden = 19 - np.minimum(d * 0.45, 7) if k == "ok" else 11 - np.minimum(d * 0.45, 1)
    grund = ndimage.gaussian_filter(np.where(innen, boden, aussen), 2)
    w, cx = (hi[0] - lo[0]) / 2 - 1, (lo[0] + hi[0]) / 2
    form2 = ((np.abs(x - cx) < w) & (y > lo[1] + 1) & (y < hi[1] - 1 - np.maximum(np.abs(x - cx) - w * 0.45, 0)))
    S |= t > grund[:, :, None]
    S &= form2[:, :, None] & (t < 36 + x[:, :, None] * 0.05)
    G = ndimage.gaussian_filter(np.pad(S, 2).astype(np.float32), 0.9)
    G += ndimage.gaussian_filter(rng.normal(size=G.shape).astype(np.float32), 1.2) * 0.08
    V, F, _, _ = measure.marching_cubes(G, 0.5)
    V, F = groesstes_stueck(((V - 2 + 0.5) * zelle + lo).astype(np.float32), F.astype(np.int32), 0.02)
    if np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() < 0:
        F = F[:, ::-1]
    return Netz((V @ Rb).astype(np.float32), F)


def verkleinert(n, dreiecke):
    v, f = fast_simplification.simplify(np.ascontiguousarray(n.V, np.float32), np.ascontiguousarray(n.F, np.int32),
                                        1 - dreiecke / len(n.F), agg=4)
    return Netz(v, f.astype(np.int32))


def zufall(rng):
    return pl.mat(drehmatrix(rng.normal(size=3) * 2.5), rng.normal(size=3) * 60)


def fall(seed, dreiecke=120000):
    """(Oberkiefer, Unterkiefer, A, C): Scans in eigenen Lagen; inv(A)·x_ok und inv(C)·x_uk sind im Schlussbiss."""
    rng = np.random.default_rng(seed)
    a = form(rng)
    o, u = verformt(gipsmodell("ok", rng), a), verformt(gipsmodell("uk", rng), a)
    go, gu = verkleinert(abgenutzt(o, u), dreiecke), verkleinert(u, dreiecke)
    A, C = zufall(rng), zufall(rng)
    return go.bewegt(A), gu.bewegt(C), A, C


if __name__ == "__main__":
    ok, uk, A, C = fall(3, 70000)
    schreibe_stl(os.path.join(BSP, "Beispiel_Gips_Oberkiefer.stl"), ok.V, ok.F, "Kuenstliches Gipsmodell")
    schreibe_stl(os.path.join(BSP, "Beispiel_Gips_Unterkiefer.stl"), uk.V, uk.F, "Kuenstliches Gipsmodell")
    with open(os.path.join(WURZEL, "tests", "gips_lage.json"), "w") as d:
        json.dump(dict(ok=A.tolist(), uk=C.tolist()), d)
    print(len(ok.F), len(uk.F))
