"""Erzeugt assets/anatomie.npz aus den BodyParts3D-Netzen (nur für die Entwicklung).

Quelle: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0
Aufruf:  python tools/anatomie_bauen.py <Ordner mit FMA*.stl>
Zusätzlich nötig: trimesh, embreex, fast-simplification
"""
import os
import sys

import numpy as np
import trimesh
import fast_simplification
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from trimesh.ray.ray_pyembree import RayMeshIntersector

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kieferstudio.mechanik import Hoehenkarte, Kiefer, Lage   # noqa: E402
from kieferstudio.netz import eckpunkt_normalen, flaechenpunkte, groesstes_stueck  # noqa: E402

Q = sys.argv[1]
SPIEGEL = np.array([-1.0, -1.0, 1.0])      # BodyParts3D (x links, y hinten) -> rechts/vorn/oben
NULL = np.array([0.65, 105.0, 1511.5])     # Nullpunkt: Mitte zwischen den Kondylen

SCHAEDEL = {52735: 12000, 52734: 14000, 52736: 13000, 52740: 6000, 9710: 1800, 52738: 10500, 52739: 10500,
            52788: 11000, 52789: 11000, 52892: 4400, 52893: 4400, 53645: 900, 53646: 900, 53647: 900,
            53648: 900, 53649: 13500, 53650: 13500, 53655: 3000, 53656: 3000, 54737: 1200, 54738: 1200}
ZAHN_OK = {17: 55697, 16: 55698, 15: 55688, 14: 55689, 13: 55798, 12: 55680, 11: 55681,
           21: 55682, 22: 55683, 23: 55799, 24: 55690, 25: 55691, 26: 55699, 27: 55700}
ZAHN_UK = {47: 55706, 46: 55705, 45: 55695, 44: 55694, 43: 55686, 42: 57140, 41: 57142,
           31: 57143, 32: 57141, 33: 55687, 34: 55693, 35: 55692, 36: 55704, 37: 55703}
# In Version 3.0 der Daten sind "superficial" und "deep" beim Masseter vertauscht beschriftet:
# FMA49004/5 ist der außen liegende, kräftige Anteil (oberflächlicher Masseter).
MUSKEL = [("masseter_o", (49004, 49005), 14000), ("masseter_t", (49001, 49002), 10000),
          ("temporalis", (49007, 49008), 42000), ("pteryg_med", (49012, 49013), 7300),
          ("pteryg_lat_u", (49022, 49023), 2400), ("pteryg_lat_o", (49024, 49025), 2300),
          ("digast_v", (46304, 46305), 3800), ("mylohyoid", (46321, 46322), 8000),
          ("geniohyoid", (46326, 46327), 4000)]
STATISCH = [("digast_h", (46306, 46307), 8000)]


def lade(fma, ziel=None):
    m = trimesh.load(os.path.join(Q, f"FMA{fma}.stl"))
    V, F = np.asarray(m.vertices, float) * SPIEGEL - NULL, np.asarray(m.faces)
    V, F = groesstes_stueck(V, F, 0.3)
    if ziel and len(F) > ziel:
        V, F = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32),
                                            1 - ziel / len(F), agg=4)
    return np.asarray(V, float), np.asarray(F, np.int64)


def zusammen(teile):
    V, F, n = [], [], 0
    for v, f in teile:
        V.append(v)
        F.append(f + n)
        n += len(v)
    return np.vstack(V), np.vstack(F)


print("Lade Knochen und Zähne ...")
sch = {k: lade(k, z) for k, z in SCHAEDEL.items()}
mand = lade(52748, 20000)
zo = {z: lade(f, 4200) for z, f in ZAHN_OK.items()}
zu = {z: lade(f, 4200) for z, f in ZAHN_UK.items()}
gum_o, gum_u = lade(59763), lade(59764)
hyo = lade(52749, 4000)

# ---- Bissebene: durch die Höckerspitzen der oberen Seitenzähne und die Schneidekanten
sp = np.array([zo[z][0][zo[z][0][:, 2].argmin()] for z in zo])
A = np.c_[sp[:, :2], np.ones(len(sp))]
ab = np.linalg.lstsq(A, sp[:, 2], rcond=None)[0]
n = np.array([-ab[0], -ab[1], 1.0])
n[0] = 0
n /= np.linalg.norm(n)
x = np.array([1.0, 0, 0])
y = np.cross(n, x)
Rb = np.stack([x, y, n])
print("Neigung der Bissebene (Grad):", round(np.degrees(np.arcsin(n[1])), 2))

