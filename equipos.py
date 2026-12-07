"""
Fichas técnicas en vivo de cada equipo del mini split.
Cada ficha se arma con el estado actual de la simulación (ctx) y devuelve HTML
para el panel lateral. Los textos y rangos son didácticos para un split de ~12 000 BTU/h
con R-410A o R-32 (los límites que dependen del gas se leen de refrigerantes.py).
"""

from refrigerantes import REFRIGERANTES, info as ref_info, psat_fallback
from fallas import FALLAS

try:
    from CoolProp.CoolProp import PropsSI
    _COOLPROP = True
except Exception:
    _COOLPROP = False

P_ATM = 1.01325
RHO_AIR, CP_AIR = 1.18, 1.006          # kg/m3, kJ/kg·K
AIR_IN_MAX = 650.0                     # m3/h ventilador interior al 100 %
AIR_OUT_MAX = 2000.0                   # m3/h ventilador exterior al 100 %
RPM_IN_MAX, RPM_OUT_MAX = 1300, 900
VOLTAGE = 220.0

# clave: (nombre, centro de la caja de resaltado, tamaño, punto para clic)
EQUIPOS = {
    "compresor":   ("Compresor inverter", (1.10, -1.85, 0.55), (0.75, 0.75, 1.05), (1.10, -1.85, 0.70)),
    "control":     ("Tarjeta inverter y control", (1.12, -2.18, 1.28), (0.55, 0.18, 0.40), (1.12, -2.22, 1.28)),
    "condensador": ("Condensador (serpentín exterior)", (-0.55, -1.40, 0.78), (2.15, 0.22, 1.25), (-1.20, -1.40, 1.05)),
    "vent_ext":    ("Ventilador exterior (axial)", (-0.55, -2.20, 0.78), (1.30, 0.30, 1.30), (-0.55, -2.25, 0.78)),
    "eev":         ("Válvula de expansión electrónica (EEV)", (1.15, -1.45, 0.74), (0.50, 0.30, 0.40), (1.15, -1.45, 0.74)),
    "tuberias":    ("Tuberías de interconexión", (1.68, -0.30, 1.80), (0.55, 1.70, 2.60), (1.68, -0.35, 1.80)),
    "acumulador":  ("Acumulador de succión", (1.42, -1.62, 0.45), (0.30, 0.30, 0.65), (1.42, -1.62, 0.50)),
    "evaporador":  ("Evaporador (serpentín interior)", (0.0, 0.40, 2.62), (2.80, 0.22, 0.75), (-0.6, 0.40, 2.75)),
    "vent_int":    ("Ventilador interior (turbina tangencial)", (0.0, 0.66, 2.30), (2.85, 0.35, 0.32), (0.6, 0.70, 2.25)),
    "refrigerante": ("Refrigerante del equipo", None, None, None),
    "sala":        ("Ambiente y carga térmica", (0.0, 1.70, 1.10), (5.0, 2.6, 2.2), None),
}

OK, WARN, BAD = "#5fd38d", "#ffc24b", "#ff6b5b"


def _psig(bar_abs):
    return (bar_abs - P_ATM) * 14.504


def _row(label, value, hint=""):
    h = f"<span style='color:#7f9cb0'> {hint}</span>" if hint else ""
    return (f"<tr><td style='color:#a9c2d3;padding:2px 10px 2px 0'>{label}</td>"
            f"<td style='color:#ffffff;font-weight:600'>{value}{h}</td></tr>")


def _table(rows):
    return "<table cellspacing='0'>" + "".join(_row(*r) for r in rows) + "</table>"


def _badge(level, text):
    return (f"<div style='margin:6px 0'><span style='background:{level};color:#08131c;"
            f"font-weight:700;padding:2px 8px;border-radius:4px'>&nbsp;{text}&nbsp;</span></div>")


def _section(title, body):
    return (f"<p style='margin:10px 0 3px 0;color:#8fd3ff;font-weight:700;"
            f"text-transform:uppercase;font-size:11px'>{title}</p>{body}")


def _p(text):
    return f"<p style='margin:2px 0;color:#dfeaf0'>{text}</p>"


