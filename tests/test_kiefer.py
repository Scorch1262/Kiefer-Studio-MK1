"""Tests ohne Oberfläche: python -m unittest discover -s tests -v"""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)
from kieferstudio import bogen, netz, platzierung as pl            # noqa: E402
from kieferstudio.anatomie import Anatomie                          # noqa: E402
from kieferstudio.fall import Fall                                   # noqa: E402
from kieferstudio.mechanik import Lage, drehmatrix, drehvektor       # noqa: E402

BSP = os.path.join(WURZEL, "beispiele")


def lade(name):
    return netz.lade_stl(os.path.join(BSP, name + ".stl"))[0]


def zufall(rng):
    return pl.mat(drehmatrix(rng.normal(size=3) * 2), rng.normal(size=3) * 60)


class StlTest(unittest.TestCase):
    def setUp(self):
        self.n = lade("Beispiel_Unterkiefer")

    def test_ascii_und_einheit(self):
        V, F = self.n.V / 25.4, self.n.F[:3000]
        with tempfile.TemporaryDirectory() as o:
            p = os.path.join(o, "a.stl")
            with open(p, "w") as f:
                f.write("solid test\n")
                for t in V[F]:
                    f.write("facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {a} {b} {c}\n" for a, b, c in t)
                            + "endloop\nendfacet\n")
                f.write("endsolid\n")
            m, einheit = netz.lade_stl(p)
        self.assertEqual(len(m.F), 3000)
        g = np.ptp(self.n.V[F].reshape(-1, 3), axis=0).max()
        if g > 41:
            self.assertEqual(einheit, "Zoll")
            self.assertAlmostEqual(np.ptp(m.V, axis=0).max(), g, places=2)

    def test_binaer_hin_und_zurueck(self):
        with tempfile.TemporaryDirectory() as o:
            p = os.path.join(o, "b.stl")
            netz.schreibe_stl(p, self.n.V, self.n.F)
            m, e = netz.lade_stl(p)
        self.assertEqual((len(m.F), e), (len(self.n.F), "mm"))

    def test_keine_stl(self):
        with tempfile.TemporaryDirectory() as o:
            p = os.path.join(o, "c.stl")
            with open(p, "wb") as f:
                f.write(b"Das ist keine STL-Datei. " * 40)
            with self.assertRaises(netz.NetzFehler):
                netz.lade_stl(p)

    def test_dateinamen(self):
        for n, a in (("Oberkiefer.stl", "ok"), ("scan_lower.stl", "uk"), ("Pat_UK.stl", "uk"), ("maxilla-1.stl", "ok"),
                     ("Knirschschiene_OK.stl", "schiene"), ("UpperJawScan.stl", "ok"), ("abc.stl", None)):
            self.assertEqual(pl.art_aus_name(n), a, n)


class KitTest(unittest.TestCase):
    def test_gleiche_versionen(self):
        """Offline-Kit und requirements.txt müssen dieselben Paketversionen nennen."""
        sys.path.insert(0, os.path.join(WURZEL, "offline_build_kit", "skripte"))
        import pakete
        with open(os.path.join(WURZEL, "requirements.txt"), encoding="utf-8") as f:
            zeilen = [z.strip() for z in f if z.strip()]
        for v in pakete.PY_VERSIONEN:
            for z in zeilen:
                paket, _, regel = z.partition(";")
                neu = int(v.split(".")[1]) >= 12
                if not regel or (">=" in regel) == neu:
                    self.assertIn(paket.strip(), pakete.liste(v), v)


    def test_abhaengigkeiten_fuer_windows(self):
        """Die Prüfung muss für Windows gelten, auch wenn Schritt 1 auf einem Mac mit altem Python läuft."""
        import zipfile
        from unittest import mock
        sys.path.insert(0, os.path.join(WURZEL, "offline_build_kit", "skripte"))
        import herunterladen
        import pakete
        braucht = {"pyinstaller": ["altgraph", "importlib-metadata>=4.6; python_version < '3.10'",
                                   "macholib>=1.8; sys_platform == 'darwin'", "packaging>=22.0",
                                   "pefile>=2022.5.30; sys_platform == 'win32'", "pytest; extra == 'test'"]}
        markers = sys.modules[herunterladen.markierungsmodul()]
        echt = markers.default_environment()
        mac = dict(echt, sys_platform="darwin", platform_system="Darwin", os_name="posix", python_version="3.9",
                   python_full_version="3.9.18", platform_machine="arm64")
        with tempfile.TemporaryDirectory() as o, mock.patch.object(markers, "default_environment", lambda: dict(mac)):
            for paket in pakete.liste("3.11"):
                name, nr = paket.split("==")
                marke = "py3-none-any" if paket in pakete.GEMEINSAM else "cp311-cp311-win_amd64"
                n = name.replace("-", "_")
                with zipfile.ZipFile(os.path.join(o, f"{n}-{nr}-{marke}.whl"), "w") as z:
                    z.writestr(f"{n}-{nr}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {nr}\n"
                               + "".join(f"Requires-Dist: {b}\n" for b in braucht.get(name, [])))
            self.assertEqual(herunterladen.fehlende(o, "3.11"), [])
            self.assertIn("numpy==2.5.3 fehlt", herunterladen.fehlende(o, "3.12"))
            os.remove(os.path.join(o, "pefile-2024.8.26-py3-none-any.whl"))
            p = herunterladen.fehlende(o, "3.11")
            self.assertEqual(len(p), 2, p)
            self.assertTrue(any("braucht pefile" in x for x in p), p)


