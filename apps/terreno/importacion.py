"""Lectura de un GeoTIFF de elevación como Grid, recortado al polígono de la parcela.

Es la puerta de entrada de los DEM (RF-02.1 y RF-02.2): sirve igual para un archivo
subido por el usuario y para el que descarga OpenTopography.

Qué hace con el archivo:
- Voltea las filas si hace falta: los GeoTIFF traen la fila 0 al norte, y motor.grid
  la quiere al sur (y crece hacia el norte).
- Convierte el nodata en NaN.
- Si hay polígono, conserva solo la zona que lo cubre más un margen de una celda, para
  que las celdas del borde de la parcela también tengan vecinas al derivar. Lo demás
  queda como NaN, y para el cálculo de flujo eso equivale a una salida.

La elevación se toma tal cual (se supone que está en metros).
"""

import math
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import CRS as _CRS
from pyproj import Transformer
from rasterio.errors import RasterioError
from rasterio.io import MemoryFile
from rasterio.windows import Window
from shapely.geometry import shape

from motor.grid import Grid

# Un DEM más grande que esto hay que recortarlo antes: el cálculo de flujo trabaja
# con unos 500 × 500 celdas, y leer más solo gasta memoria.
MAX_CELDAS = 4_000_000
MIN_CELDAS_VALIDAS = 9  # al menos 3 × 3 para poder derivar


class ImportacionInvalida(ValueError):
    """El archivo no se puede usar como DEM; el mensaje se le puede mostrar al usuario."""


def leer_geotiff(origen, poligono=None, *, margen_celdas: float = 1.0) -> Grid:
    """Lee un GeoTIFF y lo devuelve como Grid.

    `origen`: bytes, una ruta, o un archivo abierto (por ejemplo, el de un formulario).
    `poligono`: el campo "coordinates" de un Polygon GeoJSON en longitud y latitud
    (WGS 84), o None para conservar todo el archivo.
    """
    try:
        with _abrir(origen) as dataset:
            return _leer(dataset, poligono, margen_celdas)
    except ImportacionInvalida:
        raise
    except (
        RasterioError,
        ValueError,
    ) as error:  # ValueError: archivo vacío o sin formato
        raise ImportacionInvalida(
            f"No se pudo leer el archivo como GeoTIFF: {error}"
        ) from error


@contextmanager
def _abrir(origen):
    """Abre el dataset y lo cierra al terminar.

    El MemoryFile tiene que seguir vivo mientras se lee: si se descartara al abrir,
    Python podría liberarlo antes de tiempo y la lectura fallaría de forma intermitente.
    """
    if isinstance(origen, (str, Path)):
        with rasterio.open(origen) as dataset:
            yield dataset
        return
    contenido = origen if isinstance(origen, (bytes, bytearray)) else origen.read()
    with MemoryFile(bytes(contenido)) as memoria, memoria.open() as dataset:
        yield dataset


def _leer(dataset, poligono, margen_celdas) -> Grid:
    transformacion = dataset.transform
    if transformacion.b or transformacion.d:
        raise ImportacionInvalida(
            "El GeoTIFF está rotado; solo se admiten rejillas alineadas."
        )
    if transformacion.a <= 0 or transformacion.e == 0:
        raise ImportacionInvalida(
            "El GeoTIFF tiene una orientación de columnas no admitida."
        )
    if dataset.crs is None:
        raise ImportacionInvalida("El GeoTIFF no declara su sistema de coordenadas.")
    if dataset.crs.is_projected and dataset.crs.linear_units_factor[1] != 1:
        raise ImportacionInvalida(
            "Las unidades horizontales del GeoTIFF no son metros."
        )

    geografico = dataset.crs.is_geographic
    dx, dy = transformacion.a, abs(transformacion.e)

    area = None
    if poligono is not None:
        area = _poligono_en_el_crs(poligono, dataset.crs).buffer(
            margen_celdas * math.hypot(dx, dy)
        )
        ventana = _ventana_que_cubre(dataset, area)
    else:
        ventana = Window(0, 0, dataset.width, dataset.height)

    if ventana.width * ventana.height > MAX_CELDAS:
        raise ImportacionInvalida(
            "El DEM es demasiado grande: dibuja el polígono de la parcela para recortarlo."
        )

    z = dataset.read(1, window=ventana).astype(float)
    if dataset.nodata is not None:
        z[z == dataset.nodata] = np.nan
    z[~np.isfinite(z)] = np.nan

    # Esquina noroeste de la ventana y posición del centro de la primera celda
    esquina = dataset.window_transform(ventana)
    x0 = esquina.c + 0.5 * esquina.a
    if esquina.e < 0:  # la fila 0 es el norte: se voltea para que y crezca con la fila
        z = z[::-1]
        y0 = esquina.f + (z.shape[0] - 0.5) * esquina.e
    else:
        y0 = esquina.f + 0.5 * esquina.e

    crs = "EPSG:4326" if geografico else dataset.crs.to_string()
    grid = Grid(z, dx, dy, (x0, y0), crs=crs, nodata=np.nan)

    if area is not None:
        x, y = grid.coordenadas()
        grid.z[~shapely.intersects_xy(area, x, y)] = np.nan

    if min(grid.shape) < 3 or grid.validos.sum() < MIN_CELDAS_VALIDAS:
        raise ImportacionInvalida(
            "El DEM cubre muy pocas celdas de la parcela (se necesitan al menos 3 × 3); "
            "usa uno de mayor resolución o una parcela más grande."
        )
    return grid


def mascara_de_poligono(grid: Grid, coordenadas) -> np.ndarray:
    """Celdas del grid cuyo centro cae dentro del polígono (longitud y latitud, WGS 84).

    `coordenadas` es el campo "coordinates" de un Polygon GeoJSON. Sirve para limitar
    un análisis al interior de la parcela.
    """
    poligono = _poligono_en_el_crs(coordenadas, _CRS(grid.crs))
    x, y = grid.coordenadas()
    return np.asarray(shapely.intersects_xy(poligono, x, y), dtype=bool)


def _poligono_en_el_crs(coordenadas, crs):
    """El polígono (lon, lat) expresado en el sistema de coordenadas del raster."""
    try:
        poligono = shape({"type": "Polygon", "coordinates": coordenadas})
    except (TypeError, ValueError, IndexError, shapely.errors.ShapelyError) as error:
        raise ImportacionInvalida("El polígono de la parcela no es válido.") from error
    if poligono.is_empty:
        raise ImportacionInvalida("El polígono de la parcela está vacío.")
    if crs.to_epsg() == 4326:
        return poligono
    conversor = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    return shapely.transform(
        poligono, lambda c: np.column_stack(conversor.transform(c[:, 0], c[:, 1]))
    )


def _ventana_que_cubre(dataset, area) -> Window:
    """La ventana entera de celdas que cubre `area`, limitada al contenido del archivo."""
    oeste, sur, este, norte = area.bounds
    exacta = dataset.window(oeste, sur, este, norte)
    columna0 = max(0, math.floor(exacta.col_off))
    fila0 = max(0, math.floor(exacta.row_off))
    columna1 = min(dataset.width, math.ceil(exacta.col_off + exacta.width))
    fila1 = min(dataset.height, math.ceil(exacta.row_off + exacta.height))
    if columna1 <= columna0 or fila1 <= fila0:
        raise ImportacionInvalida("El GeoTIFF no cubre la parcela.")
    return Window(columna0, fila0, columna1 - columna0, fila1 - fila0)
