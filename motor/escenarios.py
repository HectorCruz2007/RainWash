"""Comparación de escenarios de lluvia sobre un mismo terreno (RF-09).

Python puro con numpy, sin Django.

Zonas de acumulación (RF-09.5): el agua que escurre se junta en las depresiones del
DEM (motor.flujo.profundidad_de_depresiones). La profundidad de cada celda es lo que
puede almacenar.
Se llenan primero las celdas más profundas hasta agotar el volumen escurrido; es una
estimación sencilla (no simula el tránsito del agua), suficiente para comparar
escenarios entre sí sobre el mismo terreno.
"""

from dataclasses import dataclass

import numpy as np

from motor import balance
from motor.flujo import profundidad_de_depresiones

# Profundidad mínima para contar una celda como depresión (evita ruido numérico).
PROFUNDIDAD_MINIMA_M = 1e-3


@dataclass(frozen=True)
class Depresiones:
    profundidad_m: np.ndarray  # 0 fuera de las depresiones
    area_celda_m2: float

    @property
    def mascara(self):
        return self.profundidad_m >= PROFUNDIDAD_MINIMA_M

    @property
    def area_m2(self):
        return float(self.mascara.sum()) * self.area_celda_m2

    @property
    def capacidad_m3(self):
        return float(self.profundidad_m[self.mascara].sum()) * self.area_celda_m2


@dataclass(frozen=True)
class Acumulacion:
    area_inundada_m2: float
    volumen_retenido_m3: float
    volumen_que_sale_m3: float
    mascara: np.ndarray


def depresiones(grid):
    """Profundidad de cada depresión del DEM, en metros."""
    profundidad = np.nan_to_num(profundidad_de_depresiones(grid), nan=0.0)
    dx, dy = grid.paso_en_metros()
    return Depresiones(profundidad, abs(dx * dy))


def acumulacion(depresiones_del_dem, volumen_m3):
    """Celdas que se llenan con el volumen escurrido, de la más profunda a la menos."""
    if volumen_m3 < 0:
        raise ValueError("el volumen no puede ser negativo")
    mascara = depresiones_del_dem.mascara
    profundidades = depresiones_del_dem.profundidad_m[mascara]
    orden = np.argsort(profundidades, kind="stable")[::-1]
    capacidades = profundidades[orden] * depresiones_del_dem.area_celda_m2
    acumulado = np.cumsum(capacidades)
    llenas = int(np.searchsorted(acumulado, volumen_m3, side="left"))
    # La celda que recibe el resto también se moja.
    mojadas = min(llenas + (1 if llenas < len(orden) and volumen_m3 > 0 else 0), len(orden))
    retenido = min(volumen_m3, float(acumulado[-1]) if len(acumulado) else 0.0)

    inundada = np.zeros_like(mascara)
    indices = np.flatnonzero(mascara)[orden[:mojadas]]
    inundada.flat[indices] = True
    return Acumulacion(
        area_inundada_m2=mojadas * depresiones_del_dem.area_celda_m2,
        volumen_retenido_m3=retenido,
        volumen_que_sale_m3=max(volumen_m3 - retenido, 0.0),
        mascara=inundada,
    )


def curva_lluvia_escurrimiento(cn, lluvia_maxima_mm, puntos=60):
    """Q(P) del método SCS-CN para graficar junto a las simulaciones (RF-09.7)."""
    lluvias = np.linspace(0.0, float(lluvia_maxima_mm), puntos)
    escurrimientos = [float(balance.escurrimiento_por_celda(float(p), float(cn))) for p in lluvias]
    return lluvias, np.array(escurrimientos)


def coeficiente_de_escurrimiento(escurrimiento_mm, lluvia_mm):
    """C = Q / P: fracción de la lluvia que escurre (0 si no llovió)."""
    return float(escurrimiento_mm) / float(lluvia_mm) if lluvia_mm > 0 else 0.0
