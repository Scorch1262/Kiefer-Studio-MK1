"""Animationen: aus den berechneten Lagen fließende Bewegungen mit Muskelwerten machen."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .anatomie import muskel_index
from .mechanik import Lage, kraft_laenge

PROGRAMME = [
    ("einsetzen", "Einsetzen", 17.0),
    ("pressen", "Zubeißen", 3.2),
    ("knirschen", "Knirschen seitlich", 6.4),
    ("vorschub", "Knirschen vor", 4.4),
    ("oeffnen", "Öffnen", 4.6),
    ("ueberlastung", "Überlastung", 6.4),
    ("nacken", "Nacken", 19.0),
]
LANG = {"einsetzen": "Schiene einsetzen", "nacken": "Kiefer → Nacken"}      # ausführliche Namen
DAUER = {k: d for k, _n, d in PROGRAMME}


@dataclass
class Zustand:
    lage: np.ndarray                              # 6er-Vektor (t, Drehvektor)
    akt: np.ndarray                               # Aktivierung je Muskel 0..1
    laenge: np.ndarray                            # mm
    kraft: np.ndarray                             # N
    schiene: float = 0.0                          # 0 = nicht da, 1 = sitzt
    schiene_weg: np.ndarray = field(default_factory=lambda: np.zeros(3))   # Bissrahmen, mm
    kontakt: str = ""                             # "", "ohne", "mit"
    text: str = ""
    differenz: float = 0.0                        # 0..1: Überblenden auf „Veränderung“
    geist: float = 0.0                            # Ausgangslage einblenden
    leuchten: float = 0.0                         # Überlastete Teile hervorheben (0..1, pulsierend)
    stufe: int = 0                                # Kiefer → Nacken: 1 Biss, 2 Kaumuskeln, 3 Halsmuskeln, 4 Halswirbel
    kau: float = 0.0                              # so weit ist der Seitenunterschied der Kaumuskeln zu sehen (0..1)
    hals: float = 0.0                             # Mitspannen der Halsmuskeln (0..1)
    wirbel: float = 0.0                           # Ausweichen der Halswirbel (0..1)


def weich(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


class Bewegung:
    """Liefert zu Programm, Zeit und Variante ('ohne'/'mit') den anzuzeigenden Zustand."""

    def __init__(self, k, v):
        self.k, self.v = k, v
        n = len(k.muskeln)
        self.oeffner = np.zeros(n)
        for s, a in (("digast_v", 0.55), ("geniohyoid", 0.4), ("mylohyoid", 0.4), ("pteryg_lat_u", 0.6)):
            for seite in "RL":
                self.oeffner[muskel_index(s, seite)] = a
        self.schub = {}
        for r, seiten in (("rechts", "L"), ("links", "R"), ("vor", "RL")):
            a = np.zeros(n)
            for seite in seiten:
                a[muskel_index("pteryg_lat_u", seite)] = 0.65
                a[muskel_index("pteryg_med", seite)] = 0.15
            if r != "vor":
                a[muskel_index("temporalis_h", "R" if r == "rechts" else "L")] = 0.35
            self.schub[r] = a
        self.biss = {}
        for z in ("ohne", "mit"):
            e = getattr(v, z)
            if e is not None:
                self.biss[z] = (e.lage.vektor(), e.aktivierung)

    def _z(self, lage, akt, **kw):
        l = self.k.laengen(Lage.aus(lage))
        return Zustand(np.asarray(lage, float), akt, l, self.k.kraefte(akt, l), **kw)

    def offen(self, mm):
        return self.k.oeffnung(mm).vektor()

    def grundton(self):
        return np.where(self.k.schliesser, 0.04, 0.0)

    def zustand(self, programm, t, variante):
        """t in Sekunden (läuft über die Programmdauer im Kreis)."""
        if variante not in self.biss:
            variante = "ohne"
        q, akt = self.biss[variante]
        d = DAUER[programm]
        t = t % d
        ist_mit = 1.0 if variante == "mit" else 0.0
        if programm == "einsetzen" and "mit" in self.biss:
            return self._einsetzen(t)
        if programm in ("pressen", "einsetzen"):
            p = weich(t / 0.9) if t < 1.7 else 1 - weich((t - 1.7) / 0.9)
            return self._z(self._andruck(q, p), self.grundton() + akt * p, schiene=ist_mit, kontakt=variante,
                           text="Zubeißen mit Schiene" if ist_mit else "Zubeißen ohne Schiene")
        if programm == "oeffnen":
            p = 0.5 - 0.5 * np.cos(2 * np.pi * t / d)
            mm = 40 * p
            q0 = self.offen(mm)
            a = np.exp(-mm / 3.0)
            lage = q0 + (q - self.offen(0)) * a
            auf = t < d / 2
            m = self.oeffner * p if auf else self.grundton() + 0.12 * np.sin(np.pi * p) * self.k.schliesser
            return self._z(lage, m, schiene=ist_mit, kontakt=variante if mm < 1 else "",
                           text="Öffnen" if auf else "Schließen")
        if programm == "ueberlastung":
            return self._ueberlastung(t, variante)
        if programm == "nacken":
            return self._nacken(t, variante)
        # Knirschen
        if programm == "knirschen":
            u = t / d
            r = "rechts" if u < 0.5 else "links"
            p = np.sin(np.pi * ((u * 2) % 1.0)) ** 2 if u != 0.5 else 0.0
            text = "Knirschen nach rechts" if r == "rechts" else "Knirschen nach links"
        else:
            r, p, text = "vor", np.sin(np.pi * t / d) ** 2, "Knirschen nach vorn"
        wege, L = self.v.knirschen[(r, variante)]
        x = p * (len(wege) - 1)
        i = min(int(x), len(wege) - 2)
        lage = L[i] * (1 - (x - i)) + L[i + 1] * (x - i)
        leicht = akt * min(1.0, 120.0 / max(getattr(self.v, variante).bisskraft, 1.0))
        return self._z(lage, self.grundton() + leicht + self.schub[r] * weich(p * 1.4), schiene=ist_mit,
                       kontakt=variante, text=text + (" · mit Schiene" if ist_mit else " · ohne Schiene"))

    def _ueberlastung(self, t, variante):
        """Locker schließen, leicht zubeißen und halten – dabei leuchten überlastete Teile auf."""
        e = self.v.locker[variante]
        q, auf = e.lage.vektor(), e.lage.vektor() + self.offen(7.0) - self.offen(0)
        zu = weich(t / 1.3) * (1 - weich((t - 5.6) / 0.8))
        halt = weich((t - 1.1) / 0.6) * (1 - weich((t - 5.3) / 0.5))
        akt = self.grundton() * (1 - halt) + e.aktivierung * halt
        return self._z(q * zu + auf * (1 - zu), akt, schiene=1.0 if variante == "mit" else 0.0,
                       kontakt=variante if zu > 0.985 else "",
                       leuchten=float(halt * (0.80 + 0.20 * np.cos(2 * np.pi * (t - 1.7) / 1.2))),
                       text=f"Locker zubeißen · {self.v.locker_kraft:.0f} N")

    def _nacken(self, t, variante):
        """Vom Biss bis zu den Halswirbeln in vier Stufen. Die Texte mit den Werten setzt das Fenster ein."""
        e = self.v.nacken[variante]
        q, auf = e.lage.vektor(), e.lage.vektor() + self.offen(9.0) - self.offen(0)
        ab = weich((t - 17.0) / 1.6)
        zu = weich(t / 1.3) * (1 - weich((t - 17.6) / 1.2))
        kau = weich((t - 3.6) / 1.5) * (1 - ab)
        akt = self.grundton() * (1 - kau) + e.aktivierung * (0.2 * weich((t - 1.1) / 0.5) * (1 - ab) * (1 - kau) + kau)
        stufe = 0 if t < 1.2 or t > 17.2 else 1 if t < 3.6 else 2 if t < 7.4 else 3 if t < 11.2 else 4
        return self._z(q * zu + auf * (1 - zu), akt, schiene=1.0 if variante == "mit" else 0.0,
                       kontakt=variante if zu > 0.985 else "", stufe=stufe, kau=float(kau),
                       hals=float(weich((t - 7.4) / 1.8) * (1 - ab)), wirbel=float(weich((t - 11.4) / 2.6) * (1 - ab)))

    def _andruck(self, q, p):
        """Ohne Druck stehen die Zähne gerade so in Kontakt, unter Druck setzen sie sich."""
        locker = q.copy()
        locker[2] -= 0.12
        return locker * (1 - p) + q * p

    def _einsetzen(self, t):
        q0, a0 = self.biss["ohne"]
        q1, a1 = self.biss["mit"]
        auf = self.offen(30.0)
        g = self.grundton()
        ob = getattr(self, "schiene_oben", True)
        fern = np.array([0.0, 62.0, -9.0 if ob else 9.0])
        vor = np.array([0.0, 0.0, -9.0 if ob else 9.0])
        if t < 2.6:
            p = weich(t / 0.8)
            return self._z(self._andruck(q0, p), g + a0 * p, kontakt="ohne", text="1  Zubeißen ohne Schiene")
        if t < 4.4:
            p = weich((t - 2.6) / 1.8)
            return self._z(q0 * (1 - p) + auf * p, self.oeffner * np.sin(np.pi * p) ** 0.5 + g + a0 * (1 - weich(p * 5)),
                           text="2  Mund öffnen")
        if t < 6.8:
            p = (t - 4.4) / 2.4
            weg = fern * (1 - weich(p / 0.6)) + vor * weich(p / 0.6) if p < 0.6 else vor * (1 - weich((p - 0.6) / 0.4))
            return self._z(auf, g + self.oeffner * 0.25, schiene=float(np.clip(p * 6, 0, 1)), schiene_weg=weg,
                           text="3  Schiene einsetzen")
        if t < 8.6:
            p = weich((t - 6.8) / 1.8)
            q = auf * (1 - p) + self._andruck(q1, 0) * p
            return self._z(q, g + 0.15 * self.k.schliesser * np.sin(np.pi * p), schiene=1.0,
                           kontakt="mit" if p > 0.97 else "", text="4  Schließen auf die Schiene")
        if t < 11.4:
            p = weich((t - 8.6) / 0.8)
            return self._z(self._andruck(q1, p), g + a1 * p, schiene=1.0, kontakt="mit",
                           text="5  Zubeißen mit Schiene")
        if t < 15.4:
            p = weich((t - 11.4) / 0.6) * (1 - weich((t - 14.9) / 0.5))
            return self._z(q1, g + a1, schiene=1.0, kontakt="mit", differenz=float(p), geist=float(p),
                           text="6  Veränderung gegenüber vorher")
        p = weich((t - 15.4) / 1.6)
        return self._z(q1 * (1 - p) + q0 * p + (auf * 0.5) * np.sin(np.pi * p), g + a1 * (1 - weich(p * 4)),
                       schiene=float(1 - weich(p * 1.6)), text="Zurück zum Anfang")

    # -- Farbwerte ---------------------------------------------------------------
    def anspannung(self, z):
        return z.kraft / self.k.fmax

    def dehnung(self, z):
        return z.laenge / self.k.l_ruhe - 1

    def veraenderung(self):
        """Änderung der Muskelkraft durch die Schiene (Anteil), nur Schließmuskeln."""
        if "mit" not in self.biss:
            return np.zeros(len(self.k.muskeln))
        a, b = self.v.ohne.muskelkraft, self.v.mit.muskelkraft
        return np.where(self.k.schliesser, (b - a) / np.maximum(a, 1.0), 0.0)


# Kamerafahrt zu „Kiefer → Nacken“: Zeit, dann Blickpunkt, Abstand, Drehung (hinterer Teil für die rechte Seite), Neigung
FAHRT = [(0.0, (0, 52, -34, 330, 46, 2)), (3.4, (0, 52, -34, 330, 52, 2)), (5.2, (0, 14, -10, 560, 66, 3)),
         (7.2, (0, 14, -10, 560, 72, 3)), (9.4, (0, -6, -62, 900, 128, 5)), (11.2, (0, -6, -62, 900, 134, 5)),
         (13.6, (0, -24, -62, 700, 172, 4)), (16.9, (0, -24, -62, 700, 186, 4)), (19.0, (0, 52, -34, 330, 46, 2))]


def kamerafahrt(t, seite=1):
    """Kameraeinstellung zur Zeit t. seite: +1 zeigt die rechte, -1 die linke Kopfseite."""
    t = t % DAUER["nacken"]
    i = max(j for j, (a, _k) in enumerate(FAHRT) if a <= t)
    i = min(i, len(FAHRT) - 2)
    (a, von), (b, bis) = FAHRT[i], FAHRT[i + 1]
    x = weich((t - a) / (b - a))
    k = np.array(von, float) * (1 - x) + np.array(bis, float) * x
    k[4] *= seite
    return k


def kapazitaet(k, laenge):
    """Kraftreserve der Muskeln in dieser Länge (Anteil der Höchstkraft)."""
    return kraft_laenge(laenge, k.l_opt, k.l_faser)
