"""Ein Fall: Scans + Schiene platzieren, Biss finden, Simulation ohne/mit Schiene rechnen."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from . import biss
from . import bogen as bg
from . import platzierung as pl
from .anatomie import Anatomie, verformung
from .mechanik import Hoehenkarte, Lage, drehmatrix, drehvektor
from .netz import Netz, ausduennen, eckpunkt_normalen, flaechenpunkte, groesstes_stueck
from .schleifen import Koerper, Schliff

HAERTE = {"hart": 250.0, "mittel": 90.0, "weich": 30.0}     # N/mm³, Zahn-Schiene-Kontakt


class PlatzierungsFehler(Exception):
    pass


@dataclass
class Meldung:
    art: str       # "ok", "hinweis", "warnung"
    text: str


@dataclass
class Vergleich:
    """Alles, was Anzeige und Auswertung brauchen (Zustand ohne und mit Schiene)."""
    ohne: object = None
    mit: object = None
    knirschen: dict = field(default_factory=dict)   # {(modus, 'ohne'|'mit'): (Wege, Lagen)}
    hebung_front: float = 0.0
    hebung_molar: tuple = (0.0, 0.0)
    schneide: np.ndarray = None                     # Weg des Schneidezahnpunktes
    winkel: np.ndarray = None                       # Grad um x/y/z
    beisskraft: float = 0.0
    erreicht: bool = True
    locker: dict = field(default_factory=dict)      # lockeres Zubeißen: {'ref'|'ohne'|'mit': Ergebnis}
    locker_kraft: float = 0.0
    nacken: dict = field(default_factory=dict)      # Zubeißen mit der Kraft wie beim Knirschen: {'ohne'|'mit': Ergebnis}
    nacken_kraft: float = 0.0
    rechts: float = 0.5                             # Anteil der Beißkraft rechts mit Schiene

    def ueberlastung(self, zustand):
        """Mehrbelastung gegenüber einem gleichmäßigen Biss mit derselben lockeren Kraft.

        Gibt (Muskeln, Gelenke rechts/links) als Anteil zurück: 0,3 = 30 % mehr. None, wenn nicht berechenbar."""
        r, e = self.locker.get("ref"), self.locker.get(zustand)
        if r is None or e is None:
            return None
        grund = max(float(r.aktivierung.max()) * 0.25, 1e-6)       # kaum beteiligte Muskeln nicht überbewerten
        m = np.where(r.aktivierung > 0, (e.aktivierung - r.aktivierung) / np.maximum(r.aktivierung, grund), 0.0)
        gr = np.array(r.gelenkdruck)
        g = (np.array(e.gelenkdruck) - gr) / np.maximum(gr, 0.1 * r.bisskraft)
        return m, g


class Fall:
    """Hält alle geladenen Teile. Rechnet ohne Oberfläche – auch für Tests nutzbar."""

    def __init__(self, basis: Anatomie):
        self.basis = basis
        self.scan = {"ok": None, "uk": None}
        self.auto = {"ok": np.eye(4), "uk": np.eye(4)}     # automatische Lage Scan -> Schädel
        self.fein = {"ok": np.zeros(6), "uk": np.zeros(6), "schiene": np.zeros(6)}
        self.guete = {"ok": None, "uk": None, "schiene": None}
        self.schiene = None
        self.schiene_kiefer = "ok"
        self.schiene_rel = np.eye(4)                       # Lage der Schiene relativ zum Kiefer
        self.schliff = None                                # geschliffene Versionen (Schliff), siehe schleifen.py
        self.rumpf = None                                  # Hals und Brustkorb, erst bei Bedarf geladen (siehe rumpf.py)
        self.anat = basis
        self.meldungen = []
        self.sockel_weg = True
        self.biss_quelle = "Modell"
        self.biss_wahl = "auto"                            # "auto", "datei" oder "berechnet"
        self.biss_guete = None
        self.biss_liste = []                               # Vorschläge: (Lage UK relativ zum OK, Güte)
        self.biss_nr = 0
        self.versatz = {"ok": None, "uk": None}
        self._punkte = {}
        self._dicht = {}
        self._krone_maske = {}
        self._schnitt = {}                                 # Kiefer -> (Scan, Scan ohne Sockel, Schnitt)
        self._bild = {}                                    # Kiefer -> (Zahnbogen, Schädel, Netz, echte Punkte)
        self._bogen = {}                                   # Kiefer -> (Bogen, Lage beim Erkennen)

    # ------------------------------------------------------------------ Scans platzieren
    def setze_scan(self, kiefer, netz):
        self.scan[kiefer] = netz
        self.fein[kiefer][:] = 0
        for c in (self._punkte, self._dicht, self._bogen, self._schnitt):
            c.pop(kiefer, None)
        self.guete[kiefer] = None

    def tauschen(self):
        """Ober- und Unterkiefer-Datei vertauschen."""
        self.scan["ok"], self.scan["uk"] = self.scan["uk"], self.scan["ok"]
        for n in ("_punkte", "_dicht"):
            setattr(self, n, {{"ok": "uk", "uk": "ok"}[k]: v for k, v in getattr(self, n).items()})
        self._bogen, self._schnitt = {}, {}
        for k in ("ok", "uk"):
            self.fein[k][:] = 0

    def _d(self, k):
        """Dichte Punkte (0,45 mm) für die Zahnbogen-Erkennung."""
        if k not in self._dicht:
            self._dicht[k] = bg.dichte_punkte(*groesstes_stueck(self.scan[k].V, self.scan[k].F, 0.02))
        return self._dicht[k]

    def _zahnbogen_finden(self, k, kron, melden):
        """Lage und Größe des Scans allein aus den Zahnkronen; Sockel und Gaumen zählen nicht mit."""
        P, N = self._p(k)
        vorl = self.basis.vorlage(k)[:2]
        lagen = pl.grob_einpassen(P, N, *vorl, melden=melden, von=0.0, bis=0.4, alle=True)
        D, DN = self._d(k)
        best = None
        for i, r in enumerate(lagen):
            q, m, _ = bg.kronen_einpassen(D, DN, r, kron, self.basis.Rb, -1 if k == "ok" else 1)
            melden(0.4 + 0.6 * (i + 1) / len(lagen))
            if m.sum() >= 200 and (best is None or q.fehler < best[0].fehler):
                best = q, m
            if best is not None and best[0].fehler < 3.3:
                break
        if best is None:
            return pl.Passung(np.eye(3), np.zeros(3), 1.0, 99.0)
        self._krone_maske[k] = best[1]
        return best[0]

    def _p(self, k):
        if k not in self._punkte:
            self._punkte[k] = pl.netz_punkte(self.scan[k])
        return self._punkte[k]

    def scans_platzieren(self, melden=lambda x: None, _zweiter=False):
        """Bestimmt Schädelgröße, Lage beider Scans und den Biss."""
        self.meldungen = []
        da = [k for k in ("ok", "uk") if self.scan[k] is not None]
        if not da:
            self.anat = self.basis
            self.biss_quelle = "Modell"
            self.auto = {"ok": np.eye(4), "uk": np.eye(4)}
            return
        roh = {}
        Rb = self.basis.Rb
        kron = {k: bg.vorlage_kronen(self.basis, k) for k in da}
        for i, k in enumerate(da):
            a, b = 0.6 * i / len(da), 0.6 * (i + 1) / len(da)
            roh[k] = self._zahnbogen_finden(k, kron[k], lambda x: melden(a + (b - a) * x))
            if roh[k].fehler > 7.0:
                raise PlatzierungsFehler(
                    f"Im {NAME[k]}-Scan wurde kein Zahnbogen erkannt. Bitte prüfen, ob die richtige Datei "
                    "geladen ist (ganzer Kiefer, Einheit mm).")
        s = float(np.exp(np.mean([np.log(roh[k].s) for k in da])))
        g = float(np.clip(1 / s, 0.85, 1.25))
        for k in da:
            P, N = self._d(k)
            r = roh[k]
            c = r.R @ P[self._krone_maske[k]].mean(0)
            t = g * (r.s * c + r.t) - c
            fein, _, bogen = bg.kronen_einpassen(P, N, pl.Passung(r.R, t, 1.0, 0.0),
                                                 (kron[k][0] * g, kron[k][1], kron[k][2]), Rb,
                                                 -1 if k == "ok" else 1, skala=False)
            self.auto[k] = fein.matrix()
            self._bogen[k] = (bogen, self.auto[k].copy())
            self._schnitt.pop(k, None)
        melden(0.65)
        self.biss_quelle = "Modell"
        self.biss_guete, self.biss_liste, self.biss_nr = None, [], 0
        if len(da) == 2:
            passt = self.biss_wahl != "berechnet" and self._schon_im_biss(g)
            datei = self.biss_wahl == "datei" or passt
            if datei:
                self.auto["uk"] = self.auto["ok"].copy()
                self.biss_quelle = "Scan-Dateien"
                self.meldungen.append(Meldung("ok", "Biss aus den Scan-Dateien übernommen (beide liegen schon "
                                                    "richtig zueinander)." if self.biss_wahl == "auto" else
                                              "Biss wie gewünscht aus den Scan-Dateien übernommen."))
                if not passt:
                    self.meldungen.append(Meldung("warnung", "In den Dateien liegen die Zahnreihen nicht im Schlussbiss "
                                                             "zueinander. Besser „Biss: aus den Zahnflächen berechnen“ "
                                                             "wählen."))
            else:
                self.auto["uk"] = self._biss_suchen(self._kronenflaeche("ok"), self._kronenflaeche("uk"), "uk",
                                                    melden=lambda x: melden(0.65 + 0.2 * x))
                self.biss_quelle = "berechnet"
                self.meldungen.append(Meldung("hinweis", "Die Dateien enthalten keinen gemeinsamen Biss. "
                                                         "Die Zahnreihen wurden auf bestmögliche Verzahnung gesetzt. "
                                                         "Bitte mit dem echten Biss vergleichen; passt er nicht, "
                                                         "hilft „Nächster Bissvorschlag“."))
                self._biss_pruefen()
        elif len(da) == 1:
            k = da[0]
            # Gegenkiefer kommt aus dem Modell: den Scan auf die Modellzähne beißen lassen
            if k == "uk":
                self.auto["uk"] = self._biss_suchen(self._modell("ok", g), self._kronenflaeche("uk"), "uk", False)
            else:
                self.auto["ok"] = self._biss_suchen(self._kronenflaeche("ok"), self._modell("uk", g), "ok", False)
            self.biss_quelle = "Gegenkiefer aus Modell"
            self.meldungen.append(Meldung("hinweis", f"Nur der {NAME[k]} ist geladen – als Gegenkiefer dienen die "
                                                     "Zähne des Modellschädels."))
        melden(0.85)
        self._knochen_anpassen(g)
        for k in da:
            self.guete[k] = self._scan_guete(k)
        falsch = self._verwechslung(da, roh)
        if len(falsch) == 2 and not _zweiter:
            # beide Dateien passen besser auf den jeweils anderen Kiefer
            self.tauschen()
            self.scans_platzieren(melden, True)
            self.meldungen.append(Meldung("hinweis", "Ober- und Unterkiefer waren vertauscht und wurden automatisch "
                                                     "richtig zugeordnet."))
            return
        for k in falsch:
            a = "uk" if k == "ok" else "ok"
            self.meldungen.append(Meldung("warnung", f"Die Datei im Feld {NAME[k]} sieht eher nach einem {NAME[a]} "
                                                     "aus. Falls vertauscht: „Ober/Unter tauschen“."))
        melden(1.0)

    def _verwechslung(self, da, roh):
        """Vertauschte Dateien erkennen: passt der Scan besser auf den Gegenkiefer?"""
        falsch = []
        for k in da:
            a = "uk" if k == "ok" else "ok"
            if pl.art_aus_name(self.scan[k].name) == k:
                continue                        # Dateiname ist eindeutig
            P, N = self._p(k)
            zP, zN, _ = self.basis.vorlage(a)
            r = pl.grob_einpassen(P, N, zP, zN)
            if r.fehler < 0.93 * roh[k].fehler:
                falsch.append(k)
        return falsch

    def zahnbogen(self, k):
        """Scan ohne Sockel (Scan-Koordinaten). Ohne erkannten Zahnbogen: der ganze Scan."""
        n = self.scan[k]
        if k not in self._schnitt or self._schnitt[k][0] is not n:
            aus, schnitt = n, None
            if k in self._bogen:
                b, M = self._bogen[k]
                Rb = self.basis.Rb
                V, F, schnitt = bg.ohne_sockel((n.V @ M[:3, :3].T + M[:3, 3]) @ Rb.T, n.F, b, k == "ok")
                if len(F) >= 100:
                    aus = Netz(((V @ Rb - M[:3, 3]) @ M[:3, :3]).astype(np.float32), F.astype(np.int32), name=n.name)
                else:
                    schnitt = None
            self._schnitt[k] = (n, aus, schnitt)
        return self._schnitt[k][1]

    def anzeigenetz(self, k):
        """Wie zahnbogen(), dazu Zahnfleisch bis über den Knochenrand (nur fürs Bild, nicht fürs Rechnen).
        Liefert (Netz, Zahl der echten Scan-Eckpunkte)."""
        n = self.zahnbogen(k)
        schnitt = self._schnitt[k][2]
        if schnitt is None:
            return n, len(n.V)
        if self._bild.get(k, (None, None))[:2] != (n, self.anat):
            M, Rb = self._bogen[k][1], self.basis.Rb
            # Knochen in die Lage bringen, in der der Zahnbogen erkannt wurde
            T = M @ np.linalg.inv(self.matrix(k))
            P = []
            for t in self.anat.gruppe("schaedel" if k == "ok" else "mandibula"):
                m = n.bewegt(self.matrix(k))
                if self.anat._nah(t.V, m.V):
                    P.append(flaechenpunkte(t.V, t.F, 0.5)[0])
            P = np.vstack(P) if P else np.zeros((0, 3))
            P = (P @ T[:3, :3].T + T[:3, 3]) @ Rb.T
            V, F, echt = bg.mit_saum((n.V @ M[:3, :3].T + M[:3, 3]) @ Rb.T, n.F, schnitt, P, 9.0 if k == "ok" else 7.5)
            netz = Netz(((V @ Rb - M[:3, 3]) @ M[:3, :3]).astype(np.float32), F.astype(np.int32), name=n.name)
            self._bild[k] = (n, self.anat, netz, echt)
        return self._bild[k][2:]

    def _flaeche(self, k):
        m = self.zahnbogen(k).bewegt(self.matrix(k))
        return [(m.V, m.F)]

    def _modell(self, k, g):
        return [(V * np.float32(g), F) for V, F in self.basis.zahnreihe(k)]

    def _karten(self, ok, uk, zelle=0.25):
        Rb = self.basis.Rb
        PU = np.vstack([V[::7] for V, _ in uk]) @ Rb.T
        PO = np.vstack([V[::7] for V, _ in ok]) @ Rb.T
        lo = np.maximum(PU[:, :2].min(0), PO[:, :2].min(0)) - 8
        hi = np.minimum(PU[:, :2].max(0), PO[:, :2].max(0)) + 8
        gr = (lo, hi)
        return (Hoehenkarte.aus_flaechen(ok, Rb, False, gr, zelle),
                Hoehenkarte.aus_flaechen(uk, Rb, True, gr, zelle))

    def _schon_im_biss(self, g):
        """Liegen beide Scans in den Dateien bereits im Schlussbiss zueinander?"""
        D = np.linalg.inv(self.auto["ok"]) @ self.auto["uk"]
        w = np.degrees(np.arccos(np.clip((np.trace(D[:3, :3]) - 1) / 2, -1, 1)))
        c = self._p("uk")[0].mean(0)
        if w > 16 or np.linalg.norm(D[:3, :3] @ c + D[:3, 3] - c) > 10:
            return False
        uk = self.scan["uk"].bewegt(self.auto["ok"])
        ho, hu = self._karten(self._kronenflaeche("ok"), [(uk.V, self._kronendreiecke("uk"))], 0.4)
        beide = ho.gueltig() & hu.gueltig()
        if beide.sum() * 0.16 < 120:
            return False
        luft = np.sort((ho.H - hu.H)[beide])
        eng = luft[int(0.01 * len(luft))]
        if not -1.2 < eng < 2.0:
            return False
        # beide Seiten müssen nahe beieinander stehen, sonst liegen die Scans nur zufällig ähnlich
        x = np.nonzero(beide)[1]
        mitte = 0.5 * (x.min() + x.max())
        d = (ho.H - hu.H)[beide]
        return all(m.sum() > 200 and np.quantile(d[m], 0.03) < 2.5 for m in (x < mitte, x >= mitte))

    def _kronendreiecke(self, k, tief=8.0, rand=2.5):
        """Dreiecke der Zahnkronen samt schmalem Saum – ohne Sockel und Zahnfleisch hinter den Zähnen."""
        n = self.scan[k]
        b, M = self._bogen[k]
        V = (n.V @ M[:3, :3].T + M[:3, 3]) @ self.basis.Rb.T

        def innen(X):
            t, w = b.tiefe(X)
            return (w <= rand) & (t < tief)
        F = n.F[innen(V)[n.F].all(1)]
        # große Dreiecke (Sockelflächen, geschlossene Löcher) müssen auch in der Mitte zum Zahnbogen gehören
        D = V[F]
        gross = np.nonzero(np.ptp(D, axis=1).max(1) > 1.5)[0]
        for a, c in ((0, 1), (1, 2), (2, 0)):
            gross = gross[innen(0.5 * (D[gross, a] + D[gross, c]))]
        weg = np.ptp(D, axis=1).max(1) > 1.5
        weg[gross] = False
        F = F[~weg]
        return F if len(F) > 50 else n.F

    def _kronenflaeche(self, k):
        M = self.auto[k]
        return [(self.scan[k].V @ M[:3, :3].T + M[:3, 3], self._kronendreiecke(k))]

    def _biss_suchen(self, ok, uk, beweglich, weit=True, melden=None, vorgabe=1.0,
                     bleiben=0.0):
        """Setzt die Zahnreihen in die beste Verzahnung. Gibt die neue Lage des beweglichen Kiefers zurück."""
        such = biss.Bisssuche(ok, uk, self.basis.Rb)
        such.vorgabe, such.bleiben = vorgabe, bleiben
        e = such.suchen(weit, melden=melden)
        if e is None:
            return self.auto[beweglich]
        lage, self.biss_guete = e
        M = lage.matrix(such.mitte)
        if beweglich == "uk":
            o = np.linalg.inv(self.auto["ok"])
            self.biss_liste = [(o @ l.matrix(such.mitte) @ self.auto["uk"], q) for l, q in such.vorschlaege()]
            self.biss_nr = 0
            return M @ self.auto["uk"]
        return np.linalg.inv(M) @ self.auto["ok"]

    def _biss_pruefen(self):
        q = self.biss_guete
        if q is None:
            return
        if min(q.rechts, q.links) < 6:
            self.meldungen.append(Meldung("warnung", "Die Zahnreihen greifen nur schlecht ineinander. Unterkiefer "
                                                     "unter „Von Hand nachstellen“ grob richtig hinschieben und dann "
                                                     "„Biss einrasten“ drücken."))

    def biss_einrasten(self, melden=lambda x: None):
        """Von der jetzigen (von Hand eingestellten) Lage aus in die nächste gute Verzahnung setzen."""
        if self.scan["ok"] is None or self.scan["uk"] is None:
            return False
        for k in ("ok", "uk"):
            self.auto[k] = self.matrix(k)
            self.fein[k][:] = 0
        vor = self.auto["uk"].copy()
        self.auto["uk"] = self._biss_suchen(self._kronenflaeche("ok"), self._kronenflaeche("uk"), "uk", False, melden,
                                            vorgabe=0.6, bleiben=0.12)
        self.biss_quelle = "von Hand + eingerastet"
        self.meldungen = [m for m in self.meldungen if "Biss" not in m.text and "Zahnreihen" not in m.text]
        self._knochen_anpassen(self.anat.skala)
        self._biss_pruefen()
        return not np.allclose(vor, self.auto["uk"])

    def biss_vorschlag(self, nr=None):
        """Nächsten (oder den nr-ten) Bissvorschlag einsetzen. Gibt die Nummer zurück."""
        if len(self.biss_liste) < 2:
            return self.biss_nr
        self.biss_nr = (self.biss_nr + 1 if nr is None else nr) % len(self.biss_liste)
        for k in ("ok", "uk"):
            self.fein[k][:] = 0
        M, self.biss_guete = self.biss_liste[self.biss_nr]
        self.auto["uk"] = self.auto["ok"] @ M
        self.biss_quelle = f"berechnet (Vorschlag {self.biss_nr + 1})"
        self._knochen_anpassen(self.anat.skala)
        return self.biss_nr

    def _knochen_anpassen(self, g):
        versatz = {"ok": None, "uk": None}
        for k in ("ok", "uk"):
            if self.scan[k] is None:
                continue
            P, N = self._p(k)
            M = self.matrix(k)
            X, XN = P @ M[:3, :3].T + M[:3, 3], N @ M[:3, :3].T
            baum = cKDTree(np.hstack([X, XN * 5]))
            zP, zN, zZ = self.basis.vorlage(k)
            zen, ver = [], []
            for z in np.unique(zZ[zZ > 0]):
                p, n = zP[zZ == z] * g, zN[zZ == z]
                u = np.zeros(3)
                for _ in range(8):
                    d, i = baum.query(np.hstack([p + u, n * 5]))
                    gut = d <= np.median(d)
                    du = (X[i[gut]] - p[gut] - u).mean(0)
                    u += du
                    if np.linalg.norm(u) > 7:
                        u *= 7 / np.linalg.norm(u)
                    if np.linalg.norm(du) < 0.02:
                        break
                if np.median(d) < 4:
                    zen.append(p.mean(0))
                    ver.append(u)
            if zen:
                versatz[k] = (np.array(zen), np.array(ver))
        self.versatz = versatz
        self.anat = self.basis.angepasst(g, versatz["ok"], versatz["uk"])
        for k in ("ok", "uk"):
            if self.scan[k] is not None:
                m = self.zahnbogen(k).bewegt(self.matrix(k))
                self._knochen_dahinter(k, *flaechenpunkte(m.V, m.F, 0.7), 0.9)
                # noch einmal für den Saum; sein letztes Stück soll im Knochen verschwinden
                n, echt = self.anzeigenetz(k)
                m = n.bewegt(self.matrix(k))
                bis = echt + int(0.7 * (len(m.V) - echt))
                w = np.arange(len(m.V)) < bis
                if k == "ok" and self._schnitt[k][2] is not None:
                    # oben nur Lippen- und Wangenseite; am Gaumen und Flügelbein sind die Knochen dünn und lose
                    M, Rb = self._bogen[k][1], self.basis.Rb
                    a = self._schnitt[k][2].nach_aussen((n.V @ M[:3, :3].T + M[:3, 3]) @ Rb.T)
                    w &= ((n.N @ M[:3, :3].T @ Rb.T)[:, :2] * a).sum(1) > 0.3
                self._knochen_dahinter(k, m.V[w], m.N[w], 0.4, 6.0)

    def _knochen_dahinter(self, k, P, N, luft, weit=20.0):
        """Drückt den Modellknochen hinter die Zahnfleischfläche (P, N), damit er nirgends hindurchragt.
        weit: Knochen, der weiter davor steht (mm), gehört zu etwas anderem und bleibt."""
        P, N = ausduennen(P, N, 0.7)
        baum = cKDTree(P)
        for t in self.anat.gruppe("schaedel" if k == "ok" else "mandibula"):
            if not self.anat._nah(t.V, P):
                continue
            d, i = baum.query(t.V, k=5, distance_upper_bound=8.0)
            nah = np.nonzero(np.isfinite(d).all(1))[0]
            if not len(nah):
                continue
            d, i = d[nah], i[nah]
            w = 1 / (d + 0.3)
            w /= w.sum(1, keepdims=True)
            n = (N[i] * w[..., None]).sum(1)
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
            u = t.V[nah] - (P[i] * w[..., None]).sum(1)
            hoehe = (u * n).sum(1)                          # + = Knochen steht vor dem Scan
            # neben dem Scanrand (schräger Abstand) weich auslaufen lassen
            a = np.linalg.norm(u, axis=1)
            seitlich = np.sqrt(np.maximum(a ** 2 - hoehe ** 2, 0))
            x = np.clip(1.6 - seitlich / 1.5, 0, 1) * np.clip((weit - hoehe) / 2.0, 0, 1)
            V = t.V.copy()
            V[nah] -= (n * (np.maximum(hoehe + luft, 0) * x)[:, None]).astype(np.float32)
            t.V, t.N = V, eckpunkt_normalen(V, t.F)

    def zahnfleisch(self, k, V, F, N):
        """Schätzt je Scan-Eckpunkt den Zahnfleischanteil (0..1) aus der angepassten Vorlage."""
        zP, zN, zZ = self.basis.vorlage(k)
        zP = zP * self.anat.skala
        if self.versatz.get(k) is not None:
            zP = zP + verformung(zP, *self.versatz[k])
        d, i = cKDTree(np.hstack([zP, zN * 1.5])).query(np.hstack([V, N * 1.5]), k=4, workers=-1)
        g = (zZ[i] == 0).mean(1)
        vz = 1 if k == "ok" else -1
        rand = (zP @ self.basis.Rb[2] * vz)[zZ > 0].max()
        h = V @ self.basis.Rb[2] * vz
        g = np.where((d[:, 0] > 4.5) | (h > rand + 1.0), 1.0, g)
        a = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
        b = np.concatenate([F[:, 1], F[:, 2], F[:, 0]])
        n = np.maximum(np.bincount(a, minlength=len(V)), 1)
        for _ in range(14):
            g = 0.3 * g + 0.7 * np.bincount(a, g[b], minlength=len(V)) / n
        x = np.clip((g - 0.35) / 0.3, 0, 1)
        return x * x * (3 - 2 * x)

    def _scan_guete(self, k):
        """Mittlerer Abstand der Modell-Zahnkronen zum Scan (mm) – grobes Maß."""
        P, N = self._p(k)
        M = self.matrix(k)
        X = P @ M[:3, :3].T + M[:3, 3]
        zP, _, zZ = self.basis.vorlage(k)
        d, _ = cKDTree(X).query(zP[zZ > 0] * self.anat.skala)
        return float(np.median(d))

    # ------------------------------------------------------------------ Lagen
    def matrix(self, k):
        """Lage inkl. Feinjustierung. k: 'ok', 'uk' oder 'schiene'."""
        if k == "schiene":
            # Die Schiene hängt am Kiefer: verschiebt man den Scan, geht sie mit
            j = self.schiene_kiefer
            M = (self.matrix(j) if self.scan[j] is not None else np.eye(4)) @ self.schiene_rel
        else:
            M = self.auto[k]
        f = self.fein[k]
        if not np.any(f):
            return M
        if k == "schiene":
            c = self.schiene.V.mean(0)
        else:
            c = self.scan[k].V.mean(0)
        c = M[:3, :3] @ c + M[:3, 3]
        Rb = self.basis.Rb
        R = Rb.T @ drehmatrix(np.radians(f[3:])) @ Rb
        F = np.eye(4)
        F[:3, :3] = R
        F[:3, 3] = c - R @ c + Rb.T @ f[:3]
        return F @ M

    def zahnflaechen(self, k):
        """Zahnreihe in Schädelkoordinaten: der Scan oder ersatzweise die Modellzähne."""
        if self.scan[k] is not None:
            return self._flaeche(k)
        return self.anat.zahnreihe(k)

    # ------------------------------------------------------------------ Schiene
    def setze_schiene(self, netz, kiefer=None):
        if netz is not self.schiene:
            self.schliff = None
        self.schiene = netz
        self.fein["schiene"][:] = 0
        self.guete["schiene"] = None
        if kiefer:
            self.schiene_kiefer = kiefer

    @property
    def version(self):
        """Aktive geschliffene Version oder None (= Original)."""
        return self.schliff.aktiv if self.schliff is not None else None

    def schiene_form(self, v=...):
        """Schiene in der Form der Version v (ohne Angabe: der aktiven). Dateikoordinaten."""
        v = self.version if v is ... else v
        if v is None or self.schiene is None:
            return self.schiene
        alt = v.__dict__.get("_netz")
        if alt is None or alt[0] != v.rev:
            v._netz = (v.rev, self.schliff.k.netz(v.d, v.name))
        return v._netz[1]

    def schliff_vorbereiten(self, melden=lambda x: None):
        """Zerlegt die Schiene fein und misst ihre Dicke – Grundlage zum Schleifen (einige Sekunden)."""
        if self.schiene is None:
            return None
        if self.schliff is None:
            self.schliff = Schliff(Koerper(self.schiene, lambda x: melden(0.95 * x)))
        self.zahnseite_merken()
        melden(1.0)
        return self.schliff

    def zahnseite_merken(self):
        """Welche Seite der Schiene liegt auf den Zähnen? (hängt vom Sitz ab)"""
        k = self.schiene_kiefer
        M = self.matrix("schiene")
        if self.scan[k] is not None:
            n = self.scan[k].bewegt(self.matrix(k))
            fl = [(n.V, n.F)]
        else:
            fl = self.anat.zahnreihe(k)
        P, N = [], []
        for V, F in fl:
            p, n = flaechenpunkte(V, F, 0.7)
            p, n = ausduennen(p, n, 0.6)
            P.append(p)
            N.append(n)
        P, N = np.vstack(P), np.vstack(N)
        self.schliff.k.setze_zahnseite((P - M[:3, 3]) @ M[:3, :3], N @ M[:3, :3])

    def schienenrahmen(self):
        """Achsen des Bissrahmens in Dateikoordinaten der Schiene (Zeilen: rechts, vorn, zu den Gegenzähnen)."""
        A = self.basis.Rb @ self.matrix("schiene")[:3, :3]
        return A * np.array([[1], [1], [-1 if self.schiene_kiefer == "ok" else 1]])

    def ort_name(self, punkt, normale):
        """Beschreibt eine Stelle der Schiene, z. B. „Zahn 16 · Kaufläche“. Eingabe in Dateikoordinaten."""
        M, Rb = self.matrix("schiene"), self.basis.Rb
        p = Rb @ (M[:3, :3] @ np.asarray(punkt, float) + M[:3, 3])
        n = self.schienenrahmen() @ np.asarray(normale, float)
        zg = self.anat.gruppe("zahn_" + self.schiene_kiefer)
        mitten = np.array([t.V.mean(0) for t in zg]) @ Rb.T
        i = int(np.argmin(((mitten[:, :2] - p[:2]) ** 2).sum(1)))
        nr = int(zg[i].name[1:])
        if n[2] > 0.72:
            seite = "Schneidekante" if nr % 10 <= 3 else "Kaufläche"
        elif n[2] < -0.72:
            seite = "Unterseite"
        else:
            # nach außen (Lippe/Wange) oder innen (Gaumen/Zunge)
            weg = mitten[i, :2] - np.array([np.median(mitten[:, 0]), mitten[:, 1].min()])
            seite = "außen" if n[:2] @ weg > 0 else "innen"
        return f"Zahn {nr} · {seite}"

    def bogenrichtung(self, punkt):
        """Richtung des Zahnbogens an einer Stelle der Schiene (Dateikoordinaten) – für Querschnitte."""
        M, Rb = self.matrix("schiene"), self.basis.Rb
        p = (Rb @ (M[:3, :3] @ np.asarray(punkt, float) + M[:3, 3]))[:2]
        zg = sorted(self.anat.gruppe("zahn_" + self.schiene_kiefer),
                    key=lambda t: (1 if t.name[1] in "14" else -1) * (int(t.name[2]) - 0.5))
        Z = (np.array([t.V.mean(0) for t in zg]) @ Rb.T)[:, :2]
        i = int(np.argmin(((Z - p) ** 2).sum(1)))
        d = Z[min(i + 1, len(Z) - 1)] - Z[max(i - 1, 0)]
        d = np.array([*(d / np.linalg.norm(d)), 0.0])
        d = M[:3, :3].T @ (Rb.T @ d)
        return d / np.linalg.norm(d)

    def gegenabstand(self, V, N, v, karten, locker=True):
        """Abstand der Schiene (Punkte V, Normalen N in Dateikoordinaten) zu den Gegenzähnen im Biss (mm).

        nan, wo nichts gegenüberliegt. Beim Schleifen zeigt das, wo die Zähne aufliegen."""
        e = (v.locker.get("mit") if locker else None) or v.mit
        aus = np.full(len(V), np.nan)
        if e is None:
            return aus
        M, Rb = self.matrix("schiene"), self.basis.Rb
        P = V @ M[:3, :3].T + M[:3, 3]
        L = e.lage.matrix(self.k.zentrum)
        oben = self.schiene_kiefer == "ok"
        if oben:
            L = np.linalg.inv(L)
        B = (P @ L[:3, :3].T + L[:3, 3]) @ Rb.T
        nz = N @ (Rb @ L[:3, :3] @ M[:3, :3])[2]
        h, _, _, da = karten["ohne"][1 if oben else 0].abtasten(B[:, 0], B[:, 1])
        g = B[:, 2] - h if oben else h - B[:, 2]
        da = da & ((nz < -0.12) if oben else (nz > 0.12)) & (g > -2.0) & (g < 12.0)
        aus[da] = g[da]
        return aus

    def _kronen(self, k, tief=6.5):
        """Punkte der Zahnkronen (Kaufläche bis ~6,5 mm Richtung Zahnfleisch)."""
        Rb = self.basis.Rb
        fl = self.zahnflaechen(k)
        P, N = [], []
        for V, F in fl:
            p, n = flaechenpunkte(V, F, 0.7)
            p, n = ausduennen(p, n, 0.6)
            P.append(p)
            N.append(n)
        P, N = np.vstack(P), np.vstack(N)
        vz = 1 if k == "ok" else -1
        # Kaufläche folgt der Spee-Kurve: Höhe örtlich (entlang y und x) bestimmen
        B = P @ Rb.T
        h = B[:, 2] * vz
        zelle = np.stack([np.floor(B[:, 0] / 7), np.floor(B[:, 1] / 7)], 1).astype(int)
        zelle -= zelle.min(0)
        key = zelle[:, 0] * 1000 + zelle[:, 1]
        _, inv = np.unique(key, return_inverse=True)
        inv = inv.ravel()
        mn = np.full(inv.max() + 1, 1e9)
        np.minimum.at(mn, inv, h)
        grund = np.sort(mn)[: max(3, int(0.5 * len(mn)))].mean()
        m = (h < mn[inv] + tief) & (h < grund + 11)
        return P[m], N[m]

    def _abdeckung(self, M, kP, kN):
        """Wie gut liegt die Schiene (Lage M) innen an den Zahnkronen an?"""
        P, N = self._sp
        X, XN = P @ M[:3, :3].T + M[:3, 3], N @ M[:3, :3].T
        d, _ = cKDTree(np.hstack([X, XN * 1.5])).query(np.hstack([kP, -kN * 1.5]))
        nah = d < 1.2
        return float(nah.mean()), float(np.median(d[nah])) if nah.any() else 9.0

    def schiene_platzieren(self, melden=lambda x: None):
        if self.schiene is None:
            return
        k = self.schiene_kiefer
        self.meldungen = [m for m in self.meldungen if not m.text.startswith("Schiene")]
        self._sp = pl.netz_punkte(self.schiene, 0.6)
        kP, kN = self._kronen(k)
        melden(0.1)
        J = self.matrix(k) if self.scan[k] is not None else np.eye(4)
        if self.scan[k] is not None:
            anteil, abst = self._abdeckung(J, kP, kN)
            if anteil > 0.35 and abst < 0.75:
                # gleiches Koordinatensystem; höchstens eine winzige Restabweichung ausgleichen
                M = self._schiene_fein(J, kP, kN, nur_wenn_besser=True)
                self.schiene_rel = np.linalg.inv(J) @ M
                self.guete["schiene"] = self._abdeckung(M, kP, kN)
                self.meldungen.append(Meldung("ok", "Schiene liegt im selben Koordinatensystem wie der Scan."))
                melden(1.0)
                return
        P, N = pl.netz_punkte(self.schiene, 0.9)
        r = pl.grob_einpassen(P, N, kP, -kN, skala=False, melden=melden, von=0.1, bis=0.85,
                              a_ziel=0.65, a_scan=0.35)
        M = self._schiene_fein(r.matrix(), kP, kN)
        anteil, abst = self._abdeckung(M, kP, kN)
        self.schiene_rel = np.linalg.inv(J) @ M
        self.guete["schiene"] = (anteil, abst)
        if anteil < 0.3 or abst > 0.7:
            anderer = "uk" if k == "ok" else "ok"
            self.meldungen.append(Meldung("warnung", f"Schiene passt nicht gut auf den {NAME[k]}. Bitte prüfen, ob sie "
                                                     f"zum {NAME[anderer]} gehört, oder von Hand nachstellen."))
        else:
            self.meldungen.append(Meldung("ok", f"Schiene automatisch auf den {NAME[k]} gesetzt."))
        melden(1.0)

    def _schiene_fein(self, M, kP, kN, nur_wenn_besser=False):
        """Punkt-zu-Ebene-Anpassung der Schieneninnenseite an die Zahnkronen."""
        P, N = self._sp
        M0 = M.copy()
        i = np.random.default_rng(7).choice(len(kP), min(5000, len(kP)), replace=False)
        A, AN = kP[i], kN[i]
        for lam, grenze in ((5, 0.6), (3, 0.6), (2, 0.55), (1.5, 0.55)):
            baum = cKDTree(np.hstack([P, N * lam]))
            for _ in range(12):
                R, t = M[:3, :3], M[:3, 3]
                Y = (A - t) @ R
                d, j = baum.query(np.hstack([Y, -AN @ R * lam]))
                gut = d <= np.quantile(d, grenze)
                X = P[j[gut]] @ R.T + t
                n = AN[gut]
                r = ((A[gut] - X) * n).sum(1)
                r = r - np.clip(np.median(r), -0.15, 0.15)       # Spalt der Schiene zulassen
                c = X.mean(0)
                J = np.hstack([n, np.cross(X - c, n)])
                x = np.linalg.solve(J.T @ J + 1e-6 * np.eye(6) * len(J), J.T @ r)
                L = Lage.aus(x).matrix(c)
                M = L @ M
                if np.abs(x).max() < 1e-4:
                    break
        if nur_wenn_besser:
            a0, d0 = self._abdeckung(M0, kP, kN)
            a1, d1 = self._abdeckung(M, kP, kN)
            weg = np.linalg.norm((M @ np.linalg.inv(M0))[:3, :3] @ kP.mean(0)
                                 + (M @ np.linalg.inv(M0))[:3, 3] - kP.mean(0))
            if weg > 0.6 or a1 < a0 + 0.02:
                return M0
        return M

    # ------------------------------------------------------------------ Simulation
    def modell(self):
        """Mechanisches Modell mit den aktuellen Zahnreihen (ohne Kontaktkarten)."""
        k = self.anat.kiefer()
        if self.scan["uk"] is not None:
            k.inzisal = self._inzisal()
            k._opt()
        return k

    def _inzisal(self):
        Rb = self.basis.Rb
        P, _ = self._kronen("uk", 5)
        B = P @ Rb.T
        mx = np.median(B[:, 0])
        m = np.abs(B[:, 0] - mx) < 5
        y = np.quantile(B[m, 1], 0.98)
        v = m & (B[:, 1] > y - 7)
        i = np.nonzero(v)[0][np.argmax(B[v, 2])]
        return P[i]

    def karten(self, form=...):
        """Höhenkarten: Zahnreihen allein und mit Schiene. {'ohne': (OK, UK), 'mit': (OK, UK)}

        form: Netz der Schiene (Dateikoordinaten); ohne Angabe die aktive Version."""
        form = self.schiene_form() if form is ... else form
        ok, uk = self.zahnflaechen("ok"), self.zahnflaechen("uk")
        Rb = self.basis.Rb
        P = np.vstack([V[::5] for V, _ in ok + uk]) @ Rb.T
        alles = [ok, uk]
        if form is not None:
            s = form.bewegt(self.matrix("schiene"))
            sf = [(s.V, s.F)]
            P = np.vstack([P, s.V[::5] @ Rb.T])
        # Kartenbereich auf die Zahnbögen begrenzen (Modellsockel sind oft viel größer)
        Z = np.vstack([V for t in self.anat.gruppe("zahn_ok", "zahn_uk") for V in [t.V]]) @ Rb.T
        gr = (np.maximum(P[:, :2].min(0), Z[:, :2].min(0) - 12), np.minimum(P[:, :2].max(0), Z[:, :2].max(0) + 12))
        kart = {"ohne": (Hoehenkarte.aus_flaechen(ok, Rb, False, gr), Hoehenkarte.aus_flaechen(uk, Rb, True, gr))}
        if form is not None:
            o, u = kart["ohne"]
            if self.schiene_kiefer == "ok":
                kart["mit"] = (Hoehenkarte.aus_flaechen(alles[0] + sf, Rb, False, gr), u)
            else:
                kart["mit"] = (o, Hoehenkarte.aus_flaechen(alles[1] + sf, Rb, True, gr))
        return kart

    def simulieren(self, beisskraft=250.0, gleiche_kraft=True, material="hart", entspannung=0.0,
                   mit_knirschen=True, melden=lambda x: None, karten=None, locker_kraft=40.0,
                   nacken_kraft=100.0):
        """Rechnet Schlussbiss und Knirschbewegungen ohne und (falls geladen) mit Schiene."""
        kart = karten or self.karten()
        melden(0.15)
        k = self.modell()
        self.k = k
        v = Vergleich(beisskraft=beisskraft)
        k.setze_kontakt(*kart["ohne"])
        v.ohne = k.pressen(beisskraft)
        v.erreicht = v.ohne.bisskraft > 0.97 * beisskraft
        melden(0.3)
        k.kontakt_ohne = (k.karte, k.P, k.A, k.K)
        if mit_knirschen:
            self._knirschen(k, v, "ohne")
        v.locker_kraft = locker_kraft
        zaehne = [t.V.mean(0) for t in self.anat.gruppe("zahn_uk") if int(t.name[-1]) >= 4]
        v.locker["ref"] = k.gleichmaessig(kart["ohne"][1], zaehne, locker_kraft)
        offen = self._offen(k)
        v.locker["ohne"] = k.locker(locker_kraft, offen)
        v.nacken_kraft = nacken_kraft
        v.nacken["ohne"] = k.locker(nacken_kraft, offen)
        melden(0.6)
        if "mit" in kart:
            hart = HAERTE[material]
            k.setze_kontakt(*kart["mit"], haerte=hart)
            k.kontakt_mit = (k.karte, k.P, k.A, k.K)
            offen = self._offen(k)
            akt = v.ohne.aktivierung * (1 - entspannung)
            lage, it, rest = k.loesen(np.where(k.schliesser, 0.15, 0.0), offen, max_it=200)
            if gleiche_kraft:
                v.mit = k.pressen(beisskraft * (1 - entspannung), lage, akt0=v.ohne.aktivierung)
            else:
                lage, it, rest = k.loesen(akt, lage)
                v.mit = k.auswerten(lage, akt, it, rest)
            if mit_knirschen:
                self._knirschen(k, v, "mit")
            v.locker["mit"] = k.locker(locker_kraft, offen)
            v.nacken["mit"] = k.locker(nacken_kraft, offen)
            self._vergleichen(k, v)
        melden(1.0)
        return v

    def _offen(self, k):
        """Kleinste Öffnung, bei der Schiene und Gegenzähne sich nicht berühren."""
        for mm in np.arange(0.0, 30.0, 0.5):
            q = k.oeffnung(mm)
            X = q.anwenden(k.P, k.zentrum) @ k.Rb.T
            h, _, _, da = k.karte.abtasten(X[:, 0], X[:, 1])
            if not da.any() or (h - X[:, 2])[da].min() > 0.05:
                return q
        return k.oeffnung(30.0)

    def _knirschen(self, k, v, zustand):
        """Kiefer unter leichtem Druck seitlich bzw. nach vorn schieben (geführte Bewegung)."""
        e = getattr(v, zustand)
        akt = e.aktivierung * min(1.0, 120.0 / max(e.bisskraft, 1.0))
        X = np.array([1.0, 0, 0])
        Y = np.array([0, 1.0, 0])
        for modus, richtung, weite in (("rechts", X, 4.0), ("links", -X, 4.0), ("vor", Y, 4.0)):
            lagen, wege = [], np.linspace(0, weite, 11)
            lage = k.loesen(akt, e.lage)[0]
            basis = richtung @ (lage.anwenden(k.inzisal, k.zentrum) - k.inzisal)
            for w in wege:
                ziel = [(richtung, float(basis + w), 60.0)]
                lage, _, _ = k.loesen(akt, lage, ziel=ziel, max_it=40)
                lagen.append(lage.vektor())
            v.knirschen[(modus, zustand)] = (wege, np.array(lagen))

    def kontaktbereich(self, e):
        """Wo treffen die Zähne auf? (Anteil rechts, Bereich mit der meisten Kraft)"""
        if len(e.kontaktkraft) == 0:
            return 0.5, ""
        zu = self.anat.gruppe("zahn_uk")
        mitten = np.array([t.V.mean(0) for t in zu]) @ self.basis.Rb.T
        nr = np.array([int(t.name[1:]) for t in zu])
        B = e.kontakte @ self.basis.Rb.T
        i = np.argmin(((B[:, None, :2] - mitten[None, :, :2]) ** 2).sum(2), axis=1)
        z, kr = nr[i], e.kontaktkraft / e.kontaktkraft.sum()
        rechts = float(kr[z // 10 == 4].sum())
        gr = {}
        for zahn, w in zip(z, kr):
            art = "Schneide- und Eckzähnen" if zahn % 10 <= 3 else \
                "vorderen Backenzähnen" if zahn % 10 <= 5 else "hinteren Backenzähnen"
            gr[art] = gr.get(art, 0.0) + w
        return rechts, max(gr, key=gr.get)

    def _vergleichen(self, k, v):
        a, b = v.ohne.lage, v.mit.lage
        Rb = k.Rb
        d = Rb @ (b.anwenden(k.inzisal, k.zentrum) - a.anwenden(k.inzisal, k.zentrum))
        v.schneide = d
        v.hebung_front = float(-d[2])
        if len(v.mit.kontaktkraft):
            v.rechts = self.kontaktbereich(v.mit)[0]
        mol = []
        Z = {t.name: t for t in self.anat.gruppe("zahn_uk")}
        for z in ("z46", "z36"):
            m = Z[z].V.mean(0)
            mol.append(float(-(Rb @ (b.anwenden(m, k.zentrum) - a.anwenden(m, k.zentrum)))[2]))
        v.hebung_molar = tuple(mol)
        v.winkel = np.degrees(drehvektor(drehmatrix(b.w) @ drehmatrix(a.w).T))


NAME = {"ok": "Oberkiefer", "uk": "Unterkiefer"}
