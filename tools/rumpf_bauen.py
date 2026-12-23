"""Erzeugt assets/rumpf.npz: Halswirbelsäule und oberer Brustkorb, Zungenbein-, Hals- und Nackenmuskeln, dazu die
Rechendaten der Halswirbelsäule (nur für die Entwicklung).

Quelle: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0
Aufruf:  python tools/rumpf_bauen.py <Ordner mit FMA*.stl (Version 3.0)>
Zusätzlich nötig: trimesh, embreex, fast-simplification
"""
import os
import sys

import fast_simplification
import numpy as np
import trimesh
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from trimesh.ray.ray_pyembree import RayMeshIntersector

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kieferstudio.anatomie import Anatomie                                     # noqa: E402
from kieferstudio.netz import eckpunkt_normalen, groesstes_stueck              # noqa: E402

Q = sys.argv[1]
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
    ("stylohyoid", (45826, 45827), 3600, "hals", "Stylohyoideus", "Griffelfortsatz → Zungenbein"),
    ("sternohyoid", (13346, 13347), 6400, "hals", "Sternohyoideus", "Zungenbein → Brustbein"),
    ("omohyoid", (13348, 13349), 9000, "hals", "Omohyoideus", "Zungenbein → Schulterblatt"),
    ("sternothyroid", (13350, 13351), 5200, "hals", "Sternothyroideus", "Schildknorpel → Brustbein"),
    ("thyrohyoid", (13352, 13353), 3600, "hals", "Thyrohyoideus", "Zungenbein → Schildknorpel"),
    ("scm", (13408, 13409), 7600, "nacken", "Sternocleidomastoideus", "Warzenfortsatz → Brustbein und Schlüsselbein"),
    ("trapezius", (33586, 33587), 8200, "nacken", "Trapezius, absteigender Teil", "Hinterhaupt, Nackenband → Schlüsselbein"),
    ("levator", (32540, 32541), 6000, "nacken", "Levator scapulae", "1. bis 4. Halswirbel → Schulterblatt"),
    ("splenius_cap", (22728, 22729), 6400, "nacken", "Splenius capitis", "Warzenfortsatz → 7. Hals- bis 3. Brustwirbel"),
    ("splenius_cerv", (22726, 22727), 5200, "nacken", "Splenius cervicis", "1. bis 3. Halswirbel → 3. bis 6. Brustwirbel"),
    ("semisp_cap", (22876, 22877), 5600, "nacken", "Semispinalis capitis", "Hinterhaupt → 4. Hals- bis 1. Brustwirbel"),
    ("semisp_cerv", (22874, 22875), 6400, "nacken", "Semispinalis cervicis", "3. bis 5. Halswirbel → obere Brustwirbel"),
    ("rectus_maj", (32530, 32531), 1900, "nacken", "Rectus capitis posterior major", "Hinterhaupt → 2. Halswirbel"),
    ("rectus_min", (32532, 32533), 1300, "nacken", "Rectus capitis posterior minor", "Hinterhaupt → 1. Halswirbel"),
    ("obliquus_sup", (32534, 32535), 1500, "nacken", "Obliquus capitis superior", "Hinterhaupt → 1. Halswirbel"),
    ("obliquus_inf", (32536, 32537), 1500, "nacken", "Obliquus capitis inferior", "1. Halswirbel → 2. Halswirbel"),
]

# Hals- und Nackenmuskeln: Ansätze oben und unten sowie Volumen je Seite in cm³.
# Volumen: Anteile aus Zheng et al. 2013 (J Biomech 46:899–904, PMC3648672, Tabelle 3) mal 331 cm³ je Seite (Mittel aus
# Männern und Frauen). Splenius im Verhältnis der 3D-Teile geteilt, beim Trapezius die Hälfte für den absteigenden Teil
# angenommen, Semispinalis cervicis mit Multifidus.
JE_SEITE = 331.0
NACKEN = {
    "scm": (["Kopf"], ["Klav", "Man"], 0.150),
    "trapezius": (["Kopf"], ["Klav"], 0.279 / 2),
    "levator": (["C1", "C2", "C3", "C4"], ["Skap"], 0.097),
    "splenius_cap": (["Kopf"], ["C7", "T1", "T2", "T3"], 0.097 * 0.68),
    "splenius_cerv": (["C1", "C2", "C3"], ["T3", "T4", "T5", "T6"], 0.097 * 0.32),
    "semisp_cap": (["Kopf"], ["C4", "C5", "C6", "C7", "T1"], 0.107),
    "semisp_cerv": (["C3", "C4", "C5"], ["T1", "T2", "T3", "T4", "T5"], 0.075),
    "rectus_maj": (["Kopf"], ["C2"], 0.008),
    "rectus_min": (["Kopf"], ["C1"], 0.009),
    "obliquus_sup": (["Kopf"], ["C1"], 0.005),
    "obliquus_inf": (["C1"], ["C2"], 0.018),
}
WIRBEL = {"Kopf": 0, **{f"C{i}": i for i in range(1, 8)}}          # alles andere steht still (8)


