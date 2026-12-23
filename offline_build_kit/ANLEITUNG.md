# Offline-Build-Kit 1.0.3 – Kiefer-Studio-MK1

Baut `Kiefer-Studio-MK1.exe` auf einem Windows-10-PC **ohne Internet**. Der Mac lädt vorher alles Nötige herunter.

## Schritt 1 – Mac (mit Internet)

Im Terminal in den Ordner `offline_build_kit` wechseln und starten:

```
bash 1_mac_pakete_herunterladen.sh
```

Das lädt die Windows-Pakete für Python 3.11, 3.12 und 3.13, prüft sie und packt alles in **eine Datei**:
`pakete_windows.zip` (rund 260 MB). Nur für Python 3.11 wird sie kleiner:

```
bash 1_mac_pakete_herunterladen.sh 3.11
```

Welches Python auf dem Mac läuft (auch Anaconda), ist egal, ab Version 3.8 reicht jedes. Ein zweiter Lauf lädt nur nach,
was fehlt oder beschädigt ist.

## Kopieren

Den ganzen Projektordner mit `offline_build_kit` und `pakete_windows.zip` darin auf den Windows-PC kopieren. Der Ordner
`pakete_windows` muss nicht mit. Am besten einen kurzen Pfad nehmen, zum Beispiel `C:\kit\Kiefer-Studio-MK1`.

Alternativ reicht der Ordner `offline_build_kit` allein, wenn die Projekt-ZIP (`Kiefer-Studio-MK1-v….zip`) darin oder
daneben liegt.

## Schritt 2 – Windows: Pakete installieren

`2_win10_pakete_installieren.bat` doppelklicken. Das Skript entpackt und prüft die Pakete und installiert sie in eine eigene
Umgebung (`arbeit\venv`). Am installierten Python ändert sich nichts.

Gebraucht wird Python 3.11, 3.12 oder 3.13 mit 64 Bit. Fehlt es, liegt der Installer in `pakete_windows.zip` im Ordner
`python`, sofern Schritt 1 ihn laden konnte.

## Schritt 3 – Windows: exe bauen

`3_win10_exe_bauen.bat` doppelklicken. Dauer: einige Minuten. Das Skript testet das Programm, baut die exe, lässt die fertige
exe das Beispiel einmal durchrechnen und legt das Ergebnis in `ausgabe` ab:

- `Kiefer-Studio-MK1.exe` – läuft allein, ohne weitere Dateien
- `Kiefer-Studio-MK1-v<Version>-Windows.zip` – exe mit README, Beispielen und Lizenzhinweisen

## Wenn etwas nicht klappt

| Meldung | Bedeutung |
|---|---|
| `FEHLT` / `UNVOLLSTAENDIG` / `BESCHAEDIGT` | Beim Kopieren ging etwas verloren: Ordner `pakete_windows` löschen, `pakete_windows.zip` neu kopieren |
| `Die Pakete wurden nicht fuer Python 3.x geladen` | Schritt 1 mit dieser Version wiederholen, z. B. `bash 1_mac_pakete_herunterladen.sh 3.12` |
| `Kein passendes Python gefunden` | Python 3.11 bis 3.13 (64 Bit) installieren, Haken bei „Add python.exe to PATH“ |
| `Die exe fehlt nach dem Bauen` | Meist der Virenscanner: Ordner `arbeit` als Ausnahme eintragen |

Das ausführliche Protokoll liegt in `arbeit\build.log`.
Ist der Pfad zum Kit sehr lang, liegt der Ordner `arbeit` stattdessen in `%LOCALAPPDATA%\KieferStudioKit`.
