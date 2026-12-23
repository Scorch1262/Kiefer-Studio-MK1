"""Speichern der Schienen-Versionen als STL: Ordner und Dateiname lassen sich eintippen, einfügen oder auswählen."""
from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from . import APP_NAME
from . import thema as T

VERBOTEN = '<>:"/\\|?*'
RESERVIERT = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def pfad_lesen(text):
    """Macht aus einer Eingabe einen Pfad: Anführungszeichen weg, ~ und %VARIABLEN% ersetzt, Schrägstriche einheitlich."""
    text = text.strip().strip('"\'').strip()
    if text.lower().startswith("file:///"):
        from PySide6.QtCore import QUrl
        text = QUrl(text).toLocalFile()
    text = os.path.expandvars(os.path.expanduser(text))
    return os.path.normpath(text) if text else ""


def name_pruefen(name):
    """Fehlertext zu einem Dateinamen (ohne Endung) oder ''."""
    if not name:
        return "Bitte einen Dateinamen eingeben."
    falsch = sorted({c for c in name if c in VERBOTEN or ord(c) < 32})
    if falsch:
        return "Im Dateinamen nicht erlaubt: " + " ".join(falsch)
    if name.split(".")[0].upper() in RESERVIERT or name[-1] in ". ":
        return "Diesen Dateinamen lässt Windows nicht zu."
    return ""


def ordner_pruefen(ordner):
    """(Fehler, Hinweis) zu einem Ordner."""
    if not ordner:
        return "Bitte einen Speicherort eingeben.", ""
    if not os.path.isabs(ordner):
        return "Bitte den vollständigen Pfad angeben, z. B. D:\\Schiene\\Versionen", ""
    if os.path.isfile(ordner):
        return "Unter diesem Pfad liegt eine Datei, kein Ordner.", ""
    if os.path.isdir(ordner):
        return ("", "") if os.access(ordner, os.W_OK) else ("In diesen Ordner darf nicht geschrieben werden.", "")
    # Nächster vorhandener Ordner darüber: fehlt schon das Laufwerk, hilft auch Anlegen nichts
    oben = ordner
    while oben and not os.path.isdir(oben):
        neu = os.path.dirname(oben)
        if neu == oben:
            return "Dieses Laufwerk oder Netzwerkziel ist nicht erreichbar.", ""
        oben = neu
    return "", "Der Ordner wird neu angelegt."