class MechanikTest(unittest.TestCase):
    def test_drehung(self):
        w = np.array([0.3, -0.7, 0.2])
        np.testing.assert_allclose(drehvektor(drehmatrix(w)), w, atol=1e-10)

    def test_gradient(self):
        """Analytische Kräfte müssen zur Energie passen (Kontakt, Gelenk, Muskeln)."""
        f = Fall(Anatomie.laden())
        k = f.modell()
        k.setze_kontakt(*f.karten()["ohne"])
        fm = k.kraefte(np.where(k.schliesser, 0.4, 0.0), k.laengen(Lage()))
        # drehvektoriell gestört, Kontakt ist aktiv
        R0, t0 = drehmatrix([0.004, 0.001, -0.002]), np.array([0.05, -0.1, 0.2])
        ziel = [(np.array([1.0, 0, 0]), 1.0, 60.0)]
        E, g, _ = k._energie(R0, t0, fm, ziel, False, None, 1.0)
        for i in range(6):
            h = 1e-6
            s = []
            for vz in (1, -1):
                q = np.zeros(6)
                q[i] = vz * h
                s.append(k._energie(drehmatrix(q[3:]) @ R0, t0 + q[:3], fm, ziel, False, None, 1.0)[0])
            num = (s[0] - s[1]) / (2 * h)
            self.assertAlmostEqual(num, g[i], delta=0.02 * (1 + abs(g).max()))


class FallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.an = Anatomie.laden()
        cls.o, cls.u, cls.s = (lade("Beispiel_" + x) for x in
                               ("Oberkiefer", "Unterkiefer", "Knirschschiene_Oberkiefer"))

    def fall(self, saat):
        rng = np.random.default_rng(saat)
        f = Fall(self.an)
        f.setze_scan("ok", self.o.bewegt(zufall(rng)))
        f.setze_scan("uk", self.u.bewegt(zufall(rng)))
        f.scans_platzieren()
        f.setze_schiene(self.s.bewegt(zufall(rng)), "ok")
        f.schiene_platzieren()
        return f

    def test_beliebige_lage(self):
        """Verdrehte Dateien landen immer an derselben Stelle im Schädel."""
        a, b = self.fall(1), self.fall(2)
        for k in ("ok", "uk", "schiene"):
            na = (a.scan[k] if k != "schiene" else a.schiene).bewegt(a.matrix(k))
            nb = (b.scan[k] if k != "schiene" else b.schiene).bewegt(b.matrix(k))
            self.assertLess(np.linalg.norm(na.V - nb.V, axis=1).mean(), 1.0, k)
        self.assertGreater(a.guete["schiene"][0], 0.4)
        self.assertLess(a.guete["schiene"][1], 0.45)

    def test_simulation(self):
        f = self.fall(3)
        v = f.simulieren(200.0)
        self.assertAlmostEqual(v.ohne.bisskraft, 200, delta=4)
        self.assertAlmostEqual(v.mit.bisskraft, 200, delta=4)
        self.assertGreater(v.hebung_front, 2.5)
        self.assertGreater(v.hebung_front, np.mean(v.hebung_molar))       # Scharnier: vorn mehr als hinten
        # Masseter ist mit Schiene länger als im Schlussbiss
        self.assertTrue((v.mit.muskellaenge[:2] > v.ohne.muskellaenge[:2]).all())
        weich = f.simulieren(200.0, material="weich", mit_knirschen=False)
        self.assertLess(weich.hebung_front, v.hebung_front)
        halb = f.simulieren(200.0, entspannung=0.5, mit_knirschen=False)
        self.assertAlmostEqual(halb.mit.bisskraft, 100, delta=3)
        gleich = f.simulieren(200.0, gleiche_kraft=False, mit_knirschen=False)
        np.testing.assert_allclose(gleich.mit.aktivierung, gleich.ohne.aktivierung)

    def test_ueberlastung(self):
        """Gleichmäßiger Biss: nichts auffällig. Hoher Zahn links: Gelenk rechts und Masseter links."""
        v = self.fall(5).simulieren(250.0, mit_knirschen=False)
        m, g = v.ueberlastung("ohne")
        self.assertLess(max(g.max(), m[:12].max()), 0.20)
        f = self.fall(6)
        # beide Dateien im selben Koordinatensystem: gemeinsamer Biss wird übernommen
        f.setze_scan("ok", lade("Beispiel_Oberkiefer_zu_hoher_Zahn"))
        f.setze_scan("uk", self.u)
        f.scans_platzieren()
        self.assertEqual(f.biss_quelle, "Scan-Dateien")
        f.schiene_platzieren()
        v = f.simulieren(250.0, mit_knirschen=False)
        for e in v.locker.values():
            self.assertAlmostEqual(e.bisskraft, 40.0, delta=1.0)
        m, g = v.ueberlastung("ohne")
        self.assertGreater(g[0], 0.25)
        self.assertGreater(m[1], 0.2)
        self.assertGreater(m[1], m[0] + 0.2)
        rechts, ort = f.kontaktbereich(v.locker["ohne"])
        self.assertLess(rechts, 0.3)
        self.assertEqual(ort, "hinteren Backenzähnen")
        m, g = v.ueberlastung("mit")
        self.assertLess(max(g.max(), m[:12].max()), 0.20)

    def test_nachstellen_nimmt_schiene_mit(self):
        f = self.fall(4)
        a = f.schiene.bewegt(f.matrix("schiene")).V.mean(0)
        f.fein["ok"][:] = [0, 2.0, 0, 0, 0, 0]
        b = f.schiene.bewegt(f.matrix("schiene")).V.mean(0)
        self.assertAlmostEqual(np.linalg.norm(b - a), 2.0, places=2)


