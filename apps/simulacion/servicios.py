"""Caso de uso para ejecutar una simulación de escurrimiento (RF-06)."""

import numpy as np

from apps.comun.models import Origen
from motor import balance, hidrologia
from motor.grid import Grid

from .models import Simulacion


class SimulacionInvalida(ValueError):
    """Los datos de entrada no permiten ejecutar la simulación."""


def ejecutar_simulacion(
    *,
    parcela,
    modelo_elevacion,
    suelo,
    intensidad_mm_h,
    duracion_horas,
    evento=None,
):
    """Calcula y guarda el escurrimiento distribuido para un DEM y un suelo.

    La lluvia es P = i · d (mm). El CN sale del grupo hidrológico, la cobertura
    y la condición del suelo. El resultado incluye la rejilla Q(x, y).
    """
    _validar_pertenencia(parcela, modelo_elevacion, suelo)
    intensidad = _validar_positivo(intensidad_mm_h, "intensidad")
    duracion = _validar_positivo(duracion_horas, "duración")
    cn = hidrologia.curva_numero(
        suelo.grupo_hidrologico, suelo.cobertura, suelo.condicion_hidrologica
    )
    lluvia_mm = intensidad * duracion

    grid = modelo_elevacion.grid
    resultado = balance.balance_distribuido(grid, lluvia_mm, cn)

    validos = grid.validos & np.isfinite(resultado.escurrimiento_mm)
    if not validos.any():
        raise SimulacionInvalida("El DEM no tiene celdas con dato para simular.")

    rejilla_q = Grid(
        z=resultado.escurrimiento_mm,
        dx=grid.dx,
        dy=grid.dy,
        origen=grid.origen,
        crs=grid.crs,
        nodata=np.nan,
    )
    simulacion = Simulacion(
        parcela=parcela,
        modelo_elevacion=modelo_elevacion,
        suelo=suelo,
        evento=evento,
        intensidad_mm_h=intensidad,
        duracion_horas=duracion,
        precipitacion_mm=lluvia_mm,
        cn=float(cn),
        almacenamiento_mm=float(hidrologia.almacenamiento_maximo(cn)),
        retraccion_mm=float(hidrologia.retraccion_inicial(cn)),
        escurrimiento_medio_mm=float(np.mean(resultado.escurrimiento_mm[validos])),
        infiltracion_media_mm=float(np.mean(resultado.infiltracion_mm[validos])),
        area_m2=float(resultado.area_m2),
        volumen_m3=float(resultado.volumen_m3),
        resultado=rejilla_q.a_bytes(),
        origen=Origen.CALCULADO,
        es_estimado=True,
        fuente=f"SCS-CN sobre {modelo_elevacion.nombre}"[:120],
    )
    simulacion.save()
    return simulacion


def _validar_pertenencia(parcela, modelo_elevacion, suelo):
    if modelo_elevacion.parcela_id != parcela.pk:
        raise SimulacionInvalida("El modelo de elevación no pertenece a la parcela.")
    if suelo.parcela_id != parcela.pk:
        raise SimulacionInvalida("El suelo no pertenece a la parcela.")


def _validar_positivo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número")
    if not np.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nombre} debe ser mayor que cero")
    return float(valor)