def _air(ctx):
    """Caudales y temperaturas del aire en ambas unidades."""
    st = ctx["st"]
    v_in = AIR_IN_MAX * ctx["fan_in"] / 100
    v_out = AIR_OUT_MAX * ctx["fan_out"] / 100 if st["running"] else 0.0
    m_in = v_in / 3600 * RHO_AIR
    m_out = v_out / 3600 * RHO_AIR
    t_in_out = ctx["indoor"] - (ctx["q_cool"] / (m_in * CP_AIR) if m_in > 0 else 0)
    t_out_out = ctx["outdoor"] + (st["q_cond"] / (m_out * CP_AIR) if m_out > 0 else 0)
    latent = max(0.0, st["capacity"] - ctx["q_cool"])
    water = latent * 3600 / 2450      # L/h de condensado
    return v_in, v_out, t_in_out, t_out_out, latent, water


# Fichas donde se explica cada falla simulada (solo si el docente no la ocultó).
FALLA_EN = {
    "falta_carga": ("refrigerante", "tuberias", "evaporador"),
    "exceso_carga": ("refrigerante", "condensador"),
    "condensador_sucio": ("condensador",),
    "filtro_sucio": ("evaporador", "vent_int"),
    "eev_trabada": ("eev",),
    "vent_ext_lento": ("vent_ext", "condensador"),
    "compresor_ineficiente": ("compresor",),
    "obstruccion_liquido": ("tuberias", "eev"),
}


def _falla_html(key, ctx):
    falla = ctx.get("falla")
    if not falla or key not in FALLA_EN.get(falla, ()):
        return ""
    F = FALLAS[falla]
    return (_badge(WARN, "FALLA SIMULADA: " + F["nombre"].upper())
            + _p(F["causa"]) + _p(f"<b>Qué se mide:</b> {F['sintomas']}"))


def details_html(key, ctx):
    name = EQUIPOS[key][0]
    st = ctx["st"]
    on = st["running"]
    f = globals()["_" + key]
    body = _falla_html(key, ctx) + f(ctx, st, on)
    return (f"<div style='font-size:12px'>"
            f"<p style='margin:0;font-size:16px;font-weight:700;color:#ffffff'>{name}</p>{body}</div>")


