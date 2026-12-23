# Kiefer-Studio-MK1 · v1.5.1

Lokales Programm für Windows (eine einzelne exe) und Mac mit Apple-Chip, keine Web-App, das 3D-Scans von Ober- und Unterkiefer
automatisch in einen menschlichen Schädel setzt, eine Knirschschiene einfügt und sichtbar macht, wie
sich dadurch Unterkiefer, Kiefergelenke und Kaumuskeln verändern. Die Schiene lässt sich virtuell abschleifen, in
mehreren Versionen ausprobieren und wieder als STL speichern. Das Modell zeigt wahlweise nur den Kopf oder das Skelett bis
zur Mitte des Brustkorbs mit Hals- und Nackenmuskeln, dazu wie sich ein einseitiger Biss bis zu den Halswirbeln fortsetzen
könnte. Jede Animation lässt sich als Video speichern. Alles läuft offline, es werden keine Daten übertragen.

![Übersicht](docs/uebersicht.png)

| Schiene einsetzen (Animation) | Kaufläche mit Kontaktfolie |
|---|---|
| ![Animation](docs/animation.gif) | ![Kaufläche](docs/kaufflaeche.png) |

| Ohne / mit Schiene nebeneinander | Veränderung der Muskelkraft |
|---|---|
| ![Vergleich](docs/vergleich.png) | ![Muskeln](docs/muskeln.png) |

**Kiefer → Nacken:** Biss trifft einseitig auf → Kaumuskeln ziehen ungleich → Halsmuskeln spannen mit → Halswirbel weichen
aus (Bewegung der Wirbel stark vergrößert)

![Vier Stufen](docs/nacken_stufen.png)

![Kiefer → Nacken im Vergleich](docs/nacken.png)

**Erweitertes Modell:** Wirbelsäule und Brustkorb bis zur Mitte, dazu die Muskeln, die von der Kieferstellung abhängen

| Kopf bis Brustkorb | Muskeln beim Öffnen |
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
3. **Animation wählen:** Einsetzen, Zubeißen, Knirschen seitlich, Knirschen vor, Öffnen, Überlastung, Nacken –
   jeweils ohne, mit Schiene oder als Vergleich nebeneinander. **Video …** oben rechts speichert sie als Film.

Zum Ausprobieren gibt es den Knopf **Beispiel** (künstliche Scans, keine Patientendaten; auch im Ordner `beispiele/`):
mit gleichmäßigem Biss, mit einem zu hohen Zahn oben links, der eine deutliche Überlastung auslöst, und als zwei einzeln
gescannte Gipsmodelle mit Sockel.

### Kopf oder erweitertes Modell

Über der 3D-Ansicht schaltet **Kopf | Erweitert** (Taste **E**) um. „Kopf“ zeigt Schädel und Kaumuskeln wie bisher.
„Erweitert“ ergänzt Hals- und Brustwirbel (C1 bis T6), sechs Rippenpaare, Brustbein, Schlüsselbeine und Schulterblätter sowie
die Muskeln an Mundboden, Zungenbein, Hals und Nacken. Gezeigt wird nur, was von der Stellung des Kiefers abhängt; die
kleinen Gesichtsmuskeln fehlen absichtlich. Darunter lässt sich jede Gruppe einzeln ausblenden:

| Schalter | Muskeln |
|---|---|
| (Regler „Muskeln“) | Masseter, Temporalis, Pterygoideus medialis und lateralis; der Regler gilt für alle Muskeln im Bild |
| Mundboden | Digastricus, Mylohyoideus, Geniohyoideus |
| Zungenbein | Stylohyoideus, Sternohyoideus, Omohyoideus, Sternothyroideus, Thyrohyoideus – nicht direkt am Kiefer, aber über Zungenbein und Mundboden mit ihm verbunden |
| Hals und Nacken | Sternocleidomastoideus, Trapezius (absteigender Teil), Levator scapulae, Splenius capitis und cervicis, Semispinalis capitis und cervicis, Rectus capitis posterior major und minor, Obliquus capitis superior und inferior – spannen beim Zubeißen mit |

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

Versionen werden automatisch auf dem PC aufgehoben (Windows: `%APPDATA%\Kiefer-Studio\Kiefer-Studio-MK1\schliffe`, Mac: `~/Library/Application Support/…`) und sind wieder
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

