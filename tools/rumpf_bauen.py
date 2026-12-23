"""Erzeugt assets/rumpf.npz: Halswirbelsäule und oberer Brustkorb, Platysma, Zungenbeinmuskeln, Zungen-,
Schlund- und Gesichtsmuskeln am Kiefer (nur für die Entwicklung).

Quelle: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0
Aufruf:  python tools/rumpf_bauen.py <Ordner mit FMA*.stl (Version 3.0)> <Ordner mit den Teilen aus Version 4.0>
Der zweite Ordner enthält genioglossus_R/L, constrictor_R/L und raphe_R/L als STL, bereits auf die Größe des Schädels der
Version 3.0 gebracht (Faktor 0,9439; bestimmt an Unterkiefer, Hinterhaupt- und Keilbein, Abweichung im Mittel 0,3 mm).
Zusätzlich nötig: trimesh, embreex, fast-simplification
"""
import os
import sys

import fast_simplification
import numpy as np
import trimesh
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from trimesh.ray.ray_pyembree import RayMeshIntersector

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kieferstudio.anatomie import Anatomie                                     # noqa: E402
from kieferstudio.netz import eckpunkt_normalen, flaechenpunkte, groesstes_stueck  # noqa: E402

Q, Q4 = sys.argv[1:3]
SPIEGEL = np.array([-1.0, -1.0, 1.0])
NULL = np.array([0.65, 105.0, 1511.5])

# (Schlüssel, FMA-Nummer, Dreiecke, Gruppe, Name)
KNOCHEN = [("C1", 12519, 4400, "Atlas (1. Halswirbel)"), ("C2", 12520, 4600, "Axis (2. Halswirbel)")]
KNOCHEN += [(f"C{i}", f, 4000, f"{i}. Halswirbel") for i, f in zip(range(3, 8), (12521, 12522, 12523, 12524, 12525))]
KNOCHEN += [(f"T{i}", f, 4200, f"{i}. Brustwirbel") for i, f in zip(range(1, 7), (9165, 9187, 9209, 9248, 9922, 9945))]
KNOCHEN += [("manubrium", 7486, 3400, "Brustbein, Handgriff"), ("sternum", 7487, 4600, "Brustbein, Körper"),
            ("xiphoid", 7488, 900, "Brustbein, Schwertfortsatz")]
PAARE = [("clavicula", (13322, 13323), 3400, "Schlüsselbein"), ("scapula", (13395, 13396), 11000, "Schulterblatt")]
PAARE += [(f"rippe{i}", f, z, f"{i}. Rippe") for i, f, z in zip(
    range(1, 7), ((7857, 7987), (7882, 8012), (7909, 8039), (7957, 8148), (8066, 8093), (8175, 8202)),
    (2600, 3200, 3600, 4000, 4200, 4400))]
KNORPEL = [("schildknorpel", 55099, 5200, "Schildknorpel")]
KNORPEL += [(f"disk{i}", f, 1100, "Bandscheibe") for i, f in enumerate(
    (25058, 13896, 13897, 13898, 13899, 13900, 10458, 13495, 13500, 13501, 13502, 13503))]
KNORPEL_PAARE = [(f"rk{i}", f, 1300, f"Rippenknorpel {i}") for i, f in zip(
    range(1, 7), ((7875, 8005), (7886, 8031), (7913, 8058), (7976, 8167), (8070, 8112), (8194, 8221)))]

