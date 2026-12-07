@echo off
rem Abre el simulador sin reinstalar nada (usar despues de instalar_y_ejecutar.bat la primera vez)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Primero ejecuta instalar_y_ejecutar.bat
  pause
  exit /b 1
)
.venv\Scripts\python.exe main.py
if errorlevel 1 pause
