# Kiefer-Studio-MK1 · v1.4.0

Lokales Windows-Programm (eine einzelne exe, keine Web-App), das 3D-Scans von Ober- und Unterkiefer
automatisch in einen menschlichen Schädel setzt, eine Knirschschiene einfügt und sichtbar macht, wie
sich dadurch Unterkiefer, Kiefergelenke und Kaumuskeln verändern. Die Schiene lässt sich virtuell abschleifen, in
mehreren Versionen ausprobieren und wieder als STL speichern. Das Modell zeigt wahlweise nur den Kopf oder das Skelett bis
zur Mitte des Brustkorbs mit allen Muskeln am Kiefer. Alles läuft offline, es werden keine Daten übertragen.

![Übersicht](docs/uebersicht.png)

| Schiene einsetzen (Animation) | Kaufläche mit Kontaktfolie |
|---|---|
| ![Animation](docs/animation.gif) | ![Kaufläche](docs/kaufflaeche.png) |

| Ohne / mit Schiene nebeneinander | Veränderung der Muskelkraft |
|---|---|
| ![Vergleich](docs/vergleich.png) | ![Muskeln](docs/muskeln.png) |

**Erweitertes Modell:** Wirbelsäule und Brustkorb bis zur Mitte, dazu alle Muskeln mit Verbindung zum Kiefer

| Kopf bis Brustkorb | Muskeln beim Öffnen (Platysma ausgeblendet) |
|---|---|
| ![Erweitertes Modell](docs/erweitert.png) | ![Kiefermuskeln](docs/kiefermuskeln.png) |

**Schiene schleifen:** Versionen anlegen, mit dem Original überlagern, Abtrag in Millimetern messen

![Schiene schleifen](docs/schleifen.png)

**Versionen im Schädel ausprobieren:** geschliffene Stellen sind bernsteinfarben, rechts steht der Vergleich

![Versionen](docs/versionen.png)

**Ansicht „Überlastung“:** Welche Gelenke und Muskeln tragen beim lockeren Zubeißen zu viel?

![Überlastung](docs/ueberlastung.png)

**Scans von Gipsmodellen:** Der Sockel wird erkannt und ausgeblendet, der Biss aus den Zahnflächen berechnet. Die Muskeln
lassen sich stufenlos durchscheinend bis unsichtbar stellen.

![Gipsmodelle](docs/gips.png)

> **Wichtig:** Das ist ein mechanisches Rechenmodell zur Veranschaulichung. Es ist kein Medizinprodukt und
> ersetzt keine zahnärztliche Untersuchung. Individuell sind nur die Scans und die Schiene – Schädel,
> Gelenke und Muskeln sind ein Durchschnittsmodell.

## Bedienung

1. **Scans laden:** Ober- und Unterkiefer (`.stl`) auf die Felder links oder zusammen in die 3D-Ansicht
   ziehen. Lage, Drehung und Einheit der Datei sind egal. Vertauschte Dateien werden erkannt.
2. **Schiene laden:** STL der Knirschschiene dazuziehen und wählen, ob sie **oben** oder **unten** sitzt.
3. **Animation wählen:** Schiene einsetzen, Zubeißen, Knirschen seitlich, Knirschen vor, Öffnen, Überlastung –
   jeweils ohne, mit Schiene oder als Vergleich nebeneinander.

Zum Ausprobieren gibt es den Knopf **Beispiel** (künstliche Scans, keine Patientendaten; auch im Ordner `beispiele/`):
mit gleichmäßigem Biss, mit einem zu hohen Zahn oben links, der eine deutliche Überlastung auslöst, und als zwei einzeln
gescannte Gipsmodelle mit Sockel.

### Kopf oder erweitertes Modell

Über der 3D-Ansicht schaltet **Kopf | Erweitert** (Taste **E**) um. „Kopf“ zeigt Schädel und Kaumuskeln wie bisher.
„Erweitert“ ergänzt Hals- und Brustwirbel (C1 bis T6), sechs Rippenpaare, Brustbein, Schlüsselbeine und Schulterblätter sowie
die übrigen Muskeln am Kiefer. Darunter lässt sich jede Gruppe einzeln ausblenden:

