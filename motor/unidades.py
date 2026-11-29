"""Conversiones y validadores de unidades del motor (Día 1 de C).

Funciones puras: no importan Django. Las conversiones aceptan cualquier número
finito; los validadores son los que exigen signos o rangos físicos.
"""

import math

MILIMETROS_POR_METRO = 1000.0
METROS_CUADRADOS_POR_HECTAREA = 10000.0
SEGUNDOS_POR_HORA = 3600.0


def milimetros_a_metros(milimetros):
    """Convierte milímetros a metros."""
    return _validar_numero(milimetros, "milímetros") / MILIMETROS_POR_METRO


def metros_a_milimetros(metros):
    """Convierte metros a milímetros."""
    return _validar_numero(metros, "metros") * MILIMETROS_POR_METRO


def hectareas_a_metros_cuadrados(hectareas):
    """Convierte hectáreas a metros cuadrados."""
    return _validar_numero(hectareas, "hectáreas") * METROS_CUADRADOS_POR_HECTAREA


def metros_cuadrados_a_hectareas(metros_cuadrados):
    """Convierte metros cuadrados a hectáreas."""
    return _validar_numero(metros_cuadrados, "metros cuadrados") / METROS_CUADRADOS_POR_HECTAREA


def milimetros_por_hora_a_metros_por_segundo(milimetros_por_hora):
    """Convierte una intensidad de mm/h a m/s."""
    return milimetros_a_metros(milimetros_por_hora) / SEGUNDOS_POR_HORA


def validar_no_negativo(valor, nombre):
    """Devuelve el valor como float si no es negativo."""
    numero = _validar_numero(valor, nombre)
    if numero < 0:
        raise ValueError(f"{nombre} no puede ser negativo.")
    return numero


def validar_positivo(valor, nombre):
    """Devuelve el valor como float si es estrictamente mayor que cero."""
    numero = validar_no_negativo(valor, nombre)
    if numero == 0:
        raise ValueError(f"{nombre} debe ser mayor que cero.")
    return numero


def validar_fraccion(valor, nombre):
    """Devuelve el valor como float si está entre 0 y 1."""
    numero = validar_no_negativo(valor, nombre)
    if numero > 1:
        raise ValueError(f"{nombre} debe estar entre 0 y 1.")
    return numero


def _validar_numero(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número.")
    if not math.isfinite(valor):
        raise ValueError(f"{nombre} debe ser finito.")
    return float(valor)