def roh(quelle):
    m = trimesh.load(os.path.join(Q, f"FMA{quelle}.stl"))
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
        # h: mit welchem Wirbel ein Punkt mitgeht (0 = Kopf, 1–7 = Halswirbel, 8 = steht still), sonst Anteile 0..1
        daten[f"{name}_{k}"] = np.round(v * 31).astype(np.uint8) if k == "h" else np.round(np.clip(v, 0, 1) * 255).astype(np.uint8)
    liste.append("|".join((name, gruppe, titel, info)))


kante = lambda x, a, b: (lambda s: s * s * (3 - 2 * s))(np.clip((x - a) / (b - a), 0, 1))     # noqa: E731


def mitgehen(k, V):
    """Wirbelnummer je Punkt für Knochen und Knorpel."""
    if k in WIRBEL:
        return np.full(len(V), float(WIRBEL[k]))
    if k == "zungenbein":                       # hängt am Schädel
        return np.zeros(len(V))
    if k == "schildknorpel":
        return np.full(len(V), 2.0)
    if k.startswith("disk") and int(k[4:]) <= 5:
        z = V[:, 2]
        return int(k[4:]) + 3 - kante(z, np.quantile(z, 0.15), np.quantile(z, 0.85))
    return np.full(len(V), 8.0)


for k, g, n, V, F in teile:
    ablegen(k, g, n, "", V, F, ao(V, F, 60.0), {"h": mitgehen(k, V)})
print(len(teile), "Knochen und Knorpel,", sum(len(x[4]) for x in teile), "Dreiecke")


# ---- Muskeln
def baum(*quellen):
    return cKDTree(np.vstack([roh(q)[0] for q in quellen]))


b_schaedel = cKDTree(np.vstack([kopf[t.name][0] for t in basis.teile if t.gruppe == "schaedel"]))
b_zb = cKDTree(fest["zungenbein"][0])
b_sk = baum(55099)
b_brust = baum(7486, 7487, 13322, 13323, 13395, 13396, 7857, 7987, 7875, 8005)
KN = {"Kopf": baum(52735, 52738, 52739), "Skap": baum(13395, 13396), "Klav": baum(13322, 13323), "Man": baum(7486)}
KN.update({k: baum(f) for k, f, _z, _n in KNOCHEN if k[0] in "CT"})


def laplace(V, F, fest_, werte):
    E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = np.unique(np.vstack([E, E[:, ::-1]]), axis=0)
    w = 1 / np.maximum(np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), 0.05)
    W = coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(V),) * 2).tocsr()
    L = diags(np.asarray(W.sum(1)).ravel()) - W + diags(np.full(len(V), 1e-9))
    x = np.where(fest_, werte, 0.0)
    _zahl, stueck = connected_components(W, directed=False)
    lose = ~np.isin(stueck, stueck[fest_])      # Stücke ohne Ansatz: Wert vom nächsten Nachbarn
    f = ~fest_ & ~lose
    x[f] = spsolve(L[f][:, f].tocsc(), -L[f][:, fest_] @ x[fest_])
    if lose.any():
        x[lose] = x[~lose][cKDTree(V[~lose]).query(V[lose])[1]]
    return x


ANSATZ = {"stylohyoid": (b_schaedel, b_zb), "sternohyoid": (b_zb, b_brust), "omohyoid": (b_zb, b_brust),
          "sternothyroid": (b_sk, b_brust), "thyrohyoid": (b_zb, b_sk)}
