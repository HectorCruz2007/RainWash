"""Susceptibilidad a inundación y erosión: TWI, SPI y niveles de riesgo (RF-08).

Fórmulas (todas en metros):
    a      = área de aporte por unidad de ancho de contorno, en m²/m
    TWI    = ln(a / tan β)     índice topográfico de humedad: alto donde se junta el agua
    SPI    = a · tan β         índice de potencia de la corriente: alto donde erosiona

El área de aporte sale de la acumulación de flujo (motor.flujo.acumulacion), que cuenta
celdas: a = celdas · dx · dy / w, con w = √(dx·dy) como ancho de contorno de una celda.

Los niveles son 0 = bajo, 1 = medio y 2 = alto; -1 marca las celdas sin dato.
"""

from dataclasses import dataclass

import numpy as np

from motor import flujo, topografia
from motor.grid import Grid

NIVELES = ("bajo", "medio", "alto")
SIN_DATO = -1

# Con pendiente cero tan β = 0 y el TWI sería infinito. Se usa este mínimo (0.1 %):
# el terreno casi plano queda con TWI muy alto, que es lo que corresponde.
TAN_BETA_MINIMA = 0.001
# Una celda con TWI alto y pendiente menor a esta (en %) se considera zona baja.
PENDIENTE_PLANA_PCT = 2.0
# Una zona plana solo es "baja" si le llega agua de al menos estas celdas (cima plana no).
APORTE_MINIMO_CELDAS = 5
# Pendiente (en %) desde la que una ladera se considera pronunciada (RF-08.3).
PENDIENTE_PRONUNCIADA_PCT = 15.0


@dataclass(frozen=True)
class Umbrales:
    """Valores desde los que una celda pasa a nivel medio o alto (RF-08.4)."""

    twi_medio: float
    twi_alto: float
    spi_medio: float
    spi_alto: float

    def __post_init__(self):
        if self.twi_medio > self.twi_alto or self.spi_medio > self.spi_alto:
            raise ValueError("el umbral medio no puede ser mayor que el alto")


@dataclass(frozen=True)
class Susceptibilidad:
    twi: np.ndarray
    spi: np.ndarray
    nivel_inundacion: np.ndarray  # int8: 0, 1, 2 o -1
    nivel_erosion: np.ndarray
    nivel_riesgo: np.ndarray  # el mayor de los dos
    zonas_bajas: np.ndarray  # bool
    pendientes_pronunciadas: np.ndarray  # bool (RF-08.3)
    umbrales: Umbrales


def area_de_aporte(acumulacion: np.ndarray, dx_m: float, dy_m: float) -> np.ndarray:
    """Área de aporte por unidad de ancho (m²/m) a partir de la acumulación en celdas."""
    return np.asarray(acumulacion, dtype=float) * np.sqrt(abs(dx_m * dy_m))


def indices(acumulacion, pendiente_pct, dx_m: float, dy_m: float):
    """(TWI, SPI) celda por celda. NaN donde no hay acumulación o pendiente."""
    a = area_de_aporte(acumulacion, dx_m, dy_m)
    tan_beta = np.asarray(pendiente_pct, dtype=float) / 100.0
    with np.errstate(divide="ignore", invalid="ignore"):
        twi = np.log(a / np.maximum(tan_beta, TAN_BETA_MINIMA))
    spi = a * tan_beta
    sin_dato = ~(np.isfinite(a) & np.isfinite(tan_beta))
    return np.where(sin_dato, np.nan, twi), np.where(sin_dato, np.nan, spi)


def umbrales_por_percentil(
    twi, spi, mascara=None, p_medio=70.0, p_alto=90.0
) -> Umbrales:
    """Umbrales relativos al terreno: el 30 % y el 10 % de celdas más susceptibles.

    Sirve de valor inicial: en cualquier DEM deja los tres niveles con celdas, y el
    usuario puede reemplazarlos por valores absolutos.
    """
    if not 0 <= p_medio <= p_alto <= 100:
        raise ValueError("los percentiles deben cumplir 0 ≤ medio ≤ alto ≤ 100")
    validas = np.isfinite(twi) & np.isfinite(spi)
    if mascara is not None:
        validas &= np.asarray(mascara, dtype=bool)
    if not validas.any():
        raise ValueError("no hay celdas con dato para calcular los umbrales")
    twi_medio, twi_alto = np.percentile(twi[validas], [p_medio, p_alto])
    spi_medio, spi_alto = np.percentile(spi[validas], [p_medio, p_alto])
    return Umbrales(
        float(twi_medio), float(twi_alto), float(spi_medio), float(spi_alto)
    )


