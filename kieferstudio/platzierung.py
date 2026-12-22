"""Automatische Platzierung: Scan-Zahnbögen und Knirschschiene in den Schädel einpassen."""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from .netz import ausduennen, flaechenpunkte, groesstes_stueck

LAMBDA = 7.0     # Gewicht der Flächenrichtung (mm je Normalen-Einheit) bei der Punktsuche


def mat(R=None, t=None, s=1.0):
    M = np.eye(4)
    if R is not None:
        M[:3, :3] = R
    M[:3, :3] *= s
    if t is not None:
        M[:3, 3] = t
    return M


def umeyama(A, B, w, mit_skala, s_fest=1.0, grenzen=(0.78, 1.3)):
    """Beste Drehung/Verschiebung (und Skalierung) A -> B, gewichtet."""
    w = w / w.sum()
    ma, mb = w @ A, w @ B
    X, Y = A - ma, B - mb
    U, D, Vt = np.linalg.svd((Y * w[:, None]).T @ X)
    S = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    R = U @ S @ Vt
    s = s_fest
    if mit_skala:
        s = float(np.clip((D * np.diag(S)).sum() / max((w * (X ** 2).sum(1)).sum(), 1e-9), *grenzen))
    return R, mb - s * R @ ma, s


@dataclass
class Punktwolke:
    P: np.ndarray
    N: np.ndarray
    baum: cKDTree = field(default=None)

    def __post_init__(self):
        self.baum = cKDTree(np.hstack([self.P, self.N * LAMBDA]))


def netz_punkte(netz, abstand=0.9):
    """Gleichmäßig verteilte Oberflächenpunkte eines Netzes."""
    V, F = groesstes_stueck(netz.V, netz.F, 0.02)
    P, N = flaechenpunkte(V, F, abstand)
    return ausduennen(P, N, abstand)


def auswahl(P, N, n, seed=0):
    if len(P) <= n:
        return P, N
    i = np.random.default_rng(seed).choice(len(P), n, replace=False)
    return P[i], N[i]


def icp(scan, ziel, sP, sN, zP, zN, R, t, s, skala, runden, a_ziel=0.80, a_scan=0.55, ende=1e-4):
    """Beidseitiges, getrimmtes ICP. scan/ziel: Punktwolken mit Suchbaum, sP.. Stichproben.

    Abbildung Scan -> Ziel: x = s·R·p + t. Liefert (R, t, s, Fehler)."""
    fehler = 1e9
    for _ in range(runden):
        # Scanpunkte -> nächster Vorlagenpunkt
        X = s * sP @ R.T + t
        dB, iB = ziel.baum.query(np.hstack([X, sN @ R.T * LAMBDA]), workers=-1)
        kB = dB <= np.partition(dB, int(a_scan * (len(dB) - 1)))[int(a_scan * (len(dB) - 1))]
        # Vorlagenpunkte -> nächster Scanpunkt
        Y = (zP - t) @ R / s
        dA, iA = scan.baum.query(np.hstack([Y, zN @ R * (LAMBDA / s)]), workers=-1)
        dA = dA * s
        kA = dA <= np.partition(dA, int(a_ziel * (len(dA) - 1)))[int(a_ziel * (len(dA) - 1))]
        A = np.vstack([sP[kB], scan.P[iA[kA]]])
        B = np.vstack([ziel.P[iB[kB]], zP[kA]])
        w = np.concatenate([np.full(kB.sum(), 0.5 / kB.sum()), np.full(kA.sum(), 1.0 / kA.sum())])
        R, t, s = umeyama(A, B, w, skala, s)
        neu = float(np.sqrt((dA[kA] ** 2).mean()) + 0.5 * np.sqrt((dB[kB] ** 2).mean()))
        if abs(fehler - neu) < ende:
            fehler = neu
            break
        fehler = neu
    return R, t, s, fehler


DREHUNGEN = []
for _perm in itertools.permutations(range(3)):
    for _vz in itertools.product((1, -1), repeat=3):
        _M = np.zeros((3, 3))
        for _i in range(3):
            _M[_i, _perm[_i]] = _vz[_i]
        if np.linalg.det(_M) > 0:
            DREHUNGEN.append(_M)


