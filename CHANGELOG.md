# Änderungen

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
