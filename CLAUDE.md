# Simulador Mini Split Inverter 3D — Escuela de Refrigeración del Perú (ERP)

Simulador didáctico de escritorio (Python + PySide6 + pyqtgraph OpenGL + CoolProp) de un split
inverter de ~12 000 BTU/h con R-410A o R-32, con vista 3D, fichas de equipos y tendencias.
Lo usan alumnos y docentes en PCs de aula Windows 10/11 (4 GB RAM, gráficos integrados).

## Reglas del proyecto
- Responder y comentar el código **en español** (textos de pantalla en español de Perú).
- **Solo marca ERP. Sin créditos personales** en pantalla, "Acerca de", EXE ni código.
- No mostrar número de versión en pantalla. La versión vive en `version.py` (y se anota en el README y el
  docstring de `main.py`); el aviso de actualización dice solo "Hay una nueva versión".
- Colores del circuito (estándar ERP): rojo descarga, amarillo líquido, celeste baja presión.
  Identidad: azul `#103c6b`, celeste `#2190d0`, blanco.
- Los valores son **didácticos**: no presentarlos como datos de servicio de un fabricante.
  Lo que deba confirmarse en el taller se anota en el README ("Valores a validar").
- Python **3.10–3.12 de 64 bits**. En las PCs de aula `python` apunta a Python 2.7: usar `py -3`
  o `.venv\Scripts\python.exe`, nunca `python` a secas en los `.bat`.
- Los `.bat` deben quedar con fin de línea CRLF (lo asegura `.gitattributes`).

## Archivos
- `main.py` — modelo del ciclo (`refrigerant_state`), control PI + histéresis, diagnóstico,
  escena 3D (`MiniSplit3D`), interfaz (`MainWindow`) y hoja de estilos (`STYLE`).
- `refrigerantes.py` — datos por gas (nombre CoolProp, desplazamiento del compresor, carga, PCG,
  seguridad, aceite, límites de descarga y coeficientes del modelo de respaldo sin CoolProp).
  Cada gas representa un equipo de fábrica de la misma capacidad, no un cambio de gas.
- `equipos.py` — fichas HTML en vivo del panel "☰ Equipos" (`EQUIPOS`, `details_html`).
- `fallas.py` — 8 fallas didácticas (`FALLAS`, `efectos`) de la pestaña "Práctica de diagnóstico" (la falla solo se aplica en esa pestaña).
- `instrumentos.py` — manifold dibujado (manómetros psig + °C de saturación, pinzas).
- `logo_erp.png` / `logo_erp.ico` — logo del encabezado e ícono (se cargan con `resource_path`).
- `version.py` (versión y repo de Releases), `actualizador.py` (aviso y descarga de actualizaciones,
  solo en el .exe), `construir.py` (PyInstaller + Inno Setup), `instalador.iss`,
  `.github/workflows/publicar.yml` (al subir la etiqueta `v<versión>` publica el instalador en Releases).
- `pruebas/test_modelo.py` — valores de referencia del modelo y generación de todas las fichas.
- `pruebas/captura.py` — abre la app y guarda una captura en `pruebas/capturas/` (ignorada por git).
- `instalar_y_ejecutar.bat` (primera vez / cambios en requirements), `ejecutar.bat` (uso diario),
  `crear_exe_windows.bat` (llama a `construir.py`, salida en `dist\`).

## Cómo verificar cada cambio
1. `.venv\Scripts\python.exe pruebas\test_modelo.py` → debe terminar en `TODO OK`.
   Si un cambio en la física mueve los valores de referencia a propósito, actualizarlos en el test y en el README.
2. Si se tocó la interfaz o la escena 3D: `.venv\Scripts\python.exe pruebas\captura.py R410A`
   (y `R32`), luego **mirar la imagen** generada antes de dar el cambio por terminado.
3. Si se agregó un archivo de datos o imagen que la app carga, agregarlo con `--add-data` en
   `construir.py` y cargarlo con `resource_path()`.
4. Para que un cambio llegue a las aulas: subir `version.py`, commit, etiqueta `v<versión>` y push
   (ver README, "Publicar una versión"). Commit sin etiqueta no se publica.

## Referencia (Tint 27 °C, Text 35 °C, 60 Hz, ventiladores 70 %, EEV 55 %, CoolProp)
| | R-410A | R-32 |
|---|---|---|
| Baja / alta | 9,62 / 27,99 bar abs (125 / 391 psig) | 9,81 / 28,62 bar abs (128 / 400 psig) |
| Descarga | 77,8 °C | 95,6 °C |
| Capacidad / potencia / COP | 3,40 kW / 1,09 kW / 3,1 | 3,41 kW / 1,06 kW / 3,2 |

## Relación con otros proyectos
- El PMV web "Taller Digital ERP / ERP SimLab" (repo `erp-simlab`, React + TypeScript) portó su motor
  desde este modelo. Cambios de física o fichas hechos aquí deben anotarse en el README para replicarlos allá.
- Pendientes conocidos: modos Aprender/Practicar/Evaluar,
  unificar el control inverter con el especialista, validar valores en el taller.
