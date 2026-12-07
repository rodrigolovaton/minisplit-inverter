"""
Versión interna del simulador y origen de las actualizaciones.

La versión NO se muestra en pantalla (regla del proyecto): solo se usa para saber si hay una más nueva.
Para liberar una versión: subir VERSION aquí, hacer commit y crear la etiqueta  v<VERSION>  (ver README).
"""
VERSION = "1.7.1"

# Repositorio público donde GitHub Actions publica cada versión (Releases).
REPO = "rodrigolovaton/minisplit-inverter"

# Archivos que publica cada versión (nombres fijos: la app siempre pide los de la última).
ARCHIVO_VERSION = "version.json"
ARCHIVO_INSTALADOR = "Instalar_Simulador_MiniSplit_ERP.exe"
NOMBRE_EXE = "Simulador_MiniSplit_ERP"
