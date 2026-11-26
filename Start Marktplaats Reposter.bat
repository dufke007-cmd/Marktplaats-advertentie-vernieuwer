@echo off
rem Marktplaats Reposter starten.
rem De eerste keer worden de benodigde onderdelen geinstalleerd (enkele minuten).
setlocal
cd /d "%~dp0"
title Marktplaats Reposter
if exist ".venv\Scripts\pythonw.exe" goto start

echo Eerste keer opstarten: benodigde onderdelen worden geinstalleerd.
echo Dit duurt een paar minuten. Sluit dit venster niet.
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY goto nopython
%PY% -m venv .venv
if errorlevel 1 goto failed
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto failed
echo.
echo Klaar! Marktplaats Reposter wordt gestart.

:start
start "" ".venv\Scripts\pythonw.exe" -m mpreposter
exit /b 0

:nopython
echo Python is niet gevonden op deze computer.
echo Installeer Python 3.12 of nieuwer via https://www.python.org/downloads/
echo Vink tijdens de installatie "Add python.exe to PATH" aan.
echo Start daarna dit bestand opnieuw.
pause
exit /b 1

:failed
echo.
echo De installatie is mislukt. Controleer je internetverbinding en probeer het opnieuw.
echo Lukt het niet? Verwijder de map .venv in deze map en start dit bestand opnieuw.
if exist ".venv" rmdir /s /q ".venv"
pause
exit /b 1