# ---- Kondylen
Vm = mand[0]
kon = []
for s in (1, -1):
    seite = Vm[(Vm[:, 0] * s > 30)]
    hinten = seite[seite[:, 1] < seite[:, 1].min() + 26]
    kopf = hinten[hinten[:, 2] > hinten[:, 2].max() - 8]
    kon.append((kopf.min(0) + kopf.max(0)) / 2)
kon = np.array(kon)
print("Kondylen:", np.round(kon, 1).tolist())
inz = (zu[41][0][zu[41][0][:, 2].argmax()] + zu[31][0][zu[31][0][:, 2].argmax()]) / 2

# ---- Modellbiss schließen: Scharnierdrehung bis zum ersten Kontakt, dann leicht setzen
OKf = [zo[z] for z in zo]
UKf = [zu[z] for z in zu]
k = Kiefer(Rb, kon, inz, [])
alle = np.vstack([v for v, _ in OKf + UKf]) @ Rb.T
gr = Hoehenkarte.rahmen(alle)
ho = Hoehenkarte.aus_flaechen(OKf, Rb, False, gr)
hu = Hoehenkarte.aus_flaechen(UKf, Rb, True, gr)
k.setze_kontakt(ho, hu)


def tiefe(a, dy=0.0):
    q = Lage(np.array([0.0, dy, 0.0]), np.array([a, 0, 0]))
    from kieferstudio.mechanik import drehmatrix
    i, d, _, _ = k.kontakt(drehmatrix(q.w), q.t)
    return d.max() if len(d) else 0.0


lo_ = np.radians(-4.0)
while tiefe(lo_) < 0.02 and lo_ < np.radians(8):
    lo_ += np.radians(0.02)
print("Scharnierdrehung bis Kontakt (Grad):", np.degrees(lo_))
mitte = np.vstack([v for v, _ in UKf]).mean(0)
setz, it, rest = k.loesen(None, start=Lage(np.zeros(3), np.array([lo_, 0, 0])), frei=True,
                          kraft_frei=(mitte, Rb[2] * 60.0), max_it=200)
kb = setz.anwenden(kon, k.zentrum) - kon
print("Setzung: Kondylenweg", np.round(kb, 2).tolist(), "it", it, "rest", rest)
if np.abs(kb).max() > 2.5:
    print("  -> zu groß, nur Scharnierdrehung")
    setz = Lage(np.zeros(3), np.array([lo_, 0, 0]))
# Zähne/Zahnfleisch setzen sich mit, der Knochen dreht nur um das Scharnier
sm, sk = setz.matrix(k.zentrum), Lage(np.zeros(3), np.array([setz.w[0], 0, 0])).matrix(k.zentrum)


def bew(v, M):
    return v @ M[:3, :3].T + M[:3, 3]


mand0 = mand
mand = (bew(mand[0], sk), mand[1])
zu = {z: (bew(v, sm), f) for z, (v, f) in zu.items()}
gum_u = (bew(gum_u[0], sm), gum_u[1])
kon_neu = bew(kon, sk)
inz = bew(inz[None], sm)[0]

# ---- Umgebungsverdeckung (macht die Knochen plastisch)
print("Berechne Umgebungsverdeckung ...")
# Knochen ohne Zahnfleisch rechnen: mit geladenem Scan liegt der Knochen dort frei
knochen = zusammen([*sch.values(), mand, *zo.values(), *zu.values(), hyo])
strahler = RayMeshIntersector(trimesh.Trimesh(knochen[0], knochen[1], process=False))
_alles = zusammen([knochen, gum_o, gum_u])
strahler_zahn = RayMeshIntersector(trimesh.Trimesh(_alles[0], _alles[1], process=False))
rng = np.random.default_rng(1)
N_STR = 64
u1, u2 = rng.random(N_STR), rng.random(N_STR)
rr, ph = np.sqrt(u1), 2 * np.pi * u2
HEMI = np.stack([rr * np.cos(ph), rr * np.sin(ph), np.sqrt(1 - u1)], 1)


