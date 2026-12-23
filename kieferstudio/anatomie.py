"""Schädel, Unterkiefer, Zähne und Kaumuskeln laden und an den Scan anpassen.

3D-Daten: BodyParts3D, (c) The Database Center for Life Science, CC BY 4.0 (bearbeitet)."""
from __future__ import annotations

import os
import sys

import numpy as np

from .mechanik import Kiefer, Muskel
from .netz import ausduennen, eckpunkt_normalen, flaechenpunkte


def datenordner():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Teil:
    __slots__ = ("name", "gruppe", "V", "F", "N", "ao", "w", "p", "titel", "info", "h")

    def __init__(self, name, gruppe, V, F, N, ao, w=None, p=None):
        self.name, self.gruppe, self.V, self.F, self.N = name, gruppe, V, F, N
        self.ao, self.w, self.p = ao, w, p
        self.titel, self.info = benennung(name)
        self.h = None                                   # Mitgehen mit den Halswirbeln (nur erweitertes Modell)


# Höchstkräfte in N je Seite, wie in Kiefermodellen üblich (Tabelle 3 in doi:10.1155/2020/2810763).
# Pterygoideus lateralis (unterer Kopf) und Mundboden sind Näherungen; sie wirken hier nur bei den
# Öffnungs- und Schiebebewegungen, nicht beim Zubeißen.
MUSKELN = [
    # Schlüssel, Anzeigename, Fmax, Schließmuskel, 3D-Teil, Anteil im Teil
    ("masseter_o", "Masseter, oberflächlich", 190.4, True, "masseter_o", 0),
    ("masseter_t", "Masseter, tief", 81.6, True, "masseter_t", 0),
    ("temporalis_v", "Temporalis, vorn", 158.0, True, "temporalis", 0),
    ("temporalis_m", "Temporalis, Mitte", 95.6, True, "temporalis", 1),
    ("temporalis_h", "Temporalis, hinten", 75.6, True, "temporalis", 2),
    ("pteryg_med", "Pterygoideus medialis", 174.8, True, "pteryg_med", 0),
    ("pteryg_lat_u", "Pterygoideus lat., unten", 66.9, False, "pteryg_lat_u", 0),
    ("pteryg_lat_o", "Pterygoideus lat., oben", 28.7, False, "pteryg_lat_o", 0),
    ("digast_v", "Digastricus, vorn", 40.0, False, "digast_v", 0),
    ("geniohyoid", "Geniohyoideus", 20.0, False, "geniohyoid", 0),
    ("mylohyoid", "Mylohyoideus", 20.0, False, "mylohyoid", 0),
]
SEITEN = ("R", "L")
SEITENNAME = {"R": "rechts", "L": "links"}
KNOCHENNAME = {
    "s52735": "Hinterhauptbein", "s52734": "Stirnbein", "s52736": "Keilbein", "s52740": "Siebbein", "s9710": "Pflugscharbein",
    "s52738": "Schläfenbein, rechts", "s52739": "Schläfenbein, links", "s52788": "Scheitelbein, rechts",
    "s52789": "Scheitelbein, links", "s52892": "Jochbein, rechts", "s52893": "Jochbein, links",
    "s53645": "Tränenbein, rechts", "s53646": "Tränenbein, links", "s53647": "Nasenbein, rechts",
    "s53648": "Nasenbein, links", "s53649": "Oberkiefer, rechts", "s53650": "Oberkiefer, links",
    "s53655": "Gaumenbein, rechts", "s53656": "Gaumenbein, links", "s54737": "Untere Nasenmuschel, rechts",
    "s54738": "Untere Nasenmuschel, links", "mandibula": "Unterkiefer", "hyoid": "Zungenbein",
    "gum_o": "Zahnfleisch, Oberkiefer", "gum_u": "Zahnfleisch, Unterkiefer"}
MUSKELNAME = {
    "masseter_o": ("Masseter, oberflächlich", "Jochbogen → Kieferwinkel"),
    "masseter_t": ("Masseter, tief", "Jochbogen → aufsteigender Unterkieferast"),
    "temporalis": ("Temporalis", "Schläfe → Kronenfortsatz des Unterkiefers"),
    "pteryg_med": ("Pterygoideus medialis", "Keilbein, Oberkiefer → Kieferwinkel innen"),
    "pteryg_lat_u": ("Pterygoideus lateralis, unten", "Keilbein → Gelenkfortsatz des Unterkiefers"),
    "pteryg_lat_o": ("Pterygoideus lateralis, oben", "Keilbein → Gelenkscheibe und Gelenkfortsatz"),
    "digast_v": ("Digastricus, vorderer Bauch", "Unterkiefer (Kinn innen) → Zungenbein"),
    "digast_h": ("Digastricus, hinterer Bauch", "Schläfenbein → Zungenbein"),
    "mylohyoid": ("Mylohyoideus", "Unterkiefer innen → Zungenbein"),
    "geniohyoid": ("Geniohyoideus", "Unterkiefer (Kinn innen) → Zungenbein")}


def benennung(name):
    """(Titel, Verlauf) eines Teils für die Anzeige unter dem Mauszeiger."""
    if name in KNOCHENNAME:
        return KNOCHENNAME[name], ""
    if name[0] == "z" and name[1:].isdigit():
        return f"Zahn {name[1:]}", ""
    if name.startswith("m_") and name[2:-2] in MUSKELNAME:
        n, info = MUSKELNAME[name[2:-2]]
        return f"{n}, {SEITENNAME[name[-1]]}", info
    return "", ""