# ---------------------------------------------------------------------------
def _compresor(ctx, st, on):
    hz = ctx["hz"]
    if not on:
        badge = _badge(OK, "DETENIDO · consigna alcanzada")
        now = (f"La sala está en {ctx['indoor']:.1f} °C, por debajo de la consigna. El control lo apagó y "
               f"volverá a arrancar cuando la sala suba a {ctx['setpoint']+0.5:.1f} °C. Mientras tanto las "
               f"presiones de alta y baja se igualan.")
        return badge + _section("Qué está pasando", _p(now)) + _section("Función", _p(
            "Aspira el gas frío de baja presión que viene del evaporador y lo comprime a alta presión y alta "
            "temperatura para que pueda ceder su calor en el condensador. Es el “corazón” del ciclo."))
    rpm = hz * 60
    amps = st["power_comp"] * 1000 / (VOLTAGE * 0.95)
    R = ref_info(ctx.get("ref"))
    lvl, txt = OK, "NORMAL"
    if st["t_dis"] > R["descarga_alarma"]:
        lvl, txt = BAD, "DESCARGA MUY CALIENTE"
    elif st["t_dis"] > R["descarga_aviso"] or st["ratio"] > 4.0:
        lvl, txt = WARN, "TRABAJO EXIGIDO"
    if not ctx["auto"]:
        why = f"Está en modo Manual: la frecuencia la fijas tú en {hz:.0f} Hz."
    elif hz > 85:
        why = (f"Gira rápido ({hz:.0f} Hz) porque la sala está {ctx['indoor']-ctx['setpoint']:.1f} K por encima de "
               f"la consigna: el inverter da máxima capacidad para enfriar rápido.")
    elif hz < 35:
        why = (f"Modula al mínimo ({hz:.0f} Hz): la carga es baja y así consume poco y es más eficiente "
               f"(COP {st['cop']:.2f}).")
    else:
        why = (f"Modula a {hz:.0f} Hz para igualar la capacidad con el calor que entra a la sala "
               f"y mantener la consigna sin apagarse.")
    return (_badge(lvl, txt)
            + _section("Qué está pasando", _p(why))
            + _section("Lecturas", _table([
                ("Frecuencia", f"{hz:.0f} Hz", f"≈ {rpm:.0f} rpm"),
                ("Presión de succión", f"{st['p_low']:.2f} bar abs", f"{_psig(st['p_low']):.0f} psig"),
                ("Presión de descarga", f"{st['p_high']:.2f} bar abs", f"{_psig(st['p_high']):.0f} psig"),
                ("Relación de compresión", f"{st['ratio']:.2f}", "típico 2,5–3,8"),
                ("Temperatura de succión", f"{st['t_suction']:.1f} °C"),
                ("Temperatura de descarga", f"{st['t_dis']:.1f} °C", f"típico {R['descarga_tipica']}"),
                ("Caudal de refrigerante", f"{st['mdot']*1000:.1f} g/s"),
                ("Rend. volumétrico", f"{st['eta_v']*100:.0f} %"),
                ("Potencia eléctrica", f"{st['power_comp']*1000:.0f} W"),
                ("Corriente estimada", f"{amps:.1f} A", f"a {VOLTAGE:.0f} V"),
                ("Entalpía entrada → salida", f"{st['h1']:.0f} → {st['h2']:.0f} kJ/kg"),
            ]))
            + _section("Función", _p(
                f"Compresor rotativo DC inverter de ~{R['desplazamiento']:.0f} cm³/rev para {R['nombre']}. "
                "Aspira gas sobrecalentado de baja presión (punto 1) y lo descarga como gas sobrecalentado "
                "de alta presión (punto 2). Al variar la frecuencia cambia el caudal de refrigerante y, con "
                "él, la capacidad."
                + (" En las mismas condiciones el R-32 descarga más caliente que el R-410A (≈ 18 K en condición "
                   "nominal, entre 10 y 30 K según la carga), por eso estos compresores admiten límites de "
                   "descarga más altos."
                   if ctx.get("ref") == "R32" else "")))
            + _section("Consejo técnico", _p(
                f"Con {R['nombre']}, una descarga sobre {R['descarga_alarma']:.0f} °C suele indicar falta de "
                "refrigerante, sobrecalentamiento alto o condensador sucio. Una descarga baja con SH ≈ 0 "
                "indica retorno de líquido.")))


def _control(ctx, st, on):
    err = ctx["indoor"] - ctx["setpoint"]
    mode = "Automático Inverter (PI + histéresis)" if ctx["auto"] else "Manual"
    state = "MARCHA" if on else "PARO por consigna"
    return (_badge(OK if on else WARN, state)
            + _section("Qué está pasando", _p(
                f"El termistor de ambiente mide {ctx['indoor']:.1f} °C; la consigna es {ctx['setpoint']:.1f} °C "
                f"(error {err:+.1f} K). " + (
                    "El control PI calcula la frecuencia: más error → más Hz. El término integral elimina el "
                    "error permanente." if ctx["auto"] else
                    "En Manual la frecuencia y la EEV las fijas tú; no hay paro automático.")))
            + _section("Lecturas", _table([
                ("Modo", mode),
                ("Error ambiente − consigna", f"{err:+.2f} K"),
                ("Término integral", f"{ctx['integral']:+.1f} Hz"),
                ("Frecuencia ordenada", f"{ctx['hz']:.0f} Hz" if on else "0 Hz"),
                ("Paro / arranque", f"< {ctx['setpoint']-0.5:.1f} °C / > {ctx['setpoint']+0.5:.1f} °C"),
                ("Apertura EEV", f"{ctx['eev']:.0f} %", f"≈ {ctx['eev']*5:.0f} pasos de 500"),
                ("Ventilador interior", f"{ctx['fan_in']:.0f} %"),
                ("Ventilador exterior", f"{ctx['fan_out']:.0f} %"),
            ]))
            + _section("Función", _p(
                "La tarjeta inverter rectifica la corriente alterna a continua y la convierte en una señal "
                "de frecuencia variable para el motor del compresor. Lee termistores (ambiente, serpentín, "
                "descarga, exterior) y gobierna compresor, EEV y ventiladores.")))


