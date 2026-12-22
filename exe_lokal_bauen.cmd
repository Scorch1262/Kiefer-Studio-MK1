@echo off
REM Baut die exe auf dem eigenen Windows-PC (alternativ zu GitHub Actions). Braucht Python 3.12.
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller==6.22.3 || goto :fehler
python -m PyInstaller --noconfirm --clean Kiefer-Studio-MK1.spec || goto :fehler
echo.
echo Fertig: dist\Kiefer-Studio-MK1.exe
pause
exit /b 0
:fehler
echo.
echo Build fehlgeschlagen - siehe Meldungen oben.
pause
exit /b 1
