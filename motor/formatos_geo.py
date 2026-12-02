"""Lectura de archivos geoespaciales: GeoJSON, KML y KMZ (RF-01.3).

Convierte el archivo en polígonos (coordenadas GeoJSON) y puntos (longitud, latitud,
elevación y nombre). No valida rangos: de eso se encargan motor.geodesia y los modelos.
Este módulo no importa Django.

- GeoJSON: Polygon, MultiPolygon, Point y MultiPoint, sueltos o dentro de Feature y
  FeatureCollection. La elevación de un punto es su tercera coordenada o la propiedad
  "elevacion" (también "elevation", "ele", "altura" o "z").
- KML (Google Earth) y KMZ (KML comprimido): Polygon y Point, también dentro de
  MultiGeometry. Google Earth guarda una altitud aunque no la use; por eso la altitud
  de un punto solo cuenta si su altitudeMode es "absolute". Si no, la elevación puede
  venir en ExtendedData con el nombre "elevacion".
"""

import io
import json
import zipfile
from dataclasses import dataclass, field

from defusedxml import ElementTree

NOMBRES_DE_ELEVACION = ("elevacion", "elevación", "elevation", "ele", "altura", "z")
NOMBRES_DE_ETIQUETA = ("nombre", "name", "descripcion", "descripción", "description")


class FormatoInvalido(ValueError):
    """El archivo no se pudo leer como el formato que dice ser."""


@dataclass
class PuntoLeido:
    longitud: object
    latitud: object
    elevacion: object = None
    nombre: str = ""


@dataclass
class DatosGeograficos:
    poligonos: list = field(default_factory=list)  # cada uno: lista de anillos GeoJSON
    puntos: list = field(default_factory=list)  # PuntoLeido


def _primera_propiedad(propiedades, nombres):
    minusculas = {str(clave).lower(): valor for clave, valor in (propiedades or {}).items()}
    for nombre in nombres:
        if minusculas.get(nombre) not in (None, ""):
            return minusculas[nombre]
    return None


# --- GeoJSON ---


def leer_geojson(contenido):
    """Lee un GeoJSON (texto o bytes)."""
    try:
        datos = json.loads(contenido)
    except (ValueError, UnicodeDecodeError) as error:
        raise FormatoInvalido(f"El archivo no es un GeoJSON válido: {error}") from error
    resultado = DatosGeograficos()
    _recorrer_geojson(datos, {}, resultado)
    return resultado


def _recorrer_geojson(objeto, propiedades, resultado):
    if not isinstance(objeto, dict):
        raise FormatoInvalido("El GeoJSON debe ser un objeto con un campo «type».")
    tipo = objeto.get("type")
    if tipo == "FeatureCollection":
        for rasgo in objeto.get("features") or []:
            _recorrer_geojson(rasgo, {}, resultado)
    elif tipo == "Feature":
        if objeto.get("geometry"):
            _recorrer_geojson(objeto["geometry"], objeto.get("properties") or {}, resultado)
    elif tipo == "GeometryCollection":
        for geometria in objeto.get("geometries") or []:
            _recorrer_geojson(geometria, propiedades, resultado)
    elif tipo == "Polygon":
        resultado.poligonos.append(objeto.get("coordinates"))
    elif tipo == "MultiPolygon":
        resultado.poligonos.extend(objeto.get("coordinates") or [])
    elif tipo == "Point":
        resultado.puntos.append(_punto_geojson(objeto.get("coordinates"), propiedades))
    elif tipo == "MultiPoint":
        for posicion in objeto.get("coordinates") or []:
            resultado.puntos.append(_punto_geojson(posicion, propiedades))
    elif tipo in ("LineString", "MultiLineString"):
        pass  # Las líneas no son parcelas ni puntos: se ignoran.
    else:
        raise FormatoInvalido(f"Tipo de GeoJSON no reconocido: {tipo!r}.")


