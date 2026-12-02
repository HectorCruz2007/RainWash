"""Modelo digital de elevación (DEM) a partir de puntos medidos (RF-02.3).

Con los puntos (longitud, latitud, elevación) de una parcela se construye una superficie
z = f(x, y) y se muestrea en un Grid regular. Se usa un spline de placa delgada:

    f(x, y) = a₀ + a₁·x + a₂·y + Σ wᵢ · φ(‖(x, y) − (xᵢ, yᵢ)‖),   φ(r) = r²·ln r

Es la superficie que pasa exactamente por todos los puntos y minimiza la energía de
flexión ∬ (f_xx² + 2·f_xy² + f_yy²) dA. Por eso es suave y tiene segundas derivadas,
y la Hessiana que calcule la topografía tiene sentido. Además reproduce exactamente
cualquier plano (por el término a₀ + a₁·x + a₂·y).

Antes de interpolar, las posiciones se proyectan a metros con la proyección local de
área igual de motor.geodesia, así que el Grid resultante ya está en metros.
Este módulo no importa Django.
"""

import math

import numpy as np
import shapely
from scipy.interpolate import RBFInterpolator
from shapely.geometry import Polygon

from motor import geodesia
from motor.grid import Grid

CELDAS_MAXIMAS_POR_LADO = 200
PASO_MINIMO_M = 1.0
# Con muchos puntos, cada celda se calcula solo con sus vecinos más cercanos.
PUNTOS_SIN_VECINDAD = 500
VECINOS = 64
# Si el ancho de la nube de puntos es menor a esta fracción de su largo, están alineados.
RELACION_MINIMA_DE_ANCHO = 1e-3


class DatosInsuficientes(ValueError):
    """Los puntos no alcanzan para construir una superficie."""


def _como_vector(valores, nombre):
    vector = np.asarray(valores, dtype=float).ravel()
    if not np.all(np.isfinite(vector)):
        raise DatosInsuficientes(f"Hay valores de {nombre} vacíos o no numéricos.")
    return vector


def _puntos_validos(longitudes, latitudes, elevaciones):
    """Valida los puntos, quita repetidos idénticos y devuelve tres vectores."""
    lon = _como_vector(longitudes, "longitud")
    lat = _como_vector(latitudes, "latitud")
    z = _como_vector(elevaciones, "elevación")
    if not len(lon) == len(lat) == len(z):
        raise DatosInsuficientes("Longitudes, latitudes y elevaciones deben ser igual de largas.")
    for lo, la, el in zip(lon, lat, z, strict=True):
        geodesia.validar_coordenada(lo, la)
        geodesia.validar_elevacion(el)

    unicos = {}
    for lo, la, el in zip(lon, lat, z, strict=True):
        anterior = unicos.setdefault((lo, la), el)
        if anterior != el:
            raise DatosInsuficientes(
                f"El punto ({la}, {lo}) aparece dos veces con elevaciones distintas "
                f"({anterior} y {el} m)."
            )
    if len(unicos) < 3:
        raise DatosInsuficientes("Se necesitan al menos 3 puntos distintos.")
    (lon, lat), z = zip(*unicos.keys(), strict=True), list(unicos.values())
    return np.array(lon), np.array(lat), np.array(z)


def interpolador(x, y, z):
    """Spline de placa delgada que pasa por los puntos (x, y, z), con x e y en metros.

    Devuelve una función f(xs, ys) que acepta matrices de coordenadas.
    """
    x, y, z = (np.asarray(v, dtype=float).ravel() for v in (x, y, z))
    # Valores singulares de las posiciones centradas: si el menor es casi cero frente al
    # mayor, los puntos están (prácticamente) sobre una línea. Al proyectar, una fila de
    # puntos a la misma latitud se curva un poco, por eso no basta con buscar un cero exacto.
    singulares = np.linalg.svd(np.column_stack([x - x.mean(), y - y.mean()]), compute_uv=False)
    if singulares[-1] <= RELACION_MINIMA_DE_ANCHO * singulares[0]:
        raise DatosInsuficientes(
            "Los puntos están alineados: no alcanzan para describir una superficie."
        )
    vecinos = None if len(x) <= PUNTOS_SIN_VECINDAD else VECINOS
    spline = RBFInterpolator(
        np.column_stack([x, y]), z, kernel="thin_plate_spline", degree=1, neighbors=vecinos
    )

    def f(xs, ys):
        xs, ys = np.broadcast_arrays(np.asarray(xs, dtype=float), np.asarray(ys, dtype=float))
        return spline(np.column_stack([xs.ravel(), ys.ravel()])).reshape(xs.shape)

    return f


def _paso_automatico(ancho, alto):
    lado = max(ancho, alto)
    return max(lado / (CELDAS_MAXIMAS_POR_LADO - 1), PASO_MINIMO_M)


def generar_dem(longitudes, latitudes, elevaciones, poligono=None, paso_m=None, centro=None):
    """Construye el DEM de los puntos y lo devuelve como Grid en metros.

    - poligono: coordenadas GeoJSON del polígono de la parcela. Si se da, el DEM cubre
      su rectángulo envolvente y las celdas fuera del polígono quedan sin dato (NaN).
      Si no, cubre el rectángulo envolvente de los puntos.
    - paso_m: tamaño de celda en metros. Si no se da, se elige para que el lado mayor
      tenga como mucho CELDAS_MAXIMAS_POR_LADO celdas (y nunca menos de 1 m).
    - centro: (longitud, latitud) donde se centra la proyección. Por omisión, el
      centroide del polígono o el promedio de los puntos.
    """
    lon, lat, z = _puntos_validos(longitudes, latitudes, elevaciones)

    poligono_geo = geodesia.validar_poligono(poligono) if poligono is not None else None
    if centro is None:
        if poligono_geo is not None:
            centro = (poligono_geo.centroid.x, poligono_geo.centroid.y)
        else:
            centro = (float(lon.mean()), float(lat.mean()))
    transformador = geodesia.proyeccion_local(*centro)

    x, y = transformador.transform(lon, lat)
    f = interpolador(x, y, z)

    poligono_m = None
    if poligono_geo is not None:
        poligono_m = Polygon(
            np.column_stack(transformador.transform(*poligono_geo.exterior.xy)),
            [
                np.column_stack(transformador.transform(*hueco.xy))
                for hueco in poligono_geo.interiors
            ],
        )
        x_min, y_min, x_max, y_max = poligono_m.bounds
    else:
        x_min, y_min, x_max, y_max = x.min(), y.min(), x.max(), y.max()

    paso = float(paso_m) if paso_m is not None else _paso_automatico(x_max - x_min, y_max - y_min)
    if not (math.isfinite(paso) and paso > 0):
        raise ValueError("El tamaño de celda debe ser un número positivo.")
    columnas = max(int(math.floor((x_max - x_min) / paso)) + 1, 2)
    filas = max(int(math.floor((y_max - y_min) / paso)) + 1, 2)

    grid = Grid(
        z=np.zeros((filas, columnas)),
        dx=paso,
        dy=paso,
        origen=(x_min, y_min),
        crs=geodesia.crs_local(*centro),
    )
    xs, ys = grid.coordenadas()
    elevacion = f(xs, ys)
    if poligono_m is not None:
        # Las celdas cuyo centro cae fuera del polígono (o en un hueco) quedan sin dato.
        elevacion = np.where(shapely.intersects_xy(poligono_m, xs, ys), elevacion, np.nan)
    grid.z = elevacion
    return grid