# (Schlüssel, Quellen rechts/links, Dreiecke, Gruppe, Name, Verlauf)
MUSKELN = [
    ("platysma", (45739, 45740), 15000, "platysma", "Platysma", "Unterkiefer → Schlüsselbein und Brusthaut"),
    ("stylohyoid", (45826, 45827), 3600, "hals", "Stylohyoideus", "Griffelfortsatz → Zungenbein"),
    ("sternohyoid", (13346, 13347), 6400, "hals", "Sternohyoideus", "Zungenbein → Brustbein"),
    ("omohyoid", (13348, 13349), 9000, "hals", "Omohyoideus", "Zungenbein → Schulterblatt"),
    ("sternothyroid", (13350, 13351), 5200, "hals", "Sternothyroideus", "Schildknorpel → Brustbein"),
    ("thyrohyoid", (13352, 13353), 3600, "hals", "Thyrohyoideus", "Zungenbein → Schildknorpel"),
    ("genioglossus", ("genioglossus_R", "genioglossus_L"), 2600, "zunge", "Genioglossus", "Unterkiefer (Kinn innen) → Zunge"),
    ("constrictor", ("constrictor_R", "constrictor_L"), 3400, "zunge", "Constrictor pharyngis superior",
     "Unterkiefer, Keilbein → hintere Schlundnaht"),
    ("raphe", ("raphe_R", "raphe_L"), 900, "zunge", "Raphe pterygomandibularis",
     "Sehnenstreifen Keilbein → Unterkiefer, Ansatz des Buccinator"),
    ("buccinator", (46835, 46836), 5600, "mimik", "Buccinator", "Ober- und Unterkiefer → Mundwinkel"),
    ("mentalis", (46826, 46827), 1900, "mimik", "Mentalis", "Unterkiefer → Kinnhaut"),
    ("dli", (46817, 46818), 5600, "mimik", "Depressor labii inferioris", "Unterkiefer → Unterlippe"),
    ("dao", (46829, 46830), 4400, "mimik", "Depressor anguli oris", "Unterkiefer → Mundwinkel"),
    ("lao", (46823, 46824), 3200, "mimik", "Levator anguli oris", "Oberkiefer → Mundwinkel"),
    ("lls", (46806, 46807), 3800, "mimik", "Levator labii superioris", "Oberkiefer → Oberlippe"),
    ("llsan", (46803, 46804), 1700, "mimik", "Levator labii sup. alaeque nasi", "Oberkiefer → Nasenflügel, Oberlippe"),
    ("nasalis", (55606, 55607), 4000, "mimik", "Nasalis", "Oberkiefer → Nasenrücken"),
    ("dsn", (55608, 55609), 1800, "mimik", "Depressor septi nasi", "Oberkiefer → Nasenscheidewand"),
]
ORIS = ("orbicularis_oris", 46841, 15000, "mimik", "Orbicularis oris", "Ringmuskel um den Mund, Zipfel an beiden Kiefern")


def roh(quelle):
    p = os.path.join(Q4, quelle + ".stl") if isinstance(quelle, str) else os.path.join(Q, f"FMA{quelle}.stl")
    m = trimesh.load(p)
    return np.asarray(m.vertices, float) * SPIEGEL - NULL, np.asarray(m.faces)


def lade(quelle, ziel=None, seite=None):
    V, F = roh(quelle)
    if seite:                                   # nur die Stücke dieser Körperseite
        m = trimesh.Trimesh(V, F, process=False)
        st = [s for s in m.split(only_watertight=False) if s.vertices[:, 0].mean() * seite > 0]
        s = max(st, key=lambda x: len(x.faces))
        V, F = np.asarray(s.vertices), np.asarray(s.faces)
    V, F = groesstes_stueck(V, F, 0.3)
    for _ in range(6):                          # in mehreren Durchgängen, damit das Ziel wirklich erreicht wird
        if not ziel or len(F) <= ziel * 1.03:
            break
        V, F = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32), 1 - ziel / len(F), agg=5)
    return np.asarray(V, float), np.asarray(F, np.int64)


basis = Anatomie.laden()
kopf = {t.name: (t.V.astype(float), t.F) for t in basis.teile}

# ---- Der Unterkiefer wurde beim Aufbau in den Biss gedreht – dieselbe Bewegung für seine Muskeln bestimmen
roh_uk = roh(52748)[0]
baum = cKDTree(kopf["mandibula"][0])
R, t = np.eye(3), np.zeros(3)
for _ in range(120):
    X = roh_uk @ R.T + t
    d, j = baum.query(X)
    m = d < np.quantile(d, 0.9)
    p, q = roh_uk[m], kopf["mandibula"][0][j[m]]
    U, S, Vt = np.linalg.svd((q - q.mean(0)).T @ (p - p.mean(0)))
    R = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt
    t = q.mean(0) - R @ p.mean(0)
print("Unterkiefer in den Biss gedreht um", round(np.degrees(np.arccos((np.trace(R) - 1) / 2)), 2), "Grad, Rest",
      round(float(np.median(d)), 3), "mm")