def _condensador(ctx, st, on):
    if not on:
        return _badge(OK, "SIN CARGA") + _section("Qué está pasando", _p(
            "Con el compresor parado no circula refrigerante y el serpentín toma la temperatura del aire exterior."))
    _, v_out, _, t_air_out, _, _ = _air(ctx)
    approach = st["tcond"] - ctx["outdoor"]
    lvl, txt = OK, "NORMAL"
    if st["p_high"] > 40:
        lvl, txt = BAD, "ALTA PRESIÓN ELEVADA"
    elif approach > 16:
        lvl, txt = WARN, "INTERCAMBIO POBRE"
    return (_badge(lvl, txt)
            + _section("Qué está pasando", _p(
                f"Entra gas a {st['t_dis']:.0f} °C, se enfría hasta saturación, condensa a {st['tcond']:.1f} °C y "
                f"sale como líquido subenfriado a {st['t_liquid']:.1f} °C. Expulsa {st['q_cond']:.2f} kW al exterior: "
                f"el calor sacado de la sala más el trabajo del compresor."))
            + _section("Lecturas", _table([
                ("Presión de condensación", f"{st['p_high']:.2f} bar abs", f"{_psig(st['p_high']):.0f} psig"),
                ("Temperatura de condensación", f"{st['tcond']:.1f} °C"),
                ("Diferencia con aire exterior", f"{approach:.1f} K", "típico 8–15 K"),
                ("Subenfriamiento", f"{st['sc']:.1f} K", "típico 3–8 K"),
                ("Calor rechazado", f"{st['q_cond']:.2f} kW"),
                ("Aire: entrada → salida", f"{ctx['outdoor']:.1f} → {t_air_out:.1f} °C"),
                ("Caudal de aire", f"{v_out:.0f} m³/h"),
                ("Entalpía entrada → salida", f"{st['h2']:.0f} → {st['h3']:.0f} kJ/kg"),
            ]))
            + _section("Consejo técnico", _p(
                "Si la diferencia con el aire exterior sube mucho, revisa aletas sucias, ventilador lento o "
                "recirculación de aire caliente. Prueba bajando el ventilador exterior en Manual.")))


def _vent_ext(ctx, st, on):
    _, v_out, _, t_air_out, _, _ = _air(ctx)
    pct = ctx["fan_out"] if on else 0
    return (_badge(OK if on else WARN, "GIRANDO" if on else "DETENIDO")
            + _section("Qué está pasando", _p(
                f"Mueve {v_out:.0f} m³/h de aire a través del condensador; el aire sale a {t_air_out:.1f} °C. "
                "Más velocidad → menor presión de alta y mejor COP, pero más ruido y consumo."
                if on else "Se detiene junto con el compresor."))
            + _section("Lecturas", _table([
                ("Velocidad", f"{pct:.0f} %", f"≈ {RPM_OUT_MAX*pct/100:.0f} rpm"),
                ("Caudal de aire", f"{v_out:.0f} m³/h"),
                ("Potencia", f"{50*pct/100:.0f} W"),
                ("Aire de salida", f"{t_air_out:.1f} °C" if on else "—"),
            ]))
            + _section("Función", _p(
                "Ventilador axial con motor DC. En equipos reales la tarjeta regula su velocidad según la "
                "temperatura exterior y la presión de alta.")))