### Kiefer → Nacken

Der Knopf **Nacken** zeigt in vier Stufen, wie sich ein schiefer Biss nach unten fortsetzen kann:

1. **Biss:** Wo treffen die Zähne auf, wie verteilt sich die Kraft auf rechts und links?
2. **Kaumuskeln:** Auf welcher Seite ziehen sie stärker? Orange heißt mehr, Türkis weniger als auf der anderen Seite.
3. **Hals- und Nackenmuskeln:** Sie spannen beim Zubeißen mit, auf der stärker beißenden Seite mehr.
4. **Halswirbel:** Ungleicher Zug lässt sie zur Seite ausweichen. Gestrichelt ist die Linie ohne Muskelzug.

Rechts stehen alle Werte ohne und mit Schiene, dazu die Halswirbelsäule von hinten. Einstellbar sind die Kraft beim
Knirschen (100 N), das Mitspannen der Halsmuskeln (25 % der Kaumuskeln) und die Vergrößerung der Wirbelbewegung. Trifft die
Schiene selbst einseitig auf, steht das dabei – im Bereich „Schiene schleifen“ lässt sich ausprobieren, was das ändert.

> **Was davon belegt ist:** Dass Hals- und Nackenmuskeln beim Pressen und Knirschen mitspannen, ist gemessen. Dass ein
> schiefer Biss Halswirbel dauerhaft verschiebt oder ausrenkt, ist es nicht. Die berechneten Ausschläge liegen unter einem
> Millimeter und unter etwa einem Grad, also weit innerhalb der normalen Beweglichkeit. Im Bild sind sie bis zu 60-fach
> vergrößert, der Faktor steht immer dabei. Bei Nackenbeschwerden, Schwindel oder Taubheitsgefühl bitte ärztlich abklären lassen.

### Video speichern

**Video …** oben rechts nimmt die gewählte Animation auf: MP4 oder MOV (H.264, spielt überall), bis 4K, Hochformat oder
quadratisch, normales oder langsames Tempo, mehrere Durchläufe, mit oder ohne Beschriftung. Die Kamera bleibt wie im Fenster,
fährt einmal um das Modell oder folgt bei „Kiefer → Nacken“ den vier Stufen. Speicherort und Dateiname sind frei wählbar.

Jedes Bild wird einzeln gerechnet, deshalb ruckelt das Video auch auf langsamen Rechnern nicht. Die Aufnahme kann dann aber
länger dauern als das Video. Abbrechen geht jederzeit, eine angefangene Datei bleibt nicht liegen.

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
| Strg + S (Mac: ⌘ S) | Bild speichern |

**Muskelfarbe:** *Anspannung* zeigt die momentane Kraft, *Dehnung* die Länge gegenüber dem Schlussbiss,
*Veränderung* den Unterschied mit Schiene zu ohne Schiene. Alle Werte lassen sich als CSV für Excel speichern.

**Biss:** Liegen beide Scans in den Dateien schon im Schlussbiss zueinander (üblich beim Export aus dem
Mundscanner), wird dieser Biss übernommen. Sonst sucht das Programm die beste Verzahnung. Kontakt- und
Gelenkwerte reagieren auf wenige Zehntelmillimeter – mit einem gescannten Biss sind sie deutlich verlässlicher.

## exe und Mac-App bauen mit GitHub Actions

1. Den **Inhalt** dieses Ordners in ein GitHub-Repository legen – auch den versteckten Ordner `.github`.
2. Nach dem Push startet unter **Actions** der Ablauf „Windows-exe und Mac-App bauen“. Er testet, baut beide Programme und
   lässt jedes das Beispiel einmal komplett durchrechnen.
3. Die fertigen ZIP-Dateien liegen danach unter **Releases** (einmal je Versionsnummer) und bei jedem Lauf unter **Artifacts**:
   `…-Windows.zip` und `…-Mac-Apple-Chip.zip`. Scheitert ein Build, erscheint das andere Programm trotzdem.

### Mac: erster Start

