@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Kiefer-Studio-MK1 - Schritt 2
cd /d "%~dp0"
call "skripte\python_suchen.cmd"
if not defined PYCMD goto :keinpython
%PYCMD% "skripte\installieren.py"
set "ERGEBNIS=%ERRORLEVEL%"
echo.
if not defined KIT_OHNE_PAUSE pause
exit /b %ERGEBNIS%

:keinpython
echo.
echo FEHLER: Kein passendes Python gefunden. Gebraucht wird Python 3.11, 3.12 oder 3.13 mit 64 Bit.
echo Ein Installer liegt in pakete_windows.zip im Ordner python, falls Schritt 1 ihn laden konnte.
echo Beim Installieren den Haken "Add python.exe to PATH" setzen und diese Datei danach erneut starten.
echo.
if not defined KIT_OHNE_PAUSE pause
exit /b 1
