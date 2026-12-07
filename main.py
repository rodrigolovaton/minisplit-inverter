"""
Mini Split Inverter - Simulador didáctico y técnico · Escuela de Refrigeración del Perú
(versión interna 1.7, definida en version.py; en pantalla no se muestra número de versión)
Ciclo 3D, controles inverter, mediciones y tendencias.
Refrigerante seleccionable: R-410A o R-32 (ver refrigerantes.py).
Las propiedades se calculan con CoolProp cuando está instalado.
El modo de respaldo es aproximado y se identifica en la interfaz.

Cambios v1.7:
- Panel "Práctica de diagnóstico": 8 fallas con intensidad, falla secreta, falla al azar y
  comprobación del diagnóstico del alumno (fallas.py). Diagnóstico frente al equipo sano.
- Manifold dibujado con manómetros de baja y alta (psig y °C de saturación) y pinzas (instrumentos.py).

Cambios v1.6:
- Carcasas redondeadas con sombreado, etiquetas 3D sin superponerse, panel de mandos con desplazamiento.
- Instalador para aulas y aviso de actualización automática desde GitHub Releases (actualizador.py).

Cambios v1.5:
- Selector de refrigerante R-410A / R-32. Cada opción representa un equipo diseñado para ese gas
  con la misma capacidad nominal (el de R-32 lleva un compresor de 10 cm³/rev en lugar de 11).
  Cambian presiones, temperaturas, caudal, descarga, potencia, límites de alerta y fichas.
- Nueva ficha "Refrigerante" (clase de seguridad, PCG, carga, aceite, comparación R-410A/R-32).
- Marca ERP: logo en el encabezado e ícono, título sin número de versión, colores del circuito
  según el estándar ERP (rojo descarga, amarillo líquido, celeste baja presión).

Cambios v1.4:
- Panel lateral plegable "Equipos" con ficha en vivo de cada componente (clic en el equipo en 3D
  o elegirlo en la lista). El equipo elegido se resalta en la vista 3D.
- Carcasa realista por paneles con control de transparencia (Rayos X <-> Real), frente con
  abertura del ventilador, rejillas del serpentín, tarjeta inverter y válvulas de servicio.

Cambios v1.3:
- Escena 3D renovada: pared, unidad interior con serpentín y deflector, unidad exterior con
  compresor cilíndrico, acumulador, EEV, serpentín del condensador y ventilador que gira.
- Animación fluida (~33 fps), partículas con color según el estado del refrigerante,
  flujo de aire frío/caliente, etiquetas con valores en vivo, leyenda y botones de cámara.

Cambios v1.2 (respecto a v1.1):
- Corregido cierre al iniciar: pyqtgraph no tiene MeshData.cube(); se crea la malla de la caja.
- Presiones: CoolProp entrega Pa; ahora se muestran en bar absolutos y bar manométricos.
- Compresor: caudal másico por desplazamiento (cm3/rev) y rendimiento volumétrico.
  Antes la capacidad salía ~0,3 kW y la habitación se calentaba en lugar de enfriar.
- Frecuencia del compresor, EEV y ventiladores ahora afectan las presiones/temperaturas.
- Control automático con paro/arranque por histéresis (ya no enfría por debajo de la consigna).
- Modelo térmico de la habitación con paso de tiempo simulado; energía integrada con ese paso.
- Flujo de partículas 3D con sentido y recorrido correctos del ciclo de refrigeración.
- Etiquetas 3D visibles (color 0-255), mensaje con salto de línea correcto,
  rango de temperatura interior coherente, valores visibles junto a los deslizadores.
- Panel de diagnóstico: alerta por descarga alta, sobrecalentamiento bajo/alto, alta presión.
"""
import sys, os, math, random
from collections import deque

from PySide6.QtCore import Qt, QTimer, Signal, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QFont, QVector3D, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QGroupBox, QLabel, QPushButton, QSlider, QDoubleSpinBox, QComboBox,
    QTabWidget, QSplitter, QMessageBox, QCheckBox, QFrame, QScrollArea, QSizePolicy
)
import pyqtgraph as pg
import pyqtgraph.opengl as gl
from pyqtgraph.opengl import shaders as glsh
import numpy as np

from actualizador import Actualizador
from equipos import EQUIPOS, details_html
from fallas import FALLAS, efectos as efectos_falla, nombre as nombre_falla
from instrumentos import Manifold
from refrigerantes import REFRIGERANTES, DEFAULT_REF, info as ref_info, psat_fallback