Die App läuft auf Macs mit Apple-Chip (M1 oder neuer) ab macOS 14. Sie ist nicht bei Apple beglaubigt, deshalb blockiert macOS
den ersten Start. Die ZIP entpacken, die App in „Programme“ ziehen und einmal öffnen, die Meldung schließen, dann unter
**Systemeinstellungen → Datenschutz & Sicherheit** ganz unten **Dennoch öffnen** wählen. Oder im Terminal:

```
xattr -dr com.apple.quarantine /Applications/Kiefer-Studio-MK1.app
```

**Ohne Internet auf dem Windows-PC:** Der Ordner `offline_build_kit` baut dieselbe exe offline – der Mac lädt die Pakete,
der Windows-10-PC baut. Schritt für Schritt in [offline_build_kit/ANLEITUNG.md](offline_build_kit/ANLEITUNG.md).

Neue Version: Nummer in `kieferstudio/__init__.py` erhöhen. Lokal mit Python 3.12: `exe_lokal_bauen.cmd` auf einem Windows-PC,
`bash mac_app_lokal_bauen.sh` auf einem Mac mit Apple-Chip.

Unter Windows ist Windows 10/11 (64 Bit) mit OpenGL 3.3 nötig. Fehlt das (z. B. über Fernzugriff), bietet das Programm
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
- **Kiefer → Nacken:** Die Kaumuskeln verlaufen zwischen Schädel und Unterkiefer und ziehen nicht am Hals. Die Verbindung ist das
  Mitspannen: Die Halsmuskeln jeder Seite bekommen einen festen Anteil der Anspannung, die die Schließmuskeln derselben Seite
  bei der eingestellten Kraft haben (Verteilung wie bei „Überlastung“). Kopf und sieben Halswirbel bilden eine Kette mit
  Federn in acht Gelenken auf dem 1. Brustwirbel. Seitliche Steifigkeiten ab C2/3: 119 N/mm, 0,68 Nm/Grad (Neigung) und
  1,16 Nm/Grad (Drehung). Muskelquerschnitte folgen aus gemessenen Volumen, 40 N/cm², angespannte Muskeln versteifen zusätzlich.
  Gerechnet werden nur Bewegungen zur Seite und Drehungen. Die Halswirbelsäule ist seitengleich gemacht, damit nur der Biss
  den Ausschlag gibt.

### Was das Modell nicht weiß

- Ob jemand mit Schiene tatsächlich **weniger presst**, hängt vom Nervensystem ab und steht nicht in der STL-Datei.
  Dafür gibt es den Regler „Angenommene Entspannung“; bei 0 % ist nur die reine Mechanik zu sehen.
- Gelenkfedern, Zahnhärte und Bahnneigung sind angenommene Werte. Aussagekräftig ist der Vergleich ohne/mit, nicht
  die einzelne Zahl in Newton.
- „Überlastet“ heißt hier: mehr als im gleichmäßigen Vergleichsbiss des Modells. Ob ein Muskel oder Gelenk wirklich
  Beschwerden macht, lässt sich daraus nicht ableiten.
- Der eigene Schädel, die Lage der Gelenke und die Muskelgröße sind nicht bekannt.
- Kiefer → Nacken beruht auf mehreren **Annahmen**: dass die stärker beißende Seite auch am Hals stärker mitspannt, dass alle
  Halsmuskeln gleich stark mitspannen, wie fest die Stellreflexe den Kopf gerade halten (20 Nm/rad) und wie steif die obersten
  beiden Kopfgelenke zur Seite sind. Die Richtung des Ausschlags folgt aus diesen Annahmen, sie ist kein Befund. Außerdem
  reagiert sie empfindlich: Schon 0,1 bis 0,2 mm an einem Kontaktpunkt können die Seite umkehren.
- Ermüdung, Verhärtungen, Schmerzen und Veränderungen über Wochen kommen im Modell nicht vor, ebenso wenig die eigene Haltung.
- Schultern und Brustkorb sind reine Anschauung, der Hals wirkt nicht auf den Biss zurück.
- Ob eine Version der Schiene besser ist, folgt aus den Werten nicht. Muskel- und Gelenkwerte reagieren schon auf ein bis zwei
  Zehntelmillimeter an einem Kontaktpunkt – so genau sind Scan und Biss selten.
