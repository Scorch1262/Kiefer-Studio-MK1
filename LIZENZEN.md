# Lizenzen

| Teil | Lizenz | Text |
|---|---|---|
| Programmcode von Kiefer-Studio-MK1 | GNU General Public License, Version 3 (GPL 3) | `LICENSE` |
| 3D-Daten in `assets/` und `beispiele/`, Bilder davon in `docs/` | CC BY 4.0 | [creativecommons.org](https://creativecommons.org/licenses/by/4.0/legalcode.de) |
| mitgelieferte Bibliotheken in exe und Mac-App | siehe unten | Ordner `lizenzen/` |

## Programm

Copyright © 2026 Scorch1262

Kiefer-Studio-MK1 ist freie Software: Du darfst es nutzen, ändern und weitergeben, unter den Bedingungen der GPL 3. Wer das
Programm weitergibt, auch in geänderter Form, muss den Quellcode unter derselben Lizenz mit anbieten. Es gibt **keine
Gewährleistung**, auch nicht für die Eignung zu einem bestimmten Zweck.

Der Grund für die GPL ist der Videobaustein: exe und Mac-App enthalten die Encoder x264 und x265, die unter der GPL stehen.
Wer sie zusammen mit dem Programm weitergibt, etwa über ein öffentliches Release, muss das Ganze unter die GPL stellen.

**Quellcode zu den fertigen Programmen:** Der Code des Programms hängt an jedem Release als „Source code“ und liegt in diesem
Repository. Woher der Quellcode der Bibliotheken kommt, steht in der Tabelle unten.

## 3D-Daten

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

## Bibliotheken in exe und Mac-App

| Bibliothek | Lizenz | Quellcode |
|---|---|---|
| Python | PSF License | https://www.python.org/downloads/source/ |
| Qt 6 / PySide6-Essentials 6.12.1 | LGPL 3 | https://download.qt.io/official_releases/ und https://code.qt.io/cgit/pyside/pyside-setup.git |
| NumPy | BSD und weitere, siehe `lizenzen/NumPy.txt` | https://github.com/numpy/numpy |
| SciPy | BSD und weitere, siehe `lizenzen/SciPy.txt` | https://github.com/scipy/scipy |
| PyInstaller (Startprogramm) | GPL 2 oder neuer mit Ausnahme für gepackte Programme | https://github.com/pyinstaller/pyinstaller |
| PyAV 18.1.1 | BSD | https://github.com/PyAV-Org/PyAV/tree/v18.1.1 |
| FFmpeg 8.1.3 | LGPL 3 oder neuer | https://ffmpeg.org/releases/ffmpeg-8.1.3.tar.xz |
| x264 (Stand b35605ac) | GPL 2 oder neuer | https://code.videolan.org/videolan/x264 |
| x265 4.3 | GPL 2 oder neuer | https://github.com/Multicorewareinc/x265/releases/tag/4.3 |
| LAME (bwlame 4.1.0) | LGPL 2.1 | https://github.com/basswood-io/bwlame/tree/v4.1.0 |
| Opus, libvpx, libwebp, dav1d, SVT-AV1, VMAF, libvpl, zlib | BSD, MIT, zlib | Adressen in `lizenzen/Video-Bibliotheken.txt` |

FFmpeg und die Encoder stammen unverändert aus den fertigen PyAV-Paketen. Bauanleitung, Versionen und Änderungen am
Original (`patches/`): https://github.com/PyAV-Org/pyav-ffmpeg/tree/8.1.3-1

Qt lässt sich austauschen, wie es die LGPL verlangt: Der Quellcode des Programms und die Bauanleitung liegen bei, eine andere
Qt-Version trägt man in `requirements.txt` ein und baut neu.
