@echo off
setlocal enabledelayedexpansion
title Installation du Terminal
cd /d "%~dp0"
set "HERE=%~dp0"

echo.
echo  Installation du Terminal de recherche
echo  ====================================
echo.

rem --- 1. Chercher Python ---
set "PYCMD="
call :findpython
if defined PYCMD goto havepython

echo  Python 3 n'a pas ete trouve.
where winget >nul 2>nul
if errorlevel 1 goto nopython

echo  Installation automatique de Python 3.12.
echo  Cela peut prendre 2 minutes, ne ferme pas cette fenetre...
winget install --exact --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements --silent
call :refreshpath
call :findpython
if not defined PYCMD goto nopython

:havepython
echo  Python trouve : %PYCMD%
echo.

rem --- 2. Environnement Python ---
if not exist ".venv\Scripts\python.exe" (
  echo [1/4] Creation de l'environnement Python...
  %PYCMD% -m venv .venv
  if errorlevel 1 goto fail
) else (
  echo [1/4] Environnement Python deja present.
)

if not exist ".env" if exist ".env.example" copy /y ".env.example" ".env" >nul

if not exist ".venv\installed.txt" (
  echo [2/4] Installation des dependances, environ 1 minute...
  ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r backend\requirements.txt
  if errorlevel 1 goto fail
  echo ok> ".venv\installed.txt"
) else (
  echo [2/4] Dependances deja installees.
)

rem --- 3. Raccourci "Terminal" avec icone ---
echo [3/4] Creation du raccourci "Terminal"...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $t='%HERE%start.bat'; foreach($p in @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('StartMenu')) 'Programs'))){ $s=$w.CreateShortcut((Join-Path $p 'Terminal.lnk')); $s.TargetPath=$t; $s.WorkingDirectory='%HERE%'; $s.IconLocation='%HERE%Terminal.ico,0'; $s.Description='Terminal de recherche'; $s.Save() }"
if errorlevel 1 echo  Raccourci non cree. Ce n'est pas grave: utilise start.bat.

echo [4/4] Demarrage du terminal.
echo.
echo  Le navigateur va s'ouvrir sur http://127.0.0.1:3000
echo  Laisse cette fenetre ouverte. Ferme-la pour arreter le terminal.
echo.
call "%~dp0start.bat"
exit /b 0

:findpython
set "PYCMD="
where py >nul 2>nul && (py -3 -c "import sys" >nul 2>nul && set "PYCMD=py -3" && exit /b 0)
where python >nul 2>nul && (python -c "import sys" >nul 2>nul && set "PYCMD=python" && exit /b 0)
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "%ProgramFiles%\Python313\python.exe"
  "%ProgramFiles%\Python312\python.exe"
  "%ProgramFiles%\Python311\python.exe"
) do (
  if not defined PYCMD if exist "%%~P" set "PYCMD="%%~P""
)
exit /b 0

:refreshpath
for /f "skip=2 tokens=2,*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "USERPATH=%%B"
if defined USERPATH set "PATH=%USERPATH%;%PATH%"
for /f "skip=2 tokens=2,*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SYS_PATH=%%B"
if defined SYS_PATH set "PATH=%SYS_PATH%;%PATH%"
exit /b 0

:nopython
echo.
echo Python 3 n'a pas pu etre installe automatiquement.
echo Installe-le depuis https://www.python.org/downloads/
echo et coche "Add python.exe to PATH", puis relance installer.bat.
echo.
pause
exit /b 1

:fail
echo.
echo Installation impossible. Verifie ta connexion Internet, puis relance installer.bat.
echo.
pause
exit /b 1
