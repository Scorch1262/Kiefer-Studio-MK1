"""Erzeugt die Beispieldateien (künstliche Scans + Knirschschiene) aus dem Modellschädel.

Keine Patientendaten: Grundlage sind die BodyParts3D-Zähne, leicht verformt und vergrößert,
jede Datei in einem eigenen, verdrehten Koordinatensystem (wie bei getrennt exportierten Scans).
Zusätzlich nötig: trimesh, embreex, scikit-image, fast-simplification"""
import os
import sys

import fast_simplification
import numpy as np
import trimesh
from scipy import ndimage
from skimage import measure
from trimesh.ray.ray_pyembree import RayMeshIntersector

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kieferstudio.anatomie import Anatomie                  # noqa: E402
from kieferstudio.mechanik import drehmatrix                # noqa: E402
from kieferstudio.netz import groesstes_stueck, schreibe_stl  # noqa: E402

AUS = os.path.join(os.path.dirname(HIER), "beispiele")
Z = 0.22                       # Rasterweite mm
an = Anatomie.laden()
Rb = an.Rb


def patient(B):
    """Andere Kieferform als das Modell: 7 % größer, etwas breiter, leicht unsymmetrisch."""
    C = np.array([0, 64.0, 0])
    X = (B - C) * [1.075, 1.05, 1.03]
    X[:, 0] += 0.0035 * X[:, 0] * np.clip(-X[:, 1], -20, 25) * 0.5
    X[:, 1] += 0.5 * np.sin(X[:, 0] / 11.0)
    return X + C


def raster(kiefer):
    teile = [(patient(t.V.astype(float) @ Rb.T), t.F) for t in an.gruppe("zahn_" + kiefer, "gum_" + kiefer)]
    V = np.vstack([v for v, _ in teile])
    lo = V.min(0) - 6
    lo[2], hi = V[:, 2].min() - 8, V.max(0) + 6
    n = np.ceil((hi - lo) / Z).astype(int)
    vol = np.zeros(n, bool)
    zahn = np.zeros(n, bool)
    for i, (v, f) in enumerate(teile):
        a = np.maximum(np.floor((v.min(0) - lo) / Z).astype(int) - 1, 0)
        b = np.minimum(np.ceil((v.max(0) - lo) / Z).astype(int) + 2, n)
        gx, gy = np.meshgrid(np.arange(a[0], b[0]), np.arange(a[1], b[1]), indexing="ij")
        O = np.stack([lo[0] + (gx.ravel() + .5) * Z, lo[1] + (gy.ravel() + .5) * Z,
                      np.full(gx.size, v[:, 2].min() - 5)], 1)
        inter = RayMeshIntersector(trimesh.Trimesh(v, f, process=False))
        _, ray, loc = inter.intersects_id(O, np.tile([0, 0, 1.0], (len(O), 1)), multiple_hits=True,
                                          return_locations=True)
        k = np.round((loc[:, 2] - lo[2]) / Z).astype(int)
        diff = np.zeros((gx.size, n[2] + 1), np.int8)
        o = np.lexsort((loc[:, 2], ray))
        r, k = ray[o], np.clip(k[o], 0, n[2])
        erst = np.r_[True, r[1:] != r[:-1]]
        pos = np.arange(len(r)) - np.maximum.accumulate(np.where(erst, np.arange(len(r)), 0))
        np.add.at(diff, (r, k), np.where(pos % 2 == 0, 1, -1).astype(np.int8))
        belegt = (np.cumsum(diff, 1)[:, :-1] > 0).reshape(gx.shape + (n[2],))
        vol[a[0]:b[0], a[1]:b[1]] |= belegt
        if i < 14:
            zahn[a[0]:b[0], a[1]:b[1]] |= belegt
    return vol, zahn, lo


