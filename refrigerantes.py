"""
Datos de cada refrigerante que puede usar el simulador (R-410A y R-32).

Cada entrada describe un EQUIPO DISEÑADO PARA ESE REFRIGERANTE con la misma capacidad nominal
(~12 000 BTU/h): en la práctica no se cambia el gas de un equipo, se instala un equipo para R-32
o uno para R-410A. Por eso el compresor de R-32 tiene menor desplazamiento.

- Con CoolProp las propiedades salen de la ecuación de estado de cada fluido.
- Sin CoolProp se usan los ajustes de respaldo de abajo, calibrados contra CoolProp
  (presión de saturación ±1,4 %, efecto frigorífico ±2 %, descarga ±10 K).

Para agregar otro refrigerante: copiar una entrada, cambiar el nombre de CoolProp y
recalibrar el respaldo y los límites con el especialista.
"""
import math

REFRIGERANTES = {
    "R410A": dict(
        nombre="R-410A",
        coolprop="R410A",
        desplazamiento=11.0,            # cm3/rev del compresor del equipo R-410A
        carga_kg=1.00,                  # carga típica de fábrica 12 000 BTU/h (validar con placa)
        gwp=2088,                       # PCG (IPCC AR4, el que usa Kigali / F-gas)
        seguridad="A1 · no inflamable",
        composicion="Mezcla casi azeotrópica R-32/R-125 (50/50 % en masa)",
        deslizamiento="< 0,2 K (despreciable)",
        aceite="POE (poliéster)",
        carga_como="Siempre en fase líquida (es mezcla)",
        descarga_tipica="60–95 °C",
        descarga_aviso=95.0,            # °C → "trabajo exigido"
        descarga_alarma=105.0,          # °C → alerta
        nota=("Refrigerante estándar de los splits de la década pasada. Alto PCG: se está "
              "reemplazando por R-32 en equipos nuevos."),
        # --- respaldo sin CoolProp ---
        psat=(-8.56190e-05, 0.0313920, 2.07235),   # ln P[bar abs] = a·t² + b·t + c
        rho_k=3.68,                     # densidad succión ≈ rho_k · P[bar] · 284 / T[K]
        dh=(154.71, -1.896, 1.099, 0.330),         # efecto frigorífico kJ/kg = a + b(tl−40) + c·SH + d·tev
        tdis=(27.68, 19.07, 0.139),     # T desc − T succ = a + b(r−1) + c·SH
        h_liq=(190.65, 1.896),          # h líquido ≈ a + b·t   (kJ/kg, ref. IIR)
        hl_ev=(200.09, 1.538),          # h líquido saturado a T evap
        lat_ev=(221.17, -1.262),        # calor latente a T evap
        cop_k=0.54,                     # COP compresor ≈ cop_k · COP Carnot
    ),
    "R32": dict(
        nombre="R-32",
        coolprop="R32",
        desplazamiento=10.0,            # cm3/rev: compresor más chico para la misma capacidad
        carga_kg=0.70,
        gwp=675,
        seguridad="A2L · levemente inflamable",
        composicion="Refrigerante puro (HFC-32, difluorometano)",
        deslizamiento="0 K (fluido puro)",
        aceite="POE específico para R-32",
        carga_como="Puede cargarse como gas o líquido (es puro)",
        descarga_tipica="70–105 °C",
        descarga_aviso=105.0,
        descarga_alarma=115.0,
        nota=("PCG casi 3 veces menor que el R-410A y menos carga para la misma capacidad. "
              "Presiones parecidas al R-410A, pero descarga más caliente. Es A2L: trabajar con "
              "ventilación, sin llamas y con herramientas aptas para A2L."),
        psat=(-8.69178e-05, 0.0315740, 2.09121),
        rho_k=2.61,
        dh=(239.23, -2.138, 1.204, 0.210),
        tdis=(32.82, 24.84, 0.301),
        h_liq=(190.35, 2.138),
        hl_ev=(200.09, 1.767),
        lat_ev=(315.03, -1.618),
        cop_k=0.55,
    ),
}

DEFAULT_REF = "R410A"


def info(ref):
    return REFRIGERANTES.get(ref, REFRIGERANTES[DEFAULT_REF])


def psat_fallback(t_c, ref=DEFAULT_REF):
    """Presión de saturación aproximada (bar abs), ajuste ±1,4 % entre −15 y 70 °C."""
    a, b, c = info(ref)["psat"]
    return math.exp(a*t_c*t_c + b*t_c + c)
