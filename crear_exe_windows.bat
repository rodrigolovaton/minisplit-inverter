@echo off
setlocal
cd /d "%~dp0"
title Crear ejecutable - Simulador Mini Split Inverter ERP

echo ============================================================
echo   Crear ejecutable - Simulador Mini Split Inverter ERP
echo ============================================================
echo   Para publicar en las aulas NO hace falta esto: basta subir una
echo   etiqueta de version a GitHub (ver README, "Publicar una version").
echo   Este archivo sirve para probar el ejecutable en esta PC.
echo.

rem --- Entorno virtual con Python 3 (evita el Python 2.7 de algunas PCs) ---
if not exist .venv\Scripts\python.exe (
  echo Creando entorno virtual...
  py -3 -m venv .venv || goto :error
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error

echo.
echo Generando el ejecutable (puede tardar 2 a 5 minutos)...
rem Con Inno Setup 6 instalado tambien se arma el instalador.
.venv\Scripts\python.exe construir.py --instalador
if errorlevel 1 (
  echo.
  echo Se genero solo la carpeta del ejecutable ^(falta Inno Setup 6 para el instalador^).
)

echo.
echo ============================================================
echo   Ejecutable: dist\Simulador_MiniSplit_ERP\Simulador_MiniSplit_ERP.exe
echo   Para otras PCs copia la CARPETA completa o usa el instalador.
echo ============================================================
start "" explorer dist
pause
exit /b 0

:error
echo.
echo *** Ocurrio un error. Copia el mensaje de arriba para revisarlo. ***
pause
exit /b 1
