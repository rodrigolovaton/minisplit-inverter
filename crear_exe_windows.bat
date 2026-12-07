@echo off
setlocal
cd /d "%~dp0"
title Crear ejecutable - Simulador Mini Split Inverter ERP

echo ============================================================
echo   Crear ejecutable (.exe) - Simulador Mini Split Inverter
echo ============================================================
echo.
echo   1 = Carpeta con el .exe  (RECOMENDADO: abre rapido)
echo   2 = Un solo archivo .exe (mas comodo, tarda mas en abrir)
echo.
choice /c 12 /n /m "Elige 1 o 2: "
if errorlevel 2 (set MODO=--onefile) else (set MODO=--onedir)

rem --- Entorno virtual con Python 3 (evita el Python 2.7 de algunas PCs) ---
if not exist .venv (
  echo Creando entorno virtual...
  py -3 -m venv .venv || goto :error
)
call .venv\Scripts\activate || goto :error
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :error

rem --- Logo ERP: icono del .exe y logo del encabezado (van dentro del ejecutable) ---
set ICONO=
set LOGOS=
if exist logo_erp.ico set ICONO=--icon logo_erp.ico
if exist logo_erp.ico set LOGOS=%LOGOS% --add-data "logo_erp.ico;."
if exist logo_erp.png set LOGOS=%LOGOS% --add-data "logo_erp.png;."

echo.
echo Generando el ejecutable (puede tardar 2 a 5 minutos)...
pyinstaller --noconfirm --clean --windowed %MODO% %ICONO% %LOGOS% ^
  --name MiniSplit_Inverter_R410A ^
  --collect-all CoolProp ^
  --collect-submodules OpenGL ^
  --exclude-module pyqtgraph.examples ^
  --exclude-module tkinter ^
  --exclude-module pkg_resources ^
  --exclude-module setuptools ^
  main.py || goto :error

echo.
echo ============================================================
if "%MODO%"=="--onefile" (
  echo   LISTO: dist\MiniSplit_Inverter_R410A.exe
) else (
  echo   LISTO: dist\MiniSplit_Inverter_R410A\MiniSplit_Inverter_R410A.exe
  echo   Para otras PCs copia la CARPETA completa, no solo el .exe
)
echo ============================================================
start "" explorer dist
pause
exit /b 0

:error
echo.
echo *** Ocurrio un error. Copia el mensaje de arriba para revisarlo. ***
pause
exit /b 1