- Zahnnummern an Messpunkten gehören zum nächsten Zahn des Modells. Bei fehlenden oder verschobenen Zähnen können sie abweichen.

### Quellen

- Schädel, Zähne, Muskeln: BodyParts3D, © The Database Center for Life Science, CC BY 4.0 – siehe [LIZENZEN.md](LIZENZEN.md)
- Höchstkräfte der Schließmuskeln: Tabelle 3 in [doi:10.1155/2020/2810763](https://doi.org/10.1155/2020/2810763);
  Pterygoideus lateralis (unterer Kopf) und Mundboden sind Näherungen
- Muskelaktivität und Bisshöhe: Manns, Miralles, Palazzi (1979), [J Prosthet Dent 42(6)](https://doi.org/10.1016/0022-3913%2879%2990200-2);
  Manns, Miralles, Guerrero (1981), [J Prosthet Dent 45(4)](https://doi.org/10.1016/0022-3913%2881%2990109-8)

- Mitspannen der Halsmuskeln: 2 bis 14 % der Höchstkraft bei 50 bis 300 N, Hellmann et al. (2012),
  [Eur J Oral Sci 120:326–334](https://doi.org/10.1111/j.1600-0722.2012.00969.x); im Liegen 2 bis 11 %, Giannakopoulos et al. (2013),
  [Arch Oral Biol 58:1751–1760](https://doi.org/10.1016/j.archoralbio.2013.09.002)
- Ein einseitiger Störkontakt von 0,2 mm macht die Aktivität der Sternocleidomastoidei ungleich: Ferrario et al. (2003),
  [J Oral Rehabil 30:34–40](https://air.unimi.it/handle/2434/26298). Eine feste Seite nennt die Kurzfassung nicht, hier rechnet
  das Modell mit seiner Annahme
- Grenzen: Zusammenhänge von Biss und Haltung zeigen sich höchstens am Übergang vom Schädel zum Hals
  ([Minerva Stomatol 1999](https://pubmed.ncbi.nlm.nih.gov/10768011/)); ein Zusammenhang beweist keine Ursache
  ([Manfredini et al. 2017](https://doi.org/10.1111/joor.12531))
- Steifigkeit der Halswirbelgelenke: Moroney et al. (1988), [J Biomech 21:769–779](https://doi.org/10.1016/0021-9290%2888%2990285-0);
  oberste Kopfgelenke: Goel et al. (1988), J Biomech 21:673–680
- Volumen der Halsmuskeln: Zheng et al. (2013), J Biomech 46:899–904, [PMC3648672](https://pmc.ncbi.nlm.nih.gov/articles/PMC3648672)

## Lizenz

Copyright © 2026 Scorch1262

Kiefer-Studio-MK1 ist freie Software unter der GNU General Public License, Version 3 (GPL 3). Du darfst das Programm nutzen,
ändern und weitergeben. Wer es weitergibt, auch in geänderter Form, muss den Quellcode unter derselben Lizenz mit anbieten. Es
gibt keine Gewährleistung. Der vollständige Text steht in [LICENSE](LICENSE).

Die 3D-Daten (`assets/`, `beispiele/`, Bilder davon in `docs/`) stammen aus BodyParts3D, © The Database Center for Life Science,
und stehen unter CC BY 4.0. Alle Bausteine mit Lizenz und Quelle: [LIZENZEN.md](LIZENZEN.md).

## Aufbau

```
Kiefer-Studio-MK1.py      Startdatei
Kiefer-Studio-MK1.spec    Bauplan für exe und Mac-App
exe_lokal_bauen.cmd       exe ohne GitHub bauen
mac_app_lokal_bauen.sh    Mac-App ohne GitHub bauen
kieferstudio/             Programmcode
assets/                   Schädelmodell, Symbol
beispiele/                Beispiel-Scans und -Schiene (STL)
docs/                     Bilder für dieses README
LICENSE, lizenzen/        GPL 3 und die Lizenztexte der mitgelieferten Bausteine
offline_build_kit/        exe ohne Internet bauen (Mac lädt, Windows 10 baut)
tests/                    automatische Tests
tools/                    Hilfsprogramme, mit denen assets/, beispiele/ und docs/ erzeugt wurden
.github/workflows/        Bau von exe und Mac-App
```
