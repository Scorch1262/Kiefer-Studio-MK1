"""Erzeugt künstliche Gipsmodelle mit Sockel: zwei Dateien ohne gemeinsamen Biss, Lage bekannt.

Aus den Beispiel-Zahnreihen (keine Patientendaten) entsteht eine andere Kieferform mit Gaumen, Umschlagfalte,
Gipsperlen und getrimmtem Sockel. Jeder Kiefer liegt in einem eigenen, verdrehten Koordinatensystem.
fall(seed) liefert beliebig viele Testfälle; direkt gestartet schreibt das Skript die Beispieldateien.
Zusätzlich nötig: fast-simplification"""
import json
import os
import sys

import fast_simplification
import numpy as np
from scipy import ndimage

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, WURZEL)
from kieferstudio import platzierung as pl                             # noqa: E402
from kieferstudio.anatomie import Anatomie                             # noqa: E402
from kieferstudio.mechanik import Hoehenkarte, drehmatrix              # noqa: E402
from kieferstudio.netz import Netz, lade_stl, schreibe_stl             # noqa: E402

BSP = os.path.join(WURZEL, "beispiele")
AN = Anatomie.laden()
Rb = AN.Rb


def zahnreihe(name, saat):
    """Beispieldatei zurück in Schädelkoordinaten (Lage wie in beispiele_bauen.ablegen); beide sind im Schlussbiss."""
    rng = np.random.default_rng(saat)
    R = drehmatrix(rng.normal(size=3) * 1.4)
    t = rng.normal(size=3) * 25
    return lade_stl(os.path.join(BSP, name + ".stl"))[0].bewegt(np.linalg.inv(pl.mat(R, t)))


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


