"""Farben und Stil – wie die übrigen Dashboards: dunkel, Amber und Teal, HUD-Ecken."""
import os
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

BG = "#14171C"
FELD = "#0F1216"
KARTE = "#181C22"
KARTE2 = "#1E232B"
LINIE = "#262B33"
LINIE2 = "#343B46"
TEXT = "#D9DEE5"
GEDAEMPFT = "#8A93A0"
TEAL = "#35D0BA"
AMBER = "#FFB84D"
ROT = "#FF5C5C"
STRG = "⌘" if sys.platform == "darwin" else "Strg+"
MONO = '"Consolas","Menlo","DejaVu Sans Mono",monospace'

def _pfeil():
    from .anatomie import datenordner
    return os.path.join(datenordner(), "assets", "pfeil.png").replace("\\", "/")


QSS = f"""
* {{ font-family: "Segoe UI","Inter","Helvetica Neue","DejaVu Sans",Arial,sans-serif; font-size: 9.5pt; color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox {{ background: {BG}; }}
QWidget#wurzel {{ background: {BG}; }}
QToolTip {{ background: {KARTE2}; color: {TEXT}; border: 1px solid {LINIE2}; padding: 5px; }}
QFrame#karte {{ background: {KARTE}; border: 1px solid {LINIE}; border-radius: 7px; }}
QFrame#kopf {{ background: {KARTE}; border: none; border-bottom: 1px solid {LINIE}; }}
QFrame#fuss {{ background: {KARTE}; border: none; border-top: 1px solid {LINIE}; }}
QLabel#marke {{ color: {AMBER}; font-size: 13pt; font-weight: 800; letter-spacing: 2px; }}
QLabel#kicker {{ color: {GEDAEMPFT}; font-size: 7.5pt; font-weight: 700; letter-spacing: 1.6px; }}
QLabel#gedaempft {{ color: {GEDAEMPFT}; }}
QLabel#klein {{ color: {GEDAEMPFT}; font-size: 8.5pt; }}
QLabel#wert {{ font-family: {MONO}; }}
QLabel#gross {{ font-family: {MONO}; font-size: 15pt; font-weight: 700; color: {AMBER}; }}
QLabel#version {{ font-family: {MONO}; color: {TEAL}; font-size: 8.5pt; }}
QPushButton {{ background: {KARTE2}; border: 1px solid {LINIE2}; border-radius: 5px; padding: 6px 11px; }}
QPushButton:hover {{ border-color: {AMBER}; }}
QPushButton:pressed {{ background: {FELD}; }}
QPushButton:focus {{ border-color: {TEAL}; }}
QPushButton:checked {{ background: #2E2718; border-color: {AMBER}; color: {AMBER}; }}
QPushButton:disabled {{ color: #545C68; border-color: {LINIE}; background: {KARTE}; }}
QPushButton#haupt {{ background: {AMBER}; color: #14171C; border: 1px solid {AMBER}; font-weight: 700; }}
QPushButton#haupt:hover {{ background: #FFC873; }}
QPushButton#haupt:disabled {{ background: {LINIE}; color: #6A7280; border-color: {LINIE}; }}
QPushButton#chip {{ padding: 5px 6px; border-radius: 4px; }}
QPushButton#bereich {{ padding: 6px 13px; font-weight: 600; }}
QPushButton#mini {{ padding: 3px 8px; font-size: 8.5pt; }}
QPushButton#klapp {{ background: transparent; border: none; text-align: left; padding: 2px 0; color: {GEDAEMPFT};
   font-size: 7.5pt; font-weight: 700; letter-spacing: 1.6px; }}
QPushButton#klapp:hover {{ color: {AMBER}; }}
QComboBox, QDoubleSpinBox, QSpinBox {{ background: {FELD}; border: 1px solid {LINIE2}; border-radius: 4px; padding: 4px 7px;
   selection-background-color: {AMBER}; selection-color: #14171C; }}
QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {TEAL}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({_pfeil()}); width: 9px; height: 6px; }}
QComboBox QAbstractItemView {{ background: {KARTE2}; border: 1px solid {LINIE2}; outline: 0;
   selection-background-color: #3A3120; selection-color: {AMBER}; }}
QListWidget, QTableWidget {{ background: {FELD}; border: 1px solid {LINIE2}; border-radius: 4px; outline: 0;
   alternate-background-color: {KARTE}; gridline-color: {LINIE}; }}
QListWidget::item {{ padding: 5px 7px; }}
QListWidget::item:hover, QTableWidget::item:hover {{ background: {KARTE2}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: #3A3120; color: {AMBER}; }}
QLineEdit#eingabe {{ background: {FELD}; border: 1px solid {LINIE2}; border-radius: 4px; padding: 6px 8px;
   selection-background-color: {TEAL}; selection-color: {FELD}; }}
QLineEdit#eingabe:focus {{ border: 1px solid {TEAL}; }}
QListWidget QLineEdit {{ background: {KARTE2}; border: 1px solid {TEAL}; padding: 1px 4px; }}
QTableWidget::item {{ padding: 0 4px; }}
QTableWidget {{ font-size: 8.5pt; }}
QHeaderView, QTableCornerButton::section {{ background: {KARTE}; border: none; }}
QHeaderView::section {{ background: {KARTE}; color: {GEDAEMPFT}; border: none; border-bottom: 1px solid {LINIE2};
   padding: 3px 4px; font-size: 8pt; }}
QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {LINIE2}; border-radius: 3px; background: {FELD}; }}
QCheckBox::indicator:checked {{ background: {TEAL}; border-color: {TEAL}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINIE2}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {TEAL}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 13px; height: 13px; margin: -5px 0; border-radius: 6px; background: {TEXT}; }}
QSlider::handle:horizontal:hover {{ background: {AMBER}; }}
QSlider::sub-page:horizontal:disabled {{ background: {LINIE2}; }}
QSlider::handle:horizontal:disabled {{ background: #545C68; }}
QProgressBar {{ background: {FELD}; border: 1px solid {LINIE}; border-radius: 3px; height: 6px; }}
QProgressBar::chunk {{ background: {AMBER}; border-radius: 2px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINIE2}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GEDAEMPFT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def farbe(hexwert, alpha=255):
    c = QColor(hexwert)
    c.setAlpha(alpha)
    return c


def hud_ecken(p: QPainter, r: QRectF, laenge=14, farbwert=TEAL, breite=1.6):
    p.setPen(QPen(QColor(farbwert), breite, Qt.SolidLine, Qt.SquareCap))
    for x, y, dx, dy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                         (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
        p.drawLine(QPointF(x, y), QPointF(x + dx * laenge, y))
        p.drawLine(QPointF(x, y), QPointF(x, y + dy * laenge))