def _eev(ctx, st, on):
    if not on:
        return _badge(OK, "EN REPOSO") + _section("Función", _p(
            "Válvula con motor paso a paso que regula cuánto refrigerante entra al evaporador."))
    dp = st["p_high"] - st["p_low"]
    lvl, txt = OK, "SH CORRECTO"
    if st["sh"] < 2:
        lvl, txt = BAD, "SOBREALIMENTA (SH BAJO)"
    elif st["sh"] > 12:
        lvl, txt = WARN, "SUBALIMENTA (SH ALTO)"
    return (_badge(lvl, txt)
            + _section("Qué está pasando", _p(
                f"Estrangula el líquido de {st['p_high']:.1f} a {st['p_low']:.1f} bar abs. Al bajar la presión, "
                f"el {st['x4']*100:.0f} % del refrigerante se evapora de golpe (gas “flash”) y la mezcla queda a "
                f"{st['tev']:.1f} °C. Con {ctx['eev']:.0f} % de apertura el sobrecalentamiento es {st['sh']:.1f} K."))
            + _section("Lecturas", _table([
                ("Apertura", f"{ctx['eev']:.0f} %", f"≈ {ctx['eev']*5:.0f} pasos de 500"),
                ("Caída de presión", f"{dp:.1f} bar"),
                ("Líquido de entrada", f"{st['t_liquid']:.1f} °C"),
                ("Mezcla de salida", f"{st['tev']:.1f} °C"),
                ("Título de vapor a la salida", f"{st['x4']*100:.0f} %"),
                ("Sobrecalentamiento resultante", f"{st['sh']:.1f} K", "objetivo 3–8 K"),
                ("Entalpía (constante)", f"{st['h3']:.0f} kJ/kg"),
            ]))
            + _section("Prueba en Manual", _p(
                "Cierra la EEV: menos refrigerante al evaporador → SH y descarga suben. Ábrela demasiado: SH "
                "cae a cero y llega líquido al compresor.")))


def _tuberias(ctx, st, on):
    if not on:
        return _badge(OK, "SIN FLUJO") + _section("Función", _p(
            "Línea delgada (1/4\") de líquido/mezcla y línea gruesa (3/8\") de succión, con aislamiento."))
    return (_badge(OK, "CIRCULANDO")
            + _section("Qué está pasando", _p(
                f"Por la línea delgada baja la mezcla fría a {st['tev']:.1f} °C hacia la unidad interior; por la "
                f"gruesa vuelve gas a {st['t_suction']:.1f} °C al compresor. Ambas deben ir aisladas para no "
                "ganar calor ni gotear condensado."))
            + _section("Lecturas", _table([
                ("Línea de líquido (1/4\")", f"{st['tev']:.1f} °C", "tras la EEV"),
                ("Línea de succión (3/8\")", f"{st['t_suction']:.1f} °C"),
                ("Presión en succión", f"{_psig(st['p_low']):.0f} psig", "toma de servicio"),
                ("Caudal másico", f"{st['mdot']*1000:.1f} g/s"),
            ]))
            + _section("Consejo técnico", _p(
                "Con manómetro en la válvula de servicio de succión y termómetro en la tubería se calcula el "
                "sobrecalentamiento real: T tubería − T saturación a esa presión.")))


def _acumulador(ctx, st, on):
    lvl, txt = (BAD, "RIESGO DE LÍQUIDO") if on and st["sh"] < 2 else (OK, "PROTEGIENDO")
    return (_badge(lvl, txt)
            + _section("Qué está pasando", _p(
                f"Recibe el gas de succión a {st['t_suction']:.1f} °C con {st['sh']:.1f} K de sobrecalentamiento. "
                + ("Con SH tan bajo puede llegar líquido: el acumulador lo retiene para que no dañe el compresor."
                   if on and st["sh"] < 2 else "El gas llega seco: el acumulador solo actúa de reserva.")
                if on else "Sin flujo con el compresor parado."))
            + _section("Función", _p(
                "Recipiente en la entrada del compresor rotativo que separa gotas de líquido y aceite, y "
                "devuelve el aceite por un orificio calibrado.")))