def hauptachsen(P):
    m = P.mean(0)
    w, U = np.linalg.eigh(np.cov((P - m).T))
    U = U[:, np.argsort(-w)]
    if np.linalg.det(U) < 0:
        U[:, 2] *= -1
    return m, U


@dataclass
class Passung:
    R: np.ndarray
    t: np.ndarray
    s: float
    fehler: float       # mittlere Abweichung (mm, inkl. Richtungsanteil)
    zweit: float = 0.0  # Fehler der zweitbesten, deutlich anderen Lage

    def matrix(self):
        return mat(self.R, self.t, self.s)


def grob_einpassen(P, N, zP, zN, skala=True, s0=1.0, melden=None, von=0.0, bis=1.0,
                   a_ziel=0.80, a_scan=0.55, alle=False):
    """Findet die Lage ohne jede Vorgabe: 24 Startlagen, die besten werden verfeinert.
    alle=True: Liste der bis zu drei besten, deutlich verschiedenen Lagen."""
    # Grobsuche auf stark ausgedünnten Punkten, Feinsuche auf den vollen
    gP, gN = ausduennen(P, N, 2.2)
    hP, hN = ausduennen(zP, zN, 2.0)
    scan, ziel = Punktwolke(gP, gN), Punktwolke(hP, hN)
    sP, sN = auswahl(gP, gN, 600, 1)
    cP, cN = auswahl(hP, hN, 600, 2)
    ms, Us = hauptachsen(P)
    mz, Uz = hauptachsen(zP)
    kand = []
    for i, D in enumerate(DREHUNGEN):
        R = Uz @ D @ Us.T
        t = mz - s0 * R @ ms
        kand.append(icp(scan, ziel, sP, sN, cP, cN, R, t, s0, skala, 6, a_ziel, a_scan, 1e-3))
        if melden:
            melden(von + (bis - von) * 0.45 * (i + 1) / 24)
    kand.sort(key=lambda r: r[3])
    kand = [icp(scan, ziel, sP, sN, cP, cN, *r[:3], skala, 14, a_ziel, a_scan, 1e-3) for r in kand[:9]]
    kand.sort(key=lambda r: r[3])
    if melden:
        melden(von + (bis - von) * 0.75)
    # fast gleiche Lagen zusammenfassen
    fein = []
    for r in kand:
        if all(np.arccos(np.clip((np.trace(r[0] @ q[0].T) - 1) / 2, -1, 1)) > np.radians(20) for q in fein):
            fein.append(r)
        if len(fein) == 3:
            break
    scan, ziel = Punktwolke(P, N), Punktwolke(zP, zN)
    sP, sN = auswahl(P, N, 2000, 3)
    cP, cN = auswahl(zP, zN, 2000, 4)
    aus = []
    for r in fein:
        aus.append(icp(scan, ziel, sP, sN, cP, cN, *r[:3], skala, 40, a_ziel, a_scan))
    aus.sort(key=lambda r: r[3])
    if melden:
        melden(bis)
    if alle:
        return [Passung(*b) for b in aus]
    b = aus[0]
    return Passung(*b, zweit=aus[1][3] if len(aus) > 1 else 0.0)


def fein_einpassen(P, N, zP, zN, start, runden=40):
    """Verfeinern mit fester Größe."""
    scan, ziel = Punktwolke(P, N), Punktwolke(zP, zN)
    sP, sN = auswahl(P, N, 3500, 5)
    cP, cN = auswahl(zP, zN, 3500, 6)
    return Passung(*icp(scan, ziel, sP, sN, cP, cN, start.R, start.t, start.s, False, runden))


# --------------------------------------------------------------------------- Dateinamen
_OK = re.compile(r"(ober|upper|maxill|(^|[^a-z])ok([^a-z]|$)|(^|[^a-z])(u|max)([^a-z]|$))", re.I)
_UK = re.compile(r"(unter|lower|mandib|(^|[^a-z])uk([^a-z]|$)|(^|[^a-z])(l|mand)([^a-z]|$))", re.I)
_SCH = re.compile(r"(schiene|splint|guard|knirsch|aligner|bite.?plate|night)", re.I)


def art_aus_name(name):
    """'schiene', 'ok', 'uk' oder None."""
    if _SCH.search(name):
        return "schiene"
    o, u = bool(_OK.search(name)), bool(_UK.search(name))
    if o != u:
        return "ok" if o else "uk"
    return None
