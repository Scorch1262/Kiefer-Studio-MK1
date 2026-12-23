"""Startdatei von Kiefer-Studio-MK1.

Aufruf:  Kiefer-Studio-MK1 [Dateien.stl ...] [--software] [--selbsttest [Protokolldatei]]

Copyright (C) 2026 Scorch1262
Freie Software unter der GNU General Public License, Version 3. Ohne Gewährleistung. Text in LICENSE, Bausteine in LIZENZEN.md."""
import os
import sys


def main():
    if "--selbsttest" in sys.argv:
        from kieferstudio.selbsttest import laufen
        i = sys.argv.index("--selbsttest")
        return laufen(sys.argv[i + 1] if len(sys.argv) > i + 1 else None)

    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication

    from kieferstudio import APP_NAME, __version__
    from kieferstudio.ansicht3d import oberflaechenformat
    from kieferstudio.fenster import Hauptfenster, dunkle_titelleiste
    from kieferstudio.thema import QSS

    if sys.platform == "darwin":
        os.environ.setdefault("QT_FONT_DPI", "96")      # sonst fällt die Schrift auf dem Mac ein Viertel kleiner aus
    if "--software" in sys.argv:
        os.environ["QT_OPENGL"] = "software"
        QCoreApplication.setAttribute(Qt.AA_UseSoftwareOpenGL)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KieferStudio.MK1")
    QSurfaceFormat.setDefaultFormat(oberflaechenformat())
    QCoreApplication.setOrganizationName("Kiefer-Studio")
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(__version__)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    f = Hauptfenster()
    f.show()
    dunkle_titelleiste(f)
    dateien = [a for a in sys.argv[1:] if a.lower().endswith(".stl") and os.path.exists(a)]
    if dateien:
        from PySide6.QtCore import QTimer

        def los():
            f._dateien_abgelegt(dateien) if not f._beschaeftigt else QTimer.singleShot(200, los)
        QTimer.singleShot(400, los)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
