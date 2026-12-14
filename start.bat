@echo off
setlocal enabledelayedexpansion
title Terminal de recherche
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto nopython

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creation de l'environnement Python...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
) else (
  echo [1/3] Environnement Python deja present.
)

if not exist ".env" (
  if exist ".env.example" copy /y ".env.example" ".env" >nul
)

if not exist ".venv\installed.txt" (
  echo [2/3] Installation des dependances, environ 1 minute...
  ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r backend\requirements.txt
  if errorlevel 1 goto fail
  echo ok> ".venv\installed.txt"
) else (
  echo [2/3] Dependances deja installees.
)

if "%PORT%"=="" set "PORT=3000"

echo [3/3] Demarrage sur http://127.0.0.1:%PORT%
echo Laisse cette fenetre ouverte. Ferme-la pour arreter le terminal.
start "" powershell -WindowStyle Hidden -Command "Start-Sleep 4; Start-Process 'http://127.0.0.1:%PORT%'"
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port %PORT%
goto end

:nopython
echo.
echo Python 3 n'est pas installe.
echo Installe-le depuis https://www.python.org/downloads/ et coche "Add python.exe to PATH".
echo.
pause
exit /b 1

:fail
echo.
echo Installation impossible. Verifie ta connexion Internet, puis relance ce fichier.
echo.
pause
exit /b 1

:end
pause
