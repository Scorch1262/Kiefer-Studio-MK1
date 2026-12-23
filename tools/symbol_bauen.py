"""Zeichnet das Programmsymbol (assets/icon.png/.ico/.icns) und den Auswahlpfeil. Nötig: Pillow"""
import os
import sys

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app = QGuiApplication(sys.argv)
AUS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
TEAL, AMBER, KARTE, LINIE = "#35D0BA", "#FFB84D", "#181C22", "#343B46"


def symbol(n):
    im = QImage(n, n, QImage.Format_ARGB32)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    s = n / 512
    p.scale(s, s)
    p.setPen(QPen(QColor(LINIE), 8))
    p.setBrush(QColor(KARTE))
    p.drawRoundedRect(QRectF(24, 24, 464, 464), 96, 96)
    klein = n < 40
    if not klein:
        p.setPen(QPen(QColor(TEAL), 12, Qt.SolidLine, Qt.SquareCap))
        for x, y, dx, dy in ((84, 84, 1, 1), (428, 84, -1, 1), (84, 428, 1, -1), (428, 428, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * 42, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy * 42))

    def reihe(y, hoehe, vz):
        """Zahnreihe von vorn: fünf Zähne entlang eines flachen Bogens."""
        for i, (b, h) in enumerate(((44, .72), (54, .9), (64, 1), (54, .9), (44, .72))):
            x = 256 + (-126, -66, 0, 66, 126)[i]
            bogen = (abs(i - 2) ** 2) * 6
            pf = QPainterPath()
            hh = hoehe * h
            y0 = y - vz * bogen
            pf.addRoundedRect(QRectF(x - b / 2, y0 - (hh if vz > 0 else 0), b, hh), 15, 15)
            p.drawPath(pf)

    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#EDE6D8"))
    reihe(238, 112, 1)
    reihe(292, 100, -1)
    # Schiene zwischen den Zahnreihen
    pf = QPainterPath(QPointF(96, 226))
    pf.quadTo(QPointF(256, 304), QPointF(416, 226))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(AMBER), 34 if klein else 28, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(pf)
    p.end()
    return im


symbol(512).save(os.path.join(AUS, "icon.png"))
gr = [16, 24, 32, 48, 64, 128, 256]
bilder = []
for g in gr:
    symbol(g * 4 if g < 64 else g * 2).save("/tmp/_i.png") if g >= 40 else symbol(g).save("/tmp/_i.png")
    bilder.append(Image.open("/tmp/_i.png").convert("RGBA").resize((g, g), Image.LANCZOS))
bilder[-1].save(os.path.join(AUS, "icon.ico"), sizes=[(g, g) for g in gr], append_images=bilder[:-1])
symbol(1024).save("/tmp/_i.png")
Image.open("/tmp/_i.png").convert("RGBA").save(os.path.join(AUS, "icon.icns"))
pf = QImage(36, 24, QImage.Format_ARGB32)
pf.fill(Qt.transparent)
p = QPainter(pf)
p.setRenderHint(QPainter.Antialiasing)
p.setPen(QPen(QColor("#8A93A0"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
p.drawPolyline([QPointF(5, 6), QPointF(18, 18), QPointF(31, 6)])
p.end()
pf.save(os.path.join(AUS, "pfeil.png"))
