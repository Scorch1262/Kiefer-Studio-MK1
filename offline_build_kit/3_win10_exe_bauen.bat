@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Kiefer-Studio-MK1 - Schritt 3
cd /d "%~dp0"
call "skripte\python_suchen.cmd"
if not defined PYCMD goto :keinpython
%PYCMD% "skripte\bauen.py"
set "ERGEBNIS=%ERRORLEVEL%"
echo.
if not defined KIT_OHNE_PAUSE pause
exit /b %ERGEBNIS%

:keinpython
echo.
echo FEHLER: Kein passendes Python gefunden. Bitte zuerst 2_win10_pakete_installieren.bat ausfuehren.
echo.
if not defined KIT_OHNE_PAUSE pause
exit /b 1
