"""Bedienelemente: Karten, Datei-Kacheln, Muskelbalken, Gelenk- und Kontaktdiagramm."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolTip, QVBoxLayout,
                               QWidget)

from . import thema as T


def zahl(x, n=1, vz=False):
    """Deutsche Zahl mit Komma, echtem Minus und ohne „−0,0“."""
    s = f"{x:+.{n}f}" if vz else f"{x:.{n}f}"
    if float(s) == 0:
        s = f"{0:.{n}f}"
    return s.replace(".", ",").replace("-", "−")


class Karte(QFrame):
    """Karte mit Überschrift; optional einklappbar (Zustand wird gemerkt)."""

    def __init__(self, titel, klappbar=False, offen=True, eltern=None):
        super().__init__(eltern)
        self.setObjectName("karte")
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(12, 9, 12, 11)
        aussen.setSpacing(8)
        self.kopf = QHBoxLayout()
        self.kopf.setSpacing(6)
        self.titel = titel
        self._klappbar = klappbar
        if klappbar:
            self.knopf = QPushButton()
            self.knopf.setObjectName("klapp")
            self.knopf.setCursor(Qt.PointingHandCursor)
            self.knopf.clicked.connect(lambda: self.setze_offen(not self.koerper.isVisibleTo(self)))
            self.kopf.addWidget(self.knopf, 1)
        else:
            l = QLabel(titel.upper())
            l.setObjectName("kicker")
            self.kopf.addWidget(l, 1)
        aussen.addLayout(self.kopf)
        self.koerper = QWidget()
        self.inhalt = QVBoxLayout(self.koerper)
        self.inhalt.setContentsMargins(0, 0, 0, 0)
        self.inhalt.setSpacing(7)
        aussen.addWidget(self.koerper)
        if klappbar:
            offen = QSettings().value(f"karte/{titel}", offen, type=bool)
            self.setze_offen(offen, False)

    def setze_offen(self, an, merken=True):
        self.koerper.setVisible(an)
        self.knopf.setText(("▾  " if an else "▸  ") + self.titel.upper())
        if merken:
            QSettings().setValue(f"karte/{self.titel}", an)


class DateiKachel(QFrame):
    """Feld für eine STL-Datei: hineinziehen oder anklicken."""
    gewaehlt = Signal(str)          # Pfad
    klick = Signal()
    entfernen = Signal()

    def __init__(self, titel, akzent, eltern=None):
        super().__init__(eltern)
        self.titel, self.akzent = titel, akzent
        self.datei, self.info, self.status = "", "", ""
        self.setAcceptDrops(True)
        self.setFixedHeight(56)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(titel)
        self._zieh = self._ueber = False
        self.x = QPushButton("×", self)
        self.x.setObjectName("mini")
        self.x.setToolTip("Entfernen")
        self.x.setFixedSize(24, 22)
        self.x.setStyleSheet("padding:0; font-size:11pt;")
        self.x.clicked.connect(self.entfernen)
        self.x.hide()

    def setze(self, datei, info="", status=""):
        self.datei, self.info, self.status = datei, info, status
        self.x.setVisible(bool(datei))
        self.setToolTip(datei)
        self.update()

    def resizeEvent(self, e):
        self.x.move(self.width() - 32, 17)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        da = bool(self.datei)
        rand = T.AMBER if self._zieh or self.hasFocus() else (T.GEDAEMPFT if self._ueber else T.LINIE2)
        p.setPen(QPen(QColor(rand), 1.2, Qt.SolidLine if da else Qt.DashLine))
        p.setBrush(T.farbe(T.AMBER, 24) if self._zieh else QColor(T.FELD))
        p.drawRoundedRect(r, 6, 6)
        fw = {"warnung": T.AMBER, "ok": T.TEAL}.get(self.status, self.akzent if da else T.LINIE2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fw))
        p.drawRoundedRect(QRectF(9, 14, 4, 28), 2, 2)
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(T.TEXT))
        p.drawText(QRectF(22, 9, self.width() - 60, 18), Qt.AlignLeft | Qt.AlignVCenter, self.titel)
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor(T.GEDAEMPFT))
        b = self.width() - 62
        text = self.datei if da else "STL hierher ziehen oder klicken"
        if da and self.info:
            iw = p.fontMetrics().horizontalAdvance("  " + self.info)
            text = p.fontMetrics().elidedText(text, Qt.ElideMiddle, max(b - iw, 60)) + "  " + self.info
        else:
            text = p.fontMetrics().elidedText(text, Qt.ElideMiddle, b)
        p.drawText(QRectF(22, 28, b, 18), Qt.AlignLeft | Qt.AlignVCenter, text)

    def enterEvent(self, e):
        self._ueber = True
        self.update()

    def leaveEvent(self, e):
        self._ueber = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.klick.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.klick.emit()
        else:
            super().keyPressEvent(e)

    def _pfad(self, e):
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".stl"):
                return u.toLocalFile()

    def dragEnterEvent(self, e):
        if self._pfad(e):
            e.acceptProposedAction()
            self._zieh = True
            self.update()

    def dragLeaveEvent(self, e):
        self._zieh = False
        self.update()

    def dropEvent(self, e):
        self._zieh = False
        self.update()
        self.gewaehlt.emit(self._pfad(e))


class Kennzahl(QFrame):
    """Zahl mit Beschriftung und Zusatzzeile."""

    def __init__(self, titel, tipp="", eltern=None):
        super().__init__(eltern)
        self.setStyleSheet(f"Kennzahl {{ background:{T.FELD}; border:1px solid {T.LINIE}; border-radius:5px; }}")
        l = QVBoxLayout(self)
        l.setContentsMargins(9, 6, 9, 7)
        l.setSpacing(0)
        a = QLabel(titel)
        a.setObjectName("klein")
        self.wert = QLabel("–")
        self.wert.setObjectName("gross")
        self.zusatz = QLabel(" ")
        self.zusatz.setObjectName("klein")
        for w in (a, self.wert, self.zusatz):
            l.addWidget(w)
        self.setToolTip(tipp)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def setze(self, wert, zusatz="", farbe=None):
        self.wert.setText(wert)
        self.wert.setStyleSheet(f"color:{farbe or T.AMBER}")
        self.zusatz.setText(zusatz or " ")


class MuskelBalken(QWidget):
    """Je Muskel zwei Balken (ohne/mit Schiene) und die Veränderung."""
    ZEILE = 27

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.zeilen = []          # (Name, ohne, mit|None, Text rechts, Tipp, Zunahme?)
        self.maximum = 1.0
        self.live = None
        self.setMouseTracking(True)
        self.setMinimumHeight(self.ZEILE * 8)

    def setze(self, zeilen, maximum):
        self.zeilen, self.maximum = zeilen, max(maximum, 1e-6)
        self.setMinimumHeight(self.ZEILE * max(len(zeilen), 1))
        self.update()

    def setze_live(self, werte):
        self.live = werte
        self.update()

    def sizeHint(self):
        return QSize(280, self.ZEILE * max(len(self.zeilen), 1))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W = self.width()
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        m = QFont("Consolas")
        m.setStyleHint(QFont.Monospace)
        m.setPointSizeF(8.5)
        rechts = 104
        for i, (name, a, b, text, _tipp, fw) in enumerate(self.zeilen):
            y = i * self.ZEILE
            p.setFont(f)
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(0, y, W - rechts, 14), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.setFont(m)
            p.setPen(QColor(fw or T.GEDAEMPFT))
            p.drawText(QRectF(W - rechts, y, rechts, 14), Qt.AlignRight | Qt.AlignVCenter, text)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.FELD))
            p.drawRoundedRect(QRectF(0, y + 15, W, 8), 2, 2)
            p.setBrush(QColor("#5B6472"))
            p.drawRoundedRect(QRectF(0, y + 15, W * min(a / self.maximum, 1), 3.5 if b is not None else 8), 1.5, 1.5)
            if b is not None:
                p.setBrush(QColor(T.AMBER))
                p.drawRoundedRect(QRectF(0, y + 19.5, W * min(b / self.maximum, 1), 3.5), 1.5, 1.5)
            if self.live is not None and i < len(self.live):
                x = W * float(np.clip(self.live[i] / self.maximum, 0, 1))
                p.setBrush(QColor(T.TEAL))
                p.drawRect(QRectF(max(x - 1, 0), y + 14, 2, 10))

    def mouseMoveEvent(self, e):
        i = int(e.position().y() // self.ZEILE)
        if 0 <= i < len(self.zeilen):
            QToolTip.showText(e.globalPosition().toPoint(), self.zeilen[i][4], self)


def last_farbe(x, schwelle):
    """Farbe für eine Mehrbelastung: unauffällig, ab der Schwelle Amber, bei +50 Punkten darüber Rot."""
    if x < schwelle:
        return None
    t = float(np.clip((x - schwelle) / 0.5, 0, 1))
    a, b = np.array([1.0, 0.72, 0.30]), np.array([1.0, 0.25, 0.20])
    return tuple(a * (1 - t) + b * t)


class LastTabelle(QWidget):
    """Mehrbelastung beim lockeren Zubeißen als Tabelle: Zeilen = Gelenk/Muskeln, Spalten = Seite."""
    ZEILE = 25

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.zeilen, self.gruppen, self.schwelle = [], [], 0.2

    def setze(self, zeilen, gruppen, schwelle):
        """zeilen: [(Name, [Werte])], gruppen: ['Ohne Schiene', ...], je Gruppe zwei Spalten (R, L)."""
        self.zeilen, self.gruppen, self.schwelle = zeilen, gruppen, schwelle
        self.setFixedHeight(38 + self.ZEILE * len(zeilen))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = max(1, 2 * len(self.gruppen))
        W = self.width()
        b = min(50.0, (W - 122) / n)
        x0 = W - n * b
        f = QFont(self.font())
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(T.GEDAEMPFT))
        for i, g in enumerate(self.gruppen):
            p.drawText(QRectF(x0 + 2 * i * b, 0, 2 * b, 15), Qt.AlignCenter, g)
            for j, s in enumerate(("rechts", "links")):
                p.drawText(QRectF(x0 + (2 * i + j) * b, 16, b, 15), Qt.AlignCenter, s)
        m = QFont("Consolas")
        m.setStyleHint(QFont.Monospace)
        m.setPointSizeF(8.5)
        t = QFont(self.font())
        t.setPointSizeF(8.5)
        for z, (name, werte) in enumerate(self.zeilen):
            y = 36 + z * self.ZEILE
            p.setFont(t)
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(0, y, x0 - 4, self.ZEILE - 3), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, int(x0 - 4)))
            p.setFont(m)
            for i, w in enumerate(werte):
                r = QRectF(x0 + i * b + 1.5, y, b - 3, self.ZEILE - 3)
                fw = last_farbe(w, self.schwelle)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor.fromRgbF(*fw) if fw else QColor(T.FELD))
                p.drawRoundedRect(r, 3, 3)
                p.setPen(QColor(T.BG if fw else T.GEDAEMPFT))
                p.drawText(r, Qt.AlignCenter, f"{zahl(w * 100, 0, True)} %")


class WirbelBild(QWidget):
    """Kopf und Halswirbel von hinten gesehen, Ausweichen zur Seite vergrößert. Rechts im Bild ist rechts am Körper."""
    ABSTAND, HOEHE = 21.0, 222

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.befunde, self.faktor = [], 1.0
        self.setFixedHeight(self.HOEHE)
        self.setAccessibleName("Halswirbel von hinten")
        self.setToolTip("Halswirbelsäule von hinten: C1 (Atlas) bis C7 auf dem 1. Brustwirbel.\nGestrichelt: ohne Muskelzug")

    def setze(self, ohne, mit, faktor):
        self.befunde = [(n, b) for n, b in (("ohne Schiene", ohne), ("mit Schiene", mit)) if b is not None]
        self.faktor = faktor
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = max(len(self.befunde), 1)
        W = self.width() / n
        f = QFont(self.font())
        f.setPointSizeF(8)
        p.setFont(f)
        groesste = max([1e-9] + [float(np.abs(b.weg[1:, 0]).max()) for _n, b in self.befunde])
        for j, (name, b) in enumerate(self.befunde):
            x0 = W * j
            m = x0 + W / 2 + 6
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.FELD))
            p.drawRoundedRect(QRectF(x0 + (3 if j else 0), 0, W - 3, self.HOEHE), 5, 5)
            p.setPen(QColor(T.GEDAEMPFT))
            p.drawText(QRectF(x0, 5, W, 14), Qt.AlignCenter, name)
            p.drawText(QRectF(x0 + 10, self.HOEHE - 19, 40, 14), Qt.AlignLeft, "links")
            p.drawText(QRectF(x0 + W - 50, self.HOEHE - 19, 40, 14), Qt.AlignRight, "rechts")
            p.setPen(QPen(QColor(T.LINIE2), 1, Qt.DashLine))
            p.drawLine(QPointF(m, 26), QPointF(m, self.HOEHE - 24))
            for i in range(9):
                y = 34 + self.ABSTAND * i
                w = b.weg[i] * self.faktor if i < 8 else np.zeros(3)
                x = float(np.clip(w[0] * 1.35, -W / 2 + 34, W / 2 - 34))
                breit, hoch = (54, 15) if i == 0 else (40 + 1.2 * i, 12)
                p.save()
                p.translate(m + x, y)
                p.rotate(float(w[1]))
                s = 0.0 if i in (0, 8) or not b.einseitig else abs(b.weg[i, 0]) / groesste
                a, z = QColor("#C9BFAE"), QColor(T.AMBER)
                fw = QColor.fromRgbF(*(q * (1 - s) + r * s for q, r in zip(a.getRgbF()[:3], z.getRgbF()[:3])))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#6B7280") if i in (0, 8) else fw)
                p.drawRoundedRect(QRectF(-breit / 2, -hoch / 2, breit, hoch), 5, 5)
                p.setPen(QColor(T.TEXT if i in (0, 8) else T.BG))
                p.drawText(QRectF(-breit / 2, -hoch / 2, breit, hoch), Qt.AlignCenter,
                           "Kopf" if i == 0 else "T1" if i == 8 else f"C{i}")
                p.restore()


class GelenkDiagramm(QWidget):
    """Kondylenbahn beider Seiten in der Seitenansicht (vorn = rechts im Bild)."""

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setFixedHeight(124)
        self.gelenk = None
        self.ohne = self.mit = self.live = None      # je (rechts, links) Versatz

    def setze(self, gelenk, ohne, mit):
        self.gelenk, self.ohne, self.mit = gelenk, ohne, mit
        self.update()

    def setze_live(self, wege):
        self.live = wege
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        b = (W - 10) / 2
        for s, name in enumerate(("Rechts", "Links")):
            x0 = s * (b + 10)
            r = QRectF(x0, 0, b, H)
            p.setPen(QPen(QColor(T.LINIE), 1))
            p.setBrush(QColor(T.FELD))
            p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 5, 5)
            f = QFont(self.font())
            f.setPointSizeF(8)
            p.setFont(f)
            p.setPen(QColor(T.GEDAEMPFT))
            p.drawText(QRectF(x0 + 8, 4, b, 14), Qt.AlignLeft, name)
            if self.gelenk is None:
                continue
            p.save()
            p.setClipRect(r.adjusted(2, 2, -2, -2))
            k = 15.0                                 # Pixel je mm
            ox, oy = x0 + b * 0.36, 46.0
            pfad = QPainterPath()
            for j, dy in enumerate(np.linspace(-3.4, 8, 60)):
                h = self.gelenk.bahn(dy)[0] if dy >= 0 else -0.35 * dy * dy * 0.6
                q = QPointF(ox + dy * k, oy - h * k)
                pfad.moveTo(q) if j == 0 else pfad.lineTo(q)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T.LINIE2), 5, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(pfad)
            p.setPen(QPen(QColor(T.LINIE2), 1, Qt.DotLine))
            p.drawLine(QPointF(ox, oy + 6), QPointF(ox, H - 20))

            def punkt(d, fw, gross, voll=True):
                q = QPointF(ox + d[1] * k, oy + 24 - d[2] * k)
                p.setPen(QPen(QColor(fw), 1.6))
                p.setBrush(T.farbe(fw, 70) if voll else Qt.NoBrush)
                p.drawEllipse(q, gross, gross)
                p.drawPoint(q)

            if self.live is not None:
                punkt(self.live[s], T.TEAL, 17)
            if self.ohne is not None:
                punkt(self.ohne[s], "#7B8594", 4.5, False)
            if self.mit is not None:
                punkt(self.mit[s], T.AMBER, 4.5)
            p.restore()
            # Maßstab 1 mm
            p.setPen(QPen(QColor(T.GEDAEMPFT), 1.4))
            p.drawLine(QPointF(x0 + b - 12 - 15, H - 10), QPointF(x0 + b - 12, H - 10))
            p.setFont(f)
            p.drawText(QRectF(x0 + b - 80, H - 17, 48, 14), Qt.AlignRight | Qt.AlignVCenter, "1 mm")
            if self.mit is not None and self.ohne is not None:
                d = np.asarray(self.mit[s]) - np.asarray(self.ohne[s])
                p.setPen(QColor(T.AMBER))
                p.drawText(QRectF(x0 + 8, H - 17, b, 14), Qt.AlignLeft | Qt.AlignVCenter,
                           f"Δ {zahl(float(np.linalg.norm(d)), 2)} mm")


class KontaktBild(QWidget):
    """Kontaktkräfte entlang des Zahnbogens, ohne und mit Schiene nebeneinander."""

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setFixedHeight(150)
        self.umriss = None
        self.daten = [None, None]

    def setze(self, umriss, ohne, mit):
        """umriss: Höhenkarten-Punkte (Bissrahmen), ohne/mit: (Punkte xy, Kräfte) oder None."""
        self.umriss, self.daten = umriss, [ohne, mit]
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        b = (W - 10) / 2
        f = QFont(self.font())
        f.setPointSizeF(8)
        for s, name in enumerate(("Ohne Schiene", "Mit Schiene")):
            x0 = s * (b + 10)
            p.setPen(QPen(QColor(T.LINIE), 1))
            p.setBrush(QColor(T.FELD))
            p.drawRoundedRect(QRectF(x0 + .5, .5, b - 1, H - 1), 5, 5)
            p.setFont(f)
            p.setPen(QColor(T.GEDAEMPFT))
            p.drawText(QRectF(x0 + 8, 4, b, 14), Qt.AlignLeft, name)
            if self.umriss is None or len(self.umriss) < 3:
                continue
            U = self.umriss
            lo, hi = U.min(0), U.max(0)
            k = min((b - 26) / (hi[0] - lo[0]), (H - 46) / (hi[1] - lo[1]))
            m = (lo + hi) / 2

            def ort(q):
                # Ansicht wie beim Blick auf die Person: rechte Seite links im Bild, Front unten
                return QPointF(x0 + b / 2 - (q[0] - m[0]) * k, H / 2 + (q[1] - m[1]) * k)

            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2A3039"))
            for q in U:
                p.drawEllipse(ort(q), 2.1, 2.1)
            d = self.daten[s]
            if d is None or len(d[1]) == 0:
                continue
            xy, kr = d
            gr = kr.max()
            for q, w in zip(xy, kr):
                t = float(np.sqrt(w / gr))
                p.setBrush(T.farbe(T.ROT if t > 0.7 else (T.AMBER if t > 0.4 else T.TEAL), 170))
                p.drawEllipse(ort(q), 1.4 + 3.8 * t, 1.4 + 3.8 * t)
            re = kr[xy[:, 0] > m[0]].sum() / kr.sum() * 100
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(x0 + 8, H - 18, b - 16, 14), Qt.AlignLeft | Qt.AlignVCenter, f"R {zahl(re, 0)} %")
            p.drawText(QRectF(x0 + 8, H - 18, b - 16, 14), Qt.AlignRight | Qt.AlignVCenter, f"L {zahl(100 - re, 0)} %")
            p.setPen(Qt.NoPen)
