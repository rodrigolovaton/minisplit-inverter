# Simulador Mini Split Inverter — Escuela de Refrigeración del Perú (v1.5)

> En pantalla no se muestra número de versión ni créditos personales: solo la marca ERP.

## Uso diario
- **Primera vez** (o si cambia `requirements.txt`): doble clic en `instalar_y_ejecutar.bat`.
- **Después**: doble clic en `ejecutar.bat` (abre en segundos, sin internet).
- Pruebas: `.venv\Scripts\python.exe pruebas\test_modelo.py` y `pruebas\captura.py R410A|R32`.
- En el repositorio **no** se suben `.venv\`, `build\`, `dist\` ni `__pycache__\` (ver `.gitignore`).

## Ajustes de interfaz posteriores a la v1.5 (solo visuales, sin cambios de física)
- **Carcasas redondeadas** con sombreado suave (unidad exterior e interior), bisel del ventilador,
  asa lateral, zócalo, patas de apoyo y panel frontal con display en la unidad interior.
- **Etiquetas 3D sin superponerse**: las lecturas de descarga, EEV y líquido salen a la derecha de la
  unidad exterior con línea guía; en las cámaras Interior y Superior algunas etiquetas cambian de lugar.
- **Panel izquierdo con desplazamiento** y campos con altura mínima: ya no se aplastan en pantallas bajas
  o con escala de Windows al 125 %.
- `pruebas/captura.py` ajusta la ventana al tamaño de la pantalla (antes dejaba una franja blanca).

## Novedades de la v1.5
- **Selector de refrigerante R-410A / R-32** (recuadro "REFRIGERANTE", arriba a la izquierda).
  Cada opción simula **un equipo de fábrica para ese gas**, con la misma capacidad nominal
  (~12 000 BTU/h): el de R-32 lleva compresor de 10 cm³/rev (el de R-410A, 11 cm³/rev), porque
  con el mismo compresor el R-32 daría ≈10 % más de capacidad. No representa cambiar el gas de un equipo.
- Al cambiar de gas se recalculan **presiones, temperaturas, caudal, entalpías, descarga, potencia y COP**,
  los **límites de alerta** del diagnóstico y de las fichas, y se marca el cambio en *Tendencias*.
- Referencia (Tint 27 °C, Text 35 °C, 60 Hz, vent. 70 %, EEV 55 %), con CoolProp:

  | | R-410A | R-32 |
  |---|---|---|
  | Baja / alta | 9,62 / 27,99 bar abs (125 / 391 psig) | 9,81 / 28,62 bar abs (128 / 400 psig) |
  | Descarga | 77,8 °C | 95,6 °C |
  | Caudal másico | 21,2 g/s | 14,0 g/s |
  | Capacidad / potencia | 3,40 / 1,09 kW | 3,41 / 1,06 kW |
  | COP | 3,12 | 3,21 |
  | Alerta de descarga | > 105 °C | > 115 °C |

- **Ficha nueva "Refrigerante del equipo"** (panel ☰ Equipos): tipo, clase de seguridad (A1 / A2L),
  PCG, carga aproximada, aceite, forma de carga, tabla presión-temperatura de ambos gases y
  recomendaciones de seguridad.
- Sin CoolProp, el modelo de respaldo usa ajustes por refrigerante calibrados contra CoolProp
  (presión ±1,4 %, efecto frigorífico ±2 %, descarga ±10 K).
- Los datos de cada gas están en **`refrigerantes.py`** (para validar con el especialista o agregar otro gas).
- **Marca ERP**: logo en el encabezado e ícono de ventana/EXE (`logo_erp.png`, `logo_erp.ico`),
  colores ERP y circuito con el estándar ERP: **rojo** descarga, **amarillo** líquido, **celeste** baja.

### Valores a validar en el taller (v1.5)
- Carga típica (1,00 kg R-410A / 0,70 kg R-32) y límites de descarga (105 / 115 °C): confirmar con placa
  y manual del fabricante de los equipos del taller.


## Novedades de la v1.4
- **Panel lateral "☰ Equipos"** (se abre y cierra sin tapar la vista 3D). Ficha en vivo de:
  compresor, tarjeta inverter y control, condensador, ventilador exterior, EEV, tuberías,
  acumulador, evaporador, ventilador interior y ambiente/carga térmica.
  Cada ficha muestra estado (normal / alerta), qué está pasando ahora, lecturas, función y consejo técnico.
- **Clic sobre un equipo en la vista 3D** abre su ficha y lo resalta en amarillo.
- **Carcasa realista con transparencia regulable**: botón *Rayos X* (ver por dentro), deslizador
  intermedio y botón *Real* (aspecto de equipo real). Se agregó tarjeta inverter, válvulas de servicio,
  rejillas del serpentín y frente con abertura del ventilador.
- Las fichas están en `equipos.py`: los textos se pueden editar sin tocar el resto del programa.

## Requisitos de PC (aulas)
Medido con la v1.4: ~350 MB de RAM y ~30 ms por cuadro incluso con OpenGL por software
(sin tarjeta de video). Funciona en PCs con 4 GB de RAM y gráficos integrados Intel/AMD.

## Novedades de la v1.3 (vista 3D)
- Escena completa: pared, unidad interior (serpentín, ventilador tangencial, deflector y display
  con la temperatura), unidad exterior (serpentín del condensador con aletas, ventilador que gira
  según su %, compresor con domo y acumulador, EEV con bobina).
- Partículas del refrigerante cambian de color según el estado: rojo (descarga), naranja (líquido),
  azul (mezcla fría tras la EEV) y celeste (succión). Su velocidad depende de los Hz y se
  detienen cuando el compresor está en OFF.
- Flujo de aire frío saliendo a la sala y aire caliente expulsado por el ventilador exterior.
- Etiquetas con valores en vivo sobre las tuberías (temperaturas, psig, SH, SC, Hz, % EEV).
- Botones de cámara (General, Exterior, Interior, Superior), giro automático y leyenda de colores.
- Animación fluida a ~33 fps, independiente del paso de cálculo.

## Correcciones de la v1.2
- **Se cerraba al iniciar**: `gl.MeshData.cube()` no existe en pyqtgraph. Ahora se genera la malla de la caja.
- **Presiones en unidad equivocada**: CoolProp entrega Pa y se dividía entre 1000 (kPa) pero se mostraba
  "bar" (≈960 "bar"). Ahora se muestran bar absolutos y psig manométricos.
- **El equipo no enfriaba**: el caudal másico estaba mal calibrado (capacidad ≈0,3 kW); la habitación
  se calentaba con el compresor a 107 Hz. Ahora el caudal sale del desplazamiento del compresor
  (11 cm³/rev, rend. volumétrico) → ≈3,5 kW a 60 Hz, COP ≈3.
- **Los mandos no influían en el ciclo**: Hz, EEV y ventiladores no cambiaban presiones. Ahora sí.
- **Sin paro por consigna**: el compresor nunca se detenía y la sala seguía enfriando. Ahora hay control
  PI de frecuencia + paro/arranque con histéresis de ±0,5 K.
- **Tiempo y energía**: se definió un paso simulado (10 s por actualización, ×20) y la energía se integra con él.
- **Animación 3D**: las partículas iban en sentido contrario en líquido y succión, y el gas caliente
  iba a la unidad interior. Ahora el recorrido es compresor → condensador → EEV → evaporador → compresor.
- Etiquetas 3D invisibles (color 0–1 en vez de 0–255), texto `\n` literal en el aviso,
  rango de temperatura interior incoherente (spin 16–35 vs. modelo hasta 38), modo respaldo
  con bar manométricos mezclados con absolutos.
- Nuevo: ventilador interior, valores junto a los deslizadores, panel de diagnóstico, leyendas y eje de tiempo.

## Cómo funciona (resumen)
Cada 0,5 s el programa:
1. **Control** (modo automático): calcula el error ambiente − consigna; un control PI fija la
   frecuencia del compresor (25–110 Hz). Si la sala baja 0,5 K de la consigna, se apaga; si sube 0,5 K, arranca.
2. **Ciclo refrigerante**: estima la temperatura de evaporación y condensación a partir de las
   temperaturas interior/exterior, Hz, ventiladores y EEV; con CoolProp obtiene presiones y entalpías
   de los puntos 1 (succión), 2 (descarga, compresión con η isentrópico 0,70), 3 (líquido subenfriado)
   y 4 (tras la EEV, h4 = h3).
3. **Resultados**: caudal = desplazamiento × Hz × densidad de succión × η volumétrico;
   capacidad = caudal × (h1 − h4); potencia = caudal × (h2 − h1) / η motor + ventiladores; COP = capacidad / potencia.
4. **Habitación**: ganancia = UA × (T ext − T int) + cargas internas; se resta la capacidad sensible y
   se actualiza la temperatura interior con su capacidad térmica.
5. **Pantalla**: mediciones, diagnóstico, gráficas y animación 3D.

Experimentos sugeridos (modo Manual): cerrar la EEV (sube el sobrecalentamiento y la descarga),
abrirla al 95 % (SH < 2 K, riesgo de líquido), bajar el ventilador exterior con 45 °C afuera
(sube alta presión y descarga).

## Qué incluye
- Vista 3D esquemática de unidad interior, unidad exterior, compresor y EEV.
- Tuberías de descarga, líquido, expansión y succión con partículas animadas.
- Controles de temperatura interior/exterior, consigna, frecuencia del compresor,
  ventilador exterior y apertura de EEV.
- Modo Automático Inverter y modo Manual.
- Mediciones de presión alta/baja, temperaturas, sobrecalentamiento,
  subenfriamiento, capacidad, potencia, COP y energía acumulada.
- Gráficas de temperatura, potencia y presiones.

## Requisitos
Windows 10/11 de 64 bits y Python 3.10–3.12 de 64 bits.

## Ejecutar desde código fuente
1. Instala Python y marca "Add Python to PATH".
2. Descomprime esta carpeta.
3. Ejecuta `instalar_y_ejecutar.bat`.
   O manualmente:
   ```
   py -m venv .venv
   .venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   python main.py
   ```

## Crear el EXE
Doble clic en `crear_exe_windows.bat` y elige:
- **1 = Carpeta** (recomendado): `dist\MiniSplit_Inverter_R410A\MiniSplit_Inverter_R410A.exe`.
  Para otras PCs copia la carpeta completa.
- **2 = Un solo archivo**: `dist\MiniSplit_Inverter_R410A.exe` (más cómodo, tarda más en abrir).

Si existe `logo_erp.ico` en esta carpeta, se usa como ícono. El EXE debe generarse en Windows
y funciona en Windows 10/11 de 64 bits sin instalar Python.
Opciones usadas (probadas): `--collect-all CoolProp --collect-submodules OpenGL
--exclude-module pyqtgraph.examples --exclude-module tkinter --exclude-module pkg_resources
--exclude-module setuptools`.

## Nota técnica importante
Esta es una primera versión didáctica. CoolProp aporta propiedades termodinámicas
del R410A (cuando la instalación y el backend funcionan), pero la capacidad,
el caudal másico y el desplazamiento equivalente del compresor están calibrados
de forma simplificada, no corresponden a un modelo de fabricante. El modo de
respaldo utiliza correlaciones aproximadas y se identifica expresamente en pantalla.
Las presiones se muestran como presión absoluta cuando CoolProp está activo.
No usar valores simulados para carga de refrigerante, diagnóstico de campo,
protecciones ni puesta en marcha de equipos reales.

## Próximas mejoras
- Geometría 3D más detallada de serpentines, ventiladores y compresor.
- Diagrama P-h interactivo y estados 1–2–3–4 del ciclo.
- Curvas de fabricante / mapas de compresor para una capacidad específica.
- Control automático de la EEV por sobrecalentamiento y del ventilador por presión.
- Selección de modelos de equipos y refrigerantes.