def _evaporador(ctx, st, on):
    v_in, _, t_air, _, latent, water = _air(ctx)
    if not on:
        return _badge(OK, "SIN ENFRIAR") + _section("Qué está pasando", _p(
            f"El ventilador sigue recirculando aire a {ctx['indoor']:.1f} °C, pero sin refrigerante frío no enfría."))
    approach = ctx["indoor"] - st["tev"]
    lvl, txt = OK, "ENFRIANDO"
    if st["tev"] < 0:
        lvl, txt = BAD, "RIESGO DE ESCARCHA"
    elif st["sh"] > 12:
        lvl, txt = WARN, "SUBALIMENTADO"
    return (_badge(lvl, txt)
            + _section("Qué está pasando", _p(
                f"Entra mezcla a {st['tev']:.1f} °C y absorbe calor del aire de la sala hasta salir como gas a "
                f"{st['t_suction']:.1f} °C. El aire baja de {ctx['indoor']:.1f} a {t_air:.1f} °C y se condensan "
                f"≈ {water:.2f} L/h de agua por la bandeja."))
            + _section("Lecturas", _table([
                ("Presión de evaporación", f"{st['p_low']:.2f} bar abs", f"{_psig(st['p_low']):.0f} psig"),
                ("Temperatura de evaporación", f"{st['tev']:.1f} °C", "típico 3–10 °C"),
                ("Diferencia con aire de sala", f"{approach:.1f} K", "típico 12–20 K"),
                ("Sobrecalentamiento", f"{st['sh']:.1f} K", "típico 3–8 K"),
                ("Capacidad total", f"{st['capacity']:.2f} kW", f"{st['capacity']*3412:.0f} BTU/h"),
                ("Sensible / latente", f"{ctx['q_cool']:.2f} / {latent:.2f} kW"),
                ("Aire: entrada → salida", f"{ctx['indoor']:.1f} → {t_air:.1f} °C"),
                ("Agua condensada", f"{water:.2f} L/h"),
                ("Entalpía entrada → salida", f"{st['h4']:.0f} → {st['h1']:.0f} kJ/kg"),
            ]))
            + _section("Consejo técnico", _p(
                "Filtros sucios o ventilador lento bajan la evaporación (puede escarcharse). Prueba bajar el "
                "ventilador interior al 20 % en Manual.")))


def _vent_int(ctx, st, on):
    v_in, _, t_air, _, _, _ = _air(ctx)
    pct = ctx["fan_in"]
    speed = "Bajo" if pct < 45 else "Medio" if pct < 75 else "Alto" if pct < 95 else "Turbo"
    return (_badge(OK, f"VELOCIDAD {speed.upper()}")
            + _section("Qué está pasando", _p(
                f"Hace pasar {v_in:.0f} m³/h por el evaporador y los impulsa por el deflector a {t_air:.1f} °C. "
                "Más velocidad → evaporación más alta, más capacidad sensible y menos deshumidificación."))
            + _section("Lecturas", _table([
                ("Velocidad", f"{pct:.0f} %", f"≈ {RPM_IN_MAX*pct/100:.0f} rpm"),
                ("Caudal de aire", f"{v_in:.0f} m³/h"),
                ("Aire de impulsión", f"{t_air:.1f} °C"),
                ("Potencia", f"{30*pct/100:.0f} W"),
            ]))
            + _section("Función", _p(
                "Turbina tangencial (de jaula) a lo largo de toda la unidad; aspira por arriba a través del "
                "filtro y descarga por la parte inferior frontal.")))


def _psat(t_c, ref):
    R = ref_info(ref)
    if _COOLPROP:
        try:
            return PropsSI("P", "T", t_c + 273.15, "Q", 1, R["coolprop"]) / 1e5
        except Exception:
            pass
    return psat_fallback(t_c, ref)