def gipsmodell(n, ok, rng, zelle=0.25, perlen=3, dreiecke=120000):
    """Höhenfeld-Modell mit Gaumen/Mundboden, Umschlagfalte und getrimmtem Sockel."""
    X = n.V.astype(float) @ Rb.T
    s = 1 if ok else -1                                      # s·z wächst Richtung Zahnfleisch
    lo, hi = X[:, :2].min(0) - 9, X[:, :2].max(0) + 9
    h = Hoehenkarte.aus_flaechen([(n.V, n.F)], Rb, not ok, (lo, hi), zelle)
    g = h.gueltig()
    Z = np.where(g, h.H * s, np.nan)
    rand = np.nanquantile(Z, 0.97)
    ny, nx = Z.shape
    xx, yy = h.x0 + np.arange(nx) * zelle, h.y0 + np.arange(ny) * zelle
    XX, YY = np.meshgrid(xx, yy)
    tiefe = rand + rng.uniform(1, 5)
    d, ix = ndimage.distance_transform_edt(~g, return_indices=True)
    d = d * zelle
    rz = Z[tuple(ix)]
    innen = ndimage.binary_fill_holes(g | ((YY < np.median(X[:, 1])) & (np.abs(XX - X[:, 0].mean()) < 20)
                                           & (YY > X[:, 1].min()))) & ~g
    gaumen = np.minimum(rz + d * 5, rand + np.minimum(d * (.5 if ok else .2), 9 if ok else 3))
    aussen = np.minimum(rz + d * 5, np.minimum(rand + d * .6, tiefe))
    Zv = np.where(g, Z, np.where(innen, gaumen, aussen))
    Zv = np.where(g, Zv, ndimage.gaussian_filter(Zv, 1.2))
    Zv += ndimage.gaussian_filter(rng.normal(size=Zv.shape), 1.2) * .05
    for _ in range(perlen):                                  # Gipsperlen aus Luftblasen im Abdruck
        j, i = np.argwhere(g)[rng.integers(g.sum())]
        r = rng.uniform(.3, .8)
        q = np.hypot(XX - xx[i], YY - yy[j])
        m = q < r
        Zv[m] = np.minimum(Zv[m], Zv[j, i] - np.sqrt(r * r - q[m] ** 2) * .8)
    # getrimmter Sockel, leicht schief
    hoch = rng.uniform(12, 26)
    kipp = np.tan(np.radians(rng.uniform(-6, 6, 2)))
    cx, w2 = (lo[0] + hi[0]) / 2, (hi[0] - lo[0]) / 2 - 1
    f = rng.uniform(.45, .7)
    P = ((np.abs(XX - cx) < w2) & (YY > lo[1] + 1)
         & (YY < hi[1] - 1 - np.maximum(np.abs(XX - cx) - w2 * (1 - f), 0) * rng.uniform(.8, 1.5)))
    P = ndimage.binary_erosion(P)
    boden = tiefe + hoch + kipp[0] * (XX - cx) + kipp[1] * (YY - YY.mean())
    nr = -np.ones(P.shape, int)
    N = int(P.sum())
    nr[P] = np.arange(N)
    V = np.vstack([np.stack([XX[P], YY[P], Zv[P] * s], 1), np.stack([XX[P], YY[P], boden[P] * s], 1)])
    a, b, c, e = nr[:-1, :-1], nr[:-1, 1:], nr[1:, 1:], nr[1:, :-1]
    q = (a >= 0) & (b >= 0) & (c >= 0) & (e >= 0)
    a, b, c, e = a[q], b[q], c[q], e[q]
    F = np.vstack([np.stack([a, b, c], 1), np.stack([a, c, e], 1)])
    K = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.sort(K, 1)
    key = key[:, 0] * N + key[:, 1]
    u, wie_oft = np.unique(key, return_counts=True)
    r = K[np.isin(key, u[wie_oft == 1])]
    F = np.vstack([F, F[:, ::-1] + N, np.stack([r[:, 1], r[:, 0], r[:, 0] + N], 1),
                   np.stack([r[:, 1], r[:, 0] + N, r[:, 1] + N], 1)])
    if ok:
        F = F[:, ::-1]
    v, f = (V @ Rb).astype(np.float32), F.astype(np.int32)
    for agg in (3, 5, 8):                                    # steile Wände geben erst in weiteren Durchgängen nach
        if len(f) > 1.1 * dreiecke:
            v, f = fast_simplification.simplify(v, f, 1 - dreiecke / len(f), agg=agg)
    return Netz(v, f)


def zufall(rng):
    return pl.mat(drehmatrix(rng.normal(size=3) * 2.5), rng.normal(size=3) * 60)


def fall(seed, dreiecke=120000):
    """(Oberkiefer, Unterkiefer, A, C): Scans in eigenen Lagen; inv(A)·x_ok und inv(C)·x_uk sind im Schlussbiss."""
    o, u = zahnreihe("Beispiel_Oberkiefer", 11), zahnreihe("Beispiel_Unterkiefer", 12)
    rng = np.random.default_rng(seed)
    a = form(rng)
    o, u = verformt(o, a), verformt(u, a)
    o = abgenutzt(o, u)
    go, gu = gipsmodell(o, True, rng, dreiecke=dreiecke), gipsmodell(u, False, rng, dreiecke=dreiecke)
    A, C = zufall(rng), zufall(rng)
    return go.bewegt(A), gu.bewegt(C), A, C


if __name__ == "__main__":
    ok, uk, A, C = fall(3, 56000)
    schreibe_stl(os.path.join(BSP, "Beispiel_Gips_Oberkiefer.stl"), ok.V, ok.F, "Kuenstliches Gipsmodell")
    schreibe_stl(os.path.join(BSP, "Beispiel_Gips_Unterkiefer.stl"), uk.V, uk.F, "Kuenstliches Gipsmodell")
    with open(os.path.join(WURZEL, "tests", "gips_lage.json"), "w") as d:
        json.dump(dict(ok=A.tolist(), uk=C.tolist()), d)
    print(len(ok.F), len(uk.F))