| Schalter | Muskeln |
|---|---|
| (Regler „Muskeln“) | Masseter, Temporalis, Pterygoideus medialis und lateralis; der Regler gilt für alle Muskeln im Bild |
| Mundboden | Digastricus, Mylohyoideus, Geniohyoideus, Genioglossus, Constrictor pharyngis superior, Raphe pterygomandibularis |
| Zungenbein | Stylohyoideus, Sternohyoideus, Omohyoideus, Sternothyroideus, Thyrohyoideus – nicht direkt am Kiefer, aber über Zungenbein und Mundboden mit ihm verbunden |
| Platysma | Hautmuskel vom Unterkiefer bis zum Schlüsselbein |
| Gesicht | am Unterkiefer: Mentalis, Depressor labii inferioris, Depressor anguli oris; an beiden Kiefern: Buccinator, Orbicularis oris; am Oberkiefer: Levator anguli oris, Levator labii superioris, Levator labii superioris alaeque nasi, Nasalis, Depressor septi nasi |

Zeigt die Maus auf ein Teil, erscheinen Name, Verlauf und – wo berechnet – die Anspannung. Abschalten lässt sich das unter
**Anzeige**.

### Gipsmodelle

Scans von Gipsabdrücken einfach wie andere Scans laden. Für Lage, Größe und Biss zählen nur die Zahnkronen; Sockel, Gaumen
und Umschlagfalte stören nicht mehr. Den Sockel blendet das Programm aus, unter **Anzeige** lässt er sich wieder einblenden.

Zwei einzeln gescannte Modelle enthalten keinen gemeinsamen Biss, er muss berechnet werden. Bitte mit dem echten Biss
vergleichen. Passt er nicht:

1. **Nächster Bissvorschlag** (Karte „Platzierung“) zeigt die nächstbeste Verzahnung.
2. Oder unter **Von Hand nachstellen** den Unterkiefer grob richtig hinschieben und **Biss einrasten** drücken.
3. Wurden die Modelle zusammengesteckt gescannt, die Auswahl auf **Biss: aus den Scan-Dateien** stellen.

### Schiene schleifen

Oben auf **Schiene schleifen** umschalten (oder links auf „Schleifen …“). Das Original bleibt immer unverändert: Der erste
Strich darauf legt von selbst „Version 1“ an.

1. **Werkzeug wählen:** *Schleifen* (weicher Rand), *Plan schleifen* (alles über einer Ebene, auf der Kaufläche parallel
   zur Bissebene), *Glätten*, *Zurückholen* (Richtung Original). Durchmesser und Abtrag je Strich sind einstellbar.
   *Kontakte kürzen* trägt überall dort ab, wo die Gegenzähne bei lockerem Zubeißen aufliegen – wie nach Kontaktfolie.
2. **Versionen:** *Neu* geht vom Original aus, *Kopie* von der gewählten Version. Jede lässt sich umbenennen und löschen.
3. **Probieren:** *Im Schädelmodell probieren* setzt die gewählte Version ein. Unter **Form** links oder in der Tabelle
   rechts wechselt man danach direkt zwischen Original und Versionen. *Alle Versionen durchrechnen* füllt die Tabelle.
4. **Unterschied zum Original:** Die Farbe zeigt den Abtrag in mm. *Original mit Schleifplan* zeigt die unveränderte
   Schiene mit dem, was dort weg muss, *beide überlagert* legt die fehlende Schicht durchscheinend über die Version.
5. **Messen:** Unter dem Mauszeiger steht immer, wie viel mm dort abzuschleifen sind und wie dick das Material danach ist.
   Mit *Messen* angeklickte Stellen kommen mit Zahnnummer in die Tabelle, *Größte Stellen* trägt die tiefsten ein. Dazu gibt
   es einen Querschnitt. Messpunkte gelten für alle Versionen; **Werte speichern** schreibt sie als CSV.
6. **Als STL speichern:** eine Version oder alle auf einmal, im Koordinatensystem der Originaldatei, in mm. Speicherort und
   Dateiname lassen sich eintippen, einfügen oder über *Durchsuchen* wählen, auch Netzlaufwerke (`\\Rechner\Freigabe`) und
   vollständige Pfade mit Dateinamen. Fehlende Ordner werden angelegt, der letzte Speicherort bleibt gemerkt.

Schutz: *Mindestdicke* verhindert zu dünne Stellen, *Zahnseite schützen* lässt die Innenseite unverändert.

Versionen werden automatisch auf dem PC aufgehoben (`%APPDATA%\Kiefer-Studio\Kiefer-Studio-MK1\schliffe`) und sind wieder
da, sobald dieselbe Schienen-Datei geladen wird. Wer alle Versionen einer Schiene löscht, löscht auch diese Datei.

