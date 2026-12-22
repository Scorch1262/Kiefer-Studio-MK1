# Kiefer-Studio-MK1 · v1.0.0

Lokales Windows-Programm (eine einzelne exe, keine Web-App), das 3D-Scans von Ober- und Unterkiefer
automatisch in einen menschlichen Schädel setzt, eine Knirschschiene einfügt und sichtbar macht, wie
sich dadurch Unterkiefer, Kiefergelenke und Kaumuskeln verändern. Alles läuft offline, es werden keine
Daten übertragen.

![Übersicht](docs/uebersicht.png)

| Schiene einsetzen (Animation) | Kaufläche mit Kontaktfolie |
|---|---|
| ![Animation](docs/animation.gif) | ![Kaufläche](docs/kaufflaeche.png) |

| Ohne / mit Schiene nebeneinander | Veränderung der Muskelkraft |
|---|---|
| ![Vergleich](docs/vergleich.png) | ![Muskeln](docs/muskeln.png) |

> **Wichtig:** Das ist ein mechanisches Rechenmodell zur Veranschaulichung. Es ist kein Medizinprodukt und
> ersetzt keine zahnärztliche Untersuchung. Individuell sind nur die Scans und die Schiene – Schädel,
> Gelenke und Muskeln sind ein Durchschnittsmodell.

## Bedienung

1. **Scans laden:** Ober- und Unterkiefer (`.stl`) auf die Felder links oder zusammen in die 3D-Ansicht
   ziehen. Lage, Drehung und Einheit der Datei sind egal. Vertauschte Dateien werden erkannt.
2. **Schiene laden:** STL der Knirschschiene dazuziehen und wählen, ob sie **oben** oder **unten** sitzt.
3. **Animation wählen:** Schiene einsetzen, Zubeißen, Knirschen seitlich, Knirschen vor, Öffnen –
   jeweils ohne, mit Schiene oder als Vergleich nebeneinander.

Zum Ausprobieren gibt es **Beispiel laden** (künstliche Scans, keine Patientendaten; auch im Ordner `beispiele/`).

| Maus / Taste | Funktion |
|---|---|
| Links ziehen | Drehen |
| Rechts ziehen (oder Umschalt + links) | Verschieben |
| Mausrad | Zoomen |
| Doppelklick | Zurück zur Schrägansicht |
| Leertaste | Animation anhalten / abspielen |
| Strg + S | Bild speichern |

**Muskelfarbe:** *Anspannung* zeigt die momentane Kraft, *Dehnung* die Länge gegenüber dem Schlussbiss,
*Veränderung* den Unterschied mit Schiene zu ohne Schiene. Alle Werte lassen sich als CSV für Excel speichern.

**Biss:** Liegen beide Scans in den Dateien schon im Schlussbiss zueinander (üblich beim Export aus dem
Mundscanner), wird dieser Biss übernommen. Sonst sucht das Programm die beste Verzahnung. Kontakt- und
Gelenkwerte reagieren auf wenige Zehntelmillimeter – mit einem gescannten Biss sind sie deutlich verlässlicher.

## exe bauen mit GitHub Actions

1. Den **Inhalt** dieses Ordners in ein GitHub-Repository legen – auch den versteckten Ordner `.github`.
2. Nach dem Push startet unter **Actions** der Ablauf „Windows-exe bauen“. Er testet, baut die exe und lässt
   sie das Beispiel einmal komplett durchrechnen.
3. Die fertige ZIP liegt danach unter **Releases** (einmal je Versionsnummer) und bei jedem Lauf unter **Artifacts**.

Neue Version: Nummer in `kieferstudio/__init__.py` erhöhen. Lokal auf einem Windows-PC mit Python 3.12:
`exe_lokal_bauen.cmd`.

Voraussetzung ist Windows 10/11 (64 Bit) mit OpenGL 3.3. Fehlt das (z. B. über Fernzugriff), bietet das Programm
eine langsamere Software-Darstellung an (`Kiefer-Studio-MK1.exe --software`).

## So wird gerechnet

- **Platzierung:** Der Zahnbogen wird aus 24 Startlagen auf die Zähne des Modellschädels eingepasst (ICP). Die
  Scans behalten ihre echte Größe, der Schädel wird passend skaliert und der Kieferknochen an den Zahnbogen gezogen.
- **Schiene:** Ihre Innenseite wird auf die Zahnkronen gelegt. Der verbleibende Spalt wird angezeigt.
- **Biss:** Der Unterkiefer ist ein starrer Körper mit sechs Freiheitsgraden. Gesucht wird die Lage, in der
  Muskelkräfte, Zahnkontakte und Kiefergelenke im Gleichgewicht sind – einmal ohne und einmal mit Schiene.
- **Kiefergelenk:** Federmodell je Seite mit 35° Gelenkbahnneigung.
- **Muskeln:** Elf Muskelanteile je Seite mit Kraft-Längen-Kurve (Thelen 2003). Die größte Kraft liegt bei rund
  17 mm Öffnung. Die Beißkraft verteilt sich zur Hälfte nach Wirksamkeit, zur Hälfte gleichmäßig auf die Schließmuskeln.

### Was das Modell nicht weiß

- Ob jemand mit Schiene tatsächlich **weniger presst**, hängt vom Nervensystem ab und steht nicht in der STL-Datei.
  Dafür gibt es den Regler „Angenommene Entspannung“; bei 0 % ist nur die reine Mechanik zu sehen.
- Gelenkfedern, Zahnhärte und Bahnneigung sind angenommene Werte. Aussagekräftig ist der Vergleich ohne/mit, nicht
  die einzelne Zahl in Newton.
- Der eigene Schädel, die Lage der Gelenke und die Muskelgröße sind nicht bekannt.

### Quellen

- Schädel, Zähne, Muskeln: BodyParts3D, © The Database Center for Life Science, CC BY 4.0 – siehe [LIZENZEN.md](LIZENZEN.md)
- Höchstkräfte der Schließmuskeln: Tabelle 3 in [doi:10.1155/2020/2810763](https://doi.org/10.1155/2020/2810763);
  Pterygoideus lateralis (unterer Kopf) und Mundboden sind Näherungen
- Muskelaktivität und Bisshöhe: Manns, Miralles, Palazzi (1979), [J Prosthet Dent 42(6)](https://doi.org/10.1016/0022-3913%2879%2990200-2);
  Manns, Miralles, Guerrero (1981), [J Prosthet Dent 45(4)](https://doi.org/10.1016/0022-3913%2881%2990109-8)

## Aufbau

```
Kiefer-Studio-MK1.py      Startdatei
Kiefer-Studio-MK1.spec    Bauplan für die exe
exe_lokal_bauen.cmd       exe ohne GitHub bauen
kieferstudio/             Programmcode
assets/                   Schädelmodell, Symbol
beispiele/                Beispiel-Scans und -Schiene (STL)
docs/                     Bilder für dieses README
tests/                    automatische Tests
tools/                    Hilfsprogramme, mit denen assets/, beispiele/ und docs/ erzeugt wurden
.github/workflows/        Bau der exe
```