def ao(V, F, strahler=strahler, weit=45.0):
    N = eckpunkt_normalen(V, F).astype(float)
    h = np.where(np.abs(N[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    t1 = np.cross(N, h)
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True) + 1e-12
    t2 = np.cross(N, t1)
    offen = np.zeros(len(V))
    for d in HEMI:
        D = t1 * d[0] + t2 * d[1] + N * d[2]
        O = V + N * 0.15
        tri, _ray, pos = strahler.intersects_id(O, D, multiple_hits=False, return_locations=True)
        ab = np.linalg.norm(pos - O[_ray], axis=1)
        v = np.zeros(len(V))
        v[_ray] = np.clip(1 - ab / weit, 0, 1)
        offen += 1 - v
    return np.clip(offen / N_STR, 0, 1)


daten, teile = {}, []


def ablegen(name, V, F, gruppe, extra=None, a=None):
    V = np.asarray(V, float)
    lo, hi = V.min(0), V.max(0)
    daten[f"{name}_g"] = np.array([lo, hi], np.float32)
    daten[f"{name}_v"] = np.round((V - lo) / (hi - lo) * 65535).astype(np.uint16)
    daten[f"{name}_f"] = F.astype(np.uint16 if len(V) < 65536 else np.uint32)
    daten[f"{name}_a"] = np.round((ao(V, F) if a is None else a) * 255).astype(np.uint8)
    for kk, vv in (extra or {}).items():
        daten[f"{name}_{kk}"] = vv
    teile.append(f"{name}|{gruppe}")


for kk, (v, f) in sch.items():
    ablegen(f"s{kk}", v, f, "schaedel")
ablegen("mandibula", *mand, "mandibula")
for z, (v, f) in zo.items():
    ablegen(f"z{z}", v, f, "zahn_ok", a=ao(v, f, strahler_zahn))
for z, (v, f) in zu.items():
    ablegen(f"z{z}", v, f, "zahn_uk", a=ao(v, f, strahler_zahn))
ablegen("gum_o", *gum_o, "gum_ok", a=ao(*gum_o, strahler_zahn))
ablegen("gum_u", *gum_u, "gum_uk", a=ao(*gum_u, strahler_zahn))
ablegen("hyoid", *hyo, "zungenbein")

# ---- Muskeln: Ansätze, Übergangsgewicht (0 = Schädel, 1 = Unterkiefer), Wirklinien
print("Muskeln ...")


def dicht(namen):
    P = [flaechenpunkte(*x, 0.6)[0] for x in namen]
    return cKDTree(np.vstack(P))


baum_mand = dicht([mand0])
baum_hyo = dicht([hyo])
URSPRUNG = {
    "masseter_o": [52892, 52893, 53649, 53650, 52738, 52739], "masseter_t": [52892, 52893, 52738, 52739],
    "temporalis": [52734, 52736, 52738, 52739, 52788, 52789],
    "pteryg_med": [52736, 53655, 53656, 53649, 53650], "pteryg_lat_u": [52736, 53655, 53656, 53649, 53650],
    "pteryg_lat_o": [52736, 52738, 52739]}
linien = {}


def gewicht(V, F, fest, bewegl):
    """Laplace-Gleichung auf dem Netz: 0 am Ursprung, 1 am Ansatz, dazwischen glatt."""
    E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = np.vstack([E, E[:, ::-1]])
    E = np.unique(E, axis=0)
    w = 1 / np.maximum(np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), 0.05)
    W = coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(V),) * 2).tocsr()
    Lp = diags(np.asarray(W.sum(1)).ravel()) - W
    b = np.zeros(len(V))
    b[bewegl] = 1
    frei = ~(fest | bewegl)
    x = b.copy()
    x[frei] = spsolve(Lp[frei][:, frei].tocsc(), -Lp[frei][:, ~frei] @ b[~frei])
    return np.clip(x, 0, 1)