def zu(V):
    return V @ R.T + t


print("Lade Knochen ...")
teile = []                                      # (Schlüssel, Gruppe, Name, V, F)
for k, f, z, n in KNOCHEN:
    teile.append((k, "knochen", n, *lade(f, z)))
for k, fs, z, n in PAARE:
    for s, f, vz in zip("RL", fs, (1, -1)):
        teile.append((f"{k}_{s}", "knochen", f"{n}, {'rechts' if s == 'R' else 'links'}", *lade(f, z)))
for k, f, z, n in KNORPEL:
    teile.append((k, "knorpel", n, *lade(f, z)))
for k, fs, z, n in KNORPEL_PAARE:
    for s, f, vz in zip("RL", fs, (1, -1)):
        teile.append((f"{k}_{s}", "knorpel", f"{n}, {'rechts' if s == 'R' else 'links'}", *lade(f, z, vz)))
teile.append(("zungenbein", "knochen", "Zungenbein", *kopf["hyoid"]))
fest = {k: (V, F) for k, _g, _n, V, F in teile}

# ---- Umgebungsverdeckung
rng = np.random.default_rng(1)
N_STR = 64
u1, u2 = rng.random(N_STR), rng.random(N_STR)
HEMI = np.stack([np.sqrt(u1) * np.cos(2 * np.pi * u2), np.sqrt(u1) * np.sin(2 * np.pi * u2), np.sqrt(1 - u1)], 1)


def strahler_aus(netze):
    V, F, n = [], [], 0
    for v, f in netze:
        V.append(v)
        F.append(np.asarray(f) + n)
        n += len(v)
    return RayMeshIntersector(trimesh.Trimesh(np.vstack(V), np.vstack(F), process=False))


kopfknochen = [kopf[t.name] for t in basis.teile if t.gruppe in ("schaedel", "mandibula", "zahn_ok", "zahn_uk")]
strahler = strahler_aus(kopfknochen + list(fest.values()))


def ao(V, F, weit):
    N = eckpunkt_normalen(V, F).astype(float)
    h = np.where(np.abs(N[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    t1 = np.cross(N, h)
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True) + 1e-12
    t2 = np.cross(N, t1)
    offen = np.zeros(len(V))
    for d in HEMI:
        D = t1 * d[0] + t2 * d[1] + N * d[2]
        O = V + N * 0.2
        _t, ray, pos = strahler.intersects_id(O, D, multiple_hits=False, return_locations=True)
        v = np.zeros(len(V))
        v[ray] = np.clip(1 - np.linalg.norm(pos - O[ray], axis=1) / weit, 0, 1)
        offen += 1 - v
    return np.clip(offen / N_STR, 0, 1)


daten, liste = {}, []


def ablegen(name, gruppe, titel, info, V, F, a, extra=None):
    lo, hi = V.min(0), V.max(0)
    daten[f"{name}_g"] = np.array([lo, hi], np.float32)
    daten[f"{name}_v"] = np.round((V - lo) / (hi - lo) * 65535).astype(np.uint16)
    daten[f"{name}_f"] = F.astype(np.uint16 if len(V) < 65536 else np.uint32)
    daten[f"{name}_a"] = np.round(a * 255).astype(np.uint8)
    for k, v in (extra or {}).items():
        daten[f"{name}_{k}"] = np.round(np.clip(v, 0, 1) * 255).astype(np.uint8)
    liste.append("|".join((name, gruppe, titel, info)))


for k, g, n, V, F in teile:
    ablegen(k, g, n, "", V, F, ao(V, F, 60.0))
print(len(teile), "Knochen und Knorpel,", sum(len(x[4]) for x in teile), "Dreiecke")


# ---- Muskeln
def dicht(netze):
    return cKDTree(np.vstack([flaechenpunkte(*x, 0.6)[0] for x in netze]))


uk_roh = lade(52748, 20000)
b_uk = dicht([uk_roh])
b_ok = dicht([kopf[f"s{i}"] for i in (53649, 53650)])
b_schaedel = dicht([kopf[t.name] for t in basis.teile if t.gruppe == "schaedel"])
b_zb = dicht([fest["zungenbein"]])
b_sk = dicht([fest["schildknorpel"]])
b_brust = dicht([fest[k] for k in ("manubrium", "sternum", "clavicula_R", "clavicula_L", "scapula_R", "scapula_L",
                                  "rippe1_R", "rippe1_L", "rk1_R", "rk1_L")])
kante = lambda x, a, b: (lambda s: s * s * (3 - 2 * s))(np.clip((x - a) / (b - a), 0, 1))     # noqa: E731

Vo, _ = roh(ORIS[1])
mitte = Vo[(np.abs(Vo[:, 0]) < 4)]
z = np.sort(mitte[:, 2])
i = np.diff(z).argmax()                         # Mundspalte: größte Lücke in der Mitte
spalt = 0.5 * (z[i] + z[i + 1])
ecke = np.abs(Vo[:, 0]).max()
print("Mundspalte bei z =", round(spalt, 1), "Breite", round(z[i + 1] - z[i], 1))


def lippen(V):
    """Übergang Oberlippe (0) -> Unterlippe (1) in Höhe der Mundspalte."""
    return kante(-(V[:, 2] - spalt), -4.5, 4.5)


def laplace(V, F, fest_, werte):
    E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = np.unique(np.vstack([E, E[:, ::-1]]), axis=0)
    w = 1 / np.maximum(np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), 0.05)
    W = coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(V),) * 2).tocsr()
    L = diags(np.asarray(W.sum(1)).ravel()) - W + diags(np.full(len(V), 1e-9))
    x = np.where(fest_, werte, 0.0)
    f = ~fest_
    x[f] = spsolve(L[f][:, f].tocsc(), -L[f][:, fest_] @ x[fest_])
    return np.clip(x, 0, 1)


