# Änderungen

## 1.5.1
- Lizenz ergänzt: Der Programmcode steht unter der GPL 3 (`LICENSE`), die 3D-Daten weiter unter CC BY 4.0
- `LIZENZEN.md` neu gegliedert, mit Versionen und Quellcode-Adressen aller Bausteine; Lizenztexte im Ordner `lizenzen/`
- Lizenztexte liegen auch in exe, Mac-App und den ZIP-Dateien des Releases; Hinweis im Info-Fenster
- Am Rechnen und Anzeigen hat sich gegenüber 1.5.0 nichts geändert

## 1.5.0
- Neue Animation „Nacken“ (Kiefer → Nacken): zeigt in vier Stufen, wie sich ein einseitiger Biss über Kaumuskeln und
  mitspannende Halsmuskeln bis zu den Halswirbeln fortsetzen kann. Mit Kamerafahrt, Werten ohne/mit Schiene und
  Wirbelsäule von hinten; die Wirbelbewegung ist vergrößert dargestellt, die echten Werte stehen daneben
- Video speichern: jede Animation als MP4 oder MOV, bis 4K, Hochformat, Zeitlupe, Kamerarunde, Speicherort frei wählbar
- GitHub Actions baut zusätzlich eine Mac-App für Apple-Chips (M1 und neuer), beide Programme kommen ins selbe Release
- Erweitertes Modell zeigt nur noch Muskeln, die von der Kieferstellung abhängen: Gesichtsmuskeln, Platysma, Zungen- und
  Schlundmuskeln entfallen, elf Hals- und Nackenmuskeln je Seite kommen dazu
- Neuer Blick „Hinten“, Halswerte in der CSV-Datei
- Offline-Build-Kit 1.0.2 mit dem Baustein für Videos

## 1.4.0
- Neues erweitertes Modell: Halswirbelsäule und obere Brustwirbel, sechs Rippenpaare, Brustbein, Schlüsselbeine und
  Schulterblätter. Umschalten zwischen „Kopf“ und „Erweitert“ über der 3D-Ansicht oder mit Taste E
- Alle weiteren Muskeln mit Verbindung zum Kiefer: Platysma, Genioglossus, oberer Schlundschnürer, zehn Gesichtsmuskeln und
  fünf Zungenbeinmuskeln. Sie bewegen sich mit dem Unterkiefer und lassen sich gruppenweise ausblenden
- Anspannung der Zungenbeinmuskeln beim Öffnen wird aus dem Kräftegleichgewicht am Zungenbein berechnet
- Name, Verlauf und Anspannung eines Teils erscheinen unter dem Mauszeiger
- STL-Export: Speicherort und Dateiname frei eintippen oder einfügen, neue Ordner werden angelegt, letzter Ort wird gemerkt
- Hinterer Bauch des Digastricus zeigt jetzt dieselbe Anspannung wie der vordere

## 1.3.0
- Neuer Bereich „Schiene schleifen“: Schiene virtuell abschleifen, plan schleifen, glätten und Material zurückholen, mit
  Mindestdicke, Schutz der Zahnseite und Rückgängig
- Beliebig viele Versionen; das Original bleibt unverändert. Versionen lassen sich nacheinander im Schädelmodell probieren
  und in einer Tabelle vergleichen (Bisshebung, Muskelkraft, Gelenkdruck, Verteilung rechts/links)
- Unterschied zum Original farbig in mm: auf der Version, als Schleifplan auf dem Original oder beide überlagert
- Messen: Abtrag und Materialdicke unter dem Mauszeiger, Messpunkte mit Zahnnummer, größte Stellen, Querschnitt
- Export einzelner oder aller Versionen als STL; Schleifwerte in der CSV-Datei
- Farbansichten für Materialdicke und Zahnkontakte, „Kontakte kürzen“ nach Art der Kontaktfolie
- Versionen bleiben auf dem PC gespeichert und erscheinen wieder, wenn dieselbe Schiene geladen wird

## 1.2.1
- Anzeigefehler behoben: Um gescannte Kiefer lagen zerrissene Zahnfleisch-Fetzen des Modellschädels, zum Teil frei
  schwebend. Mit Scan wird jetzt nur noch das gescannte Zahnfleisch gezeigt
- Das Zahnfleisch läuft vom Scanrand glatt bis auf den Knochen weiter, statt als offene Kante davor zu enden
- Modellknochen ragt nicht mehr durch das gescannte Zahnfleisch
- Sockel wird auch dort sauber abgeschnitten, wo die Umschlagfalte unter vorstehenden Schneidezähnen liegt
- Kleine Scanlöcher werden geschlossen
- Beispiel-Gipsmodelle mit echten Unterschnitten, übrige Beispiel-Scans ohne Löcher im Zahnfleisch

## 1.2.0
- Scans von Gipsmodellen: Der Sockel verfälscht Lage, Größe und Biss nicht mehr. Bisher rutschte der Unterkiefer dadurch
  mehrere Millimeter nach hinten (starker Überbiss)
- Bisssuche neu: größerer Suchbereich, Bewertung nach beidseitigem Kontakt, Mittellinie und Schneidezahnstellung
- Neu: „Nächster Bissvorschlag“, „Biss einrasten“ nach dem Verschieben von Hand und Auswahl, woher der Biss kommt
- Sockel der Gipsmodelle wird automatisch entlang der Umschlagfalte abgeschnitten und zählt auch nicht in der Rechnung
- Regler „Muskeln sichtbar“ direkt über der 3D-Ansicht, durchscheinend bis unsichtbar; Taste M schaltet um
- 3D-Steuerung: rechts und links beim Drehen mit Maus und Pfeiltasten richtig herum
- Drittes Beispiel: zwei einzeln gescannte Gipsmodelle mit Sockel

## 1.1.1
- Offline-Build-Kit 1.0.1: Schritt 1 brach auf dem Mac nach dem Laden ab („importlib-metadata“ bzw. „macholib“ fehlt).
  Die Abhängigkeiten werden jetzt für Windows geprüft, unabhängig vom Python auf dem Mac
- Schritt 1 lädt bei einem erneuten Lauf nur noch, was fehlt oder beschädigt ist

## 1.1.0
- Neue Ansicht „Überlastung“: hebt Kiefergelenke und Kaumuskeln hervor, die beim lockeren Zubeißen mehr tragen als bei
  einem gleichmäßigen Biss; beide Seiten zugleich, ohne/mit Schiene, Kraft und Schwelle einstellbar
- Zweites Beispiel mit zu hohem Zahn oben links; die Überlastungswerte stehen auch im CSV-Export
- Offline-Build-Kit für Windows (Mac lädt, Windows 10 baut), Python 3.11 bis 3.13
- requirements.txt nennt passende Paketversionen auch für Python 3.11

## 1.0.0
- Erste Version: Ober-/Unterkiefer-Scans automatisch im Schädelmodell platzieren
- Knirschschiene auf Ober- oder Unterkiefer setzen
- Simulation von Biss, Kiefergelenk und Kaumuskeln ohne und mit Schiene
- Fünf Animationen, Vergleich nebeneinander, Kontaktfolie, Export als PNG und CSV
