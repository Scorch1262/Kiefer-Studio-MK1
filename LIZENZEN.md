# Lizenzen und Quellen der 3D-Daten

**Schädel, Zähne, Zahnfleisch und Muskeln** (`assets/anatomie.npz`), **Wirbelsäule, Brustkorb, Hals- und Nackenmuskeln**
(`assets/rumpf.npz`) sowie die daraus abgeleiteten Beispieldateien in `beispiele/`:

> BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

- Datenbank: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/desc.html
- Lizenz: https://creativecommons.org/licenses/by/4.0/
- Verwendet: Version 3.0, als STL aus https://github.com/Kevin-Mattheus-Moerman/BodyParts3D
  (dort steht noch der ältere Hinweis CC BY-SA 2.1 JP; die Datenbank selbst nennt inzwischen CC BY 4.0)

Änderungen: Koordinaten gedreht und verschoben, Netze vereinfacht, Unterkiefer in den Schlussbiss
gedreht, Muskelansätze und Umgebungsverdeckung berechnet, vertauschte Beschriftung der beiden
Masseter-Anteile korrigiert. Bei den Teilen des erweiterten Modells Sehnenbereiche und Mitbewegung mit den Halswirbeln ergänzt. Für die Beispieldateien zusätzlich vergrößert und leicht verformt.

**Programmbibliotheken in exe und Mac-App:** Qt / PySide6 (LGPL v3), NumPy (BSD), SciPy (BSD), Python (PSF),
PyInstaller-Startprogramm (GPL mit Ausnahme für gepackte Programme).

**Videos:** PyAV (BSD) mit FFmpeg und dem H.264-Encoder x264, beide in dieser Zusammenstellung unter der GPL. Für die eigene
Nutzung spielt das keine Rolle. Wer exe oder App an andere **weitergibt**, muss die GPL beachten, also unter anderem den
Quelltext mit anbieten. Quellen: https://github.com/PyAV-Org/PyAV, https://ffmpeg.org, https://www.videolan.org/developers/x264.html