def gewicht(k, V, F):
    """Wie stark ein Punkt mit dem Unterkiefer mitgeht (0..1)."""
    dm = b_uk.query(V)[0]
    if k in ("stylohyoid", "sternohyoid", "omohyoid", "sternothyroid", "thyrohyoid", "lls", "llsan", "nasalis", "dsn"):
        return np.zeros(len(V))
    if k in ("mentalis",):
        return np.ones(len(V))
    if k in ("orbicularis_oris",):
        return lippen(V)
    if k == "lao":
        return lippen(V)
    if k in ("dli", "dao"):
        an = (dm < 2.2) & (V[:, 2] < spalt - 10)
        frei = V[:, 2] > spalt - 7
        return laplace(V, F, an | frei, np.where(an, 1.0, lippen(V)))
    if k == "buccinator":
        oben, unten = b_ok.query(V)[0], dm
        a = (unten < 2.0) & (V[:, 2] < spalt - 2)
        b = (oben < 2.0) & (V[:, 2] > spalt + 2) & ~a
        vorn = (V[:, 1] > V[:, 1].max() - 4) & ~a & ~b
        return laplace(V, F, a | b | vorn, np.where(a, 1.0, np.where(vorn, lippen(V), 0.0)))
    if k == "raphe":
        return kante(-V[:, 2], -V[:, 2].max() + 2, -V[:, 2].min() - 2)
    if k == "genioglossus":
        an = dm < max(1.6, np.quantile(dm, 0.02))
        o = V[an].mean(0)
        weit = np.linalg.norm(V - o, axis=1) > 30
        return laplace(V, F, an | weit, np.where(an, 1.0, 0.0))
    if k == "constrictor":
        an = dm < 1.4
        hinten = V[:, 1] < V[:, 1].min() + 12
        oben = (b_schaedel.query(V)[0] < 1.4) & ~an
        return laplace(V, F, an | hinten | oben, np.where(an, 1.0, 0.0))
    if k == "platysma":
        an = dm < 5.0
        unten = V[:, 2] < -118
        gesicht = (V[:, 2] > V[an, 2].max()) & ~an
        return laplace(V, F, an | unten, np.where(an, 1.0, 0.0)) * np.where(gesicht, 1.0, 1.0)
    raise KeyError(k)


ANSATZ = {"stylohyoid": (b_schaedel, b_zb), "sternohyoid": (b_zb, b_brust), "omohyoid": (b_zb, b_brust),
          "sternothyroid": (b_sk, b_brust), "thyrohyoid": (b_zb, b_sk)}
