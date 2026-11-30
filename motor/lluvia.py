"""Cálculos de lluvia: hietogramas, precipitación acumulada y escenarios.

Funciones puras: no importan Django. La lluvia se expresa en milímetros y la
intensidad en mm/h; el tiempo se recibe en horas.
"""

import math


def _validar_numero(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número.")
    if not math.isfinite(valor):
        raise ValueError(f"{nombre} debe ser finito.")
    return float(valor)


def _validar_no_negativo(valor, nombre):
    numero = _validar_numero(valor, nombre)
    if numero < 0:
        raise ValueError(f"{nombre} no puede ser negativo.")
    return numero


def _validar_positivo(valor, nombre):
    numero = _validar_no_negativo(valor, nombre)
    if numero == 0:
        raise ValueError(f"{nombre} debe ser mayor que cero.")
    return numero


def validar_intensidades(intensidades):
    """Valida un hietograma como una secuencia de intensidades en mm/h."""
    if intensidades is None:
        raise TypeError("Las intensidades deben ser una secuencia.")
    try:
        valores = list(intensidades)
    except TypeError as error:
        raise TypeError("Las intensidades deben ser una secuencia.") from error
    if not valores:
        raise ValueError("El hietograma debe tener al menos un intervalo.")
    return [_validar_no_negativo(valor, "intensidad") for valor in valores]


def precipitacion_total(intensidades, duracion_horas):
    """Precipitación total P = ∫ i(t) dt, en milímetros.

    `intensidades` es un hietograma en mm/h con intervalos de igual duración.
    """
    hietograma = validar_intensidades(intensidades)
    duracion = _validar_positivo(duracion_horas, "duración")
    dt = duracion / len(hietograma)
    return sum(intensidad * dt for intensidad in hietograma)


def intensidad_media(intensidades, duracion_horas):
    """Intensidad media del evento, en mm/h."""
    duracion = _validar_positivo(duracion_horas, "duración")
    return precipitacion_total(intensidades, duracion) / duracion


def hietograma_acumulado(intensidades, duracion_horas):
    """Lámina acumulada al final de cada intervalo, en milímetros."""
    hietograma = validar_intensidades(intensidades)
    duracion = _validar_positivo(duracion_horas, "duración")
    dt = duracion / len(hietograma)
    acumulado = 0.0
    serie = []
    for intensidad in hietograma:
        acumulado += intensidad * dt
        serie.append(acumulado)
    return serie


def escenarios_lluvia(precipitacion_mm, factores=None):
    """Genera escenarios de lluvia a partir de una precipitación base, en mm.

    Por defecto devuelve bajo (80%), medio (100%) y alto (120%).
    """
    base = _validar_no_negativo(precipitacion_mm, "precipitación")
    if factores is None:
        factores = {"bajo": 0.8, "medio": 1.0, "alto": 1.2}
    escenarios = {}
    for nombre, factor in factores.items():
        escenarios[nombre] = base * _validar_no_negativo(factor, "factor")
    return escenarios


def agrupar_horas_consecutivas(horas_lluvia, separacion_max_horas=1):
    """Agrupa horas con lluvia en eventos de horas consecutivas.

    `horas_lluvia` es una secuencia de horas enteras o flotantes (misma unidad),
    ya filtrada a horas con precipitación mayor que cero. Dos horas pertenecen al
    mismo evento si su diferencia es menor o igual a `separacion_max_horas`.
    """
    if separacion_max_horas < 0:
        raise ValueError("La separación máxima no puede ser negativa.")
    horas = sorted({_validar_numero(hora, "hora") for hora in (horas_lluvia or [])})
    if not horas:
        return []
    eventos = [[horas[0]]]
    for hora in horas[1:]:
        if hora - eventos[-1][-1] <= separacion_max_horas:
            eventos[-1].append(hora)
        else:
            eventos.append([hora])
    return eventos