def zahnfleisch_schliessen(vol, lo, vz):
    """Spalten zwischen Zahnhals und Zahnfleisch des Modells schließen (sonst hat der Scan dort Löcher).

    Nur oberhalb der Kronen, Kauflächen und Zahnzwischenräume bleiben unverändert."""
    h = (lo[2] + (np.arange(vol.shape[2]) + .5) * Z) * vz                     # wächst von der Kaufläche weg
    unten = h[vol.any((0, 1))].min()
    r = 6
    zu = np.pad(vol, r)
    zu = ndimage.distance_transform_edt(~zu) <= r                             # Schließen mit 1,3-mm-Kugel
    zu = ndimage.distance_transform_edt(zu) > r
    zu = zu[r:-r, r:-r, r:-r]
    grenze = unten + 7.0 + 1.5 * np.clip((np.arange(vol.shape[1]) * Z + lo[1] - (lo[1] + vol.shape[1] * Z - 28)) / 14, 0, 1)
    neu = vol | (zu & (h[None, None] > grenze[None, :, None]))
    # Hohlräume, die von der Kaufläche aus nicht erreichbar sind, füllen
    luft, _ = ndimage.label(~neu)
    aussen = luft[0, 0, 0 if vz > 0 else -1]
    return luft != aussen


def abstand(vol, glatt=0.9):
    """Vorzeichenbehafteter Abstand (außen positiv), geglättet."""
    d = ndimage.distance_transform_edt(~vol).astype(np.float32) - ndimage.distance_transform_edt(vol).astype(np.float32)
    return ndimage.gaussian_filter(d, glatt) * Z


def netz(feld, lo, ziel, wert=0.0):
    v, f, _, _ = measure.marching_cubes(feld, wert)
    v = v * Z + lo + Z / 2
    v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), 1 - ziel / len(f), agg=3)
    m = trimesh.Trimesh(v, f, process=False)
    # nach außen gerichtete Flächen sicherstellen
    if m.volume < 0:
        f = f[:, ::-1]
    return np.asarray(v, float), np.asarray(f, np.int64)


def offen_schneiden(v, f, vz, hoch):
    """Wie ein Mundscan: nur die von der Kaufläche aus sichtbare Haut, oben offen."""
    c = v[f].mean(1)
    h = c[:, 2] * vz
    f = f[h < h.min() + hoch]
    m = trimesh.Trimesh(v, f, process=False)
    # Innenwände (z. B. Wurzeln im Zahnfleisch) entfernen
    fn = m.face_normals
    O = m.triangles_center + fn * 0.2
    R = RayMeshIntersector(m)
    frei = np.zeros(len(f))
    rng = np.random.default_rng(0)
    for _ in range(24):
        d = rng.normal(size=3)
        d[2] = -abs(d[2]) * vz
        d /= np.linalg.norm(d)
        s = (fn @ d) > 0.05
        frei[s] += ~R.intersects_any(O[s], np.tile(d, (s.sum(), 1)))
    f = f[frei > 0]
    v, f = groesstes_stueck(v, f, 0.2)
    return v, f


def ablegen(name, v, f, saat):
    rng = np.random.default_rng(saat)
    W = v @ Rb                                         # zurück in Schädelkoordinaten
    R = drehmatrix(rng.normal(size=3) * 1.4)
    t = rng.normal(size=3) * 25
    schreibe_stl(os.path.join(AUS, name + ".stl"), (W @ R.T + t).astype(np.float32), f)
    print(name, len(f), "Dreiecke,", round(os.path.getsize(os.path.join(AUS, name + ".stl")) / 1e6, 1), "MB")


os.makedirs(AUS, exist_ok=True)
vo, zo, lo_o = raster("ok")
vo = zahnfleisch_schliessen(vo, lo_o, 1)
fo = abstand(vo)
v, f = netz(fo, lo_o, 110000)
v, f = offen_schneiden(v, f, 1, 13.5)
ablegen("Beispiel_Oberkiefer", v, f, 11)
# Zweites Beispiel: der erste große Backenzahn oben links (26) ist 0,9 mm zu hoch, z. B. durch eine
# zu hohe Krone. Gleiches Koordinatensystem wie der Unterkiefer (Saat 12), also mit gemeinsamem Biss.
z26 = next(t for t in an.teile if t.name == "z26")
m = patient(z26.V.astype(float) @ Rb.T).mean(0)
w = np.clip((8.5 - np.hypot(*(v[:, :2] - m[:2]).T)) / 3.0, 0, 1)
hoch = v.copy()
hoch[:, 2] -= 0.9 * w * w * (3 - 2 * w)
ablegen("Beispiel_Oberkiefer_zu_hoher_Zahn", hoch, f, 12)
vu, zu, lo_u = raster("uk")
vu = zahnfleisch_schliessen(vu, lo_u, -1)
fu = abstand(vu)
v, f = netz(fu, lo_u, 110000)
ablegen("Beispiel_Unterkiefer", *offen_schneiden(v, f, -1, 13.0), 12)