| Maus / Taste im Schleifbereich | Funktion |
|---|---|
| Links | Arbeiten mit dem gewählten Werkzeug |
| Rechts ziehen (oder links neben der Schiene) | Drehen |
| Mittlere Taste oder Umschalt + ziehen | Verschieben |
| Mausrad / Strg + Mausrad | Zoomen / Werkzeuggröße |
| Strg + Z / Strg + Y | Rückgängig / Wiederholen |

> Zum Ausprobieren gedacht. Vor dem Schleifen an der echten Schiene bitte mit der Zahnarztpraxis sprechen.

### Überlastung beim lockeren Zubeißen

Der Knopf **Überlastung** unter der 3D-Ansicht zeigt den Schädel durchscheinend von rechts und links. Der Kiefer schließt
nur leicht (40 N, einstellbar). Gelenke und Kaumuskeln, die dabei mehr tragen müssen als bei einem gleichmäßigen, gut
verzahnten Biss mit derselben Kraft, leuchten auf: Amber ab +20 % (einstellbar), Rot bei hoher Mehrbelastung. Rechts
stehen alle Werte als Tabelle, dazu wo die Zähne zuerst auftreffen. **Vergleich** stellt ohne und mit Schiene untereinander.

| Maus / Taste | Funktion |
|---|---|
| Links ziehen | Drehen |
| Rechts ziehen (oder Umschalt + links) | Verschieben |
| Mausrad | Zoomen |
| Doppelklick | Zurück zur Schrägansicht |
| Leertaste | Animation anhalten / abspielen |
| Regler „Muskeln“ über dem Bild | Muskeln durchscheinend bis unsichtbar |
| M | Muskeln aus / ein |
| E | zwischen Kopf und erweitertem Modell wechseln |
| Strg + S | Bild speichern |

**Muskelfarbe:** *Anspannung* zeigt die momentane Kraft, *Dehnung* die Länge gegenüber dem Schlussbiss,
*Veränderung* den Unterschied mit Schiene zu ohne Schiene. Matt rosa gezeichnete Muskeln (Gesicht, Platysma, Zunge,
Schlund) bewegen sich mit, ihre Kraft wird aber nicht berechnet. Alle Werte lassen sich als CSV für Excel speichern.

**Biss:** Liegen beide Scans in den Dateien schon im Schlussbiss zueinander (üblich beim Export aus dem
Mundscanner), wird dieser Biss übernommen. Sonst sucht das Programm die beste Verzahnung. Kontakt- und
Gelenkwerte reagieren auf wenige Zehntelmillimeter – mit einem gescannten Biss sind sie deutlich verlässlicher.

## exe bauen mit GitHub Actions

1. Den **Inhalt** dieses Ordners in ein GitHub-Repository legen – auch den versteckten Ordner `.github`.
2. Nach dem Push startet unter **Actions** der Ablauf „Windows-exe bauen“. Er testet, baut die exe und lässt
   sie das Beispiel einmal komplett durchrechnen.
3. Die fertige ZIP liegt danach unter **Releases** (einmal je Versionsnummer) und bei jedem Lauf unter **Artifacts**.

**Ohne Internet auf dem Windows-PC:** Der Ordner `offline_build_kit` baut dieselbe exe offline – der Mac lädt die Pakete,
der Windows-10-PC baut. Schritt für Schritt in [offline_build_kit/ANLEITUNG.md](offline_build_kit/ANLEITUNG.md).

Neue Version: Nummer in `kieferstudio/__init__.py` erhöhen. Lokal auf einem Windows-PC mit Python 3.12:
`exe_lokal_bauen.cmd`.

Voraussetzung ist Windows 10/11 (64 Bit) mit OpenGL 3.3. Fehlt das (z. B. über Fernzugriff), bietet das Programm
eine langsamere Software-Darstellung an (`Kiefer-Studio-MK1.exe --software`).

## So wird gerechnet

- **Platzierung:** Der Scan wird aus 24 Startlagen grob auf den Modellschädel gelegt. Dann werden die Zahnkronen als
  schmaler Wall über ihrer Umgebung erkannt und nur sie genau auf die Modellzähne eingepasst (ICP). Die
  Scans behalten ihre echte Größe, der Schädel wird passend skaliert und der Kieferknochen an den Zahnbogen gezogen.