def clasificar(valores, umbral_medio: float, umbral_alto: float) -> np.ndarray:
    """0 bajo, 1 medio (≥ umbral_medio), 2 alto (≥ umbral_alto) y -1 sin dato."""
    valores = np.asarray(valores, dtype=float)
    with np.errstate(invalid="ignore"):
        nivel = np.where(
            valores >= umbral_alto, 2, np.where(valores >= umbral_medio, 1, 0)
        )
    return np.where(np.isfinite(valores), nivel, SIN_DATO).astype(np.int8)


def evaluar(
    twi,
    spi,
    profundidad_depresiones,
    pendiente_pct,
    umbrales: Umbrales | None = None,
    mascara=None,
    pendiente_plana_pct: float = PENDIENTE_PLANA_PCT,
    acumulacion=None,
    aporte_minimo_celdas: int = APORTE_MINIMO_CELDAS,
    pendiente_pronunciada_pct: float = PENDIENTE_PRONUNCIADA_PCT,
) -> Susceptibilidad:
    """Niveles de inundación, erosión y riesgo, y zonas bajas (RF-08.2 a 08.8).

    - Inundación: por TWI; toda celda en una depresión (donde se estanca el agua) es alta.
    - Erosión: por SPI.
    - Riesgo: el mayor de los dos niveles.
    - Zonas bajas: depresiones, más las celdas planas (pendiente ≤ `pendiente_plana_pct`)
      con TWI alto y, si se da `acumulacion`, con al menos `aporte_minimo_celdas` celdas
      de aporte (así una cima plana no cuenta como zona baja).

    `mascara` (booleana) limita el cálculo a una zona, por ejemplo el interior de la
    parcela; fuera de ella todo queda sin dato.
    """
    twi = np.asarray(twi, dtype=float)
    spi = np.asarray(spi, dtype=float)
    profundidad = np.nan_to_num(np.asarray(profundidad_depresiones, dtype=float))
    pendiente = np.asarray(pendiente_pct, dtype=float)
    if not twi.shape == spi.shape == profundidad.shape == pendiente.shape:
        raise ValueError("las matrices deben tener la misma forma")

    dentro = np.isfinite(twi) & np.isfinite(spi)
    if mascara is not None:
        dentro &= np.asarray(mascara, dtype=bool)
    twi = np.where(dentro, twi, np.nan)
    spi = np.where(dentro, spi, np.nan)
    if umbrales is None:
        umbrales = umbrales_por_percentil(twi, spi, dentro)

    en_depresion = (profundidad > 0) & dentro
    nivel_inundacion = clasificar(twi, umbrales.twi_medio, umbrales.twi_alto)
    nivel_inundacion = np.where(en_depresion, 2, nivel_inundacion).astype(np.int8)
    nivel_erosion = clasificar(spi, umbrales.spi_medio, umbrales.spi_alto)
    nivel_riesgo = np.maximum(nivel_inundacion, nivel_erosion).astype(np.int8)

    with np.errstate(invalid="ignore"):
        plana_y_humeda = (twi >= umbrales.twi_alto) & (pendiente <= pendiente_plana_pct)
        if acumulacion is not None:
            plana_y_humeda &= (
                np.asarray(acumulacion, dtype=float) >= aporte_minimo_celdas
            )
    zonas_bajas = (en_depresion | plana_y_humeda) & dentro
    with np.errstate(invalid="ignore"):
        pronunciadas = (pendiente >= pendiente_pronunciada_pct) & dentro
    return Susceptibilidad(
        twi,
        spi,
        nivel_inundacion,
        nivel_erosion,
        nivel_riesgo,
        zonas_bajas,
        pronunciadas,
        umbrales,
    )


def evaluar_dem(
    grid: Grid, umbrales: Umbrales | None = None, mascara=None
) -> Susceptibilidad:
    """Todo el recorrido sobre un DEM: relleno, D8, acumulación, índices y niveles."""
    relleno = flujo.rellenar_depresiones(grid)
    direccion = flujo.direccion_d8(relleno)
    acumulado = flujo.acumulacion(relleno, direccion)
    _, pendiente_pct = topografia.pendiente(grid)
    profundidad = flujo.profundidad_de_depresiones(grid)
    dx, dy = grid.paso_en_metros()
    twi, spi = indices(acumulado, pendiente_pct, dx, dy)
    return evaluar(
        twi, spi, profundidad, pendiente_pct, umbrales, mascara, acumulacion=acumulado
    )


def superficie_por_nivel(niveles, area_celda_m2: float) -> dict[str, float]:
    """Área (m²) de cada nivel: {"bajo": …, "medio": …, "alto": …} (RF-08.7)."""
    niveles = np.asarray(niveles)
    return {
        nombre: float(np.count_nonzero(niveles == k)) * area_celda_m2
        for k, nombre in enumerate(NIVELES)
    }