# ---- Schiene für den Oberkiefer: 1,6 mm Mantel um die Kronen + ebener Aufbiss
nx, ny, nz = vo.shape
zz = lo_o[2] + (np.arange(nz) + .5) * Z
krone_unten = np.where(zo.any(2), zz[np.argmax(zo, 2)], 1e3)      # tiefster Zahnpunkt je Spalte
y0 = lo_o[1] + (np.arange(ny) + .5) * Z
x0 = lo_o[0] + (np.arange(nx) + .5) * Z
# Aufbiss wie nach dem Einschleifen: Unterkiefer um das Scharnier öffnen, bis überall
# mindestens 1 mm Material bleibt; geglättete Hüllfläche der unteren Zähne ergibt den Aufbiss
nxu, nyu, nzu = vu.shape
zu_oben = np.where(zu.any(2), lo_u[2] + (nzu - np.argmax(zu[:, :, ::-1], 2) - .5) * Z, np.nan)
ix, iy = np.nonzero(np.isfinite(zu_oben))
Pu = np.stack([lo_u[0] + (ix + .5) * Z, lo_u[1] + (iy + .5) * Z, zu_oben[ix, iy]], 1)
achse = patient(an.kondylen @ Rb.T).mean(0)


def aufbiss(grad):
    X = (Pu - achse) @ drehmatrix([-np.radians(grad), 0, 0]).T + achse
    H = np.full((nx, ny), -1e3)
    i, j = np.round((X[:, 0] - x0[0]) / Z).astype(int), np.round((X[:, 1] - y0[0]) / Z).astype(int)
    ok = (i >= 0) & (i < nx) & (j >= 0) & (j < ny)
    np.maximum.at(H, (i[ok], j[ok]), X[ok, 2])
    H = ndimage.maximum_filter(H, footprint=np.hypot(*np.mgrid[-24:25, -24:25]) <= 24)
    gut = H > -500
    k = ndimage.distance_transform_edt(~gut, return_distances=False, return_indices=True)
    return ndimage.gaussian_filter(H[tuple(k)], 9)


for grad in np.arange(1.5, 8, 0.1):
    bo = aufbiss(grad)
    if (krone_unten - bo)[krone_unten < 500].min() > 1.0:
        break
print("Öffnung am Scharnier:", round(grad, 1), "Grad")
boden = bo[:, :, None]
spalte = ndimage.binary_dilation(zo.any(2) & (krone_unten < bo + 9), iterations=1)
mantel2d = ndimage.distance_transform_edt(~spalte) * Z
# Front: Aufbiss nach innen verbreitern, damit die unteren Schneidezähne aufliegen
XX, YY = np.meshgrid(x0, y0, indexing="ij")
mx = (XX[spalte].min() + XX[spalte].max()) / 2
vorn = (np.abs(XX - mx) < 17) & (YY > YY[spalte].max() - 16)
breit = np.where(vorn, 5.5, 1.6)
innen = YY < ndimage.maximum_filter(np.where(spalte, YY, -1e9), size=(5, 1)).max(1, keepdims=True) + 1.6
flach = (mantel2d < breit) & innen
decke = boden + 5.6                                               # Rand der Schiene
block = flach[:, :, None] & (zz > boden) & (zz < np.minimum(krone_unten[:, :, None] + 1.5, decke))
huelle = (fo > 0) & (fo < 1.6) & (zz > boden) & (zz < decke)
voll = (huelle | (block & np.where(vorn, True, False)[:, :, None] & (zz < boden + 2.8)) | (block & (mantel2d < 1.6)[:, :, None]))
voll = ndimage.binary_closing(voll, iterations=2)
fs = np.maximum(abstand(voll, 2.6), -(fo - 0.08))                      # Zahnraum + 0,08 mm Spalt aussparen
fs = np.maximum(fs, (boden - zz).astype(np.float32))
v, f = netz(fs, lo_o, 60000)
v, f = groesstes_stueck(v, f, 0.2)
ablegen("Beispiel_Knirschschiene_Oberkiefer", v, f, 13)
