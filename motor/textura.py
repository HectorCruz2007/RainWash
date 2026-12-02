"""Clase textural USDA y propiedades hidrológicas que se deducen de ella.

Se usa para convertir los porcentajes de arena, limo y arcilla (por ejemplo, los de
SoilGrids) en los datos que pide el formulario de suelos: textura, grupo hidrológico,
infiltración y permeabilidad. Python puro, sin Django.
"""

from dataclasses import dataclass


class TexturaInvalida(ValueError):
    """Los porcentajes no describen un suelo (negativos o todos en cero)."""


@dataclass(frozen=True)
class Granulometria:
    """Fracciones de arena, limo y arcilla en porcentaje; siempre suman 100."""

    arena: float
    limo: float
    arcilla: float

    @classmethod
    def normalizada(cls, arena, limo, arcilla):
        """Escala los porcentajes para que sumen 100 (las fuentes suelen dar 99 o 101)."""
        valores = [float(arena), float(limo), float(arcilla)]
        if any(v < 0 for v in valores) or sum(valores) <= 0:
            raise TexturaInvalida(f"Porcentajes no válidos: {valores}")
        total = sum(valores)
        return cls(*(100 * v / total for v in valores))


def clase_textural(g):
    """Clase del triángulo de texturas del USDA (clave igual a apps.suelos Textura).

    Las reglas son las del programa de texturas del NRCS; cada línea es una región
    del triángulo.
    """
    arena, limo, arcilla = g.arena, g.limo, g.arcilla
    if limo + 1.5 * arcilla < 15:
        return "arena"
    if limo + 2 * arcilla < 30:
        return "arena_franca"
    if (7 <= arcilla < 20 and arena > 52) or (arcilla < 7 and limo < 50):
        return "franca_arenosa"
    if 7 <= arcilla < 27 and 28 <= limo < 50 and arena <= 52:
        return "franca"
    if limo >= 80 and arcilla < 12:
        return "limo"
    if (limo >= 50 and 12 <= arcilla < 27) or (50 <= limo < 80 and arcilla < 12):
        return "franca_limosa"
    if 20 <= arcilla < 35 and limo < 28 and arena > 45:
        return "franca_arcillo_arenosa"
    if 27 <= arcilla < 40 and 20 < arena <= 45:
        return "franca_arcillosa"
    if 27 <= arcilla < 40 and arena <= 20:
        return "franca_limo_arcillosa"
    if arcilla >= 35 and arena > 45:
        return "arcilla_arenosa"
    if arcilla >= 40 and limo >= 40:
        return "arcilla_limosa"
    return "arcilla"


# Grupo hidrológico típico de cada textura (USDA-NRCS, NEH parte 630, cap. 7).
GRUPO_POR_TEXTURA = {
    "arena": "A",
    "arena_franca": "A",
    "franca_arenosa": "A",
    "franca": "B",
    "franca_limosa": "B",
    "limo": "B",
    "franca_arcillo_arenosa": "C",
    "franca_arcillosa": "D",
    "franca_limo_arcillosa": "D",
    "arcilla_arenosa": "D",
    "arcilla_limosa": "D",
    "arcilla": "D",
}

# Conductividad hidráulica saturada media en mm/h (Rawls, Brakensiek y Saxton, 1982).
# Rawls no tiene la clase limo; se usa el valor de franca limosa.
INFILTRACION_MM_H = {
    "arena": 210.0,
    "arena_franca": 61.1,
    "franca_arenosa": 25.9,
    "franca": 13.2,
    "franca_limosa": 6.8,
    "limo": 6.8,
    "franca_arcillo_arenosa": 4.3,
    "franca_arcillosa": 2.3,
    "franca_limo_arcillosa": 1.5,
    "arcilla_arenosa": 1.2,
    "arcilla_limosa": 0.9,
    "arcilla": 0.6,
}

PERMEABILIDAD_POR_GRUPO = {"A": "rapida", "B": "moderada", "C": "moderada", "D": "lenta"}


@dataclass(frozen=True)
class PropiedadesHidrologicas:
    textura: str
    grupo_hidrologico: str
    infiltracion_mm_h: float
    permeabilidad: str


def propiedades_hidrologicas(g):
    """Textura, grupo, infiltración y permeabilidad estimados a partir de la granulometría."""
    textura = clase_textural(g)
    grupo = GRUPO_POR_TEXTURA[textura]
    return PropiedadesHidrologicas(
        textura=textura,
        grupo_hidrologico=grupo,
        infiltracion_mm_h=INFILTRACION_MM_H[textura],
        permeabilidad=PERMEABILIDAD_POR_GRUPO[grupo],
    )
