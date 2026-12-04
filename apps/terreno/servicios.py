"""Casos de uso del terreno: importar un GeoTIFF o descargar el DEM de una parcela.

Las vistas llaman a estas funciones; así la lógica se prueba sin pasar por formularios.
Los errores que se le pueden mostrar al usuario son ImportacionInvalida, FaltaLlave,
FuenteNoDisponible y ParcelaSinPoligono.
"""

import os
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.comun.models import Origen
from apps.terreno.importacion import ImportacionInvalida, leer_geotiff
from apps.terreno.models import ModeloElevacion
from motor.fuentes import opentopography
from motor.fuentes.base import FuenteNoDisponible
from motor.fuentes.opentopography import FaltaLlave

# Nombre de la variable de entorno (en .env) con la llave de OpenTopography
VARIABLE_LLAVE = "OPENTOPOGRAPHY_API_KEY"

__all__ = [
    "FaltaLlave",
    "FuenteNoDisponible",
    "ImportacionInvalida",
    "ParcelaSinPoligono",
    "descargar_dem_opentopography",
    "importar_geotiff",
]


class ParcelaSinPoligono(ValueError):
    """La parcela no tiene polígono, y hace falta para saber qué zona descargar."""


def importar_geotiff(
    parcela, archivo, nombre_archivo, *, nombre=None
) -> ModeloElevacion:
    """Importa un GeoTIFF subido por el usuario (RF-02.1) y lo recorta a la parcela (RF-02.2).

    `archivo` son los bytes o un archivo abierto. Si la parcela aún no tiene polígono se
    conserva todo el GeoTIFF.
    """
    grid = leer_geotiff(archivo, _poligono_de(parcela))
    modelo = ModeloElevacion.desde_grid(
        grid,
        parcela,
        nombre or f"Importado: {nombre_archivo}"[:120],
        origen=Origen.ARCHIVO,
        fuente=nombre_archivo[:120],
        fecha_consulta=timezone.now(),
    )
    modelo.save()
    return modelo


def descargar_dem_opentopography(
    parcela, *, api_key=None, nombre=None, cliente=None, refrescar=False
) -> ModeloElevacion:
    """Descarga el DEM Copernicus GLO-30 de la zona de la parcela y lo guarda.

    La llave sale de la variable de entorno OPENTOPOGRAPHY_API_KEY, salvo que se pase
    `api_key`. Si el mismo recuadro ya se descargó, sale de la caché (datos_cache/).
    """
    poligono = _poligono_de(parcela)
    if poligono is None:
        raise ParcelaSinPoligono(
            "Dibuja el polígono de la parcela antes de descargar su DEM."
        )

    respuesta = opentopography.descargar_dem(
        opentopography.recuadro_de_poligono(poligono),
        api_key if api_key is not None else os.environ.get(VARIABLE_LLAVE, ""),
        Path(settings.DATOS_CACHE_DIR) / "opentopography",
        cliente=cliente,
        refrescar=refrescar,
    )
    grid = leer_geotiff(respuesta.contenido, poligono)
    modelo = ModeloElevacion.desde_grid(
        grid,
        parcela,
        nombre or "DEM Copernicus GLO-30 (OpenTopography)",
        origen=Origen.EXTERNA,
        fuente=respuesta.fuente,
        fecha_consulta=respuesta.fecha_consulta,
    )
    modelo.save()
    return modelo


def _poligono_de(parcela):
    return parcela.geometria["coordinates"] if parcela.geometria else None