def _refrigerante(ctx, st, on):
    ref = ctx.get("ref")
    R = ref_info(ref)
    otro_key = "R32" if ref != "R32" else "R410A"
    O = REFRIGERANTES[otro_key]
    a2l = ref == "R32"
    badge = _badge(WARN if a2l else OK, f"{R['nombre']} · {R['seguridad'].upper()}")
    if on:
        now = (f"Circulan {st['mdot']*1000:.1f} g/s de {R['nombre']}. Evapora a {st['tev']:.1f} °C "
               f"({_psig(st['p_low']):.0f} psig) y condensa a {st['tcond']:.1f} °C ({_psig(st['p_high']):.0f} psig). "
               f"Cada kg absorbe {st['h1']-st['h4']:.0f} kJ en el evaporador.")
    else:
        now = (f"Compresor parado: el {R['nombre']} se reparte en el circuito y las presiones se igualan "
               f"(≈ {_psig(st['p_high']):.0f} psig).")
    # Tabla presión-temperatura de saturación (útil con el manómetro)
    pt = "".join(
        f"<tr><td style='color:#a9c2d3;padding:1px 12px 1px 0'>{t:+d} °C</td>"
        f"<td style='color:#ffffff;font-weight:600;padding-right:12px'>{_psig(_psat(t, ref)):.0f} psig</td>"
        f"<td style='color:#7f9cb0'>{_psig(_psat(t, otro_key)):.0f} psig</td></tr>"
        for t in (0, 5, 10, 40, 45, 50, 55))
    pt_table = ("<table cellspacing='0'><tr><td style='color:#7f9cb0;padding-right:12px'>T sat.</td>"
                f"<td style='color:#8fd3ff;padding-right:12px'>{R['nombre']}</td>"
                f"<td style='color:#7f9cb0'>{O['nombre']}</td></tr>{pt}</table>")
    seguridad = (
        "A2L = baja toxicidad y levemente inflamable. Ventilar el área, sin llamas ni chispas cerca, "
        "recuperar el gas antes de soldar, usar bomba de vacío y recuperadora aptas para A2L y respetar la "
        "carga máxima del fabricante para el tamaño del ambiente."
        if a2l else
        "A1 = baja toxicidad y no inflamable. Aun así, en espacios cerrados desplaza el oxígeno y a alta "
        "temperatura se descompone en productos tóxicos: ventilar y no soldar con el circuito cargado.")
    return (badge
            + _section("Qué está pasando", _p(now))
            + _section("Datos del refrigerante", _table([
                ("Tipo", R["composicion"]),
                ("Deslizamiento", R["deslizamiento"]),
                ("Clase de seguridad", R["seguridad"]),
                ("PCG (GWP)", f"{R['gwp']}", f"{O['nombre']}: {O['gwp']}"),
                ("Carga del equipo", f"≈ {R['carga_kg']:.2f} kg", "ver placa"),
                ("Aceite", R["aceite"]),
                ("Cómo se carga", R["carga_como"]),
                ("Compresor", f"{R['desplazamiento']:.0f} cm³/rev", f"{O['nombre']}: {O['desplazamiento']:.0f}"),
                ("Descarga típica", R["descarga_tipica"], f"alerta > {R['descarga_alarma']:.0f} °C"),
            ]))
            + _section("Presión de saturación (manómetro)", pt_table)
            + _section("Comparación R-410A / R-32", _p(
                "A la misma temperatura el R-32 trabaja con presiones apenas mayores (≈ 2–3 %), así que el "
                "juego de manómetros sirve si tiene la escala de R-32. Absorbe más calor por kilo (≈ 50 % más), "
                "por eso circula menos caudal y lleva menos carga. Su descarga es más caliente."))
            + _section("Seguridad", _p(seguridad))
            + _section("Importante", _p(
                "Los equipos no son intercambiables: no se carga R-32 en un equipo de R-410A ni al revés. "
                "Este selector simula dos equipos de fábrica de la misma capacidad, uno para cada gas. "
                + R["nota"])))


def _sala(ctx, st, on):
    err = ctx["indoor"] - ctx["setpoint"]
    trend = "bajando" if ctx["q_cool"] > ctx["q_gain"] else "subiendo"
    return (_badge(OK if abs(err) <= 0.6 else WARN, "EN CONSIGNA" if abs(err) <= 0.6 else f"{err:+.1f} K DE LA CONSIGNA")
            + _section("Qué está pasando", _p(
                f"Entran {ctx['q_gain']:.2f} kW de calor (paredes, ventanas, personas, equipos) y el equipo retira "
                f"{ctx['q_cool']:.2f} kW sensibles: la temperatura está {trend}."))
            + _section("Lecturas", _table([
                ("Temperatura de la sala", f"{ctx['indoor']:.1f} °C"),
                ("Consigna", f"{ctx['setpoint']:.1f} °C"),
                ("Temperatura exterior", f"{ctx['outdoor']:.1f} °C"),
                ("Calor que entra", f"{ctx['q_gain']:.2f} kW"),
                ("Calor que se retira", f"{ctx['q_cool']:.2f} kW"),
                ("Consumo total", f"{st['power']:.2f} kW"),
                ("Energía acumulada", f"{ctx['energy']:.3f} kWh"),
                ("Tiempo simulado", f"{ctx['sim_time']/60:.1f} min"),
            ])))
