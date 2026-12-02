"""Conector de ESA WorldCover 2021 v200: cobertura del suelo dentro de un polígono.

El mapa está publicado como GeoTIFF optimizados para la nube (COG) en mosaicos de 3°×3°,
en un bucket público de AWS. rasterio (GDAL) lee solo los bloques del área pedida, así
que no se descarga el mosaico completo. Resolución: 10 m. Exactitud global: ~77 %.
"""

import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import shapely

from .raster import abrir_remoto

FUENTE = "ESA WorldCover 2021 v200"
URL_MOSAICO = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_{nombre}_Map.tif"
)
SIN_DATO = 0
# Límite de lectura (~10 km × 10 km); una parcela agrícola cabe de sobra.
MAX_LADO_PX = 1000

CLASES = {
    10: "Árboles",
    20: "Arbustos",
    30: "Pastizal",
    40: "Cultivos",
    50: "Construido",
    60: "Suelo desnudo o vegetación escasa",
    70: "Nieve y hielo",
    80: "Agua permanente",
    90: "Humedal herbáceo",
    95: "Manglar",
    100: "Musgo y liquen",
}


class SinDatosDeCobertura(Exception):
    """El polígono no tiene píxeles con clase de cobertura."""


@dataclass(frozen=True)
class CoberturaWorldCover:
    fracciones: dict  # clase WorldCover -> fracción del polígono (0–1)
    fuente: str
    url: str
    fecha_consulta: datetime

    @property
    def clase_dominante(self):
        return max(self.fracciones, key=self.fracciones.get)


def nombre_mosaico(longitud, latitud):
    """Nombre del mosaico 3°×3° que contiene el punto (esquina suroeste, p. ej. N18W102)."""
    lat = math.floor(latitud / 3) * 3
    lon = math.floor(longitud / 3) * 3
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"


def url_mosaico(longitud, latitud):
    return URL_MOSAICO.format(nombre=nombre_mosaico(longitud, latitud))


def fracciones_en_poligono(dataset, anillos):
    """Fracción de cada clase en los píxeles cuyo centro cae dentro del polígono.

    `dataset` es un raster abierto con rasterio en EPSG:4326; `anillos` son las
    coordenadas GeoJSON del polígono (longitud, latitud).
    """
    from rasterio.windows import Window

    poligono = shapely.Polygon(anillos[0], anillos[1:])
    oeste, sur, este, norte = poligono.bounds
    # Filas y columnas del rectángulo que envuelve al polígono, recortadas al raster.
    col_ini, fila_ini = ~dataset.transform @ (oeste, norte)
    col_fin, fila_fin = ~dataset.transform @ (este, sur)
    col_ini = min(max(math.floor(col_ini), 0), dataset.width - 1)
    fila_ini = min(max(math.floor(fila_ini), 0), dataset.height - 1)
    ancho = min(max(math.ceil(col_fin) - col_ini, 1), dataset.width - col_ini, MAX_LADO_PX)
    alto = min(max(math.ceil(fila_fin) - fila_ini, 1), dataset.height - fila_ini, MAX_LADO_PX)
    ventana = Window(col_ini, fila_ini, ancho, alto)
    clases = dataset.read(1, window=ventana)

    filas, columnas = np.indices(clases.shape)
    transformacion = dataset.window_transform(ventana)
    xs, ys = transformacion @ (columnas + 0.5, filas + 0.5)
    dentro = shapely.contains_xy(poligono, xs, ys)
    if not dentro.any():
        # Polígono más chico que un píxel: se usa el píxel de su centro.
        dentro = np.zeros_like(dentro)
        centro = poligono.representative_point()
        columna, fila = ~transformacion @ (centro.x, centro.y)
        dentro[min(int(fila), alto - 1), min(int(columna), ancho - 1)] = True

    conteo = Counter(int(c) for c in clases[dentro] if c != SIN_DATO)
    total = sum(conteo.values())
    if not total:
        raise SinDatosDeCobertura("WorldCover no tiene cobertura para este polígono.")
    return {clase: n / total for clase, n in conteo.most_common()}


def consultar(anillos, carpeta_cache, *, abrir=abrir_remoto, ahora=None):
    """Fracciones de cobertura del polígono, desde la caché si ya se consultó."""
    centro = shapely.Polygon(anillos[0], anillos[1:]).representative_point()
    url = url_mosaico(centro.x, centro.y)
    clave = hashlib.sha256(json.dumps([url, anillos]).encode("utf-8")).hexdigest()
    cache = Path(carpeta_cache) / f"{clave}.json"
    if cache.exists():
        datos = json.loads(cache.read_text(encoding="utf-8"))
        fracciones = {int(k): v for k, v in datos["fracciones"].items()}
        fecha = datetime.fromisoformat(datos["fecha_consulta"])
        return CoberturaWorldCover(fracciones, FUENTE, url, fecha)

    try:
        with abrir(url) as dataset:
            fracciones = fracciones_en_poligono(dataset, anillos)
    except SinDatosDeCobertura:
        raise
    except Exception as error:  # GDAL lanza distintos errores de red y de lectura.
        from .base import FuenteNoDisponible

        raise FuenteNoDisponible(f"{FUENTE} no respondió ({type(error).__name__}): {url}") from None

    fecha = (ahora or (lambda: datetime.now(UTC)))()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps({"fracciones": fracciones, "fecha_consulta": fecha.isoformat()}),
        encoding="utf-8",
    )
    return CoberturaWorldCover(fracciones, FUENTE, url, fecha)
