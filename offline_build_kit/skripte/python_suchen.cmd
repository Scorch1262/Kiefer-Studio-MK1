@rem Sucht ein passendes 64-Bit-Python (3.11 bis 3.13) und setzt PYCMD. Wird von Schritt 2 und 3 aufgerufen.
@set "PYCMD="
@call :probe py -3.11
@call :probe py -3.12
@call :probe py -3.13
@call :probe python
@call :probe "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
@call :probe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
@call :probe "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
@exit /b 0

:probe
@if defined PYCMD exit /b 0
@%* -c "import sys; v = sys.version_info[1]; sys.exit(0 if sys.version_info[0] == 3 and v in (11, 12, 13) and sys.maxsize == 9223372036854775807 else 1)" >nul 2>nul
@if not errorlevel 1 set PYCMD=%*
@exit /b 0
