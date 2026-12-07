"""
Fallas didácticas del mini split (panel "Práctica de diagnóstico").

Cada falla tiene una intensidad de 0 a 1 y modifica el modelo del ciclo con desplazamientos
en evaporación, condensación, sobrecalentamiento y subenfriamiento, o cambiando el aire o el
compresor. Las magnitudes son DIDÁCTICAS: buscan que el patrón de síntomas sea el que se enseña
en el taller (qué sube y qué baja), no reproducir los datos de servicio de un fabricante.
Están anotadas en el README ("Valores a validar en el taller") para que las revise el especialista.

Una sola falla activa a la vez (es como se practica el diagnóstico en clase).
"""

# clave: nombre, causa en el equipo real, síntomas esperados (↑ sube, ↓ baja, = casi igual)
FALLAS = {
    "falta_carga": dict(
        nombre="Falta de carga (fuga)",
        causa="Fuga en uniones abocardadas, válvulas de servicio o serpentines; el sistema quedó con menos refrigerante.",
        sintomas="Baja ↓ · Alta ↓ · SH ↑ · SC ↓ · Descarga ↑ · Capacidad ↓",
    ),
    "exceso_carga": dict(
        nombre="Exceso de carga",
        causa="Se cargó más refrigerante del indicado en la placa (o se completó sin pesar).",
        sintomas="Alta ↑ · Baja ↑ · SC ↑ · SH ↓ · Potencia ↑ · COP ↓",
    ),
    "condensador_sucio": dict(
        nombre="Condensador sucio u obstruido",
        causa="Aletas del serpentín exterior con polvo, grasa u hojas; el aire no pasa bien.",
        sintomas="Alta ↑ · Descarga ↑ · Potencia ↑ · Capacidad ↓ · COP ↓",
    ),
    "filtro_sucio": dict(
        nombre="Filtro de aire del evaporador sucio",
        causa="Filtros de la unidad interior sin limpiar; poco caudal de aire por el evaporador.",
        sintomas="Baja ↓ · Evaporación ↓ (riesgo de escarcha) · SH ↓ · Capacidad ↓",
    ),
    "eev_trabada": dict(
        nombre="EEV trabada casi cerrada",
        causa="Bobina de la válvula de expansión dañada o aguja pegada; no responde a la tarjeta.",
        sintomas="Baja ↓ · SH ↑ · SC ↑ · Descarga ↑ · La EEV no responde al mando",
    ),
    "vent_ext_lento": dict(
        nombre="Ventilador exterior lento",
        causa="Capacitor o motor del ventilador débil, rodamiento duro o aspas sucias.",
        sintomas="Alta ↑ · Descarga ↑ · Potencia ↑ · Capacidad ↓",
    ),
    "compresor_ineficiente": dict(
        nombre="Compresor ineficiente (válvulas gastadas)",
        causa="Desgaste interno: el gas se devuelve de la descarga a la succión y bombea menos.",
        sintomas="Baja ↑ · Alta ↓ · Diferencia de presiones ↓ · Capacidad ↓ · Descarga ↑",
    ),
    "obstruccion_liquido": dict(
        nombre="Obstrucción en la línea de líquido",
        causa="Filtro secador tapado, tubería aplastada o humedad congelada antes de la EEV.",
        sintomas="Baja ↓ · SH ↑ · SC ↑ · Alta = · Línea fría o escarchada después de la obstrucción",
    ),
}

SIN_FALLA = None


def efectos(falla, intensidad):
    """Desplazamientos que la falla aplica al modelo del ciclo (todos 0 sin falla)."""
    e = dict(dtev=0.0, dtcond=0.0, dsh=0.0, dsc=0.0,
             k_fan_out=1.0, k_fan_in=1.0, eev_fija=None, k_etav=1.0, k_isen=1.0)
    k = max(0.0, min(1.0, intensidad))
    if not falla or k == 0:
        return e
    if falla == "falta_carga":
        e.update(dtev=-6.0*k, dtcond=-2.5*k, dsh=14.0*k, dsc=-4.5*k)
    elif falla == "exceso_carga":
        e.update(dtev=1.5*k, dtcond=7.0*k, dsh=-3.5*k, dsc=7.0*k)
    elif falla == "condensador_sucio":
        e.update(dtcond=12.0*k, dsc=-1.0*k, dtev=0.8*k)
    elif falla == "filtro_sucio":
        e.update(dtev=-9.0*k, dsh=-3.0*k, k_fan_in=1.0-0.65*k)
    elif falla == "eev_trabada":
        e.update(eev_fija=55.0 - 40.0*k, dtev=-5.0*k, dsh=9.0*k, dsc=4.0*k)
    elif falla == "vent_ext_lento":
        e.update(k_fan_out=1.0-0.75*k, dtcond=4.0*k)
    elif falla == "compresor_ineficiente":
        e.update(dtev=4.0*k, dtcond=-5.0*k, k_etav=1.0-0.50*k, k_isen=1.0-0.45*k)
    elif falla == "obstruccion_liquido":
        e.update(dtev=-6.0*k, dsh=12.0*k, dsc=5.0*k, dtcond=-0.5*k)
    return e


def nombre(falla):
    return FALLAS[falla]["nombre"] if falla in FALLAS else "Sin falla"