class GipsTest(unittest.TestCase):
    """Zwei einzeln gescannte Gipsmodelle mit Sockel, jedes in eigener Lage. Der wahre Biss ist bekannt."""

    @classmethod
    def setUpClass(cls):
        cls.f = f = Fall(Anatomie.laden())
        with open(os.path.join(WURZEL, "tests", "gips_lage.json")) as d:
            cls.L = {k: np.array(M) for k, M in json.load(d).items()}
        f.setze_scan("ok", lade("Beispiel_Gips_Oberkiefer"))
        f.setze_scan("uk", lade("Beispiel_Gips_Unterkiefer"))
        f.scans_platzieren()

    def abweichung(self):
        """Mittlerer Abstand der Unterkieferzähne von ihrer wahren Lage zum Oberkiefer (mm)."""
        O = self.f.matrix("ok") @ self.L["ok"]
        U = self.f.matrix("uk") @ self.L["uk"]
        P = self.f.zahnbogen("uk").bewegt(np.linalg.inv(self.L["uk"])).V
        return float(np.linalg.norm(P @ (U - O)[:3, :3].T + (U - O)[:3, 3], axis=1).mean())

    def test_1_biss(self):
        self.assertEqual(self.f.biss_quelle, "berechnet")
        self.assertLess(self.abweichung(), 0.5)
        self.assertLess(abs(self.f.biss_guete.mitte), 1.0)

    def test_2_schaedelgroesse_ohne_sockel(self):
        """Der Sockel darf Größe und Neigung nicht verfälschen."""
        self.assertAlmostEqual(self.f.anat.skala, 0.947, delta=0.03)      # wahre Größe des Testmodells
        R = (self.f.matrix("ok") @ self.L["ok"])[:3, :3]
        self.assertLess(np.degrees(np.arccos((np.trace(R) - 1) / 2)), 3.0)

    def test_3_sockel_weg(self):
        for k, hoch in (("ok", 20), ("uk", 16)):
            ganz, rest = self.f.scan[k], self.f.zahnbogen(k)
            self.assertGreater(np.ptp(ganz.bewegt(self.f.matrix(k)).V @ self.f.basis.Rb[2]), 33)
            self.assertLess(np.ptp(rest.bewegt(self.f.matrix(k)).V @ self.f.basis.Rb[2]), hoch)
            # alle Kronen sind noch da: jeder Kronenpunkt des Scans liegt auch auf dem Rest
            b, M = self.f._bogen[k]
            P, _ = netz.flaechenpunkte(ganz.V, ganz.F, 1.0)
            B = (P @ M[:3, :3].T + M[:3, 3]) @ self.f.basis.Rb.T
            Q, _ = netz.flaechenpunkte(rest.V, rest.F, 0.6)
            d, _ = pl.cKDTree(Q).query(P[b.ist_krone(B)])
            self.assertLess(np.quantile(d, 0.995), 1.0)

    def test_4_vorschlaege_und_einrasten(self):
        f, M = self.f, self.f.auto["uk"].copy()
        self.assertGreater(len(f.biss_liste), 1)
        f.biss_vorschlag()
        self.assertGreater(np.abs(f.auto["uk"] - M).max(), 0.01)
        f.biss_vorschlag(0)
        np.testing.assert_allclose(f.auto["uk"], M, atol=1e-6)
        f.fein["uk"][:] = [0.3, 0.4, -0.5, 0, 0, 0]
        f.biss_einrasten()
        self.assertFalse(np.any(f.fein["uk"]))
        self.assertLess(self.abweichung(), 0.5)

    def test_6_kein_doppeltes_zahnfleisch(self):
        """Mit Scan wird kein Modell-Zahnfleisch gezeichnet, und der Knochen ragt nicht durch das gescannte."""
        from kieferstudio.fenster import objekte_bauen
        f = self.f
        objekte = objekte_bauen(f)
        self.assertEqual([o.name for o in objekte if o.gruppe == "zahnfleisch"], [])
        for k, gruppe in (("ok", "schaedel"), ("uk", "mandibula")):
            m = f.zahnbogen(k).bewegt(f.matrix(k))
            P, N = netz.flaechenpunkte(m.V, m.F, 0.6)
            baum = pl.cKDTree(P)
            zahl = 0
            for t in f.anat.gruppe(gruppe):
                d, i = baum.query(t.V)
                h = ((t.V - P[i]) * N[i]).sum(1)
                # echt davor (nicht nur schräg neben dem Rand) und nahe
                zahl += ((h > 0.3) & (h > 0.9 * d) & (d < 3)).sum()
            self.assertLess(zahl, 30, gruppe)               # einzelne Punkte am Scanrand sind unsichtbar

    def test_7_saum(self):
        """Das Anzeigenetz schließt an den Scan an, bleibt nahe am Kiefer und zählt nicht beim Rechnen."""
        for k in ("ok", "uk"):
            n, (m, echt) = self.f.zahnbogen(k), self.f.anzeigenetz(k)
            self.assertGreater(len(m.V), echt)
            np.testing.assert_allclose(m.V[:len(n.V)], n.V, atol=1e-3)
            d, _ = pl.cKDTree(n.V).query(m.V[echt:])
            self.assertLess(d.max(), 16.0)
            self.assertLess(np.quantile(d, 0.5), 7.0)

    def test_5_schnitt_ohne_luecken(self):
        """Zuschneiden trennt genau an der Fläche und behält die Dreiecksrichtung."""
        V = np.array([[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0.0]])
        W, F = bogen.zuschneiden(V, np.array([[0, 1, 2], [0, 2, 3]]), lambda X: X[:, 0] + X[:, 1] - 3)
        n = np.cross(W[F[:, 1]] - W[F[:, 0]], W[F[:, 2]] - W[F[:, 0]])
        self.assertAlmostEqual(np.linalg.norm(n, axis=1).sum() / 2, 3.5, places=6)
        self.assertTrue((n[:, 2] >= 0).all())

    def test_8_loecher(self):
        """Kleine Scanlöcher werden geschlossen, der Außenrand bleibt offen."""
        x, y = np.meshgrid(np.arange(12.0), np.arange(12.0), indexing="ij")
        V = np.c_[x.ravel(), y.ravel(), np.zeros(144)]
        i = np.arange(144).reshape(12, 12)
        a, b, c, d = i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]
        F = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
        F = F[~(F == i[5, 5]).any(1)]                       # Loch um einen Punkt
        W, G = bogen.loecher_schliessen(V, F, 14.0)
        n = np.cross(W[G[:, 1]] - W[G[:, 0]], W[G[:, 2]] - W[G[:, 0]])
        self.assertAlmostEqual(n[:, 2].sum() / 2, 121.0, places=6)
        self.assertTrue((n[:, 2] > 0).all())


if __name__ == "__main__":
    unittest.main()