class ExportDialog(QDialog):
    """versionen: [(Name, Version oder None)] – None ist das Original. basis: Name der Schienen-Datei."""

    def __init__(self, basis, versionen, gewaehlt, ordner, eltern=None):
        super().__init__(eltern)
        self.setWindowTitle(f"{APP_NAME} · Als STL speichern")
        self.setMinimumWidth(620)
        self.basis = basis
        self.versionen, self.gewaehlt = versionen, gewaehlt
        self.geschliffen = [(n, v) for n, v in versionen if v is not None]
        self._name_von_hand = False
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(12)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.was = QButtonGroup(self)
        self.was.setExclusive(True)
        for i, n in enumerate((f"Nur „{gewaehlt[0]}“", f"Alle Versionen ({len(self.geschliffen)})")):
            b = QPushButton(n.replace("&", "&&"))
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setAutoDefault(False)
            self.was.addButton(b, i)
            h.addWidget(b)
        self.was.button(1).setEnabled(bool(self.geschliffen))
        self.was.idClicked.connect(self._was)
        h.addStretch(1)
        v.addLayout(h)
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(9)
        g.setColumnStretch(1, 1)
        l = QLabel("Speicherort")
        l.setObjectName("gedaempft")
        g.addWidget(l, 0, 0)
        self.e_ordner = QLineEdit(ordner)
        self.e_ordner.setObjectName("eingabe")
        self.e_ordner.setClearButtonEnabled(True)
        self.e_ordner.setAccessibleName("Speicherort")
        self.e_ordner.setPlaceholderText("Pfad eintippen oder einfügen, z. B. D:\\Schiene\\Versionen")
        self.e_ordner.setToolTip("Der Pfad lässt sich frei eintippen oder aus dem Explorer einfügen. Auch Netzlaufwerke "
                                 "(\\\\Rechner\\Freigabe) und vollständige Pfade mit Dateinamen gehen.")
        self.e_ordner.textChanged.connect(self._geaendert)
        self.e_ordner.editingFinished.connect(self._aufteilen)
        g.addWidget(self.e_ordner, 0, 1)
        b = QPushButton("Durchsuchen …")
        b.setAutoDefault(False)
        b.clicked.connect(self._durchsuchen)
        g.addWidget(b, 0, 2)
        self.l_name = QLabel("Dateiname")
        self.l_name.setObjectName("gedaempft")
        g.addWidget(self.l_name, 1, 0)
        self.e_name = QLineEdit()
        self.e_name.setObjectName("eingabe")
        self.e_name.setAccessibleName("Dateiname")
        self.e_name.textEdited.connect(self._von_hand)
        self.e_name.textChanged.connect(self._geaendert)
        g.addWidget(self.e_name, 1, 1)
        self.l_endung = QLabel(".stl")
        self.l_endung.setObjectName("wert")
        g.addWidget(self.l_endung, 1, 2)
        v.addLayout(g)
        self.l_ziel = QLabel()
        self.l_ziel.setObjectName("klein")
        self.l_ziel.setWordWrap(True)
        self.l_ziel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.l_ziel)
        self.l_hinweis = QLabel()
        self.l_hinweis.setWordWrap(True)
        self.l_hinweis.setMinimumHeight(20)
        v.addWidget(self.l_hinweis)
        h = QHBoxLayout()
        h.addStretch(1)
        b = QPushButton("Abbrechen")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        h.addWidget(b)
        self.b_ok = QPushButton("Speichern")
        self.b_ok.setObjectName("haupt")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self._fertig)
        h.addWidget(self.b_ok)
        v.addLayout(h)
        self._was()

    # ------------------------------------------------------------------ Eingaben
    @property
    def alle(self):
        return self.was.checkedId() == 1

    def ordner(self):
        return pfad_lesen(self.e_ordner.text())

    def _vorschlag(self, name):
        return f"{self.basis}_{name}".replace(" ", "_")

    def _was(self, *_):
        self._name_von_hand = False
        self.l_name.setText("Namensanfang" if self.alle else "Dateiname")
        self.l_endung.setText("_<Version>.stl" if self.alle else ".stl")
        self.e_name.setText(self.basis.replace(" ", "_") if self.alle else self._vorschlag(self.gewaehlt[0]))
        self._geaendert()

    def _von_hand(self, _t):
        self._name_von_hand = True

    def _aufteilen(self):
        """Ein eingefügter Pfad mit Dateinamen (….stl) wird auf beide Felder verteilt."""
        p = self.ordner()
        if p.lower().endswith(".stl") and not os.path.isdir(p):
            ordner, name = os.path.split(p)
            self.e_ordner.setText(ordner)
            if not self.alle:
                self.e_name.setText(name[:-4])
                self._name_von_hand = True

    def _durchsuchen(self):
        start = self.ordner()
        while start and not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        o = QFileDialog.getExistingDirectory(self, "Speicherort wählen", start)
        if o:
            self.e_ordner.setText(os.path.normpath(o))

    def _name(self):
        n = self.e_name.text().strip()
        return n[:-4] if n.lower().endswith(".stl") else n

    def ziele(self):
        """[(Pfad, Version)] nach dem jetzigen Stand der Felder."""
        o, n = self.ordner(), self._name()
        if o.lower().endswith(".stl") and not os.path.isdir(o):          # noch nicht aufgeteilt
            o, d = os.path.split(o)
            n = n if self.alle or self._name_von_hand else d[:-4]
        if self.alle:
            return [(os.path.join(o, f"{n}_{name.replace(' ', '_')}.stl"), v) for name, v in self.geschliffen]
        return [(os.path.join(o, n + ".stl"), self.gewaehlt[1])]

    def _geaendert(self, *_):
        ziele = self.ziele()
        fehler, hinweis = ordner_pruefen(os.path.dirname(ziele[0][0]) if self.ordner() else "")
        fehler = fehler or name_pruefen(self._name())
        da = [] if fehler else [os.path.basename(p) for p, _ in ziele if os.path.exists(p)]
        if da:
            hinweis = f"„{da[0]}“ gibt es dort schon und wird ersetzt." if len(da) == 1 else \
                f"{len(da)} Dateien gibt es dort schon, sie werden ersetzt."
        self.l_ziel.setText("" if fehler else "Ziel: " + ziele[0][0] + (f"  und {len(ziele) - 1} weitere" if len(ziele) > 1 else ""))
        self.l_hinweis.setText(fehler or hinweis)
        self.l_hinweis.setStyleSheet(f"color: {T.ROT if fehler else T.AMBER};")
        self.b_ok.setEnabled(not fehler)

    def _fertig(self):
        self._aufteilen()
        self._geaendert()
        if self.b_ok.isEnabled():
            self.accept()


def letzter_ordner(sonst):
    """Zuletzt benutzter Speicherort, falls es ihn noch gibt."""
    o = QSettings().value("export_ordner", "")
    return o if o and os.path.isdir(o) else os.path.normpath(sonst)
