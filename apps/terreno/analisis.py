"""Análisis topográfico de un DEM y generación del DEM desde los puntos (RF-02, RF-05).

Casos de uso que llaman las vistas; el cálculo está en motor/ (flujo, topografia,
interpolacion).
"""

from io import BytesIO

import numpy as np
from django.utils import timezone

from apps.comun.models import Origen
from motor import flujo, topografia
from motor.interpolacion import DatosInsuficientes, generar_dem

from .models import AnalisisTopografico, ModeloElevacion

__all__ = ["DatosInsuficientes", "analizar", "generar_desde_puntos", "umbral_sugerido"]

PUNTOS_DE_CONCENTRACION = 5


def umbral_sugerido(modelo):
    """5 % de las celdas con dato, y al menos 10: deja los cauces principales.

    Con umbrales bajos, D8 marca como cauce cualquier ladera larga (en un plano
    inclinado salen muchas líneas paralelas); el usuario puede bajarlo para ver más.
    """
    return max(10, round(0.05 * modelo.celdas_validas))


def analizar(modelo, umbral_celdas=None) -> AnalisisTopografico:
    """Calcula y guarda pendiente, D8, acumulación, cauces, rutas y depresiones."""
    grid = modelo.grid
    umbral = int(umbral_celdas or umbral_sugerido(modelo))
    _, pendiente_pct = topografia.pendiente(grid)

    relleno = flujo.rellenar_depresiones(grid)
    direccion = flujo.direccion_d8(relleno)
    acumulado = flujo.acumulacion(relleno, direccion)
    red = flujo.cauces(acumulado, umbral)
    juntas = flujo.convergencias(direccion, red)
    profundidad = flujo.profundidad_de_depresiones(grid)
    tramos = flujo.rutas(grid, direccion, acumulado, red)
    puntos = flujo.puntos_de_concentracion(grid, direccion, acumulado, PUNTOS_DE_CONCENTRACION)

    dx, dy = grid.paso_en_metros()
    area_celda = abs(dx * dy)
    en_depresion = np.nan_to_num(profundidad) > 0
    try:
        rutas = flujo.a_geojson(grid, tramos, puntos)
    except ValueError:  # DEM sin sistema de coordenadas: no se puede ubicar en el mapa
        rutas = None

    datos = BytesIO()
    np.savez_compressed(
        datos,
        pendiente_pct=pendiente_pct,
        direccion=direccion,
        acumulacion=acumulado,
        cauces=red,
        convergencias=juntas,
        profundidad_depresiones=profundidad,
    )
    return AnalisisTopografico.objects.create(
        modelo_elevacion=modelo,
        umbral_celdas=umbral,
        pendiente_media_pct=float(np.nanmean(pendiente_pct)),
        pendiente_maxima_pct=float(np.nanmax(pendiente_pct)),
        acumulacion_maxima=float(np.nanmax(acumulado)),
        celdas_de_cauce=int(red.sum()),
        convergencias=int(juntas.sum()),
        area_depresiones_m2=float(en_depresion.sum()) * area_celda,
        volumen_depresiones_m3=float(np.nansum(profundidad)) * area_celda,
        profundidad_maxima_m=float(np.nanmax(profundidad)) if en_depresion.any() else 0.0,
        rutas=rutas,
        datos=datos.getvalue(),
        origen=Origen.CALCULADO,
        fuente=f"Priority-flood y D8 sobre {modelo.nombre}"[:120],
        fecha_consulta=timezone.now(),
        es_estimado=modelo.es_estimado,
    )


def generar_desde_puntos(parcela, *, paso_m=None, nombre=None) -> ModeloElevacion:
    """DEM interpolado (spline de placa delgada) de los puntos de la parcela (RF-02.3)."""
    puntos = list(parcela.puntos.values_list("longitud", "latitud", "elevacion_msnm"))
    if len(puntos) < 3:
        raise DatosInsuficientes("La parcela necesita al menos 3 puntos con elevación.")
    longitudes, latitudes, elevaciones = (list(columna) for columna in zip(*puntos, strict=True))
    poligono = parcela.geometria["coordinates"] if parcela.geometria else None
    grid = generar_dem(longitudes, latitudes, elevaciones, poligono=poligono, paso_m=paso_m)
    modelo = ModeloElevacion.desde_grid(
        grid,
        parcela,
        nombre or f"Interpolado de {len(puntos)} puntos",
        origen=Origen.CALCULADO,
        fuente=f"Spline de placa delgada con {len(puntos)} puntos"[:120],
        fecha_consulta=timezone.now(),
        es_estimado=True,
    )
    modelo.save()
    return modelo
