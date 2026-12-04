"""Conector de OpenTopography: DEM Copernicus GLO-30 (30 m) por recuadro (RF-02).

Descarga un GeoTIFF con la elevación de un recuadro en longitud y latitud (WGS 84).
Usa ClienteFuente, así que hereda reintentos, caché en disco y procedencia; aquí solo
se arma la consulta y se comprueba que lo recibido sea de verdad un GeoTIFF.

El servicio exige una llave de API (gratuita, con un límite diario de consultas), por
eso conviene no saltarse la caché. La llave se envía al servicio pero nunca queda en la
URL guardada ni en los mensajes de error.
"""

import math

from motor.fuentes.base import ClienteFuente, FuenteNoDisponible, Respuesta

URL_BASE = "https://portal.opentopography.org/API/globaldem"
FUENTE = "OpenTopography · Copernicus GLO-30"
DEMTYPE_POR_DEFECTO = "COP30"
DEMTYPES = {"COP30", "COP90", "SRTMGL1", "SRTMGL3", "NASADEM", "AW3D30"}

# Se agrega a la parcela para que el borde también tenga vecinas al derivar
# (0.003° ≈ 330 m, unas 10 celdas de 30 m).
MARGEN_GRADOS = 0.003
# Una parcela no necesita más: evita gastar consultas por un polígono mal dibujado.
LADO_MAXIMO_GRADOS = 1.0

# Los cuatro encabezados válidos de un archivo TIFF o BigTIFF
_ENCABEZADOS_TIFF = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")


class FaltaLlave(Exception):
    """No hay llave de API de OpenTopography."""


def recuadro_de_poligono(coordenadas, margen: float = MARGEN_GRADOS) -> dict:
    """El recuadro (oeste, sur, este, norte) que contiene a un polígono GeoJSON.

    `coordenadas` es el campo "coordinates" de un Polygon: una lista de anillos de
    puntos [longitud, latitud]. Solo cuenta el anillo exterior. El resultado se
    amplía `margen` grados por cada lado y se redondea a 6 decimales (~0.1 m),
    para que la misma parcela produzca siempre la misma consulta y la misma caché.
    """
    try:
        puntos = [(float(p[0]), float(p[1])) for p in coordenadas[0]]
    except (TypeError, ValueError, IndexError) as error:
        raise ValueError("coordenadas de polígono inválidas") from error
    if not puntos or not all(math.isfinite(v) for p in puntos for v in p):
        raise ValueError("coordenadas de polígono inválidas")
    if margen < 0:
        raise ValueError("el margen no puede ser negativo")

    longitudes = [p[0] for p in puntos]
    latitudes = [p[1] for p in puntos]
    return {
        "west": round(max(-180.0, min(longitudes) - margen), 6),
        "south": round(max(-90.0, min(latitudes) - margen), 6),
        "east": round(min(180.0, max(longitudes) + margen), 6),
        "north": round(min(90.0, max(latitudes) + margen), 6),
    }


def crear_cliente(carpeta_cache, **opciones) -> ClienteFuente:
    """El cliente HTTP de esta fuente. `opciones` se pasan a ClienteFuente (pruebas)."""
    ajustes = {
        "timeout": 120,  # un recuadro tarda más que una consulta de texto
        "intervalo_minimo": 1.0,
        "parametros_secretos": ("API_Key",),
    }
    ajustes.update(opciones)
    return ClienteFuente(FUENTE, URL_BASE, carpeta_cache, **ajustes)


def descargar_dem(
    recuadro: dict,
    api_key: str,
    carpeta_cache,
    *,
    demtype: str = DEMTYPE_POR_DEFECTO,
    cliente: ClienteFuente | None = None,
    refrescar: bool = False,
) -> Respuesta:
    """Descarga el DEM de un recuadro. `Respuesta.contenido` son los bytes del GeoTIFF.

    Si ya se descargó el mismo recuadro, sale de la caché sin consultar el servicio.
    Lanza FaltaLlave sin llave, ValueError con un recuadro inválido y
    FuenteNoDisponible si el servicio falla o no devuelve un GeoTIFF.
    """
    if not (api_key or "").strip():
        raise FaltaLlave("Falta la llave de OpenTopography: defínela en .env.")
    if demtype not in DEMTYPES:
        raise ValueError(f"demtype desconocido: {demtype}")
    _validar_recuadro(recuadro)

    cliente = cliente or crear_cliente(carpeta_cache)
    params = {
        "demtype": demtype,
        "south": f"{recuadro['south']:.6f}",
        "north": f"{recuadro['north']:.6f}",
        "west": f"{recuadro['west']:.6f}",
        "east": f"{recuadro['east']:.6f}",
        "outputFormat": "GTiff",
        "API_Key": api_key.strip(),
    }
    respuesta = cliente.obtener(params=params, refrescar=refrescar)

    if not respuesta.contenido.startswith(_ENCABEZADOS_TIFF):
        # El servicio contestó 200 o 204 sin un GeoTIFF: no se deja en la caché,
        # para que la siguiente consulta lo intente de nuevo.
        for ruta in cliente._rutas_cache(respuesta.url):
            ruta.unlink(missing_ok=True)
        raise FuenteNoDisponible(
            "OpenTopography no devolvió un GeoTIFF (sin datos para el recuadro "
            f"o error del servicio): {respuesta.url}"
        )
    return respuesta


def _validar_recuadro(recuadro: dict) -> None:
    try:
        oeste, sur = float(recuadro["west"]), float(recuadro["south"])
        este, norte = float(recuadro["east"]), float(recuadro["north"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("el recuadro necesita west, south, east y north") from error
    if not all(math.isfinite(v) for v in (oeste, sur, este, norte)):
        raise ValueError("el recuadro tiene valores no finitos")
    if not (-180 <= oeste < este <= 180 and -90 <= sur < norte <= 90):
        raise ValueError("el recuadro está fuera de rango o invertido")
    if este - oeste > LADO_MAXIMO_GRADOS or norte - sur > LADO_MAXIMO_GRADOS:
        raise ValueError(
            f"el recuadro mide más de {LADO_MAXIMO_GRADOS:g}°; revisa el polígono de la parcela"
        )
