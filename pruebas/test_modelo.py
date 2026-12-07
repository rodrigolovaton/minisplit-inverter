"""
Prueba rápida del modelo termodinámico (no abre ventanas).
Uso:  .venv\\Scripts\\python.exe pruebas\\test_modelo.py      (Windows)
      python pruebas/test_modelo.py                          (otros)

Verifica los valores de referencia documentados (Tint 27 °C, Text 35 °C, 60 Hz,
ventiladores 70 %, EEV 55 %) para R-410A y R-32, y que todas las fichas se generen.
Si un cambio en la física mueve estos valores a propósito, actualizar aquí y en el README.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import main as m          # noqa: E402
import equipos as E       # noqa: E402

PSIG = lambda bar_abs: (bar_abs - 1.01325) * 14.5038

# valor esperado, tolerancia  (con CoolProp)
REFERENCIA = {
    "R410A": dict(p_low=(9.62, 0.10), p_high=(27.99, 0.25), t_dis=(77.8, 1.0),
                  capacity=(3.40, 0.05), power=(1.09, 0.03), cop=(3.12, 0.06)),
    "R32":   dict(p_low=(9.81, 0.10), p_high=(28.62, 0.25), t_dis=(95.6, 1.0),
                  capacity=(3.41, 0.05), power=(1.06, 0.03), cop=(3.21, 0.06)),
}

fallos = 0


def revisar(nombre, valor, esperado, tol):
    global fallos
    ok = abs(valor - esperado) <= tol
    fallos += 0 if ok else 1
    print(f"  {'OK ' if ok else 'MAL'} {nombre:9s} {valor:8.2f}  (esperado {esperado} ± {tol})")


print("Fuente de propiedades:", "CoolProp" if m.COOLPROP_OK else "modelo aproximado (respaldo)")
for ref, esperado in REFERENCIA.items():
    st = m.refrigerant_state(27, 35, 60, 70, 70, 55, running=True, ref=ref)
    print(f"\n{ref}: {PSIG(st['p_low']):.0f} / {PSIG(st['p_high']):.0f} psig")
    for clave, (val, tol) in esperado.items():
        if not m.COOLPROP_OK:
            tol *= 3          # el respaldo es aproximado
        revisar(clave, st[clave], val, tol)

    # Coherencia física básica
    st_off = m.refrigerant_state(27, 35, 0, 70, 70, 55, running=False, ref=ref)
    if not (st_off["capacity"] == 0 and abs(st_off["p_low"] - st_off["p_high"]) < 1e-9):
        fallos += 1; print("  MAL compresor parado: presiones no igualadas")
    alto = m.refrigerant_state(27, 35, 100, 70, 70, 55, ref=ref)
    if not alto["capacity"] > st["capacity"]:
        fallos += 1; print("  MAL más Hz no da más capacidad")

    # Todas las fichas deben generarse sin errores
    for on in (True, False):
        s = st if on else st_off
        ctx = dict(st=s, hz=60 if on else 0, auto=True, fan_in=70, fan_out=70, eev=55, indoor=27,
                   outdoor=35, setpoint=24, integral=0, q_gain=1.3, q_cool=2.0, energy=0.1,
                   sim_time=60, ref=ref)
        for clave in E.EQUIPOS:
            try:
                E.details_html(clave, ctx)
            except Exception as e:  # pragma: no cover
                fallos += 1; print(f"  MAL ficha '{clave}': {e!r}")

# Fallas: cada una debe mover las mediciones en el sentido que se enseña en el taller.
# (+1 sube, -1 baja frente al equipo sano en las mismas condiciones)
SINTOMAS = {
    "falta_carga":           dict(p_low=-1, p_high=-1, sh=+1, sc=-1, t_dis=+1, capacity=-1),
    "exceso_carga":          dict(p_high=+1, sc=+1, sh=-1, power=+1, cop=-1),
    "condensador_sucio":     dict(p_high=+1, t_dis=+1, power=+1, cop=-1),
    "filtro_sucio":          dict(p_low=-1, tev=-1, sh=-1, capacity=-1),
    "eev_trabada":           dict(p_low=-1, sh=+1, sc=+1, t_dis=+1),
    "vent_ext_lento":        dict(p_high=+1, t_dis=+1, power=+1, capacity=-1),
    "compresor_ineficiente": dict(p_low=+1, p_high=-1, capacity=-1, t_dis=+1),
    "obstruccion_liquido":   dict(p_low=-1, sh=+1, sc=+1),
}
print("\nFallas (intensidad 70 %):")
for ref in REFERENCIA:
    sano = m.refrigerant_state(27, 35, 60, 70, 70, 55, ref=ref)
    for falla, esperado in SINTOMAS.items():
        st = m.refrigerant_state(27, 35, 60, 70, 70, 55, ref=ref, falla=falla, intensidad=0.7)
        malos = [k for k, signo in esperado.items() if (st[k] - sano[k])*signo <= 0]
        if malos:
            fallos += 1
        print(f"  {'OK ' if not malos else 'MAL'} {ref:5s} {falla:22s}" + (f" no cumple: {malos}" if malos else ""))
        if m.diagnose(st, sano).startswith("✔"):
            fallos += 1; print("      MAL el diagnóstico no muestra síntomas")
        ctx = dict(st=st, hz=60, auto=True, fan_in=st["fan_in_ef"], fan_out=st["fan_out_ef"], eev=55,
                   indoor=27, outdoor=35, setpoint=24, integral=0, q_gain=1.3, q_cool=2.0, energy=0.1,
                   sim_time=60, ref=ref, falla=falla)
        for clave in E.EQUIPOS:
            try:
                E.details_html(clave, ctx)
            except Exception as e:  # pragma: no cover
                fallos += 1; print(f"      MAL ficha '{clave}': {e!r}")
    if not m.diagnose(sano, sano).startswith("✔"):
        fallos += 1; print("  MAL el equipo sano no da diagnóstico normal")

print("\n" + ("TODO OK" if fallos == 0 else f"{fallos} FALLO(S)"))
sys.exit(1 if fallos else 0)