def muskel_index(schluessel, seite):
    for i, m in enumerate(MUSKELN):
        if m[0] == schluessel:
            return i * 2 + SEITEN.index(seite)
    raise KeyError(schluessel)


class Anatomie:
    def __init__(self, teile, linien, Rb, kondylen, inzisal, skala=1.0):
        self.teile = teile
        self.linien = linien
        self.Rb = Rb
        self.kondylen = kondylen
        self.inzisal = inzisal
        self.skala = skala
        self.versatz = (None, None)                     # Anpassung an die Scans (Oberkiefer, Unterkiefer)

    @classmethod
    def laden(cls, pfad=None):
        pfad = pfad or os.path.join(datenordner(), "assets", "anatomie.npz")
        with np.load(pfad) as D:
            teile = []
            for eintrag in D["teile"]:
                name, gruppe = str(eintrag).split("|")
                lo, hi = D[name + "_g"].astype(np.float64)
                V = (D[name + "_v"] / 65535.0 * (hi - lo) + lo).astype(np.float32)
                F = D[name + "_f"].astype(np.int32)
                w = D[name + "_w"] / 255.0 if name + "_w" in D else None
                p = D[name + "_p"] / 255.0 if name + "_p" in D else None
                teile.append(Teil(name, gruppe, V, F, eckpunkt_normalen(V, F), D[name + "_a"] / 255.0, w, p))
            linien = {str(n): l.astype(float) for n, l in zip(D["linien_namen"], D["linien"])}
            return cls(teile, linien, D["Rb"], D["kondylen"], D["inzisal"])

    def gruppe(self, *namen):
        return [t for t in self.teile if t.gruppe in namen]

    def zahnreihe(self, kiefer):
        """(V,F)-Liste der Modellzähne ('ok' oder 'uk')."""
        return [(t.V, t.F) for t in self.gruppe("zahn_" + kiefer)]

    def vorlage(self, kiefer, abstand=0.9):
        """Sichtbare Punkte von Zahnkronen und Zahnfleisch zur Lage-Erkennung des Scans."""
        P, N, Z = [], [], []
        for t in self.gruppe("zahn_" + kiefer, "gum_" + kiefer):
            sicht = t.ao[t.F].mean(1) > (0.22 if t.gruppe.startswith("zahn") else 0.30)
            p, n = flaechenpunkte(t.V, t.F[sicht], abstand)
            P.append(p)
            N.append(n)
            Z.append(np.full(len(p), int(t.name[1:]) if t.gruppe.startswith("zahn") else 0))
        P, N = zip(*(ausduennen(p, n, abstand) for p, n in zip(P, N)))
        Z = np.concatenate([np.full(len(p), z[0]) for p, z in zip(P, Z)])
        P, N = np.vstack(P), np.vstack(N)
        hoehe = P @ self.Rb[2] * (1 if kiefer == "ok" else -1)
        m = hoehe < hoehe.min() + 15 * self.skala      # nur der Bereich, den ein Scan zeigt
        return P[m], N[m], Z[m]

    def kiefer(self):
        ms = []
        for s, name, fmax, schl, _teil, _a in MUSKELN:
            for seite in SEITEN:
                O, I = self.linien[f"{s}_{seite}"]
                ms.append(Muskel(s, name, seite, fmax, O, I, schl))
        return Kiefer(self.Rb, self.kondylen, self.inzisal, ms)

    def angepasst(self, skala, versatz_ok=None, versatz_uk=None):
        """Schädel gleichmäßig skaliert (Mitte der Kondylen bleibt) und der Kieferknochen
        im Bereich der Zahnreihe weich an den Scan gezogen.

        versatz_xx: (Zahnmittelpunkte, Verschiebungen) in bereits skalierten Koordinaten."""
        teile = []
        for t in self.teile:
            V = t.V * np.float32(skala)
            N = t.N
            vs = {"schaedel": versatz_ok, "gum_ok": versatz_ok, "zahn_ok": None,
                  "mandibula": versatz_uk, "gum_uk": versatz_uk}.get(t.gruppe)
            if vs is not None and len(vs[0]) and (t.gruppe != "schaedel" or self._nah(V, vs[0])):
                V = V + verformung(V, *vs).astype(np.float32)
                N = eckpunkt_normalen(V, t.F)
            teile.append(Teil(t.name, t.gruppe, V, t.F, N, t.ao, t.w, t.p))
        linien = {k: v * skala for k, v in self.linien.items()}
        neu = Anatomie(teile, linien, self.Rb, self.kondylen * skala, self.inzisal * skala, skala)
        neu.versatz = (versatz_ok, versatz_uk)
        return neu

    @staticmethod
    def _nah(V, Z):
        return bool(((V.max(0) > Z.min(0) - 25) & (V.min(0) < Z.max(0) + 25)).all())


def verformung(V, zentren, versatz, sigma=8.0, reich=17.0):
    d2 = ((V[:, None, :] - zentren[None]) ** 2).sum(2)
    g = np.exp(-d2 / (2 * sigma ** 2))
    s = g.sum(1)
    u = (g @ versatz) / np.maximum(s, 1e-9)[:, None]
    ab = np.sqrt(d2.min(1))
    return u * np.exp(-np.maximum(ab - 6, 0) ** 2 / (2 * (reich / 2) ** 2))[:, None]