ENDEN = {"stylohyoid": (0, 0), "sternohyoid": (0, 8), "omohyoid": (0, 8), "sternothyroid": (2, 8), "thyrohyoid": (0, 2)}
linien, kennwert, strang, quer = {}, {}, {}, {}
for k, qs, z_, g, n, info in MUSKELN:
    for s, q_ in zip("RL", qs):
        V, F = lade(q_, z_)
        if k in NACKEN:
            oben, unten, anteil = NACKEN[k]
            d = np.stack([KN[b].query(V)[0] for b in oben + unten], 1)
            nr = np.array([WIRBEL.get(b, 8) for b in oben + unten], float)
            nah = d.min(1) < 1.6
            h = laplace(V, F, nah, nr[d.argmin(1)])
            o, u = d[:, :len(oben)].min(1), d[:, len(oben):].min(1)
            sehne = np.maximum(kante(-o, -4.0, -0.8), kante(-u, -4.0, -0.8)) * 0.85
            # Stränge für die Rechnung: von jedem Ansatz oben zu einem unten
            R, _ = roh(q_)

            def ort(b):
                x = KN[b].query(R)[0]
                return R[x < max(1.5, np.quantile(x, 0.004))].mean(0)
            O, U = [(WIRBEL.get(b, 8), ort(b)) for b in oben], [(WIRBEL.get(b, 8), ort(b)) for b in unten]
            m = max(len(O), len(U))
            paare = [(O[i * len(O) // m], U[i * len(U) // m]) for i in range(m)]
            strang[k, s] = [(1 / m, a[0], *a[1], b[0], *b[1]) for a, b in paare]
            lang = np.mean([np.linalg.norm(a[1] - b[1]) for a, b in paare])
            quer[k, s] = anteil * JE_SEITE * 1000 / lang                 # mm²
        else:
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
            h = laplace(V, F, a | b, np.where(a, *map(float, ENDEN[k]))) if ENDEN[k][0] != ENDEN[k][1] else np.zeros(len(V))
            if k == "omohyoid":                 # am Zungenbein zieht nur der obere Bauch
                b = np.abs(np.abs(V[:, 0]) - 33) < 3
            A, B = np.average(V[a], axis=0, weights=fl[a]), np.average(V[b], axis=0, weights=fl[b])
            linien[f"{k}_{s}"] = (A, B)
            vol = abs(trimesh.Trimesh(*roh(q_), process=False).volume)
            lang = np.linalg.norm(A - B) if k != "omohyoid" else np.linalg.norm(A - B) + 70
            quer[k, s] = kennwert[f"{k}_{s}"] = vol / lang               # mittlerer Querschnitt in mm²
        a_ = ao(V, F, 45.0) * 0.55 + 0.45
        ablegen(f"{k}_{s}", g, f"{n}, {'rechts' if s == 'R' else 'links'}", info, V, F, a_, {"s": sehne, "h": np.clip(h, 0, 8)})
        print(f"  {k}_{s}: {len(F)} Dreiecke · Querschnitt {quer[k, s]:.0f} mm² · Wirbel {h.min():.1f} bis {h.max():.1f}")

# ---- Rechendaten der Halswirbelsäule, seitengleich gemacht: links gespiegelt und mit rechts gemittelt
vz = np.array([1, 1, -1, 1, 1, 1, -1, 1, 1.0])
nk = sorted(NACKEN, key=list(NACKEN).index)
daten["nk_namen"] = np.array(nk)
daten["nk_quer"] = np.array([(quer[k, "R"] + quer[k, "L"]) / 2 for k in nk], np.float32)
daten["nk_strang"] = np.array([[i, *z] for i, k in enumerate(nk) for z in
                               (np.array(strang[k, "R"]) + np.array(strang[k, "L"]) * vz) / 2], np.float32)
atlas = roh(12519)[0]
gelenke = [atlas[KN["Kopf"].query(atlas)[0] < 2.5].mean(0), atlas[KN["C2"].query(atlas)[0] < 2.0].mean(0)]
gelenke += [fest[f"disk{i}"][0].mean(0) for i in range(6)]
zentren = [np.array([0, -5.0, 35.0])] + [fest[f"C{i}"][0].mean(0) for i in range(1, 8)]
daten["nk_gelenke"] = (np.array(gelenke) * [0, 1, 1]).astype(np.float32)
daten["nk_zentren"] = (np.array(zentren) * [0, 1, 1]).astype(np.float32)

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
