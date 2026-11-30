"""Cálculos hidrológicos: SCS-CN, método racional y Kirpich (Día 1 de C).

Funciones puras: no importan Django ni otros módulos de RainWash. Lluvia,
almacenamiento y escurrimiento se expresan en milímetros; el caudal pico sale en
m³/s y el tiempo de concentración en minutos.
"""

import math

# Coberturas cuya CN no depende de la condición hidrológica. Valores del manual TR-55
# del USDA (1986), condición de humedad antecedente II, para los grupos A, B, C y D.
CN_SUELO_DESNUDO = {"A": 77, "B": 86, "C": 91, "D": 94}  # barbecho, suelo desnudo
CN_URBANO = {"A": 98, "B": 98, "C": 98, "D": 98}  # superficies impermeables: caminos, techos
CN_SIN_CONDICION = {"desnudo": CN_SUELO_DESNUDO, "urbano": CN_URBANO}

CN_NORMAL = {
    "cultivo": {"A": 72, "B": 81, "C": 88, "D": 91},
    "pastizal": {"A": 68, "B": 79, "C": 86, "D": 89},
    "bosque": {"A": 57, "B": 73, "C": 82, "D": 86},
    **CN_SIN_CONDICION,
}

CN_POR_CONDICION = {
    "buena": {
        "cultivo": {"A": 67, "B": 78, "C": 85, "D": 89},
        "pastizal": {"A": 39, "B": 61, "C": 74, "D": 80},
        "bosque": {"A": 30, "B": 55, "C": 70, "D": 77},
        **CN_SIN_CONDICION,
    },
    "normal": CN_NORMAL,
    "mala": {
        "cultivo": {"A": 76, "B": 85, "C": 91, "D": 94},
        "pastizal": {"A": 76, "B": 86, "C": 92, "D": 94},
        "bosque": {"A": 66, "B": 80, "C": 88, "D": 92},
        **CN_SIN_CONDICION,
    },
}

# La app de suelos llama "regular" a la condición intermedia (en TR-55, "fair").
SINONIMOS_CONDICION = {"regular": "normal"}

CONSTANTE_MM = 254.0
FRACCION_RETRACCION = 0.2


def curva_numero(grupo_suelo, uso_suelo="cultivo", condicion="normal"):
    """Devuelve la CN de un grupo hidrológico, un uso de suelo y su condición."""
    grupo = str(grupo_suelo).strip().upper()
    uso = str(uso_suelo).strip().lower()
    estado = str(condicion).strip().lower()
    estado = SINONIMOS_CONDICION.get(estado, estado)
    if estado not in CN_POR_CONDICION:
        raise ValueError(f"Condición desconocida: {condicion!r}.")
    if uso not in CN_POR_CONDICION[estado]:
        raise ValueError(f"Uso de suelo desconocido: {uso_suelo!r}.")
    if grupo not in CN_POR_CONDICION[estado][uso]:
        raise ValueError(f"Grupo de suelo desconocido: {grupo_suelo!r}. Usa A, B, C o D.")
    return CN_POR_CONDICION[estado][uso][grupo]


def almacenamiento_maximo(cn):
    """Almacenamiento potencial del suelo S, en milímetros."""
    _validar_cn(cn)
    return 25400.0 / cn - CONSTANTE_MM


def retraccion_inicial(cn):
    """Lluvia inicial retenida antes de que empiece a escurrir, en milímetros."""
    return FRACCION_RETRACCION * almacenamiento_maximo(cn)


def escurrimiento(lluvia, cn):
    """Escurrimiento directo de un evento de lluvia, en milímetros."""
    _validar_lluvia(lluvia)
    almacenamiento = almacenamiento_maximo(cn)
    retraccion = FRACCION_RETRACCION * almacenamiento
    if lluvia <= retraccion:
        return 0.0
    if almacenamiento == 0:
        return lluvia
    excedente = lluvia - retraccion
    return excedente**2 / (excedente + almacenamiento)


def escurrimientos(lluvias, cn):
    """Escurrimientos de varios eventos con la misma CN (humedad normal en cada uno)."""
    return [escurrimiento(lluvia, cn) for lluvia in lluvias]


def infiltracion(lluvia, cn):
    """Lámina que infiltra, F = P - Q, en milímetros."""
    _validar_lluvia(lluvia)
    return lluvia - escurrimiento(lluvia, cn)


def metodo_racional(coeficiente, intensidad_mm_h, area_km2):
    """Caudal pico Qp = C·i·A/3.6, en m³/s."""
    _validar_fraccion(coeficiente, "coeficiente de escurrimiento")
    _validar_no_negativo(intensidad_mm_h, "intensidad")
    _validar_no_negativo(area_km2, "área")
    return coeficiente * intensidad_mm_h * area_km2 / 3.6


def kirpich(longitud_m, pendiente_m_m):
    """Tiempo de concentración de Kirpich, tc = 0.0195·L^0.77·S^-0.385, en minutos."""
    _validar_positivo(longitud_m, "longitud")
    pendiente = _validar_positivo(pendiente_m_m, "pendiente")
    return 0.0195 * longitud_m**0.77 * pendiente**-0.385


def _validar_cn(cn):
    if not isinstance(cn, (int, float)) or isinstance(cn, bool):
        raise TypeError("La curva número debe ser un número.")
    if not math.isfinite(cn) or not 0 < cn <= 100:
        raise ValueError("La curva número debe estar en el intervalo (0, 100].")


def _validar_lluvia(lluvia):
    if not isinstance(lluvia, (int, float)) or isinstance(lluvia, bool):
        raise TypeError("La lluvia debe ser un número.")
    if not math.isfinite(lluvia) or lluvia < 0:
        raise ValueError("La lluvia no puede ser negativa ni infinita.")


def _validar_no_negativo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número.")
    if not math.isfinite(valor) or valor < 0:
        raise ValueError(f"{nombre} no puede ser negativa ni infinita.")
    return float(valor)


def _validar_positivo(valor, nombre):
    numero = _validar_no_negativo(valor, nombre)
    if numero == 0:
        raise ValueError(f"{nombre} debe ser mayor que cero.")
    return numero


def _validar_fraccion(valor, nombre):
    numero = _validar_no_negativo(valor, nombre)
    if numero > 1:
        raise ValueError(f"{nombre} debe estar entre 0 y 1.")
    return numero
