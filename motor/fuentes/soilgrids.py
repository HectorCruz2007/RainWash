"""Conector de ISRIC SoilGrids 2.0: arena, limo y arcilla en un punto.

Hay dos formas de obtener el dato:

- consultar_archivos(): lee los mapas publicados en https://files.isric.org (VRT de
  GeoTIFF optimizados para la nube) con rasterio. Es la principal, porque no depende
  del servicio de consultas.
- consultar(): la API REST (beta) en https://rest.isric.org/soilgrids/v2.0/docs. ISRIC
  la pausó a finales de 2026; queda como respaldo. Pide unas 5 consultas por minuto,
  por eso el cliente espera 12 s entre consultas.

Las dos guardan cada resultado en la caché. SoilGrids es un modelo de predicción: los valores
siempre son estimados.
"""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from motor.textura import Granulometria

from .base import ClienteFuente, FuenteNoDisponible
from .raster import abrir_remoto

FUENTE = "ISRIC SoilGrids 2.0"
URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
URL_ARCHIVOS = "https://files.isric.org/soilgrids/latest/data/"
# Los mapas guardan g/kg como enteros; entre 10 da porcentaje (igual que d_factor).
FACTOR_ARCHIVOS = 10
PROPIEDADES = ("sand", "silt", "clay")

# Capa superficial que más influye en la infiltración: 0–30 cm, ponderada por espesor.
PROFUNDIDADES_CM = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15}


class SinDatosDeSuelo(Exception):
    """SoilGrids no tiene predicción en ese punto (agua, zona urbana, roca)."""


@dataclass(frozen=True)
class TexturaSoilGrids:
    granulometria: Granulometria
    fuente: str
    url: str
    fecha_consulta: object


def cliente(carpeta_cache, **opciones):
    opciones.setdefault("intervalo_minimo", 12.0)
    # Si SoilGrids no contesta en 15 s, casi nunca contesta después: mejor avisar pronto.
    opciones.setdefault("timeout", 15)
    return ClienteFuente(FUENTE, URL, carpeta_cache, **opciones)


def parametros(longitud, latitud):
    # Cuatro decimales (~11 m): suficiente para celdas de 250 m y reutiliza mejor la caché.
    return {
        "lon": round(float(longitud), 4),
        "lat": round(float(latitud), 4),
        "property": list(PROPIEDADES),
        "depth": list(PROFUNDIDADES_CM),
        "value": "mean",
    }


def leer_granulometria(datos):
    """Promedio 0–30 cm de arena, limo y arcilla (en %) desde la respuesta JSON."""
    promedios = {}
    for capa in datos.get("properties", {}).get("layers", []):
        nombre = capa.get("name")
        if nombre not in PROPIEDADES:
            continue
        # Los valores vienen en g/kg; d_factor (10) los convierte a porcentaje.
        factor = capa.get("unit_measure", {}).get("d_factor") or 1
        suma = peso = 0.0
        for profundidad in capa.get("depths", []):
            espesor = PROFUNDIDADES_CM.get(profundidad.get("label"))
            valor = profundidad.get("values", {}).get("mean")
            if espesor and valor is not None:
                suma += espesor * valor / factor
                peso += espesor
        if peso:
            promedios[nombre] = suma / peso
    if set(promedios) != set(PROPIEDADES):
        raise SinDatosDeSuelo("SoilGrids no tiene textura para este punto.")
    return Granulometria.normalizada(promedios["sand"], promedios["silt"], promedios["clay"])


def consultar(longitud, latitud, cliente_fuente):
    """Granulometría del punto, con su procedencia."""
    # ClienteFuente envía las listas como parámetros repetidos (property=sand&property=…).
    respuesta = cliente_fuente.obtener(params=parametros(longitud, latitud))
    return TexturaSoilGrids(
        granulometria=leer_granulometria(respuesta.json()),
        fuente=respuesta.fuente,
        url=respuesta.url,
        fecha_consulta=respuesta.fecha_consulta,
    )


def url_archivo(propiedad, profundidad):
    return f"{URL_ARCHIVOS}{propiedad}/{propiedad}_{profundidad}_mean.vrt"


def valor_en_punto(dataset, longitud, latitud):
    """Valor del píxel bajo el punto, o None si no hay predicción ahí.

    Los mapas de SoilGrids están en proyección homolosina de Goode: el punto se
    convierte a esa proyección antes de buscar el píxel.
    """
    from pyproj import Transformer

    transformador = Transformer.from_crs("EPSG:4326", dataset.crs.to_wkt(), always_xy=True)
    x, y = transformador.transform(longitud, latitud)
    izquierda, abajo, derecha, arriba = dataset.bounds
    if not (izquierda <= x < derecha and abajo < y <= arriba):
        return None
    valor = next(dataset.sample([(x, y)]))[0]
    if dataset.nodata is not None and valor == dataset.nodata:
        return None
    return float(valor)


def _leer_capa(abrir, propiedad, profundidad, longitud, latitud):
    with abrir(url_archivo(propiedad, profundidad)) as dataset:
        return valor_en_punto(dataset, longitud, latitud)


def consultar_archivos(longitud, latitud, carpeta_cache, *, abrir=abrir_remoto, ahora=None):
    """Granulometría del punto leyendo los mapas de SoilGrids, desde la caché si ya se leyó."""
    longitud, latitud = round(float(longitud), 4), round(float(latitud), 4)
    clave = hashlib.sha256(f"archivos {longitud} {latitud}".encode()).hexdigest()
    cache = Path(carpeta_cache) / f"{clave}.json"
    if cache.exists():
        datos = json.loads(cache.read_text(encoding="utf-8"))
        return TexturaSoilGrids(
            Granulometria(**datos["granulometria"]),
            FUENTE,
            URL_ARCHIVOS,
            datetime.fromisoformat(datos["fecha_consulta"]),
        )

    capas = [(p, d) for p in PROPIEDADES for d in PROFUNDIDADES_CM]
    try:
        # Las 9 capas (3 propiedades × 3 profundidades) se leen al mismo tiempo.
        with ThreadPoolExecutor(max_workers=len(capas)) as hilos:
            valores = list(
                hilos.map(lambda capa: _leer_capa(abrir, *capa, longitud, latitud), capas)
            )
    except Exception as error:  # GDAL lanza distintos errores de red y de lectura.
        raise FuenteNoDisponible(
            f"{FUENTE} (archivos) no respondió ({type(error).__name__})"
        ) from None

    # Mismo formato que la respuesta de la API, para reutilizar leer_granulometria.
    respuesta = {"properties": {"layers": []}}
    for propiedad in PROPIEDADES:
        respuesta["properties"]["layers"].append(
            {
                "name": propiedad,
                "unit_measure": {"d_factor": FACTOR_ARCHIVOS},
                "depths": [
                    {"label": profundidad, "values": {"mean": valor}}
                    for (p, profundidad), valor in zip(capas, valores, strict=True)
                    if p == propiedad
                ],
            }
        )
    granulometria = leer_granulometria(respuesta)

    fecha = (ahora or (lambda: datetime.now(UTC)))()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps(
            {
                "granulometria": {
                    "arena": granulometria.arena,
                    "limo": granulometria.limo,
                    "arcilla": granulometria.arcilla,
                },
                "fecha_consulta": fecha.isoformat(),
            }
        ),
        encoding="utf-8",
    )
    return TexturaSoilGrids(granulometria, FUENTE, URL_ARCHIVOS, fecha)
