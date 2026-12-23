"""Tests ohne Oberfläche: python -m unittest discover -s tests -v"""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)
from kieferstudio import bogen, export, nacken, netz, platzierung as pl, rumpf, schleifen, video  # noqa: E402
from kieferstudio.anatomie import Anatomie                          # noqa: E402
from kieferstudio.bewegung import Bewegung                           # noqa: E402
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


class SchleifTest(unittest.TestCase):
    """Schiene virtuell abschleifen."""

    @classmethod
    def setUpClass(cls):
        f = Fall(Anatomie.laden())
        f.setze_scan("ok", lade("Beispiel_Oberkiefer"))
        f.setze_scan("uk", lade("Beispiel_Unterkiefer"))
        f.scans_platzieren()
        f.setze_schiene(lade("Beispiel_Knirschschiene_Oberkiefer"), "ok")
        f.schiene_platzieren()
        cls.f = f
        cls.S = f.schliff_vorbereiten()

    def setUp(self):
        S, k = self.S, self.S.k
        S.versionen.clear()
        S.messpunkte.clear()
        S.neu()
        self.E, self.N = k.V.astype(float), k.N.astype(float)
        # Stelle auf der Kaufläche über einem Backenzahn
        A = self.f.schienenrahmen()
        B = k.V @ A.T
        flach = np.nonzero(~k.innen & (k.N @ A[2] > 0.95))[0]
        self.i = flach[np.argmin(np.abs(B[flach, 1] - B[:, 1].min() - 12) + 0.2 * np.abs(B[flach, 0] - B[:, 0].max() + 5))]
        self.A = A

    def strich(self, werkzeug, weg=((0, 0),), radius=2.5, tiefe=0.4, dicke=0.5, schutz=True):
        S, k = self.S, self.S.k
        S.beginne(werkzeug, radius, tiefe, dicke, schutz, self.A[2] if werkzeug == "plan" else None)
        for x, y in weg:
            j = k.baum.query(k.V[self.i] + self.A[0] * x + self.A[1] * y)[1]
            i = S.bewege(self.E[j], self.N[j], self.E, self.N)
            if len(i):
                k.normalen_an(self.E, self.N, i)
        return S.beende()

    def test_verfeinern_ohne_luecken(self):
        n, k = self.f.schiene, self.S.k
        self.assertLessEqual(np.linalg.norm(k.V[k.F] - np.roll(k.V[k.F], 1, axis=1), axis=2).max(), schleifen.KANTE + 1e-3)
        self.assertEqual(len(bogen.randkanten(k.F, k.n)), len(bogen.randkanten(n.F, len(n.V))))

        def volumen(V, F):
            return np.einsum("ij,ij->i", V[F[:, 0]].astype(float), np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6
        self.assertAlmostEqual(volumen(k.V, k.F), volumen(n.V, n.F), delta=0.5)

    def test_abtrag_wie_eingestellt(self):
        """Ein Strich trägt höchstens den eingestellten Wert ab, auch wenn er dieselbe Stelle mehrmals trifft."""
        weg = [(0, y) for y in np.linspace(0, 5, 12)]
        self.strich("schleifen", weg + weg[::-1])
        v = self.S.aktiv
        self.assertAlmostEqual(float(v.abtrag[self.i]), 0.4, delta=0.01)
        self.assertLess(v.abtrag.max(), 0.41)
        self.strich("schleifen", weg)
        self.assertAlmostEqual(float(v.abtrag[self.i]), 0.8, delta=0.03)

    def test_messen_stimmt(self):
        """Gemessener Abtrag = kürzester Abstand der Originalpunkte zur neuen Fläche (unabhängig abgetastet)."""
        self.strich("schleifen", [(0, y) for y in np.linspace(0, 6, 12)], tiefe=0.7)
        self.strich("plan", [(-2, y) for y in np.linspace(0, 6, 12)], radius=3)
        S, k = self.S, self.S.k
        i = np.nonzero(S.aktiv.abtrag > 0.02)[0][::3]
        nah = (np.abs(self.E - k.V[self.i]) < 16).all(1)
        P, _ = netz.flaechenpunkte(self.E, k.F[nah[k.F].any(1)], 0.05)
        d = schleifen.cKDTree(P).query(k.V[i])[0]
        self.assertLess(np.abs(d - S.aktiv.abtrag[i]).max(), 0.05)
        self.assertLess(np.quantile(np.abs(d - S.aktiv.abtrag[i]), 0.95), 0.01)

    def test_plan_ist_eben(self):
        self.strich("plan", [(0, y) for y in np.linspace(0, 6, 16)], radius=3, tiefe=0.5, dicke=0.0)
        k, v = self.S.k, self.S.aktiv
        x = self.E - k.V[self.i]
        m = (np.abs(x @ self.A[0]) < 1.5) & (x @ self.A[1] > 0) & (x @ self.A[1] < 6) & ~k.innen & (np.abs(x @ self.A[2]) < 2)
        self.assertGreater(m.sum(), 50)
        self.assertLess(np.ptp(self.E[m] @ self.A[2]), 0.02)
        self.assertGreater(v.abtrag.max(), 0.45)

    def test_mindestdicke_und_zahnseite(self):
        S, k = self.S, self.S.k
        for _ in range(8):
            self.strich("schleifen", tiefe=1.0, radius=4, dicke=0.8)
        m = S.aktiv.abtrag > 0.05
        vorher = k.dicke[m]
        self.assertGreater(S.restdicke()[m][vorher > 0.85].min(), 0.75)
        self.assertEqual(S.aktiv.abtrag[k.innen].max(), 0)
        self.assertGreater(S.aktiv.abtrag.max(), 1.0)

    def test_nie_ueber_das_original(self):
        """Glätten und Zurückholen tragen nichts auf, was vorher nicht da war."""
        k, v = self.S.k, self.S.aktiv
        weg = [(0, y) for y in np.linspace(0, 6, 10)]
        self.strich("schleifen", weg, tiefe=0.8)
        for _ in range(3):
            self.strich("glaetten", weg, radius=4)
        self.assertLess((v.d * k.N).sum(1).max(), 1e-4)
        self.strich("zurueck", weg, radius=6, tiefe=1.0)
        self.assertLess(v.abtrag[self.i], 1e-6)

    def test_rueckgaengig(self):
        S, v = self.S, self.S.aktiv
        self.strich("schleifen")
        a = v.d.copy()
        self.strich("plan", [(1, 1)])
        b, m = v.d.copy(), v.abtrag.copy()
        S.rueckgaengig()
        np.testing.assert_array_equal(v.d, a)
        S.rueckgaengig()
        self.assertEqual(float(np.abs(v.d).max()), 0)
        self.assertEqual(len(S.rueckgaengig()), 0)
        S.rueckgaengig(True)
        S.rueckgaengig(True)
        np.testing.assert_array_equal(v.d, b)
        np.testing.assert_array_equal(v.abtrag, m)
        S.zuruecksetzen()
        self.assertEqual(float(v.abtrag.max()), 0)
        S.rueckgaengig()
        np.testing.assert_array_equal(v.d, b)

    def test_versionen_unabhaengig(self):
        S = self.S
        eins = S.aktiv
        self.strich("schleifen")
        zwei = S.neu(eins)
        self.assertEqual((eins.name, zwei.name), ("Version 1", "Version 2"))
        S.zuruecksetzen()
        self.assertEqual(float(zwei.abtrag.max()), 0)
        self.assertGreater(float(eins.abtrag.max()), 0.3)
        self.assertEqual(float(S.original.abtrag.max()), 0)
        self.assertEqual(S.eindeutig("version 1", zwei), "version 1 (2)")
        self.assertEqual(S.eindeutig(' Links/hinten: "neu" '), "Linkshinten neu")
        S.loesche(zwei)
        self.assertIs(S.aktiv, eins)

    def test_wirkung_und_dateien(self):
        """Eine geschliffene Version verändert Biss und Kontakte; Export und Sicherung geben sie genau wieder."""
        f, S, k = self.f, self.S, self.S.k
        S.aktiv = None
        kart = f.karten()
        v = f.simulieren(karten=kart, mit_knirschen=False)
        a = f.gegenabstand(k.V, k.N, v, kart)
        self.assertLess(np.nanmin(a), 0.03)
        S.aktiv = S.versionen[0]
        self.assertGreater(len(S.flaeche_abtragen(np.nan_to_num(a, nan=9) < 0.5, 0.3, 0.5)), 20)
        w = f.simulieren(mit_knirschen=False)
        self.assertLess(w.hebung_front, v.hebung_front - 0.1)
        S.messpunkte.append(self.i)
        with tempfile.TemporaryDirectory() as o:
            n = f.schiene_form()
            netz.schreibe_stl(os.path.join(o, "v.stl"), n.V, n.F)
            m, einheit = netz.lade_stl(os.path.join(o, "v.stl"))
            self.assertEqual((len(m.F), einheit), (len(k.F), "mm"))
            np.testing.assert_allclose(m.V.min(0), f.schiene.V.min(0), atol=0.4)
            S.sichern(os.path.join(o, "x", "v.npz"))
            T = schleifen.Schliff(k)
            self.assertEqual(T.laden(os.path.join(o, "x", "v.npz")), 1)
            np.testing.assert_array_equal(T.versionen[0].d, S.aktiv.d)
            self.assertEqual((T.messpunkte, T.aktiv), ([self.i], None))
            with open(os.path.join(o, "kaputt.npz"), "wb") as g:
                g.write(b"PK nichts")
            self.assertEqual(T.laden(os.path.join(o, "kaputt.npz")), 0)
            self.assertEqual(len(T.versionen), 1)

    def test_ortsangabe(self):
        self.assertRegex(self.f.ort_name(self.S.k.V[self.i], self.S.k.N[self.i]), r"^Zahn 1[67] · Kaufläche$")

    def test_querschnitt(self):
        k = self.S.k
        s = schleifen.querschnitt(k.V.astype(float), k.F, k.V[self.i].astype(float), self.f.bogenrichtung(k.V[self.i]))
        self.assertGreater(len(s), 50)
        self.assertLess(np.abs((s.reshape(-1, 3) - k.V[self.i]) @ self.f.bogenrichtung(k.V[self.i])).max(), 1e-3)


class LizenzTest(unittest.TestCase):
    def test_lizenzen_liegen_bei(self):
        """Lizenztext vollständig, jede Bibliothek genannt, Texte in exe, Release und Offline-Kit enthalten."""
        def lies(*p):
            with open(os.path.join(WURZEL, *p), encoding="utf-8") as f:
                return f.read()
        gpl = lies("LICENSE")
        self.assertIn("GNU GENERAL PUBLIC LICENSE", gpl[:200])
        self.assertIn("Version 3, 29 June 2007", gpl[:200])
        self.assertIn("END OF TERMS AND CONDITIONS", gpl)
        hinweise = lies("LIZENZEN.md").lower()
        for z in lies("requirements.txt").splitlines():
            if z.strip():
                name, _, nr = z.split(";")[0].strip().partition("==")
                self.assertIn({"av": "pyav " + nr}.get(name, name).lower(), hinweise)
        for datei in (("Kiefer-Studio-MK1.spec",), (".github", "workflows", "build-exe.yml"),
                      ("offline_build_kit", "skripte", "bauen.py")):
            self.assertIn("LICENSE", lies(*datei), datei)
            self.assertIn("lizenzen", lies(*datei), datei)


class RumpfTest(unittest.TestCase):
    """Erweitertes Modell: Wirbelsäule, Brustkorb, Zungenbein-, Hals- und Nackenmuskeln."""

    @classmethod
    def setUpClass(cls):
        cls.anat = Anatomie.laden()
        cls.r = rumpf.Rumpf.laden()
        cls.teil = {t.name: t for t in cls.r.teile}
        cls.k = cls.anat.kiefer()

    @staticmethod
    def baum(*teile):
        return schleifen.cKDTree(np.vstack([netz.flaechenpunkte(t.V, t.F, 0.8)[0] for t in teile]))

    def test_skelett_vollstaendig(self):
        """C1 bis T6 lückenlos übereinander, sechs Rippenpaare bis zum Brustbein, passend unter dem Schädel."""
        wirbel = [self.teil[f"C{i}"] for i in range(1, 8)] + [self.teil[f"T{i}"] for i in range(1, 7)]
        for a, b in zip(wirbel, wirbel[1:]):
            self.assertLess(self.baum(a).query(b.V)[0].min(), 2.5, (a.titel, b.titel))
            self.assertGreater(a.V[:, 2].mean(), b.V[:, 2].mean())
        hinterhaupt = next(t for t in self.anat.teile if t.name == "s52735")
        self.assertLess(self.baum(hinterhaupt).query(self.teil["C1"].V)[0].min(), 2.5)
        brustbein = self.baum(self.teil["manubrium"], self.teil["sternum"], self.teil["xiphoid"])
        for i in range(1, 7):
            for s in "RL":
                rippe, knorpel = self.teil[f"rippe{i}_{s}"], self.teil[f"rk{i}_{s}"]
                self.assertLess(self.baum(rippe).query(self.teil[f"T{i}"].V)[0].min(), 2.5, rippe.titel)
                self.assertLess(self.baum(rippe).query(knorpel.V)[0].min(), 2.5, knorpel.titel)
                self.assertLess(brustbein.query(knorpel.V)[0].min(), 3.5, knorpel.titel)

    def test_nur_muskeln_die_mitwirken(self):
        """Zungenbeinmuskeln hängen am Zungenbein oder Schildknorpel, Hals- und Nackenmuskeln oben an Kopf oder Halswirbeln.
        Gesichtsmuskeln gibt es nicht."""
        self.assertEqual({t.gruppe for t in self.r.teile}, {"knochen", "knorpel", "hals", "nacken"})
        muskeln = [t for t in self.r.teile if t.p is not None]
        self.assertEqual(sorted(t.name for t in muskeln),
                         sorted(f"{n}_{s}" for n in rumpf.ZUNGENBEIN + rumpf.HALSMUSKELN for s in "RL"))
        zungenbein = self.baum(self.teil["zungenbein"], self.teil["schildknorpel"])
        oben = self.baum(*[t for t in self.anat.teile if t.gruppe == "schaedel"], *[self.teil[f"C{i}"] for i in range(1, 8)])
        for t in muskeln:
            V = t.V[t.V[:, 2] > np.quantile(t.V[:, 2], 0.8)] if t.gruppe == "nacken" else t.V
            self.assertLess((zungenbein if t.gruppe == "hals" else oben).query(V)[0].min(), 2.5, t.titel)
            self.assertTrue(t.titel and t.info)

    def test_teile_gehen_mit_ihrem_wirbel(self):
        """Mitbewegung: Wirbel starr, Muskeln an ihren Ansätzen genauso wie der Knochen dort."""
        for i in range(1, 8):
            self.assertTrue((self.teil[f"C{i}"].h == i).all())
        self.assertTrue((self.teil["T1"].h == 8).all() and (self.teil["clavicula_R"].h == 8).all())
        self.assertTrue((self.teil["zungenbein"].h == 0).all())
        for name, wirbel in (("levator_R", (1, 2, 3, 4)), ("obliquus_inf_L", (1, 2)), ("rectus_maj_R", (2,))):
            t = self.teil[name]
            self.assertTrue(t.h.min() >= 0 and t.h.max() <= 8)
            for i in wirbel:
                nah = self.baum(self.teil[f"C{i}"]).query(t.V)[0] < 1.0
                self.assertGreater(nah.sum(), 2, (name, i))
                self.assertLess(abs(np.median(t.h[nah]) - i), 0.4, (name, i))

    def test_zungenbein_im_gleichgewicht(self):
        z = rumpf.ZungenbeinKraft(self.r, self.k, 1.0)
        f = Fall(self.anat)
        b = Bewegung(f.anat.kiefer(), f.simulieren(mit_knirschen=False))
        auf = b.zustand("oeffnen", 1.9, "ohne")
        a = z.anspannung(auf.kraft)
        self.assertTrue((a >= 0).all() and (a <= 1).all())
        self.assertGreater(a.max(), 0.2)
        np.testing.assert_array_equal(a[::2], a[1::2])
        x = np.array([a[2 * rumpf.ZUNGENBEIN.index(n)] for n in z.unbekannt])
        last = z.last(auf.kraft)
        self.assertGreater(last[1], 5)
        self.assertLess(abs(z.A[1] @ x + last[1]), 0.05 * last[1])       # senkrecht voll gehalten
        zu = b.zustand("pressen", 1.3, "ohne")
        self.assertLess(z.anspannung(zu.kraft).max(), 0.02)              # beim Zubeißen ziehen die Öffner nicht

    def test_namen(self):
        for t in self.anat.teile + self.r.teile:
            self.assertTrue(t.titel, t.name)


class NackenTest(unittest.TestCase):
    """Vom Biss über die Halsmuskeln bis zu den Halswirbeln."""

    @classmethod
    def setUpClass(cls):
        cls.r = rumpf.Rumpf.laden()
        cls.h = nacken.Halskette(cls.r)

    def test_kette_gegen_handrechnung(self):
        """Ohne Muskeln und Stellreflex: Unter einem reinen Moment am Kopf addieren sich die Nachgiebigkeiten der Gelenke."""
        K = self.h.K0.copy()
        K[1, 1] -= nacken.KOPFHALTUNG * 1000
        K[2, 2] -= nacken.KOPFHALTUNG * 1000
        for spalte, dof in ((1, 1), (2, 2)):
            F = np.zeros(24)
            F[dof] = 100.0                                               # N·mm
            u = np.linalg.solve(K, F).reshape(8, 3)
            soll = np.cumsum([100.0 / (g[spalte] * 1000 * 180 / np.pi) for g in nacken.GELENKE][::-1])[::-1]
            np.testing.assert_allclose(u[:, dof], soll, rtol=1e-9)

    def test_seitengleich(self):
        self.assertEqual(np.abs(self.h.loesen(0.08, 0.08)).max(), 0)
        a, b = self.h.loesen(0.05, 0.03), self.h.loesen(0.03, 0.05)
        np.testing.assert_allclose(a, -b, atol=1e-12)
        self.assertTrue((a[:, 0] > 0).all() and (a[:, 1] > 0).all())     # weicht zur stärkeren Seite aus
        self.assertTrue((np.diff(a[:, 0]) < 0).all())                    # oben am meisten

    def test_matrizen(self):
        weg = nacken.grad(self.h.loesen(0.06, 0.03))
        M = self.h.matrizen(weg, 1.0)
        np.testing.assert_array_equal(M[8], np.eye(4))
        z = self.h.zentren[1]
        self.assertAlmostEqual((M[1] @ np.append(z, 1))[0] - z[0], weg[1, 0], places=6)
        oben = (M[1] @ np.append(z + [0, 0, 50], 1))[0] - (M[1] @ np.append(z, 1))[0]
        self.assertGreater(oben, 0)                                      # Neigung nach rechts: oben wandert nach rechts
        vorn = (M[1] @ np.append(z + [0, 50, 0], 1))[0] - (M[1] @ np.append(z, 1))[0]
        self.assertEqual(np.sign(vorn), np.sign(weg[1, 2]))              # Drehung nach rechts: vorn wandert nach rechts

    def test_vom_biss_bis_zum_wirbel(self):
        for datei, einseitig in (("Beispiel_Oberkiefer", False), ("Beispiel_Oberkiefer_zu_hoher_Zahn", True)):
            f = Fall(Anatomie.laden())
            f.setze_scan("ok", lade(datei))
            f.setze_scan("uk", lade("Beispiel_Unterkiefer"))
            f.scans_platzieren()
            v = f.simulieren(mit_knirschen=False, nacken_kraft=100.0)
            e = v.nacken["ohne"]
            self.assertLess(abs(e.bisskraft - 100), 3)
            b = nacken.befund(nacken.Halskette(self.r, f.anat.skala), f.k, e, f.kontaktbereich(e))
            self.assertEqual(b.einseitig, einseitig)
            self.assertTrue(0.02 < b.hals.mean() < 0.14)                 # im gemessenen Bereich
            _nr, mm, neigung, _d = b.groesste()
            self.assertLess(mm, 1.0)
            if einseitig:                                                # hoher Zahn links: links mehr Kraft, Hals nach links
                self.assertLess(b.kontakt_rechts, 0.4)
                self.assertTrue(b.unterschied < 0 and (b.weg[:, 0] < 0).all())
                self.assertTrue(mm > 0.05 and neigung < 2)
                g = nacken.vergroesserung([b, None], 60)
                self.assertTrue(1 < g <= 60 and (np.abs(b.weg) * g <= nacken.HOECHSTENS + 1e-9).all())


class VideoTest(unittest.TestCase):
    def test_mp4_und_mov(self):
        import av
        farbe = np.array([77, 184, 255, 255], np.uint8)                  # Blau, Grün, Rot
        with tempfile.TemporaryDirectory() as o:
            for endung in video.ENDUNGEN:
                p = os.path.join(o, "Probe" + endung)
                s = video.Schreiber(p, 320, 180, 30)
                for i in range(12):
                    B = np.zeros((180, 320, 4), np.uint8)
                    B[:, :160 + 5 * i] = farbe
                    s.bild(B)
                s.fertig()
                self.assertEqual([d for d in os.listdir(o) if "unfertig" in d], [])
                with av.open(p) as d:
                    spur = d.streams.video[0]
                    bilder = [b.to_ndarray(format="rgb24") for b in d.decode(video=0)]
                self.assertEqual((spur.codec_context.name, spur.codec_context.pix_fmt), ("h264", "yuv420p"))
                self.assertEqual((len(bilder), bilder[0].shape), (12, (180, 320, 3)))
                self.assertLess(np.abs(bilder[0][90, 60].astype(int) - farbe[2::-1]).max(), 12)
                self.assertLess(bilder[0][90, 250].max(), 12)

    def test_abbruch_und_fehler(self):
        with tempfile.TemporaryDirectory() as o:
            s = video.Schreiber(os.path.join(o, "a.mp4"), 320, 180)
            for _ in range(3):
                s.bild(np.zeros((180, 320, 4), np.uint8))
            s.abbrechen()
            self.assertEqual(os.listdir(o), [])
            with self.assertRaises(video.VideoFehler):
                video.Schreiber(os.path.join(o, "fehlt", "a.mp4"), 320, 180)


class SpeicherortTest(unittest.TestCase):
    """Von Hand eingegebene Pfade beim STL-Export."""

    def test_pfad_lesen(self):
        with tempfile.TemporaryDirectory() as o:
            self.assertEqual(export.pfad_lesen(f'  "{o}" '), os.path.normpath(o))
            os.environ["KIEFER_TEST"] = o
            v = "%KIEFER_TEST%" if os.name == "nt" else "$KIEFER_TEST"
            self.assertEqual(export.pfad_lesen(os.path.join(v, "a")), os.path.join(os.path.normpath(o), "a"))
        self.assertEqual(export.pfad_lesen("~"), os.path.normpath(os.path.expanduser("~")))
        self.assertEqual(export.pfad_lesen("  "), "")

    def test_ordner_pruefen(self):
        with tempfile.TemporaryDirectory() as o:
            self.assertEqual(export.ordner_pruefen(o), ("", ""))
            fehler, hinweis = export.ordner_pruefen(os.path.join(o, "neu", "tief"))
            self.assertEqual(fehler, "")
            self.assertIn("neu angelegt", hinweis)
            p = os.path.join(o, "datei")
            open(p, "w").close()
            self.assertIn("Datei", export.ordner_pruefen(p)[0])
        self.assertTrue(export.ordner_pruefen("")[0])
        self.assertTrue(export.ordner_pruefen("nur ein Name")[0])

    def test_name_pruefen(self):
        for n in ("Version 1", "Schiene_äöü", "v1.2"):
            self.assertEqual(export.name_pruefen(n), "", n)
        for n in ("", "a:b", "a/b", "CON", "nul.x", "Punkt.", 'x"y'):
            self.assertTrue(export.name_pruefen(n), n)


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