def _punto_geojson(posicion, propiedades):
    if not isinstance(posicion, list | tuple) or len(posicion) < 2:
        raise FormatoInvalido(f"Un punto debe ser [longitud, latitud]; se encontró {posicion!r}.")
    elevacion = posicion[2] if len(posicion) > 2 else None
    if elevacion is None:
        elevacion = _primera_propiedad(propiedades, NOMBRES_DE_ELEVACION)
    nombre = _primera_propiedad(propiedades, NOMBRES_DE_ETIQUETA) or ""
    return PuntoLeido(posicion[0], posicion[1], elevacion, str(nombre))


# --- KML y KMZ ---


def _local(etiqueta):
    """Nombre de la etiqueta sin el espacio de nombres: {http://...}Point -> Point."""
    return etiqueta.rsplit("}", 1)[-1]


def _hijos(nodo, nombre):
    return [hijo for hijo in nodo.iter() if _local(hijo.tag) == nombre]


def _texto(nodo, nombre):
    for hijo in nodo:
        if _local(hijo.tag) == nombre:
            return (hijo.text or "").strip()
    return ""


def _coordenadas(texto):
    """'lon,lat,alt lon,lat,alt …' -> [[lon, lat, alt?], …] como números."""
    posiciones = []
    for tupla in texto.split():
        try:
            posiciones.append([float(valor) for valor in tupla.split(",")])
        except ValueError as error:
            raise FormatoInvalido(f"Coordenada de KML no válida: {tupla!r}.") from error
    return posiciones


def leer_kml(contenido):
    """Lee un KML (bytes o texto)."""
    try:
        raiz = ElementTree.fromstring(contenido)
    except ElementTree.ParseError as error:
        raise FormatoInvalido(f"El archivo no es un KML válido: {error}") from error
    except Exception as error:  # defusedxml rechaza entidades y DTD peligrosos
        raise FormatoInvalido(f"El KML contiene construcciones no permitidas: {error}") from error

    resultado = DatosGeograficos()
    for marca in _hijos(raiz, "Placemark"):
        nombre = _texto(marca, "name")
        datos_extra = {
            dato.get("name", ""): _texto(dato, "value") for dato in _hijos(marca, "Data")
        }
        for poligono in _hijos(marca, "Polygon"):
            anillos = []
            for borde in ("outerBoundaryIs", "innerBoundaryIs"):
                for contenedor in _hijos(poligono, borde):
                    for coordenadas in _hijos(contenedor, "coordinates"):
                        anillos.append(_coordenadas(coordenadas.text or ""))
            resultado.poligonos.append(anillos)
        for punto in _hijos(marca, "Point"):
            posiciones = []
            for coordenadas in _hijos(punto, "coordinates"):
                posiciones.extend(_coordenadas(coordenadas.text or ""))
            if len(posiciones) != 1:
                raise FormatoInvalido(f"El punto «{nombre}» debe tener una sola coordenada.")
            posicion = posiciones[0]
            if len(posicion) < 2:
                raise FormatoInvalido(f"El punto «{nombre}» no tiene longitud y latitud.")
            absoluta = _texto(punto, "altitudeMode") == "absolute"
            elevacion = posicion[2] if absoluta and len(posicion) > 2 else None
            if elevacion is None:
                elevacion = _primera_propiedad(datos_extra, NOMBRES_DE_ELEVACION)
            resultado.puntos.append(PuntoLeido(posicion[0], posicion[1], elevacion, nombre))
    return resultado


def leer_kmz(contenido):
    """Lee un KMZ: un ZIP que contiene un archivo .kml (normalmente doc.kml)."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as comprimido:
            nombres = [n for n in comprimido.namelist() if n.lower().endswith(".kml")]
            if not nombres:
                raise FormatoInvalido("El KMZ no contiene ningún archivo .kml.")
            principal = "doc.kml" if "doc.kml" in nombres else nombres[0]
            return leer_kml(comprimido.read(principal))
    except zipfile.BadZipFile as error:
        raise FormatoInvalido("El archivo KMZ está dañado o no es un KMZ.") from error


LECTORES = {".geojson": leer_geojson, ".json": leer_geojson, ".kml": leer_kml, ".kmz": leer_kmz}