linien, kennwert = {}, {}
for k, qs, z_, g, n, info in MUSKELN + [(ORIS[0], (ORIS[1],), *ORIS[2:])]:
    for s, q_ in zip("RL" if len(qs) == 2 else " ", qs):
        V, F = lade(q_, z_)
        w = gewicht(k, V, F)
        sehne = np.zeros(len(V))
        if k in ANSATZ:
            o, u = (b.query(V)[0] for b in ANSATZ[k])
            # am Schildknorpel liegt der Muskel flach auf, dort keine Sehne zeichnen
            sehne = np.maximum(*(0 if b is b_sk else kante(-x, -4.5, -1.0) for x, b in zip((o, u), ANSATZ[k])))
            if k == "omohyoid":                 # Zwischensehne dort, wo der Muskel umlenkt
                x = np.abs(V[:, 0])
                sehne = np.maximum(sehne, np.exp(-((x - 33) / 5.0) ** 2) * 0.9)
            # Wirklinie: Mittelpunkte der beiden Ansätze
            fl = np.zeros(len(V))
            fa = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 6
            for e in range(3):
                np.add.at(fl, F[:, e], fa)
            a, b = (o < max(2.0, np.quantile(o, 0.03))), (u < max(2.0, np.quantile(u, 0.03)))
            if k == "omohyoid":                 # am Zungenbein zieht nur der obere Bauch
                b = np.abs(np.abs(V[:, 0]) - 33) < 3
            A, B = np.average(V[a], axis=0, weights=fl[a]), np.average(V[b], axis=0, weights=fl[b])
            linien[f"{k}_{s}"] = (A, B)
            r_ = roh(q_)
            vol = abs(trimesh.Trimesh(*r_, process=False).volume)
            lang = np.linalg.norm(A - B) if k != "omohyoid" else np.linalg.norm(A - B) + 70
            kennwert[f"{k}_{s}"] = vol / lang           # mittlerer Querschnitt in mm²
        elif k == "raphe":
            sehne[:] = 1.0
        elif k == "genioglossus":
            sehne = kante(w, 0.86, 1.0)
        a_ = ao(V, F, 45.0) * 0.55 + 0.45
        V2 = V * (1 - w[:, None]) + zu(V) * w[:, None]
        ablegen(k if s == " " else f"{k}_{s}", g, n if s == " " else f"{n}, {'rechts' if s == 'R' else 'links'}", info,
                V2, F, a_, {"w": w, "s": sehne})
        print(f"  {k}_{s}: {len(F)} Dreiecke, geht mit: {np.mean(w > 0.95) * 100:.0f} % ganz, {np.mean(w < 0.05) * 100:.0f} % gar nicht",
              f"· Querschnitt {kennwert[f'{k}_{s}']:.0f} mm²" if f"{k}_{s}" in kennwert else "")

# Hinterer Bauch des Digastricus (liegt schon in anatomie.npz): Zugrichtung am Zungenbein
for s in "RL":
    V, F = kopf[f"m_digast_h_{s}"]
    d = b_zb.query(V)[0]
    linien[f"digast_h_{s}"] = (V[d < np.quantile(d, 0.05)].mean(0), V[V[:, 2] > np.quantile(V[:, 2], 0.93)].mean(0))
    kennwert[f"digast_h_{s}"] = abs(trimesh.Trimesh(V, F, process=False).volume) / np.linalg.norm(np.subtract(*linien[f"digast_h_{s}"]))

ln = sorted(linien)
daten["linien_namen"] = np.array(ln)
daten["linien"] = np.array([linien[x] for x in ln], np.float32)
daten["querschnitt"] = np.array([kennwert[x] for x in ln], np.float32)
daten["teile"] = np.array(liste)
ziel = os.path.join(os.path.dirname(HIER), "assets", "rumpf.npz")
np.savez_compressed(ziel, **daten)
print("Gespeichert:", ziel, round(os.path.getsize(ziel) / 1e6, 2), "MB,", sum(len(daten[x.split("|")[0] + "_f"]) for x in liste),
      "Dreiecke")