- **Biss ohne gemeinsame Aufnahme:** Viele Unterkieferlagen werden verglichen, die besten unter leichtem Druck
  zusammengesetzt. Gewertet wird viel gleichmäßiger Kontakt rechts und links, dazu übliche Stellung der Schneidezähne und
  Mittellinien. Bei künstlichen Gipsmodellen mit bekanntem Biss lag die Abweichung unter 0,5 mm, mit mehreren
  fehlenden Backenzähnen bei 1 bis 1,6 mm.
- **Zahnfleisch:** Mit Scan zeigt das Bild nur das gescannte Zahnfleisch. Vom Scanrand aus wird es bis über den Knochen
  weitergeführt, und der Modellknochen weicht dahinter zurück. Das betrifft nur das Bild, nicht die Rechnung.
- **Schiene:** Ihre Innenseite wird auf die Zahnkronen gelegt. Der verbleibende Spalt wird angezeigt.
- **Schleifen:** Die Schiene wird auf Kanten bis 0,5 mm unterteilt, die Form bleibt dabei gleich. Der Abtrag ist der kürzeste
  Abstand vom Original zur geschliffenen Fläche, die Materialdicke der kürzeste Weg zur Gegenseite. An schrägen Stellen
  ergeben Abtrag und Restdicke deshalb zusammen nicht genau die ursprüngliche Dicke.
- **Biss:** Der Unterkiefer ist ein starrer Körper mit sechs Freiheitsgraden. Gesucht wird die Lage, in der
  Muskelkräfte, Zahnkontakte und Kiefergelenke im Gleichgewicht sind – einmal ohne und einmal mit Schiene.
- **Kiefergelenk:** Federmodell je Seite mit 35° Gelenkbahnneigung.
- **Muskeln:** Elf Muskelanteile je Seite mit Kraft-Längen-Kurve (Thelen 2003). Die größte Kraft liegt bei rund
  17 mm Öffnung. Die Beißkraft verteilt sich zur Hälfte nach Wirksamkeit, zur Hälfte gleichmäßig auf die Schließmuskeln.

- **Zungenbeinmuskeln:** Beim Öffnen ziehen die Mundöffner genauso stark am Zungenbein wie am Unterkiefer. Berechnet wird, wie
  stark die fünf Muskeln gegenhalten müssen, damit es stehen bleibt. Ihre Höchstkraft ist aus dem Querschnitt im Modell
  geschätzt (40 N/cm²). Auf Biss, Gelenke und Kaumuskeln hat das keinen Einfluss.
- **Überlastung:** Beim lockeren Biss wird die Muskelaktivierung mit der kleinsten Summe aus Muskelanstrengung und
  Gelenklast gesucht (die Schließmuskeln ziehen dabei ähnlich stark mit). Dieselbe Rechnung läuft für einen Vergleichsbiss, bei
  dem alle Seitenzähne rechts und links gleichmäßig tragen. Angezeigt wird der Unterschied in Prozent.

### Was das Modell nicht weiß

- Ob jemand mit Schiene tatsächlich **weniger presst**, hängt vom Nervensystem ab und steht nicht in der STL-Datei.
  Dafür gibt es den Regler „Angenommene Entspannung“; bei 0 % ist nur die reine Mechanik zu sehen.
- Gelenkfedern, Zahnhärte und Bahnneigung sind angenommene Werte. Aussagekräftig ist der Vergleich ohne/mit, nicht
  die einzelne Zahl in Newton.
- „Überlastet“ heißt hier: mehr als im gleichmäßigen Vergleichsbiss des Modells. Ob ein Muskel oder Gelenk wirklich
  Beschwerden macht, lässt sich daraus nicht ableiten.
- Der eigene Schädel, die Lage der Gelenke und die Muskelgröße sind nicht bekannt.
- Kopfhaltung, Halswirbelsäule und Schultern sind reine Anschauung: Sie stehen still und wirken nicht auf den Biss zurück.
- Ob eine Version der Schiene besser ist, folgt aus den Werten nicht. Muskel- und Gelenkwerte reagieren schon auf ein bis zwei
  Zehntelmillimeter an einem Kontaktpunkt – so genau sind Scan und Biss selten.
- Zahnnummern an Messpunkten gehören zum nächsten Zahn des Modells. Bei fehlenden oder verschobenen Zähnen können sie abweichen.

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
offline_build_kit/        exe ohne Internet bauen (Mac lädt, Windows 10 baut)
tests/                    automatische Tests
tools/                    Hilfsprogramme, mit denen assets/, beispiele/ und docs/ erzeugt wurden
.github/workflows/        Bau der exe
```