for name, fmas, ziel in MUSKEL:
    for s, fma in zip("RL", fmas):
        V, F = lade(fma, ziel)
        dm = baum_mand.query(V)[0]
        if name in URSPRUNG:
            ds = dicht([sch[i] for i in URSPRUNG[name]]).query(V)[0]
        else:
            ds = baum_hyo.query(V)[0]
            if name == "mylohyoid":          # hinteres Ende hängt am Zungenbein, Mitte an der Raphe
                ds = np.minimum(ds, np.where(np.abs(V[:, 0]) < 2.0, 0.5, 99))
            if name == "digast_v":
                ds = np.where(V[:, 1] < V[:, 1].min() + 5, 0.0, 99)
        gm, gs = 1.6, 1.6
        while (dm < gm).sum() < 0.03 * len(V):
            gm += 0.4
        while ((ds < gs) & (dm > gm)).sum() < 0.03 * len(V):
            gs += 0.4
        bewegl = (dm < gm) & (dm < ds)
        fest = (ds < gs) & ~bewegl
        if name == "temporalis":             # nur Kronenfortsatz, nicht die Innenseite des Jochbogens
            bewegl &= V[:, 2] < mand0[0][np.abs(mand0[0][:, 1] - V[bewegl, 1].mean()) < 12, 2].max() + 2
            fest &= V[:, 2] > V[bewegl, 2].max() + 6
        w = gewicht(V, F, fest, bewegl)
        nachschub = {"w": np.round(w * 255).astype(np.uint8)}
        area = np.zeros(len(V))
        fa = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
        for i in range(3):
            np.add.at(area, F[:, i], fa / 6)
        I = np.average(V[bewegl], axis=0, weights=area[bewegl])
        if name == "temporalis":
            # Fächer in drei Anteile: Winkel der Fasern vom Kronenfortsatz aus
            phi = np.degrees(np.arctan2(V[:, 2] - I[2], -(V[:, 1] - I[1])))
            fl = phi[fest]
            g1, g2 = np.quantile(fl, [0.36, 0.70])
            pv = 1 / (1 + np.exp(-(phi - g2) / 4))
            ph_ = 1 / (1 + np.exp((phi - g1) / 4))
            pm = np.clip(1 - pv - ph_, 0, 1)
            nah = np.clip((np.linalg.norm(V - I, axis=1) - 12) / 14, 0, 1)
            anteile = np.stack([pv, pm, ph_], 1) * nah[:, None] + (1 - nah[:, None]) / 3
            nachschub["p"] = np.round(anteile * 255).astype(np.uint8)
            for t_, p_ in zip(("temporalis_v", "temporalis_m", "temporalis_h"), (pv, pm, ph_)):
                # Wirklinie: Ursprungsfläche in halber Höhe, damit die Faserrichtung stimmt
                gw = area * fest * p_
                linien[f"{t_}_{s}"] = (np.average(V, axis=0, weights=gw), I)
        else:
            linien[f"{name}_{s}"] = (np.average(V[fest], axis=0, weights=area[fest]), I)
        a = ao(V, F) * 0.6 + 0.4
        # Unterkiefer wurde geschlossen -> bewegliche Anteile mitnehmen
        V2 = V * (1 - w[:, None]) + bew(V, sk) * w[:, None]
        ablegen(f"m_{name}_{s}", V2, F, "muskel", nachschub, a)
        print(f"  {name}_{s}: Ansatz {bewegl.sum()} Ursprung {fest.sum()} (Abstand {gm:.1f}/{gs:.1f})")
for name, fmas, ziel in STATISCH:
    for s, fma in zip("RL", fmas):
        V, F = lade(fma, ziel)
        ablegen(f"m_{name}_{s}", V, F, "muskel", {"w": np.zeros(len(V), np.uint8)}, ao(V, F) * 0.6 + 0.4)

ln = sorted(linien)
daten["linien_namen"] = np.array(ln)
daten["linien"] = np.array([[linien[k_][0], bew(linien[k_][1][None], sk)[0]] for k_ in ln], np.float32)
daten["teile"] = np.array(teile)
daten["Rb"] = Rb
daten["kondylen"] = kon_neu
daten["inzisal"] = inz
ziel = os.path.join(os.path.dirname(HIER), "assets", "anatomie.npz")
np.savez_compressed(ziel, **daten)
print("Gespeichert:", ziel, round(os.path.getsize(ziel) / 1e6, 2), "MB")