def resource_path(name):
    """Ruta de un archivo junto al programa (también dentro del EXE de PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


ERP_AZUL, ERP_CELESTE = "#103c6b", "#2190d0"

try:
    from CoolProp.CoolProp import PropsSI
    COOLPROP_OK = True
except Exception:
    COOLPROP_OK = False

# ---------------------------------------------------------------------------
# Parámetros del equipo (split residencial ~12 000 BTU/h, 3,5 kW)
# El desplazamiento del compresor depende del refrigerante (ver refrigerantes.py).
# ---------------------------------------------------------------------------
ETA_VOL = 0.90              # rendimiento volumétrico
ETA_ISEN = 0.70             # rendimiento isentrópico
ETA_MOTOR = 0.88            # rendimiento motor + variador
P_ATM = 1.01325             # bar
FAN_POWER_KW = 0.08         # ventiladores interior + exterior a 100 %

# Habitación
ROOM_UA = 0.12              # kW/K  (pérdidas por envolvente)
ROOM_INTERNAL = 0.30        # kW    (personas, equipos, iluminación)
ROOM_C = 250.0              # kJ/K  (capacidad térmica efectiva aire + mobiliario)
SENSIBLE_RATIO = 0.75       # fracción sensible de la capacidad
TICK_MS = 500               # periodo real de actualización
ANIM_MS = 30                # periodo de animación 3D
SIM_DT = 10.0               # segundos simulados por paso (simulación acelerada ×20)
HYST = 0.5                  # K histéresis paro/arranque


def _source(ref):
    return f"CoolProp · {ref_info(ref)['nombre']}" if COOLPROP_OK else f"Modelo aproximado · {ref_info(ref)['nombre']}"


def refrigerant_state(indoor, outdoor, hz, fan_out, fan_in, eev, running=True, ref=DEFAULT_REF,
                      falla=None, intensidad=0.0):
    """Modelo cuasi-estacionario del ciclo. Devuelve presiones en bar absolutos.
    falla / intensidad (0-1): falla didáctica activa (ver fallas.py)."""
    R = ref_info(ref)
    fluid = R["coolprop"]
    disp = R["desplazamiento"]
    # Falla: cambia lo que "ve" el ciclo (aire real por los serpentines, apertura real de la EEV...).
    fx = efectos_falla(falla, intensidad)
    fan_out *= fx["k_fan_out"]; fan_in *= fx["k_fan_in"]
    if fx["eev_fija"] is not None:
        eev = fx["eev_fija"]
    extra = dict(falla=falla if falla and intensidad > 0 else None, intensidad=intensidad,
                 fan_out_ef=fan_out, fan_in_ef=fan_in, eev_ef=eev)
    if not running or hz <= 0:
        # Compresor parado: presiones se igualan hacia la temperatura exterior.
        p_eq = PropsSI("P", "T", outdoor+273.15, "Q", 1, fluid)/1e5 if COOLPROP_OK else psat_fallback(outdoor, ref)
        p_eq *= 0.85
        return dict(p_low=p_eq, p_high=p_eq, tev=outdoor, tcond=outdoor, sh=0.0, sc=0.0,
                    t_suction=indoor, t_dis=outdoor, t_liquid=outdoor, mdot=0.0,
                    capacity=0.0, power=0.01 + FAN_POWER_KW*fan_in/100*0.4, cop=0.0,
                    running=False, power_comp=0.0, power_fans=0.01 + FAN_POWER_KW*fan_in/100*0.4,
                    q_cond=0.0, ratio=1.0, eta_v=0.0, rho_s=0.0, x4=0.0,
                    h1=0.0, h2=0.0, h3=0.0, h4=0.0, ref=ref, source=_source(ref), **extra)

    hz = max(20.0, min(120.0, hz))
    # Las temperaturas de evaporación y condensación las fijan los intercambiadores y el aire,
    # por eso se usan las mismas correlaciones para ambos refrigerantes; lo que cambia con el
    # gas son las presiones, densidades, entalpías y la temperatura de descarga.
    # Temperatura de evaporación: sube con aire interior caliente y más ventilación interior,
    # baja con más frecuencia del compresor (más succión) y con EEV más cerrada.
    tev = 6.0 + (indoor-27.0)*0.45 - (hz-60.0)*0.09 + (eev-55.0)*0.05 + (fan_in-70.0)*0.03
    tev = max(-12.0, min(15.0, tev + fx["dtev"]))
    # Condensación: aire exterior + salto que crece con la frecuencia y baja con el ventilador.
    tcond = outdoor + 8.0 + (hz-60.0)*0.10 + (100.0-fan_out)*0.10
    tcond = max(outdoor+3.0, min(70.0, tcond + fx["dtcond"]))
    # EEV más cerrada -> más sobrecalentamiento; más Hz con la misma apertura -> más SH.
    sh = 5.0 + (55.0-eev)*0.18 + (hz-60.0)*0.04
    sh = max(0.5, min(30.0, sh + fx["dsh"]))
    # Subenfriamiento: más alto con buen ventilador exterior y EEV más cerrada (líquido retenido).
    sc = 3.0 + fan_out*0.02 + (55.0-eev)*0.04
    sc = max(0.5, min(16.0, sc + fx["dsc"]))
    rps = hz  # se asume 1 Hz eléctrico = 1 rev/s (motor 2 polos equivalente)

    if COOLPROP_OK:
        try:
            p_low = PropsSI("P", "T", tev+273.15, "Q", 1, fluid)            # Pa (rocío)
            p_high = PropsSI("P", "T", tcond+273.15, "Q", 0, fluid)         # Pa (burbuja)
            t_suction = tev + sh
            h1 = PropsSI("H", "T", t_suction+273.15, "P", p_low, fluid)     # J/kg
            s1 = PropsSI("S", "T", t_suction+273.15, "P", p_low, fluid)
            rho_s = PropsSI("D", "T", t_suction+273.15, "P", p_low, fluid)
            h2s = PropsSI("H", "P", p_high, "S", s1, fluid)
            h2 = h1 + (h2s-h1)/(ETA_ISEN*fx["k_isen"])
            t_dis = PropsSI("T", "P", p_high, "H", h2, fluid) - 273.15
            t_liq = tcond - sc
            h3 = PropsSI("H", "T", t_liq+273.15, "P", p_high, fluid)
            h4 = h3                                                         # expansión isoentálpica
            # Eficiencia volumétrica cae con la relación de compresión.
            ratio = p_high/p_low
            eta_v = max(0.5, ETA_VOL - 0.025*(ratio-3.0))*fx["k_etav"]
            mdot = disp*1e-6*rps*rho_s*eta_v                                # kg/s
            capacity = mdot*(h1-h4)/1000                                    # kW
            power_comp = mdot*(h2-h1)/1000/ETA_MOTOR
            power_fans = FAN_POWER_KW*(fan_in+fan_out)/200
            power = power_comp + power_fans
            try:   # título de vapor a la entrada del evaporador (gas "flash")
                hl = PropsSI("H", "P", p_low, "Q", 0, fluid); hv = PropsSI("H", "P", p_low, "Q", 1, fluid)
                x4 = (h4-hl)/(hv-hl)
            except Exception:
                x4 = 0.25
            return dict(p_low=p_low/1e5, p_high=p_high/1e5, tev=tev, tcond=tcond,
                        sh=sh, sc=sc, t_suction=t_suction, t_dis=t_dis,
                        t_liquid=t_liq, mdot=mdot, capacity=capacity,
                        power=power, cop=capacity/power, running=True,
                        power_comp=power_comp, power_fans=power_fans,
                        q_cond=mdot*(h2-h3)/1000, ratio=ratio, eta_v=eta_v, rho_s=rho_s, x4=x4,
                        h1=h1/1000, h2=h2/1000, h3=h3/1000, h4=h4/1000,
                        ref=ref, source=_source(ref), **extra)
        except Exception:
            pass

    # Respaldo orientativo (bar abs aproximados; no usar para servicio real).
    # Coeficientes por refrigerante calibrados contra CoolProp (refrigerantes.py).
    p_low = psat_fallback(tev, ref)
    p_high = psat_fallback(tcond, ref)
    t_suction = tev + sh
    t_liq = tcond - sc
    ratio = p_high/p_low
    a, b, c = R["tdis"]
    t_dis = t_suction + a + b*(ratio-1.0) + c*sh
    lift = tcond - tev
    rho_s = R["rho_k"]*p_low*284.0/(t_suction+273.15)
    eta_v = max(0.5, ETA_VOL - 0.025*(ratio-3.0))*fx["k_etav"]
    t_dis += (1.0/fx["k_isen"] - 1.0)*(t_dis - t_suction)
    mdot = disp*1e-6*rps*rho_s*eta_v
    a, b, c, d = R["dh"]
    dh_evap = a + b*(t_liq-40.0) + c*sh + d*tev                     # kJ/kg
    capacity = mdot*dh_evap
    cop = R["cop_k"]*(tev+273.15)/max(lift, 5.0)
    power_comp = capacity/cop/ETA_MOTOR/fx["k_isen"]
    power_fans = FAN_POWER_KW*(fan_in+fan_out)/200
    power = power_comp + power_fans
    h3 = R["h_liq"][0] + R["h_liq"][1]*t_liq; h4 = h3; h1 = h4 + dh_evap
    h2 = h1 + power_comp*ETA_MOTOR/max(mdot, 1e-6)
    hl = R["hl_ev"][0] + R["hl_ev"][1]*tev
    lat = R["lat_ev"][0] + R["lat_ev"][1]*tev
    x4 = max(0.0, min(1.0, (h4-hl)/lat))
    return dict(p_low=p_low, p_high=p_high, tev=tev, tcond=tcond,
                sh=sh, sc=sc, t_suction=t_suction, t_dis=t_dis,
                t_liquid=t_liq, mdot=mdot, capacity=capacity,
                power=power, cop=capacity/power, running=True,
                power_comp=power_comp, power_fans=power_fans,
                q_cond=capacity+power_comp*ETA_MOTOR, ratio=ratio, eta_v=eta_v, rho_s=rho_s,
                x4=x4, h1=h1, h2=h2, h3=h3, h4=h4, ref=ref, source=_source(ref), **extra)


def comparar(st, sano):
    """Síntomas medidos frente al mismo equipo sano en las mismas condiciones
    (lo que el técnico compara con la tabla del fabricante). Lista de (texto, sube)."""
    if not (st["running"] and sano and sano["running"]):
        return []
    psig = lambda b: (b-P_ATM)*14.504
    out = []
    for nombre, dif, umbral, unidad in (
            ("Baja", psig(st["p_low"])-psig(sano["p_low"]), 7, "psig"),
            ("Alta", psig(st["p_high"])-psig(sano["p_high"]), 18, "psig"),
            ("SH", st["sh"]-sano["sh"], 2.5, "K"),
            ("SC", st["sc"]-sano["sc"], 2.0, "K"),
            ("Descarga", st["t_dis"]-sano["t_dis"], 5, "K"),
            ("Capacidad", (st["capacity"]/sano["capacity"]-1)*100, 7, "%"),
            ("Potencia", (st["power"]/sano["power"]-1)*100, 7, "%")):
        if abs(dif) >= umbral:
            out.append((f"{nombre} {'↑' if dif > 0 else '↓'} {abs(dif):.0f} {unidad}", dif > 0))
    return out


def diagnose(st, sano=None):
    """Mensajes didácticos según el estado del ciclo (límites según el refrigerante).
    Con `sano` (mismo equipo sin falla y en las mismas condiciones) agrega los síntomas."""
    if not st["running"]:
        return "Compresor detenido (consigna alcanzada). Presiones igualándose."
    R = ref_info(st.get("ref", DEFAULT_REF))
    msgs = []
    sint = comparar(st, sano)
    if sint:
        msgs.append("Frente al equipo sano: " + " · ".join(t for t, _ in sint))
    if st["t_dis"] > R["descarga_alarma"]:
        msgs.append(f"⚠ Temperatura de descarga alta (>{R['descarga_alarma']:.0f} °C con {R['nombre']}): "
                    "riesgo para el aceite.")
    if st["sh"] < 2:
        msgs.append("⚠ Sobrecalentamiento bajo (<2 K): riesgo de retorno de líquido.")
    elif st["sh"] > 12:
        msgs.append("⚠ Sobrecalentamiento alto (>12 K): evaporador subalimentado "
                    "(EEV muy cerrada, falta de carga o restricción).")
    if st["p_high"] > 40:
        msgs.append("⚠ Alta presión elevada (>40 bar abs): revisar ventilador/condensador.")
    if st["tev"] < 0:
        msgs.append("⚠ Evaporación bajo 0 °C: riesgo de escarcha en el evaporador.")
    return "\n".join(msgs) if msgs else "✔ Funcionamiento dentro de rangos normales."


# ---------------------------------------------------------------------------
# Vista 3D
#   Ejes: x a lo largo de la pared, y>0 interior de la casa, y<0 exterior, z hacia arriba.
# ---------------------------------------------------------------------------
def box_mesh():
    """Cubo unitario centrado en el origen (pyqtgraph no trae MeshData.cube)."""
    v = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return gl.MeshData(vertexes=v, faces=f)


def _band_coords(h, r, cell, k=6):
    """Coordenadas de malla de -h a h: finas en las franjas curvas (radio r) y regulares al centro."""
    inner = h - r
    mid = np.linspace(-inner, inner, max(2, int(round(2*inner/cell)) + 1))
    return np.unique(np.round(np.concatenate([np.linspace(-h, -inner, k), mid, np.linspace(inner, h, k)]), 6))


def rounded_box(center, size, r, faces=("+x", "-x", "+y", "-y", "+z", "-z"), hole=None, cell=0.05):
    """Caja con aristas redondeadas (radio r), solo con las caras pedidas.
    hole = (cx, cz, R): abertura circular en la cara -y (frente con ventilador), en coordenadas del mundo.
    Las normales se calculan exactas para que la luz se vea suave en las curvas."""
    c = np.array(center, float); h = np.array(size, float)/2; r = min(r, h.min()*0.95)
    inner = h - r
    verts, norms, tris = [], [], []
    for f in faces:
        a = "xyz".index(f[1]); s = 1.0 if f[0] == "+" else -1.0
        b, d = [i for i in range(3) if i != a]
        ub, ud = _band_coords(h[b], r, cell), _band_coords(h[d], r, cell)
        P = np.zeros((len(ub), len(ud), 3)); P[..., a] = s*h[a]
        P[..., b] = ub[:, None]; P[..., d] = ud[None, :]
        Q = np.clip(P, -inner, inner); N = P - Q
        N /= np.linalg.norm(N, axis=2, keepdims=True)
        W = c + Q + r*N
        base = sum(len(v) for v in verts)
        verts.append(W.reshape(-1, 3)); norms.append(N.reshape(-1, 3))
        nd = len(ud)
        for i in range(len(ub)-1):
            for j in range(nd-1):
                if hole is not None and f == "-y":
                    m = (W[i, j] + W[i+1, j+1])/2
                    if (m[0]-hole[0])**2 + (m[2]-hole[1])**2 < hole[2]**2:
                        continue
                k0 = base + i*nd + j
                tris += [[k0, k0+nd, k0+nd+1], [k0, k0+nd+1, k0+1]]
    md = gl.MeshData(vertexes=np.concatenate(verts), faces=np.array(tris))
    md._vertexNormals = np.concatenate(norms).astype(np.float32)   # normales exactas (evita el cálculo lento)
    return md


def ring_mesh(cx, y, cz, r0, r1, n=64):
    """Anillo plano (bisel de la abertura del ventilador) en el plano XZ."""
    verts, faces = [], []
    for k in range(n):
        t = 2*math.pi*k/n
        verts += [(cx + r0*math.cos(t), y, cz + r0*math.sin(t)), (cx + r1*math.cos(t), y, cz + r1*math.sin(t))]
        a, b = 2*k, 2*((k+1) % n)
        faces += [[a, a+1, b+1], [a, b+1, b]]
    md = gl.MeshData(vertexes=np.array(verts), faces=np.array(faces))
    md._vertexNormals = np.tile([0.0, -1.0, 0.0], (len(verts), 1)).astype(np.float32)
    return md


# Sombreado suave para las carcasas: luz ambiente alta + luz difusa desde arriba a la izquierda,
# de ambas caras (las carcasas pueden verse desde dentro en modo Rayos X).
CASE_SHADER = glsh.ShaderProgram("erp_carcasa", [
    glsh.VertexShader("""
        uniform mat4 u_mvp;
        uniform mat3 u_normal;
        attribute vec4 a_position;
        attribute vec3 a_normal;
        attribute vec4 a_color;
        varying vec4 v_color;
        varying vec3 v_normal;
        void main() {
            v_normal = normalize(u_normal * a_normal);
            v_color = a_color;
            gl_Position = u_mvp * a_position;
        }
    """),
    glsh.FragmentShader("""
        #ifdef GL_ES
        precision mediump float;
        #endif
        varying vec4 v_color;
        varying vec3 v_normal;
        void main() {
            vec3 n = normalize(v_normal);
            float d1 = abs(dot(n, normalize(vec3(-0.45, 0.75, 0.50))));
            float d2 = abs(dot(n, normalize(vec3(0.60, -0.20, 0.75))));
            float l = 0.50 + 0.38*d1 + 0.14*d2;
            gl_FragColor = vec4(min(v_color.rgb*l, vec3(1.0)), v_color.a);
        }
    """),
])


def blades_mesh(n=4, r_in=0.10, r_out=0.52, width=0.30):
    """Aspas de ventilador axial en el plano XZ (eje de giro = Y)."""
    verts, faces = [], []
    for b in range(n):
        a = 2*math.pi*b/n
        pts = []
        for r, da, dy in ((r_in, -width*0.6, -0.04), (r_in, width*0.6, 0.04),
                          (r_out, width, 0.06), (r_out, -width*0.3, -0.06)):
            pts.append((r*math.cos(a+da), dy, r*math.sin(a+da)))
        k = len(verts); verts += pts
        faces += [[k, k+1, k+2], [k, k+2, k+3]]
    # buje
    hub = gl.MeshData.cylinder(rows=1, cols=16, radius=[0.12, 0.12], length=0.12)
    hv = hub.vertexes(); hv = np.c_[hv[:, 0], hv[:, 2]-0.06, hv[:, 1]]
    k = len(verts); verts += hv.tolist(); faces += (hub.faces()+k).tolist()
    return gl.MeshData(vertexes=np.array(verts), faces=np.array(faces))


def serpentine(x0, x1, y, z0, z1, passes, n=10):
    """Serpentín: pasadas horizontales alternadas entre x0 y x1, de z0 a z1, con curvas."""
    pts = []
    for i in range(passes):
        z = z0 + (z1-z0)*i/(passes-1)
        a, b = (x0, x1) if i % 2 == 0 else (x1, x0)
        pts += [(a, y, z), (b, y, z)]
        if i < passes-1:  # codo semicircular
            zn = z0 + (z1-z0)*(i+1)/(passes-1)
            r = (zn-z)/2; sgn = 1 if b > a else -1
            for k in range(1, n):
                t = math.pi*k/n
                pts.append((b + sgn*r*math.sin(t)*0.6, y, z + r - r*math.cos(t)))
    return pts


def circle(cx, y, cz, r, n=48):
    return [(cx + r*math.cos(2*math.pi*k/n), y, cz + r*math.sin(2*math.pi*k/n)) for k in range(n+1)]


def lerp_colors(c0, c1, n):
    c0, c1 = np.array(c0, float), np.array(c1, float)
    return np.array([c0 + (c1-c0)*k/max(1, n-1) for k in range(n)])


# Estándar ERP: rojo descarga, amarillo líquido, celeste lado de baja.
C_HOT = (0.95, 0.16, 0.12, 1)     # gas de descarga (rojo)
C_LIQ = (1.00, 0.86, 0.10, 1)     # líquido de alta (amarillo)
C_MIX = (0.62, 0.90, 1.00, 1)     # mezcla fría tras la EEV (celeste claro)
C_SUC = (0.13, 0.62, 0.95, 1)     # gas de succión (celeste ERP)

# Geometría
COMP_XY = (1.10, -1.85)
COMP_R, COMP_H, COMP_Z0 = 0.28, 0.80, 0.12
EEV_C = (1.15, -1.45, 0.70)
FAN_C = (-0.55, -2.22, 0.78)
LOUVER = (0.0, 0.80, 2.22)

COND_COIL = serpentine(0.40, -1.50, -1.40, 1.30, 0.25, 8)
EVAP_COIL = serpentine(1.25, -1.25, 0.40, 2.30, 2.90, 6)

SECTIONS = [  # (nombre, puntos, color inicio, color fin) en el sentido del flujo
    ("descarga", [(1.10, -1.85, 0.95), (1.10, -1.85, 1.30), (0.40, -1.40, 1.30)], C_HOT, C_HOT),
    ("condensador", COND_COIL, C_HOT, C_LIQ),
    ("liquido", [COND_COIL[-1], (0.75, -1.40, 0.25), (0.75, -1.45, 0.70), (1.00, -1.45, 0.70)], C_LIQ, C_LIQ),
    ("eev", [(1.00, -1.45, 0.70), (1.30, -1.45, 0.70)], C_LIQ, C_MIX),
    ("linea_fria", [(1.30, -1.45, 0.70), (1.55, -1.45, 0.70), (1.55, -0.35, 0.70),
                    (1.55, -0.35, 2.30), (1.55, 0.40, 2.30), EVAP_COIL[0]], C_MIX, C_MIX),
    ("evaporador", EVAP_COIL, C_MIX, C_SUC),
    ("succion", [EVAP_COIL[-1], (1.80, 0.40, 2.90), (1.80, -0.45, 2.90), (1.80, -0.45, 1.10),
                 (1.42, -1.30, 1.10), (1.42, -1.62, 1.10), (1.42, -1.62, 0.72)], C_SUC, C_SUC),
]

# Posición de las etiquetas 3D (esquina inferior izquierda del texto)
LBL = {
    "interior":  (-1.6, 0.95, 3.15),
    "exterior":  (-1.7, -2.3, 1.92),
    "pared":     (-2.9, 0.05, 3.7),
    "compresor": (0.75, -2.45, -0.05),
    "descarga":  (2.35, -2.30, 1.30),
    "eev":       (2.35, -2.30, 0.92),
    "liquido":   (2.35, -2.30, 0.52),
    "succion":   (2.05, -0.45, 1.75),
    "mezcla":    (2.05, -0.35, 2.25),
    "ambiente":  (-3.3, 1.3, 1.35),
    "aire_ext":  (-2.6, -3.6, 0.6),
}
# Posiciones distintas en algunas cámaras (desde adentro el eje x se ve invertido; desde arriba no hay altura)
LBL_VISTA = {
    "Interior": {"interior": (1.5, 0.95, 3.22), "ambiente": (1.2, 1.4, 1.70)},
    "Superior": {"descarga": (2.35, -1.45, 1.30), "eev": (2.35, -1.95, 0.92), "liquido": (2.35, -2.45, 0.52),
                 "exterior": (-1.7, -2.75, 1.50), "compresor": (0.9, -3.05, 0.0),
                 "ambiente": (-3.3, 1.9, 1.35), "succion": (2.05, -0.75, 1.75), "mezcla": (2.05, -0.20, 2.25)},
}
# Línea guía: etiqueta -> punto que mide (dentro de la unidad exterior)
LEADERS = {
    "descarga": (1.10, -1.85, 1.25),
    "eev":      (EEV_C[0], EEV_C[1], EEV_C[2]),
    "liquido":  (0.75, -1.42, 0.40),
}

VIEWS = {
    "General": dict(center=(0.1, -0.6, 1.4), distance=10.5, elevation=20, azimuth=-62),
    "Exterior": dict(center=(0.1, -1.8, 0.8), distance=6.5, elevation=20, azimuth=-105),
    "Interior": dict(center=(0.0, 0.6, 2.3), distance=6.0, elevation=10, azimuth=62),
    "Superior": dict(center=(0.1, -0.6, 1.2), distance=11.0, elevation=80, azimuth=-90),
}


class MiniSplit3D(gl.GLViewWidget):
    N_REF = 90       # partículas de refrigerante
    N_AIR = 60       # partículas de aire por unidad
    picked = Signal(str)   # clave del equipo clicado

    def __init__(self):
        super().__init__()
        self.setBackgroundColor((14, 24, 36, 255))
        self.auto_rotate = False
        self.state = dict(hz=60, running=True, fan_in=70, fan_out=70, eev=55,
                          st=None, indoor=30, outdoor=35, setpoint=24)
        self.phase = 0.0; self.fan_angle = 0.0; self.air_phase = 0.0
        self.casing = []          # (item, rgb, tipo) paneles con transparencia regulable
        self.current_view = "General"
        self.selected = None; self._press = None; self.glow_t = 0.0

        # Piso y pared
        grid = gl.GLGridItem(); grid.setSize(14, 10); grid.setSpacing(0.5, 0.5)
        grid.setColor((80, 110, 130, 90)); self.addItem(grid)
        self._box((0, -1.5, -0.01), (6, 4.5, 0.02), (0.10, 0.16, 0.20, 1.0), edges=False, opaque=True)   # vereda exterior
        self._box((0, 1.6, -0.01), (6, 3.0, 0.02), (0.20, 0.16, 0.13, 1.0), edges=False, opaque=True)    # piso interior
        self.wall = self._box((0, 0.05, 1.8), (6, 0.20, 3.6), (0.55, 0.60, 0.66, 0.16), depth=15)        # pared (se dibuja tras las carcasas)

        # Unidad exterior: base, carcasa, divisor, compresor, EEV, ventilador, rejilla, serpentín
        # Patas de apoyo (rieles) en lugar de una losa plana
        for fx in (-1.25, 1.25):
            self._box((fx, -1.8, 0.04), (0.20, 1.12, 0.08), (0.16, 0.18, 0.20, 1), edges=False, opaque=True)
        # Carcasa con aristas redondeadas: techo, lateral derecho, fondo y frente con abertura del ventilador;
        # el lateral izquierdo y la parte trasera son rejillas del serpentín (más transparentes).
        body_c, body_s = (0, -1.8, 0.80), (3.4, 1.0, 1.44)
        shell = (0.90, 0.91, 0.89)
        self._shell(rounded_box(body_c, body_s, 0.09, faces=("+z", "+x", "-z", "-y"),
                                hole=(FAN_C[0], FAN_C[2], 0.60)), shell, "solid")
        guard = (0.55, 0.62, 0.60)
        self._shell(rounded_box(body_c, body_s, 0.09, faces=("-x", "+y")), guard, "guard")
        bezel = (0.24, 0.27, 0.29)
        self._shell(ring_mesh(FAN_C[0], -2.312, FAN_C[2], 0.56, 0.68), bezel, "solid", depth=11)       # bisel del ventilador
        self._shell(rounded_box((1.715, -1.95, 1.08), (0.03, 0.34, 0.11), 0.014), bezel, "solid", depth=11)  # asa lateral
        self._shell(rounded_box((0.98, -2.312, 0.20), (1.20, 0.012, 0.05), 0.005), (0.72, 0.74, 0.74),
                    "solid", depth=11)                                                                    # zócalo frontal
        self._box((0.58, -1.8, 0.80), (0.03, 0.86, 1.26), (0.7, 0.75, 0.8, 0.18), edges=False, depth=9)  # divisor (dentro del radio de las aristas)
        # Tarjeta inverter con disipador y componentes
        self._box((1.12, -2.16, 1.28), (0.50, 0.03, 0.34), (0.08, 0.42, 0.24, 1), opaque=True, edges=False)
        self._box((0.98, -2.12, 1.30), (0.16, 0.08, 0.16), (0.70, 0.72, 0.75, 1), opaque=True)                 # disipador
        for dx, dz in ((1.18, 1.38), (1.28, 1.20), (1.18, 1.18)):
            self._box((dx, -2.13, dz), (0.07, 0.03, 0.06), (0.05, 0.05, 0.07, 1), opaque=True, edges=False)
        self._cylinder((1.30, -2.10, 1.32), 0.035, 0.10, (0.15, 0.25, 0.65, 1), axis="y")                      # condensador electrolítico
        # Válvulas de servicio (bronce) en la parte trasera
        for vx, vz in ((1.55, 0.70), (1.42, 1.10)):
            self._cylinder((vx, -1.40, vz), 0.06, 0.16, (0.80, 0.60, 0.25, 1), axis="y")
        steel = (0.42, 0.47, 0.52, 1)
        self._cylinder((COMP_XY[0], COMP_XY[1], COMP_Z0), COMP_R, COMP_H, steel)
        self._sphere((COMP_XY[0], COMP_XY[1], COMP_Z0+COMP_H), COMP_R, steel)
        self._cylinder((COMP_XY[0], COMP_XY[1], COMP_Z0-0.02), COMP_R+0.04, 0.06, (0.2, 0.2, 0.22, 1))  # base
        self._cylinder((1.42, -1.62, 0.20), 0.09, 0.50, (0.30, 0.34, 0.38, 1))                          # acumulador
        self._sphere((1.42, -1.62, 0.70), 0.09, (0.30, 0.34, 0.38, 1))
        self._line([(1.42, -1.62, 0.25), (1.42, -1.62, 0.15), (1.30, -1.75, 0.30)], C_SUC, 4)
        self.eev_item = self._cylinder((EEV_C[0]-0.12, EEV_C[1], EEV_C[2]), 0.09, 0.26,
                                       (0.80, 0.62, 0.30, 1), axis="x")
        self._cylinder((EEV_C[0], EEV_C[1], EEV_C[2]+0.05), 0.05, 0.22, (0.85, 0.85, 0.88, 1))         # bobina EEV
        self.fan_blades = gl.GLMeshItem(meshdata=blades_mesh(), smooth=False, drawEdges=True,
                                        edgeColor=(0.9, 0.95, 1.0, 0.8),
                                        color=(0.45, 0.55, 0.62, 0.95), glOptions="translucent")
        self.addItem(self.fan_blades)
        for r in (0.25, 0.42, 0.58):
            self._line(circle(FAN_C[0], -2.31, FAN_C[2], r), (0.75, 0.8, 0.85, 0.6), 1.5)
        for k in range(8):
            a = math.pi*k/8
            self._line([(FAN_C[0]-0.58*math.cos(a), -2.31, FAN_C[2]-0.58*math.sin(a)),
                        (FAN_C[0]+0.58*math.cos(a), -2.31, FAN_C[2]+0.58*math.sin(a))], (0.75, 0.8, 0.85, 0.45), 1)
        for x in np.linspace(-1.5, 0.4, 20):   # aletas del condensador
            self._line([(x, -1.36, 0.20), (x, -1.36, 1.36)], (0.55, 0.75, 0.65, 0.35), 1)

        # Unidad interior: carcasa, frente, deflector, ventilador tangencial, aletas
        white = (0.95, 0.96, 0.97)
        self._shell(rounded_box((0, 0.47, 2.60), (3.0, 0.55, 0.85), 0.14), white, "solid")
        self._shell(rounded_box((0, 0.752, 2.73), (2.84, 0.02, 0.56), 0.009), (0.99, 0.99, 1.0), "solid", depth=11)  # panel frontal
        self._shell(rounded_box((0.80, 0.765, 2.80), (0.40, 0.01, 0.15), 0.004), (0.10, 0.17, 0.24), "solid", depth=12)  # display
        self.louver = self._box(LOUVER, (2.6, 0.22, 0.03), (0.85, 0.9, 0.95, 0.9), rot=(-30, 1, 0, 0))
        self._cylinder((-1.3, 0.62, 2.33), 0.10, 2.6, (0.35, 0.42, 0.48, 1), axis="x")
        for x in np.linspace(-1.25, 1.25, 26):
            self._line([(x, 0.37, 2.25), (x, 0.37, 2.95)], (0.6, 0.8, 0.95, 0.30), 1)
        self.display = self._label("24.0 °C", (1.02, 0.80, 2.75), size=11, color=(120, 230, 255, 255))  # sobre el display

        # Tuberías y serpentines
        self.loop = []
        self.loop_cols = []
        for name, pts, c0, c1 in SECTIONS:
            width = 3 if name in ("condensador", "evaporador") else 6
            cols = lerp_colors(c0, c1, len(pts))
            self._line(pts, cols, width)
            self.loop += pts if not self.loop else pts[1:]
            self.loop_cols += cols.tolist() if not self.loop_cols else cols[1:].tolist()
        self.loop = np.array(self.loop, float); self.loop_cols = np.array(self.loop_cols)
        seg = np.linalg.norm(np.diff(self.loop, axis=0), axis=1)
        self.loop_s = np.concatenate([[0], np.cumsum(seg)]) / seg.sum()

        self.ref = gl.GLScatterPlotItem(pos=np.zeros((self.N_REF, 3)), size=8, pxMode=True)
        self.ref.setGLOptions("translucent"); self.ref.setDepthValue(1); self.addItem(self.ref)
        self.air_in = gl.GLScatterPlotItem(pos=np.zeros((self.N_AIR, 3)), size=6, pxMode=True)
        self.air_out = gl.GLScatterPlotItem(pos=np.zeros((self.N_AIR, 3)), size=6, pxMode=True)
        for it in (self.air_in, self.air_out):
            it.setGLOptions("additive"); it.setDepthValue(21); self.addItem(it)
        rng = np.random.default_rng(7)
        self.air_seed = rng.random((self.N_AIR, 3))

        # Etiquetas
        # Las lecturas de la unidad exterior van fuera de la carcasa, a la derecha, con una línea guía
        # hacia el punto que miden (así no se pisan con el equipo ni entre ellas).
        L = self.lbl_items = {}
        L["interior"] = self._label("UNIDAD INTERIOR · EVAPORADOR", LBL["interior"], size=10, color=(140, 220, 255, 255))
        L["exterior"] = self.lbl_cond = self._label("UNIDAD EXTERIOR · CONDENSADOR", LBL["exterior"], size=10,
                                                    color=(140, 255, 180, 255))
        L["pared"] = self._label("PARED", LBL["pared"], size=8, color=(170, 180, 190, 255))
        L["compresor"] = self.lbl_comp = self._label("COMPRESOR", LBL["compresor"], size=9, color=(255, 255, 255, 255))
        L["eev"] = self.lbl_eev = self._label("EEV", LBL["eev"], size=9, color=(255, 225, 90, 255))
        L["descarga"] = self.lbl_dis = self._label("", LBL["descarga"], size=8, color=(255, 110, 95, 255))
        L["liquido"] = self.lbl_liq = self._label("", LBL["liquido"], size=8, color=(255, 225, 80, 255))
        L["succion"] = self.lbl_suc = self._label("", LBL["succion"], size=8, color=(90, 185, 255, 255))
        L["mezcla"] = self.lbl_cold = self._label("", LBL["mezcla"], size=8, color=(170, 230, 255, 255))
        L["ambiente"] = self.lbl_in = self._label("", LBL["ambiente"], size=9, color=(160, 230, 255, 255))
        L["aire_ext"] = self.lbl_out = self._label("", LBL["aire_ext"], size=9, color=(255, 180, 130, 255))
        self.leader_items = {k: self._line([LBL[k], tgt], (0.85, 0.92, 1.0, 0.45), 1) for k, tgt in LEADERS.items()}
        self.leaders = list(self.leader_items.values())
        self.outdoor_labels = [self.lbl_comp, self.lbl_eev, self.lbl_dis, self.lbl_liq, self.lbl_out,
                               self.lbl_cond, self.lbl_suc, self.lbl_cold] + self.leaders
        # Resaltado del equipo seleccionado (se ve a través de la carcasa)
        self.glow = gl.GLMeshItem(meshdata=box_mesh(), smooth=False, drawEdges=True,
                                  color=(1.0, 0.85, 0.2, 0.10), edgeColor=(1.0, 0.85, 0.2, 1.0),
                                  glOptions="additive")
        self.glow.setDepthValue(60); self.glow.setVisible(False); self.addItem(self.glow)
        self.set_casing(15)
        self.set_view("General")

    # ---- helpers de construcción ----
    def _box(self, pos, size, color, edges=True, opaque=False, depth=0, rot=None):
        item = gl.GLMeshItem(meshdata=box_mesh(), smooth=False, drawFaces=True, drawEdges=edges,
                             color=color, edgeColor=(0.75, 0.88, 0.95, 0.55),
                             glOptions="opaque" if opaque else "translucent")
        item.scale(*size)
        if rot:
            item.rotate(*rot)
        item.translate(*pos); item.setDepthValue(depth)
        self.addItem(item); return item

    def _panel(self, item, rgb, kind):
        self.casing.append((item, rgb, kind)); return item

    def _shell(self, md, rgb, kind, depth=10):
        """Pieza de carcasa con sombreado suave y transparencia regulable (Rayos X <-> Real)."""
        item = gl.GLMeshItem(meshdata=md, smooth=True, drawEdges=False, shader=CASE_SHADER,
                             color=tuple(rgb) + (1,), glOptions="translucent")
        item.setDepthValue(depth); self.addItem(item)
        return self._panel(item, rgb, kind)

    def _cylinder(self, base, r, h, color, axis="z"):
        md = gl.MeshData.cylinder(rows=1, cols=28, radius=[r, r], length=h)
        item = gl.GLMeshItem(meshdata=md, smooth=True, shader="shaded", color=color, glOptions="opaque")
        if axis == "x":
            item.rotate(90, 0, 1, 0)
        elif axis == "y":
            item.rotate(90, 1, 0, 0)
        item.translate(*base); self.addItem(item); return item

    def _sphere(self, c, r, color):
        item = gl.GLMeshItem(meshdata=gl.MeshData.sphere(rows=12, cols=24, radius=r), smooth=True,
                             shader="shaded", color=color, glOptions="opaque")
        item.translate(*c); self.addItem(item); return item

    def _line(self, pts, color, width):
        item = gl.GLLinePlotItem(pos=np.array(pts, float), color=color, width=width,
                                 antialias=True, mode="line_strip")
        self.addItem(item); return item

    def _label(self, text, pos, size=9, color=(255, 255, 255, 255)):
        f = QFont("Segoe UI", size); f.setBold(True)
        item = gl.GLTextItem(pos=pos, text=text, color=color, font=f)
        item.setDepthValue(100)  # dibujar al final para que paredes/carcasas no tapen el texto
        self.addItem(item); return item

    # ---- carcasa: 0 = rayos X, 100 = aspecto real ----
    def set_casing(self, pct):
        a = 0.06 + 0.94*pct/100.0
        for item, rgb, kind in self.casing:
            alpha = a if kind == "solid" else min(a, 0.32)
            item.setColor(tuple(rgb) + (alpha,))

    # ---- selección de equipos ----
    def highlight(self, key):
        self.selected = key
        if key is None or key not in EQUIPOS:
            self.glow.setVisible(False); return
        _, c, size, _ = EQUIPOS[key]
        if c is None:                      # fichas sin equipo físico (p. ej. refrigerante)
            self.glow.setVisible(False); return
        self.glow.resetTransform(); self.glow.scale(*size); self.glow.translate(*c)
        self.glow.setVisible(True)

    def _project(self, p):
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        region = (0, 0, int(w*dpr), int(h*dpr))
        try:
            proj = self.projectionMatrix(region, region)
        except TypeError:
            proj = self.projectionMatrix()
        v = (proj * self.viewMatrix()).map(QVector3D(*p))
        if not -1.0 <= v.z() <= 1.0:
            return None
        return (v.x()+1)/2*w, (1-v.y())/2*h

    def pick(self, x, y):
        best, dist = None, 70.0
        for key, (_, _, _, anchor) in EQUIPOS.items():
            if anchor is None:
                continue
            if self.current_view == "Interior" and anchor[1] < 0:
                continue
            pt = self._project(anchor)
            if pt is None:
                continue
            d = math.hypot(pt[0]-x, pt[1]-y)
            if d < dist:
                best, dist = key, d
        return best

    def mousePressEvent(self, ev):
        self._press = ev.position()
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        super().mouseReleaseEvent(ev)
        if self._press is not None and ev.button() == Qt.LeftButton:
            d = ev.position() - self._press
            if abs(d.x()) + abs(d.y()) < 5:
                key = self.pick(ev.position().x(), ev.position().y())
                if key:
                    self.picked.emit(key)
        self._press = None

    # ---- cámara ----
    def set_view(self, name):
        self.current_view = name
        v = VIEWS[name]
        self.opts["center"] = pg.Vector(*v["center"])
        self.setCameraPosition(distance=v["distance"], elevation=v["elevation"], azimuth=v["azimuth"])
        # Pared casi opaca vista desde dentro de la casa, transparente desde fuera/arriba.
        alpha = {"Interior": 0.88, "Exterior": 0.30}.get(name, 0.16)
        self.wall.setColor((0.55, 0.60, 0.66, alpha) if name != "Interior" else (0.78, 0.74, 0.68, alpha))
        # Algunas etiquetas cambian de lugar según la cámara para no salirse de la vista ni juntarse.
        pos = {k: LBL_VISTA.get(name, {}).get(k, p) for k, p in LBL.items()}
        for k, item in self.lbl_items.items():
            item.setData(pos=pos[k])
        # Sobre la pared clara (vista Interior) el texto celeste no se lee: se usa el azul ERP.
        dark = name == "Interior"
        self.lbl_items["interior"].setData(color=(16, 60, 107, 255) if dark else (140, 220, 255, 255))
        self.lbl_items["ambiente"].setData(color=(16, 60, 107, 255) if dark else (160, 230, 255, 255))
        for k, item in self.leader_items.items():
            item.setData(pos=np.array([pos[k], LEADERS[k]], float))
        for l in self.outdoor_labels:
            l.setVisible(name != "Interior")
        self.air_out.setVisible(name != "Interior")
        self.lbl_in.setVisible(name != "Exterior")

    # ---- estado y animación ----
    def set_state(self, **kw):
        self.state.update(kw)
        s, st = self.state, self.state["st"]
        self.display.setData(text=f"{s['indoor']:.1f} °C")
        self.lbl_in.setData(text=f"AMBIENTE {s['indoor']:.1f} °C  ·  consigna {s['setpoint']:.1f} °C")
        self.lbl_out.setData(text=f"AIRE EXTERIOR {s['outdoor']:.1f} °C")
        self.lbl_comp.setData(text=f"COMPRESOR {s['hz']:.0f} Hz" if s["running"] else "COMPRESOR  OFF")
        if st:
            self.lbl_cond.setData(text=f"UNIDAD EXTERIOR · CONDENSADOR · {ref_info(st.get('ref'))['nombre']}")
        self.lbl_eev.setData(text=f"EEV {s['eev']:.0f} %")
        if st and st["running"]:
            psig = lambda p: (p-P_ATM)*14.504
            self.lbl_dis.setData(text=f"DESCARGA {st['t_dis']:.0f} °C · {psig(st['p_high']):.0f} psig")
            self.lbl_liq.setData(text=f"LÍQUIDO {st['t_liquid']:.0f} °C  (SC {st['sc']:.1f} K)")
            self.lbl_suc.setData(text=f"SUCCIÓN {st['t_suction']:.1f} °C · {psig(st['p_low']):.0f} psig  (SH {st['sh']:.1f} K)")
            self.lbl_cold.setData(text=f"MEZCLA {st['tev']:.1f} °C")
        else:
            for l in (self.lbl_dis, self.lbl_liq, self.lbl_suc, self.lbl_cold):
                l.setData(text="")

    def tick(self, dt):
        s = self.state
        on = s["running"]
        if self.auto_rotate:
            self.orbit(12*dt, 0)
        if self.glow.visible():
            self.glow_t += dt
            k = 0.5 + 0.5*math.sin(self.glow_t*4)
            self.glow.setColor((1.0, 0.85, 0.2, 0.02 + 0.06*k))
        # Refrigerante: velocidad proporcional a la frecuencia del compresor
        if on:
            self.phase += dt*0.035*(s["hz"]/60.0)
        t = (np.arange(self.N_REF)/self.N_REF + self.phase) % 1.0
        idx = np.clip(np.searchsorted(self.loop_s, t, side="right")-1, 0, len(self.loop)-2)
        f = ((t-self.loop_s[idx])/(self.loop_s[idx+1]-self.loop_s[idx]))[:, None]
        pos = self.loop[idx]*(1-f) + self.loop[idx+1]*f
        cols = self.loop_cols[idx]*(1-f) + self.loop_cols[idx+1]*f
        cols[:, 3] = 1.0 if on else 0.35
        self.ref.setData(pos=pos, color=cols)

        # Ventilador exterior girando
        fan_speed = s["fan_out"]/100.0 if on else 0.0
        self.fan_angle = (self.fan_angle + dt*900*fan_speed) % 360
        self.fan_blades.resetTransform()
        self.fan_blades.rotate(self.fan_angle, 0, 1, 0)
        self.fan_blades.translate(*FAN_C)

        # Flujo de aire
        self.air_phase += dt*0.45
        a = self.air_seed
        # Interior: aire frío sale por el deflector hacia la sala
        k_in = (a[:, 0] + self.air_phase*(0.4+0.6*s["fan_in"]/100)) % 1.0
        p_in = np.c_[(a[:, 1]-0.5)*2.5 + (a[:, 2]-0.5)*0.4*k_in,
                     LOUVER[1] + 0.1 + 1.8*k_in,
                     LOUVER[2] - 0.05 - 1.1*k_in**1.3 + (a[:, 2]-0.5)*0.25]
        c_in = np.zeros((self.N_AIR, 4))
        c_in[:] = (0.45, 0.85, 1.0, 1) if on else (0.6, 0.6, 0.6, 1)
        c_in[:, 3] = (1-k_in)*0.55
        self.air_in.setData(pos=p_in, color=c_in)
        # Exterior: aire caliente expulsado por el ventilador
        k_out = (a[:, 1] + self.air_phase*(0.3+0.9*fan_speed)) % 1.0
        ang = a[:, 0]*2*math.pi; rad = a[:, 2]*0.5
        p_out = np.c_[FAN_C[0] + np.cos(ang)*rad*(1+k_out),
                      FAN_C[1] - 0.15 - 2.0*k_out,
                      FAN_C[2] + np.sin(ang)*rad*(1+k_out) + 0.3*k_out]
        c_out = np.zeros((self.N_AIR, 4))
        c_out[:] = (1.0, 0.45, 0.20, 1)
        c_out[:, 3] = (1-k_out)*(0.6 if on else 0.0)*max(fan_speed, 0.2)
        self.air_out.setData(pos=p_out, color=c_out)


class Scene3DPanel(QWidget):
    """Vista 3D + barra de herramientas + leyenda + panel lateral plegable con fichas de equipos."""
    DRAWER_W = 380

    def __init__(self):
        super().__init__()
        self.ctx = None
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)
        bar = QHBoxLayout(); bar.setContentsMargins(6, 6, 6, 0)
        self.view = MiniSplit3D()
        bar.addWidget(QLabel("Cámara:"))
        for name in VIEWS:
            b = QPushButton(name); b.setFixedHeight(28)
            b.clicked.connect(lambda _=False, n=name: self.view.set_view(n))
            bar.addWidget(b)
        self.rot = QCheckBox("Girar")
        self.rot.toggled.connect(lambda v: setattr(self.view, "auto_rotate", v))
        bar.addWidget(self.rot)
        bar.addSpacing(16)
        bar.addWidget(QLabel("Carcasa:"))
        bx = QPushButton("Rayos X"); bx.setFixedHeight(28)
        self.casing = QSlider(Qt.Horizontal); self.casing.setRange(0, 100); self.casing.setValue(15)
        self.casing.setFixedWidth(110); self.casing.setToolTip("0 % = ver por dentro · 100 % = aspecto real")
        br = QPushButton("Real"); br.setFixedHeight(28)
        bx.clicked.connect(lambda: self.casing.setValue(0)); br.clicked.connect(lambda: self.casing.setValue(100))
        self.casing.valueChanged.connect(self.view.set_casing)
        bar.addWidget(bx); bar.addWidget(self.casing); bar.addWidget(br)
        bar.addStretch()
        self.btn_drawer = QPushButton("☰  Equipos"); self.btn_drawer.setFixedHeight(28)
        self.btn_drawer.setCheckable(True); self.btn_drawer.toggled.connect(self.toggle_drawer)
        bar.addWidget(self.btn_drawer)
        lay.addLayout(bar)

        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0)
        body.addWidget(self.view, 1)
        body.addWidget(self._build_drawer())
        lay.addLayout(body, 1)

        legend = QLabel(
            "<b>Refrigerante</b><br>"
            "<span style='color:#f2291f'>■</span> Gas caliente (descarga)<br>"
            "<span style='color:#ffdb1a'>■</span> Líquido de alta<br>"
            "<span style='color:#9ee6ff'>■</span> Mezcla fría (tras EEV)<br>"
            "<span style='color:#219ef2'>■</span> Gas de succión<br>"
            "<b>Aire</b><br>"
            "<span style='color:#73d9ff'>●</span> Aire frío a la sala<br>"
            "<span style='color:#ff7333'>●</span> Calor expulsado afuera", self.view)
        legend.setStyleSheet("background:rgba(10,20,30,190);border:1px solid #3d5a6e;"
                             "border-radius:6px;padding:8px;color:#dfeaf0;font-size:12px")
        legend.move(12, 12); legend.adjustSize()
        hint = QLabel("Clic en un equipo = ver su ficha · arrastrar = girar · rueda = zoom · "
                      "Ctrl+arrastrar = desplazar", self.view)
        hint.setStyleSheet("background:rgba(10,20,30,160);color:#9fc0d3;font-size:11px;"
                           "padding:4px 8px;border-radius:4px")
        hint.adjustSize(); self._hint = hint
        self.manifold = Manifold(self.view)      # empieza cerrado: solo la barra con las presiones
        self.manifold.cambio.connect(self._place_hint)
        self.view.picked.connect(self.show_equipment)

    def _build_drawer(self):
        d = QFrame(); d.setObjectName("drawer")
        d.setStyleSheet("#drawer{background:#111d28;border-left:1px solid #3d5a6e;}")
        d.setMaximumWidth(0); d.setMinimumWidth(0)
        d.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        v = QVBoxLayout(d); v.setContentsMargins(12, 10, 10, 10)
        head = QHBoxLayout()
        t = QLabel("FICHA DEL EQUIPO"); t.setStyleSheet("color:#8fd3ff;font-weight:700;letter-spacing:1px")
        close = QPushButton("✕"); close.setFixedSize(28, 28)
        close.clicked.connect(lambda: self.btn_drawer.setChecked(False))
        head.addWidget(t); head.addStretch(); head.addWidget(close); v.addLayout(head)
        self.combo = QComboBox()
        for key, (name, *_rest) in EQUIPOS.items():
            self.combo.addItem(name, key)
        self.combo.currentIndexChanged.connect(self._combo_changed)
        v.addWidget(self.combo)
        self.chk_glow = QCheckBox("Resaltar en la vista 3D"); self.chk_glow.setChecked(True)
        self.chk_glow.toggled.connect(lambda _: self._apply_highlight())
        v.addWidget(self.chk_glow)
        self.details = QLabel(); self.details.setWordWrap(True); self.details.setTextFormat(Qt.RichText)
        self.details.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.details.setStyleSheet("background:transparent;padding:2px 4px 8px 0")
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(self.details)
        sa.setStyleSheet("QScrollArea{border:0;background:transparent}")
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(sa, 1)
        self.drawer = d
        self.anim = QPropertyAnimation(d, b"maximumWidth", self)
        self.anim.setDuration(220); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        return d

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place_hint()

    def _place_hint(self):
        # Manifold abajo a la izquierda: a la derecha están las etiquetas de descarga, EEV y líquido.
        m = self.manifold
        m.set_escala(self.view.width()/1350)
        m.move(10, max(0, self.view.height() - m.height() - 10))
        if m.abierto:   # la ayuda va a la derecha del manifold abierto, o encima de la barra cerrada
            x, y = m.width() + 20, self.view.height() - self._hint.height() - 10
        else:
            x, y = 12, m.y() - self._hint.height() - 6
        self._hint.move(x, max(0, y))
        self._hint.setVisible(x + self._hint.width() + 10 < self.view.width())

    def toggle_drawer(self, open_):
        self.anim.stop()
        self.anim.setStartValue(self.drawer.width())
        self.anim.setEndValue(self.DRAWER_W if open_ else 0)
        self.drawer.setMinimumWidth(0)
        self.anim.start()
        self._apply_highlight()
        self.refresh()

    def show_equipment(self, key):
        i = self.combo.findData(key)
        if i >= 0:
            self.combo.setCurrentIndex(i)
        if not self.btn_drawer.isChecked():
            self.btn_drawer.setChecked(True)
        self._apply_highlight(); self.refresh()

    def _combo_changed(self, _):
        self._apply_highlight(); self.refresh()

    def _apply_highlight(self):
        on = self.btn_drawer.isChecked() and self.chk_glow.isChecked()
        self.view.highlight(self.combo.currentData() if on else None)

    def update_details(self, ctx):
        self.ctx = ctx
        self.manifold.set_data(ctx["st"])
        self._place_hint()
        if self.btn_drawer.isChecked():
            self.refresh()

    def refresh(self):
        if self.ctx is not None:
            self.details.setText(details_html(self.combo.currentData(), self.ctx))


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------
DEFAULTS = dict(indoor=30.0, outdoor=35.0, setpoint=24.0, hz=60.0, fan_out=70.0, fan_in=70.0, eev=55.0)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simulador Mini Split Inverter · Escuela de Refrigeración del Perú")
        if os.path.exists(resource_path("logo_erp.ico")):
            self.setWindowIcon(QIcon(resource_path("logo_erp.ico")))
        elif os.path.exists(resource_path("logo_erp.png")):
            self.setWindowIcon(QIcon(resource_path("logo_erp.png")))
        self.ref = DEFAULT_REF
        self.resize(1420, 900)
        self.__dict__.update(DEFAULTS)
        self.running = True
        self.integral = 0.0
        self.history = {k: deque(maxlen=240) for k in ("t", "temp", "hz", "power", "cap", "pl", "ph")}
        self.sim_time = 0.0
        self.energy_kwh = 0.0
        self.ref_marks = []
        self.falla, self.intensidad, self.oculta = None, 0.7, False
        self.modo_practica = False      # la falla solo se aplica en la pestaña "Práctica de diagnóstico"

        root = QWidget(); self.setCentralWidget(root)
        main = QVBoxLayout(root); main.setContentsMargins(0, 0, 0, 6)
        band = QFrame(); band.setObjectName("erpBand")
        band.setStyleSheet(f"#erpBand{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                           f"stop:0 {ERP_AZUL},stop:1 #0b2a4b);border-bottom:3px solid {ERP_CELESTE};}}"
                           "#erpBand QLabel{background:transparent;}")
        header = QHBoxLayout(band); header.setContentsMargins(14, 8, 16, 8); header.setSpacing(12)
        logo = QLabel()
        pix = QPixmap(resource_path("logo_erp.png"))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(58, 58, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            logo.setText("ERP"); logo.setStyleSheet("font-size:22px;font-weight:800;color:white")
        header.addWidget(logo)
        names = QVBoxLayout(); names.setSpacing(0)
        school = QLabel("ESCUELA DE REFRIGERACIÓN DEL PERÚ")
        school.setStyleSheet("color:#9fd4f5;font-size:11px;font-weight:700;letter-spacing:2px")
        title = QLabel("Simulador Mini Split Inverter  ·  Ciclo frigorífico 3D")
        title.setStyleSheet("font-size:22px;font-weight:700;color:#ffffff")
        names.addWidget(school); names.addWidget(title)
        header.addLayout(names); header.addStretch()
        self.ref_badge = QLabel()
        self.ref_badge.setStyleSheet(f"background:{ERP_CELESTE};color:white;font-weight:800;font-size:15px;"
                                     "padding:5px 12px;border-radius:5px")
        header.addWidget(self.ref_badge)
        self.falla_badge = QLabel(); self.falla_badge.hide()
        self.falla_badge.setStyleSheet("background:#ffc24b;color:#08131c;font-weight:800;font-size:13px;"
                                       "padding:5px 10px;border-radius:5px")
        header.addWidget(self.falla_badge)
        self.status = QLabel("simulación educativa")
        self.status.setStyleSheet("color:#bfe3fa;font-size:12px")
        header.addWidget(self.status)
        self.btn_actualizar = QPushButton("⟳  Actualizar"); self.btn_actualizar.setFixedHeight(30)
        self.btn_actualizar.setToolTip("Buscar actualizaciones: revisa en internet si hay una versión nueva del simulador")
        self.btn_actualizar.setStyleSheet("QPushButton{background:transparent;border:1px solid #2190d0;"
                                          "border-radius:5px;font-size:12px;padding:4px 10px;color:#cfe8f7}"
                                          "QPushButton:hover{background:#2190d0;color:white}")
        header.addWidget(self.btn_actualizar)
        main.addWidget(band)

        splitter = QSplitter(Qt.Horizontal); main.addWidget(splitter, 1)
        splitter.setContentsMargins(8, 0, 8, 0)
        controls = QWidget(); controls.setObjectName("controls")
        cl = QVBoxLayout(controls); cl.setContentsMargins(4, 4, 10, 4)
        cl.addWidget(self._refrigerant_box())
        cl.addWidget(self._control_box())
        cl.addWidget(self._measurement_box())
        self.diag = QLabel(""); self.diag.setWordWrap(True)
        dbox = QGroupBox("DIAGNÓSTICO"); QVBoxLayout(dbox).addWidget(self.diag)
        cl.addWidget(dbox)
        cl.addStretch()
        buttons = QHBoxLayout()
        self.run_btn = QPushButton("⏸ Pausar")
        self.reset_btn = QPushButton("Reiniciar")
        self.run_btn.clicked.connect(self.toggle_run); self.reset_btn.clicked.connect(self.reset)
        buttons.addWidget(self.run_btn); buttons.addWidget(self.reset_btn); cl.addLayout(buttons)
        # Panel con desplazamiento: en pantallas bajas (laptops, escala 125 %) los campos ya no se aplastan.
        scroll = QScrollArea(); scroll.setWidget(controls); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame); scroll.setMinimumWidth(350)
        # Panel izquierdo en dos pestañas: Simulador (informativo, equipo sano) y Práctica de diagnóstico.
        # La vista 3D y el manifold son los mismos; solo cambia el panel y si hay falla.
        self.modos = QTabWidget(); self.modos.setObjectName("modos")
        self.modos.addTab(scroll, "Simulador")
        self.modos.addTab(self._practice_page(), "Práctica de diagnóstico")
        self.modos.setMinimumWidth(370)
        self.modos.currentChanged.connect(self._modo_changed)
        splitter.addWidget(self.modos)

        right = QTabWidget()
        self.scene = Scene3DPanel(); self.view = self.scene.view; right.addTab(self.scene, "Vista 3D")
        self.graph = pg.GraphicsLayoutWidget()
        self.plot_temp = self.graph.addPlot(title="Temperatura ambiente y consigna · °C")
        self.plot_temp.addLegend(offset=(10, 5))
        self.curve_temp = self.plot_temp.plot(pen=pg.mkPen("#ffb347", width=2), name="Ambiente")
        self.curve_set = self.plot_temp.plot(pen=pg.mkPen("#4fc3f7", width=2, style=Qt.DashLine), name="Consigna")
        self.graph.nextRow()
        self.plot_power = self.graph.addPlot(title="Potencia eléctrica y capacidad · kW")
        self.plot_power.addLegend(offset=(10, 5))
        self.curve_power = self.plot_power.plot(pen=pg.mkPen("#81c784", width=2), name="Potencia")
        self.curve_cap = self.plot_power.plot(pen=pg.mkPen("#4dd0e1", width=2), name="Capacidad")
        self.graph.nextRow()
        self.plot_pressure = self.graph.addPlot(title="Presiones · bar abs")
        self.plot_pressure.addLegend(offset=(10, 5))
        self.curve_low = self.plot_pressure.plot(pen=pg.mkPen("#42a5f5", width=2), name="Baja")
        self.curve_high = self.plot_pressure.plot(pen=pg.mkPen("#ef5350", width=2), name="Alta")
        for p in (self.plot_temp, self.plot_power, self.plot_pressure):
            p.setLabel("bottom", "tiempo simulado (min)"); p.showGrid(x=True, y=True, alpha=0.2)
        right.addTab(self.graph, "Tendencias")
        splitter.addWidget(right); splitter.setSizes([380, 1040])
        splitter.setStretchFactor(0, 0); splitter.setStretchFactor(1, 1)

        self.timer = QTimer(); self.timer.timeout.connect(self.update_sim); self.timer.start(TICK_MS)
        # Animación 3D fluida (~33 fps), independiente del paso de simulación.
        self.anim = QTimer(); self.anim.timeout.connect(lambda: self.view.tick(ANIM_MS/1000)); self.anim.start(ANIM_MS)
        self.update_sim()
        # Aviso de actualización (solo en el .exe instalado; sin internet no muestra nada).
        self.actualizador = Actualizador(self)
        self.btn_actualizar.clicked.connect(self.actualizador.revisar_ahora)
        QTimer.singleShot(3000, self.actualizador.revisar)

    # ---- refrigerante ----
    def _refrigerant_box(self):
        box = QGroupBox("REFRIGERANTE")
        g = QGridLayout(box)
        self.ref_combo = QComboBox()
        for key, R in REFRIGERANTES.items():
            self.ref_combo.addItem(f"{R['nombre']}   ·   {R['seguridad']}", key)
        self.ref_combo.setToolTip("Cada opción simula un equipo de fábrica para ese refrigerante "
                                  "(misma capacidad nominal, ~12 000 BTU/h).")
        self.ref_info = QLabel(); self.ref_info.setWordWrap(True)
        self.ref_info.setStyleSheet("color:#a9c2d3;font-size:11px")
        g.addWidget(QLabel("Equipo para"), 0, 0); g.addWidget(self.ref_combo, 0, 1)
        g.addWidget(self.ref_info, 1, 0, 1, 2)
        self.ref_combo.currentIndexChanged.connect(self._ref_changed)
        self._ref_changed()
        return box

    def _ref_changed(self, *_):
        old = self.ref
        self.ref = self.ref_combo.currentData() or DEFAULT_REF
        R = ref_info(self.ref)
        self.ref_info.setText(
            f"PCG {R['gwp']} · carga ≈ {R['carga_kg']:.2f} kg · aceite {R['aceite']} · "
            f"compresor {R['desplazamiento']:.0f} cm³/rev")
        self.ref_badge.setText(R["nombre"])
        if old != self.ref and hasattr(self, "plot_temp"):
            # Marca vertical en las tendencias para comparar antes / después del cambio.
            for p in (self.plot_temp, self.plot_power, self.plot_pressure):
                line = pg.InfiniteLine(pos=self.sim_time/60, angle=90, movable=False,
                                       pen=pg.mkPen(ERP_CELESTE, width=1, style=Qt.DashLine),
                                       label=R["nombre"], labelOpts=dict(position=0.92, color="#9fd4f5"))
                p.addItem(line); self.ref_marks.append((p, line))

    # ---- controles ----
    def _control_box(self):
        box = QGroupBox("CONDICIONES Y MANDOS")
        g = QGridLayout(box)
        self.spin_indoor = self._spin(10, 40, self.indoor, 0.5)
        self.spin_outdoor = self._spin(15, 48, self.outdoor, 0.5)
        self.spin_set = self._spin(16, 30, self.setpoint, 0.5)
        for row, (name, w) in enumerate([("Temperatura interior", self.spin_indoor),
                                          ("Temperatura exterior", self.spin_outdoor),
                                          ("Consigna", self.spin_set)]):
            g.addWidget(QLabel(name), row, 0); g.addWidget(w, row, 1, 1, 2)
        self.sliders = {}
        specs = [("hz", "Compresor (Hz)", 20, 120), ("fan_out", "Vent. exterior (%)", 20, 100),
                 ("fan_in", "Vent. interior (%)", 20, 100), ("eev", "Válvula EEV (%)", 10, 100)]
        for row, (key, name, lo, hi) in enumerate(specs, 3):
            sl = QSlider(Qt.Horizontal); sl.setRange(lo, hi); sl.setValue(int(getattr(self, key)))
            val = QLabel(str(int(getattr(self, key)))); val.setMinimumWidth(32)
            sl.valueChanged.connect(lambda v, k=key, lab=val: (setattr(self, k, float(v)), lab.setText(str(v))))
            g.addWidget(QLabel(name), row, 0); g.addWidget(sl, row, 1); g.addWidget(val, row, 2)
            self.sliders[key] = (sl, val)
        self.auto = QComboBox(); self.auto.addItems(["Automático Inverter", "Manual"])
        self.auto.currentIndexChanged.connect(self._mode_changed)
        g.addWidget(QLabel("Control"), 7, 0); g.addWidget(self.auto, 7, 1, 1, 2)
        self.spin_indoor.valueChanged.connect(lambda v: setattr(self, "indoor", v))
        self.spin_outdoor.valueChanged.connect(lambda v: setattr(self, "outdoor", v))
        self.spin_set.valueChanged.connect(lambda v: setattr(self, "setpoint", v))
        self._mode_changed()
        return box

    def _mode_changed(self):
        auto = self.auto.currentIndex() == 0
        self.sliders["hz"][0].setEnabled(not auto)
        if not auto:
            self.running = True

    def _spin(self, lo, hi, val, step):
        w = QDoubleSpinBox(); w.setRange(lo, hi); w.setDecimals(1)
        w.setValue(val); w.setSingleStep(step); w.setSuffix(" °C")
        return w

    # ---- pestaña "Práctica de diagnóstico" (fallas simuladas) ----
    def _practice_page(self):
        page = QWidget()
        v = QVBoxLayout(page); v.setContentsMargins(4, 4, 10, 4)

        guia = QGroupBox("CÓMO PRACTICAR")
        pasos = QLabel(
            "1. El docente elige una falla (o pulsa <b>🎲 Falla al azar</b>) y marca <b>Falla secreta</b>.<br>"
            "2. El alumno abre el <b>manifold</b> (abajo en la vista 3D) y anota baja, alta, SH y SC.<br>"
            "3. Compara con el equipo sano en <b>Síntomas medidos</b>.<br>"
            "4. Elige su diagnóstico y pulsa <b>Comprobar</b>.")
        pasos.setWordWrap(True); pasos.setStyleSheet("color:#cfe2ee;font-size:12px")
        QVBoxLayout(guia).addWidget(pasos)
        v.addWidget(guia)

        # Falla a simular (lo maneja el docente)
        box = QGroupBox("FALLA A SIMULAR")
        bv = QVBoxLayout(box); bv.setSpacing(6)
        self.falla_ctrl = QWidget(); g = QGridLayout(self.falla_ctrl); g.setContentsMargins(0, 0, 0, 0)
        self.falla_combo = QComboBox(); self.falla_combo.addItem("Sin falla", None)
        for key, F in FALLAS.items():
            self.falla_combo.addItem(F["nombre"], key)
        self.falla_slider = QSlider(Qt.Horizontal); self.falla_slider.setRange(10, 100)
        self.falla_slider.setValue(int(self.intensidad*100))
        self.falla_val = QLabel(f"{self.falla_slider.value()} %"); self.falla_val.setMinimumWidth(38)
        g.addWidget(QLabel("Falla"), 0, 0); g.addWidget(self.falla_combo, 0, 1, 1, 2)
        g.addWidget(QLabel("Intensidad"), 1, 0); g.addWidget(self.falla_slider, 1, 1); g.addWidget(self.falla_val, 1, 2)
        self.falla_info = QLabel(); self.falla_info.setWordWrap(True)
        self.falla_info.setStyleSheet("color:#ffd88a;font-size:11px")
        g.addWidget(self.falla_info, 2, 0, 1, 3)
        bv.addWidget(self.falla_ctrl)
        self.oculta_lbl = QLabel("La falla es secreta (puede ser ninguna). Pulsa «Mostrar falla» para verla.")
        self.oculta_lbl.setWordWrap(True); self.oculta_lbl.setStyleSheet("color:#9fd4f5;font-size:12px")
        bv.addWidget(self.oculta_lbl)
        fila = QHBoxLayout()
        self.chk_oculta = QCheckBox("🔒 Falla secreta")
        self.chk_oculta.setToolTip("El alumno no ve qué falla está activa: debe medir y diagnosticar.")
        azar = QPushButton("🎲 Falla al azar"); azar.setToolTip("Elige una falla (o ninguna) e intensidad al azar y la deja secreta")
        fila.addWidget(self.chk_oculta); fila.addStretch(); fila.addWidget(azar)
        bv.addLayout(fila)
        v.addWidget(box)

        # Respuesta del alumno
        alumno = QGroupBox("TU DIAGNÓSTICO")
        gp = QGridLayout(alumno)
        self.resp_combo = QComboBox(); self.resp_combo.addItem("Sin falla", None)
        for key, F in FALLAS.items():
            self.resp_combo.addItem(F["nombre"], key)
        comprobar = QPushButton("Comprobar"); revelar = QPushButton("Mostrar falla")
        self.resp_lbl = QLabel(); self.resp_lbl.setWordWrap(True)
        gp.addWidget(QLabel("La falla es"), 0, 0); gp.addWidget(self.resp_combo, 0, 1)
        bt = QHBoxLayout(); bt.addWidget(comprobar); bt.addWidget(revelar)
        gp.addLayout(bt, 1, 0, 1, 2); gp.addWidget(self.resp_lbl, 2, 0, 1, 2)
        v.addWidget(alumno)

        sint = QGroupBox("SÍNTOMAS MEDIDOS")
        self.diag_prac = QLabel(""); self.diag_prac.setWordWrap(True)
        QVBoxLayout(sint).addWidget(self.diag_prac)
        v.addWidget(sint)
        v.addStretch()
        sano = QPushButton("↺ Volver al equipo sano")
        sano.clicked.connect(lambda: (self.chk_oculta.setChecked(False), self.falla_combo.setCurrentIndex(0)))
        v.addWidget(sano)

        self.falla_combo.currentIndexChanged.connect(self._falla_changed)
        self.falla_slider.valueChanged.connect(self._falla_changed)
        self.chk_oculta.toggled.connect(self._falla_changed)
        azar.clicked.connect(self._falla_azar)
        comprobar.clicked.connect(self._comprobar)
        revelar.clicked.connect(lambda: self.chk_oculta.setChecked(False))
        self._falla_changed()

        scroll = QScrollArea(); scroll.setWidget(page); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        return scroll

    def _modo_changed(self, i):
        self.modo_practica = i == 1
        # En práctica el manifold se abre solo; al volver al simulador se pliega.
        self.scene.manifold.set_abierto(self.modo_practica)
        self._badge_falla()
        self.update_sim()

    def _badge_falla(self):
        visible = self.modo_practica and bool(self.falla) and not self.oculta
        self.falla_badge.setVisible(visible)
        if visible:
            self.falla_badge.setText(f"⚠ FALLA: {nombre_falla(self.falla)}")

    def _falla_changed(self, *_):
        self.falla = self.falla_combo.currentData()
        self.intensidad = self.falla_slider.value()/100
        self.oculta = self.chk_oculta.isChecked()
        self.falla_val.setText(f"{self.falla_slider.value()} %")
        self.falla_slider.setEnabled(self.falla is not None)
        if self.falla:
            F = FALLAS[self.falla]
            self.falla_info.setText(f"<b>Causa:</b> {F['causa']}<br><b>Síntomas esperados:</b> {F['sintomas']}")
        else:
            self.falla_info.setText("Equipo sano. Elige una falla para que el alumno la diagnostique.")
        self.falla_ctrl.setVisible(not self.oculta)
        self.oculta_lbl.setVisible(self.oculta)
        self.resp_lbl.setText("")
        self._badge_falla()

    def _falla_azar(self):
        claves = [None] + list(FALLAS)
        self.chk_oculta.setChecked(True)
        self.falla_combo.setCurrentIndex(claves.index(random.choice(claves)))
        self.falla_slider.setValue(random.randint(5, 10)*10)
        self.resp_combo.setCurrentIndex(0)

    def _comprobar(self):
        if self.resp_combo.currentData() == self.falla:
            self.resp_lbl.setText("<span style='color:#5fd38d;font-weight:700'>✔ Correcto.</span> "
                                  "Pulsa «Mostrar falla» para ver la causa y los síntomas.")
        else:
            self.resp_lbl.setText("<span style='color:#ff6b5b;font-weight:700'>✘ No es esa.</span> "
                                  "Compara baja, alta, SH y SC con el equipo sano.")

    def _measurement_box(self):
        box = QGroupBox("MEDICIONES EN VIVO")
        g = QGridLayout(box)
        self.values = {}
        self.fields = [("Presión baja", "pl"), ("Presión alta", "ph"),
                       ("Evaporación", "tev"), ("Condensación", "tcond"),
                       ("Succión", "ts"), ("Descarga", "td"),
                       ("Sobrecalentamiento", "sh"), ("Subenfriamiento", "sc"),
                       ("Caudal másico", "mdot"), ("Capacidad estimada", "cap"),
                       ("Potencia estimada", "power"), ("COP estimado", "cop"),
                       ("Energía acumulada", "energy")]
        for i, (label, key) in enumerate(self.fields):
            g.addWidget(QLabel(label), i, 0)
            v = QLabel("--"); v.setStyleSheet("font-weight:700;color:#8fd3ff")
            self.values[key] = v; g.addWidget(v, i, 1)
        return box

    def toggle_run(self):
        if self.timer.isActive():
            self.timer.stop(); self.anim.stop(); self.run_btn.setText("▶ Continuar")
        else:
            self.timer.start(TICK_MS); self.anim.start(ANIM_MS); self.run_btn.setText("⏸ Pausar")

    def reset(self):
        self.__dict__.update(DEFAULTS)
        self.running = True
        self.integral = 0.0
        self.auto.setCurrentIndex(0)
        self.spin_indoor.setValue(self.indoor); self.spin_outdoor.setValue(self.outdoor)
        self.spin_set.setValue(self.setpoint)
        for key, (sl, _) in self.sliders.items():
            sl.setValue(int(DEFAULTS[key]))
        for q in self.history.values():
            q.clear()
        for p, line in self.ref_marks:
            p.removeItem(line)
        self.ref_marks = []
        self.sim_time = 0.0; self.energy_kwh = 0.0
        self.chk_oculta.setChecked(False); self.falla_combo.setCurrentIndex(0); self.falla_slider.setValue(70)

    # ---- bucle de simulación ----
    def update_sim(self):
        if self.auto.currentIndex() == 0:
            err = self.indoor - self.setpoint
            # Paro/arranque por histéresis (termostato) + modulación proporcional de frecuencia.
            if self.running and err < -HYST:
                self.running = False
                self.integral = 0.0
            elif not self.running and err > HYST:
                self.running = True
            if self.running:
                # PI: el término integral elimina el error permanente respecto a la consigna.
                self.integral = max(-15.0, min(30.0, self.integral + err*0.15))
                target = max(25.0, min(110.0, 30.0 + err*12.0 + self.integral))
                self.hz += (target - self.hz)*0.15
            sl, lab = self.sliders["hz"]
            sl.blockSignals(True); sl.setValue(round(self.hz)); sl.blockSignals(False)
            lab.setText(str(round(self.hz)) if self.running else "OFF")

        args = (self.indoor, self.outdoor, self.hz, self.fan_out, self.fan_in, self.eev, self.running)
        falla = self.falla if self.modo_practica else None
        st = refrigerant_state(*args, ref=self.ref, falla=falla, intensidad=self.intensidad)
        # Mismo equipo sano en las mismas condiciones: referencia para leer los síntomas.
        sano = refrigerant_state(*args, ref=self.ref) if falla else st
        # Balance térmico de la habitación (kW -> K por paso simulado).
        q_gain = ROOM_UA*(self.outdoor - self.indoor) + ROOM_INTERNAL
        q_cool = st["capacity"]*SENSIBLE_RATIO*(0.6 + 0.4*st["fan_in_ef"]/100)
        self.indoor += (q_gain - q_cool)*SIM_DT/ROOM_C
        self.indoor = max(10.0, min(40.0, self.indoor))
        self.spin_indoor.blockSignals(True); self.spin_indoor.setValue(self.indoor); self.spin_indoor.blockSignals(False)

        self.sim_time += SIM_DT
        self.energy_kwh += st["power"]*SIM_DT/3600

        pg_low, pg_high = st["p_low"]-P_ATM, st["p_high"]-P_ATM
        text = {
            "pl": f"{st['p_low']:.2f} bar abs · {pg_low*14.504:.0f} psig",
            "ph": f"{st['p_high']:.2f} bar abs · {pg_high*14.504:.0f} psig",
            "tev": f"{st['tev']:.1f} °C", "tcond": f"{st['tcond']:.1f} °C",
            "ts": f"{st['t_suction']:.1f} °C", "td": f"{st['t_dis']:.1f} °C",
            "sh": f"{st['sh']:.1f} K", "sc": f"{st['sc']:.1f} K",
            "mdot": f"{st['mdot']*1000:.1f} g/s", "cap": f"{st['capacity']:.2f} kW",
            "power": f"{st['power']:.2f} kW", "cop": f"{st['cop']:.2f}",
            "energy": f"{self.energy_kwh:.3f} kWh",
        }
        for k, v in text.items():
            self.values[k].setText(v)
        # El gas ya está en el distintivo de al lado: aquí solo la fuente y el tiempo simulado.
        self.status.setText(f"{'CoolProp' if COOLPROP_OK else 'Modelo aproximado'}<br>"
                            f"t sim {self.sim_time/60:.1f} min · ×{SIM_DT*1000/TICK_MS:.0f}")
        txt = diagnose(st, sano)
        self.diag.setText(txt)
        if falla and not self.oculta:
            txt = f"Falla simulada: {nombre_falla(falla)} ({self.intensidad*100:.0f} %).\n" + txt
        self.diag_prac.setText(txt)

        h = self.history
        h["t"].append(self.sim_time/60); h["temp"].append(self.indoor); h["hz"].append(self.hz if self.running else 0)
        h["power"].append(st["power"]); h["cap"].append(st["capacity"])
        h["pl"].append(st["p_low"]); h["ph"].append(st["p_high"])
        t = list(h["t"])
        self.curve_temp.setData(t, list(h["temp"]))
        self.curve_set.setData(t, [self.setpoint]*len(t))
        self.curve_power.setData(t, list(h["power"])); self.curve_cap.setData(t, list(h["cap"]))
        self.curve_low.setData(t, list(h["pl"])); self.curve_high.setData(t, list(h["ph"]))
        self.scene.update_details(dict(
            st=st, hz=self.hz, auto=self.auto.currentIndex() == 0, fan_in=st["fan_in_ef"],
            fan_out=st["fan_out_ef"], eev=self.eev, falla=None if self.oculta else falla, indoor=self.indoor, outdoor=self.outdoor,
            setpoint=self.setpoint, integral=self.integral, q_gain=q_gain, q_cool=q_cool,
            energy=self.energy_kwh, sim_time=self.sim_time, ref=self.ref))
        self.view.set_state(st=st, hz=self.hz, running=st["running"], fan_in=st["fan_in_ef"],
                            fan_out=st["fan_out_ef"], eev=self.eev, indoor=self.indoor,
                            outdoor=self.outdoor, setpoint=self.setpoint)


STYLE = """
      QMainWindow,QWidget { background:#11253b; color:#e8f1f5; }
      QGroupBox { border:1px solid #2f557a; border-radius:7px; margin-top:10px; padding:9px; font-weight:600; }
      QGroupBox::title { subcontrol-origin:margin; left:10px; padding:0 4px; color:#7cc6f2; }
      QPushButton { background:#1b6fa8; border:0; border-radius:5px; padding:8px; color:white; }
      QPushButton:hover { background:#2190d0; }
      QPushButton:checked { background:#2190d0; }
      QDoubleSpinBox,QComboBox { background:#1a3550; border:1px solid #3f6a90; border-radius:4px;
                                 padding:2px 6px; min-height:24px; }
      QDoubleSpinBox::up-button,QDoubleSpinBox::down-button { width:18px; }
      QScrollArea { background:transparent; }
      QScrollBar:vertical { background:#11253b; width:10px; margin:0; }
      QScrollBar::handle:vertical { background:#2f557a; border-radius:4px; min-height:30px; }
      QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
      QTabWidget::pane { border:1px solid #2f557a; }
      QTabBar::tab { background:#1a3550; padding:9px 18px; }
      QTabBar::tab:selected { background:#2190d0; }
      #modos QTabBar::tab { padding:9px 14px; font-weight:600; }
    """


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    w = MainWindow(); w.show()
    if not COOLPROP_OK:
        QMessageBox.information(w, "Modo de propiedades",
            "CoolProp no está disponible. Se ejecuta con un modelo aproximado didáctico.\n"
            "Instala requirements.txt para activar las propiedades exactas de R-410A y R-32.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
