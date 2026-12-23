"""Kiefer → Nacken: Mitspannen der Hals- und Nackenmuskeln beim Zubeißen und was das mit den Halswirbeln macht.

Die Kaumuskeln ziehen zwischen Schädel und Unterkiefer, auf den Hals wirken sie nicht direkt. Gemessen ist aber: Beim
Pressen und Knirschen spannen Hals- und Nackenmuskeln mit – 2 bis 14 % ihrer Höchstkraft bei 50 bis 300 N Beißkraft
(Hellmann et al. 2012, Eur J Oral Sci 120:326–334). Dieses Mitspannen ist hier die Verbindung:

1. Biss            Kaumuskeln rechts/links aus dem Kiefermodell (lockere Verteilung bei der eingestellten Kraft)
2. Mitspannen      Halsmuskeln einer Seite = Anteil × Anspannung der Schließmuskeln derselben Seite (Annahme)
3. Wirbelsäule     Kopf und sieben Halswirbel als Kette aus Federn auf dem 1. Brustwirbel; ziehen die Muskeln rechts und
                   links verschieden stark, weicht die Kette zur Seite aus

Gerechnet werden nur Bewegungen zur Seite und Drehungen; nach vorn und hinten bleibt die normale Haltung. Muskelzug wirkt
hier sofort und dauerhaft, Umbau oder Ermüdung über Wochen kommen nicht vor."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SPANNUNG_MAX = 0.40                     # N/mm² Muskelquerschnitt
MITSPANNEN = 0.25                       # Halsmuskeln je Anspannung der Schließmuskeln
RUHE = 0.03                             # Grundspannung, hält nur steif
KURZE_STEIFE = 10.0                     # Steifigkeit eines angespannten Muskels: 10 × Kraft / Länge
KOPFHALTUNG = 20.0                      # Nm/rad: so fest halten die Stellreflexe den Kopf gerade (Annahme)
KRAFT_KNIRSCHEN = 100.0                 # N, wie in den Versuchen von Giannakopoulos et al. 2018

# Steifigkeit der Gelenke: seitlicher Schub N/mm, Seitneigung Nm/Grad, Drehung Nm/Grad.
# Ab C2/3 nach Moroney et al. 1988 (J Biomech 21:769–779). Darüber weicher: Atlas/Axis dreht nach Goel et al. 1988
# (J Biomech 21:673–680) schon bei 0,3 Nm um 23 Grad, Hinterhaupt/Atlas um 2,5 Grad; Neigung und Schub dort geschätzt.
GELENKE = [(200.0, 0.08, 0.3 / 2.5), (120.0, 0.08, 0.3 / 23.3)] + [(119.0, 0.68, 1.16)] * 6
NAMEN = ["Kopf"] + [f"C{i}" for i in range(1, 8)]
HOECHSTENS = np.array([26.0, 15.0, 30.0])        # Darstellung: mm zur Seite, Grad Neigung, Grad Drehung
GRENZE = 0.03                           # ab diesem Unterschied gilt die Anspannung als einseitig


@dataclass
class Nackenbefund:
    """Ergebnis für einen Zustand (ohne oder mit Schiene)."""
    kau: np.ndarray                     # Anspannung der Schließmuskeln rechts/links (0..1)
    hals: np.ndarray                    # Anspannung der Halsmuskeln rechts/links (0..1)
    zug: np.ndarray                     # Summe der Muskelkräfte am Hals rechts/links in N
    druck: float                        # zusätzlicher Druck auf die Halswirbelsäule in N
    weg: np.ndarray                     # (8, 3): mm nach rechts, Grad Neigung nach rechts, Grad Drehung nach rechts
    knick: np.ndarray                   # (7, 2): Neigung und Drehung zwischen benachbarten Wirbeln in Grad
    kontakt_rechts: float               # Anteil der Beißkraft auf der rechten Seite
    kontakt_ort: str
    bisskraft: float

    @property
    def unterschied(self):
        """Rechts gegen links: +0,1 heißt, rechts zieht 10 % stärker als der Mittelwert."""
        m = self.kau.mean()
        return float((self.kau[0] - m) / m) if m > 1e-6 else 0.0

    @property
    def einseitig(self):
        return abs(self.unterschied) >= GRENZE

    def groesste(self):
        """(Wirbel-Nr. 1..7 mit dem größten Seitversatz, mm, größte Neigung, größte Drehung) ohne den Kopf."""
        w = np.abs(self.weg[1:])
        i = int(w[:, 0].argmax())
        return i + 1, float(w[i, 0]), float(w[:, 1].max()), float(w[:, 2].max())


class Halskette:
    """Lineares Federmodell. Freiheitsgrade je Körper: Weg nach rechts (mm), Drehung um y und um z (rad)."""

    def __init__(self, rumpf, skala=1.0):
        self.zentren = rumpf.zentren * skala
        gelenke = rumpf.gelenke * skala
        self.fmax = rumpf.quer * skala ** 2 * SPANNUNG_MAX               # N je Muskel und Seite
        n = 8
        self.K0 = np.zeros((3 * n, 3 * n))
        for j, (ks, kn, kd) in enumerate(GELENKE):
            C = np.diag([ks, kn * 1000 * 180 / np.pi, kd * 1000 * 180 / np.pi])
            T = np.zeros((3, 3 * n))
            for b, vz in ((j, 1.0), (j + 1, -1.0)):
                if b < n:
                    r = gelenke[j] - self.zentren[b]
                    T[:, 3 * b:3 * b + 3] = vz * np.array([[1, r[2], -r[1]], [0, 1, 0], [0, 0, 1]])
            self.K0 += T.T @ C @ T
        self.K0[1, 1] += KOPFHALTUNG * 1000
        self.K0[2, 2] += KOPFHALTUNG * 1000
        # Muskeln der rechten Seite; links ist das Spiegelbild (gleiche Steifigkeit, entgegengesetzte Kraft)
        self.f1, self.K1 = np.zeros(3 * n), np.zeros((3 * n, 3 * n))
        self.last = np.zeros(len(GELENKE))
        for i, anteil, a, ax, ay, az, b, bx, by, bz in rumpf.strang:
            p, q = np.array([ax, ay, az]) * skala, np.array([bx, by, bz]) * skala
            d = q - p
            lang = np.linalg.norm(d)
            e = d / lang
            F = self.fmax[int(i)] * anteil
            z = np.zeros(3 * n)
            for k, P, vz in ((int(a), p, 1.0), (int(b), q, -1.0)):
                if k < n:
                    x, y, h = P - self.zentren[k]
                    B = np.array([[1, h, -y], [0, 0, x], [0, -x, 0]])
                    z[3 * k:3 * k + 3] += vz * (B.T @ e)
            self.f1 += F * z
            self.K1 += KURZE_STEIFE * F / lang * np.outer(z, z)
            self.last[int(a):int(b)] += F * abs(e[2])

    def loesen(self, rechts, links):
        """Auslenkung (8, 3) in mm und rad, wenn die Halsmuskeln rechts/links so stark angespannt sind (0..1)."""
        K = self.K0 + self.K1 * (rechts + links + 2 * RUHE)
        return np.linalg.solve(K, self.f1 * (rechts - links)).reshape(8, 3)

    def druck(self, rechts, links):
        """Druck, den der Muskelzug zusätzlich zum Kopfgewicht auf die Halswirbel bringt (am stärksten belastetes Gelenk)."""
        return float(self.last.max() * (rechts + links))

    def matrizen(self, weg, faktor=1.0):
        """(9, 4, 4): Bewegung von Kopf, C1 bis C7 und dem festen Rest zu Nackenbefund.weg, faktor-fach vergrößert."""
        M = np.tile(np.eye(4), (9, 1, 1))
        for i in range(8):
            s, wy, wz = weg[i] * faktor * [1.0, np.pi / 180, -np.pi / 180]
            cy, sy, cz, sz = np.cos(wy), np.sin(wy), np.cos(wz), np.sin(wz)
            R = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            M[i, :3, :3] = R
            M[i, :3, 3] = self.zentren[i] - R @ self.zentren[i] + [s, 0, 0]
        return M


def grad(u):
    """Auslenkung für Menschen: mm nach rechts, Grad Neigung nach rechts, Grad Drehung nach rechts (Blick zur Seite)."""
    return u * [1.0, 180 / np.pi, -180 / np.pi]


def seiten(k, aktivierung):
    """Mittlere Anspannung der Schließmuskeln rechts und links (nach Höchstkraft gewichtet)."""
    aus = []
    for i in (0, 1):
        s, f = k.schliesser[i::2], k.fmax[i::2]
        aus.append(float((aktivierung[i::2] * f)[s].sum() / f[s].sum()))
    return np.array(aus)


def befund(kette, k, e, bereich, mitspannen=MITSPANNEN):
    """e: Ergebnis des Kiefermodells; bereich: (Anteil rechts, Ort) der Zahnkontakte."""
    kau = seiten(k, e.aktivierung)
    hals = np.minimum(kau * mitspannen, 1.0)
    u = grad(kette.loesen(*hals))
    return Nackenbefund(kau, hals, hals * kette.fmax.sum(), kette.druck(*hals), u, np.diff(u[:, 1:], axis=0), bereich[0],
                        bereich[1], e.bisskraft)


def vergroesserung(befunde, wunsch):
    """Vergrößerung für die Darstellung: wie gewünscht, aber so begrenzt, dass die Wirbel nicht ineinander laufen."""
    g = max([1e-9] + [float((np.abs(b.weg) / HOECHSTENS).max()) for b in befunde if b is not None])
    return max(1.0, min(float(wunsch), 1.0 / g))
