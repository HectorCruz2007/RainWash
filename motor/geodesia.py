"""Geografía de las parcelas: validar ubicaciones (RF-01.8) y calcular superficies (RF-01.7).

Todas las posiciones van en el orden de GeoJSON, (longitud, latitud), en grados del
sistema WGS 84. Un polígono se recibe como en GeoJSON: una lista de anillos, donde el
primero es el borde exterior y los siguientes son huecos. Este módulo no importa Django.
"""

import math

from pyproj import Transformer
from shapely.geometry import Point, Polygon
from shapely.validation import explain_validity

LATITUD_MIN, LATITUD_MAX = -90.0, 90.0
LONGITUD_MIN, LONGITUD_MAX = -180.0, 180.0
# El punto más bajo y el más alto de la superficie terrestre: la orilla del mar Muerto
# y la cima del Everest. Una elevación fuera de este rango es un error de captura.
ELEVACION_MIN_MSNM, ELEVACION_MAX_MSNM = -430.0, 8849.0

M2_POR_HECTAREA = 10_000


class GeometriaInvalida(ValueError):
    """Una coordenada, una elevación o un polígono no corresponde a una ubicación válida."""


def _numero(valor, nombre):
    """Devuelve `valor` como float si es un número finito; si no, lanza GeometriaInvalida."""
    if isinstance(valor, bool) or not isinstance(valor, int | float) or not math.isfinite(valor):
        raise GeometriaInvalida(f"La {nombre} debe ser un número, no {valor!r}.")
    return float(valor)


def validar_coordenada(longitud, latitud):
    """Revisa que la posición exista en la Tierra. Devuelve (longitud, latitud) como floats."""
    longitud = _numero(longitud, "longitud")
    latitud = _numero(latitud, "latitud")
    if not LATITUD_MIN <= latitud <= LATITUD_MAX:
        raise GeometriaInvalida(f"La latitud {latitud} está fuera del rango de -90 a 90 grados.")
    if not LONGITUD_MIN <= longitud <= LONGITUD_MAX:
        raise GeometriaInvalida(
            f"La longitud {longitud} está fuera del rango de -180 a 180 grados."
        )
    return longitud, latitud


def validar_elevacion(elevacion_msnm):
    """Revisa que la elevación, en metros sobre el nivel del mar, sea posible en tierra firme."""
    elevacion_msnm = _numero(elevacion_msnm, "elevación")
    if not ELEVACION_MIN_MSNM <= elevacion_msnm <= ELEVACION_MAX_MSNM:
        raise GeometriaInvalida(
            f"La elevación {elevacion_msnm} m está fuera del rango posible en tierra "
            f"({ELEVACION_MIN_MSNM:g} a {ELEVACION_MAX_MSNM:g} m.s.n.m.)."
        )
    return elevacion_msnm


def _anillo(posiciones, numero):
    """Convierte un anillo GeoJSON en una lista de (longitud, latitud) validadas."""
    if not isinstance(posiciones, list):
        raise GeometriaInvalida(
            f"El anillo {numero} del polígono debe ser una lista de posiciones."
        )
    anillo = []
    for posicion in posiciones:
        # GeoJSON permite una tercera cifra (altura); aquí solo importan las dos primeras.
        if not isinstance(posicion, list | tuple) or len(posicion) < 2:
            raise GeometriaInvalida(f"La posición {posicion!r} debe ser [longitud, latitud].")
        anillo.append(validar_coordenada(posicion[0], posicion[1]))
    return anillo


def validar_poligono(anillos):
    """Revisa un polígono en formato de coordenadas GeoJSON y lo devuelve como Polygon de shapely.

    Rechaza posiciones fuera de la Tierra, bordes con menos de tres vértices distintos,
    polígonos sin superficie y bordes que se cruzan consigo mismos.
    """
    if not isinstance(anillos, list) or not anillos:
        raise GeometriaInvalida("El polígono necesita al menos su borde exterior.")
    exterior, *huecos = (_anillo(anillo, numero) for numero, anillo in enumerate(anillos, 1))

    if len(set(exterior)) < 3:
        raise GeometriaInvalida("El polígono necesita al menos 3 vértices distintos.")
    if any(len(set(hueco)) < 3 for hueco in huecos):
        raise GeometriaInvalida("Cada hueco del polígono necesita al menos 3 vértices distintos.")

    poligono = Polygon(exterior, huecos)
    # Se revisa la envolvente convexa y no el área: un borde que se cruza en forma de moño
    # también da área 0, porque sus dos mitades giran en sentidos opuestos.
    if poligono.convex_hull.area == 0:
        raise GeometriaInvalida("El polígono no encierra superficie: sus vértices están alineados.")
    if not poligono.is_valid:
        razon = explain_validity(poligono)
        if razon.startswith("Self-intersection"):
            raise GeometriaInvalida("El borde del polígono se cruza consigo mismo.")
        raise GeometriaInvalida(f"El polígono no es válido ({razon}).")
    return poligono


def crs_local(longitud_centro, latitud_centro):
    """Definición PROJ de la proyección azimutal de Lambert de área igual, en metros,
    centrada en la posición dada. Sirve para guardar en qué sistema está un Grid."""
    return (
        f"+proj=laea +lat_0={latitud_centro} +lon_0={longitud_centro} "
        "+x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
    )


def proyeccion_local(longitud_centro, latitud_centro):
    """Transformador de grados a metros con una proyección azimutal de Lambert de área igual.

    Al estar centrada en la parcela, conserva las áreas y deforma muy poco las distancias,
    así que en el plano (x, y) resultante se puede integrar como en el plano cartesiano.
    """
    return Transformer.from_crs(
        "EPSG:4326", crs_local(longitud_centro, latitud_centro), always_xy=True
    )


def area_green(xs, ys):
    """Área encerrada por una curva poligonal cerrada, por el teorema de Green.

    A = ½ ∮ (x dy − y dx). Sobre cada lado recto del polígono la integral es exacta y da
    la fórmula del shoelace: A = ½ |Σ (xᵢ·yᵢ₊₁ − xᵢ₊₁·yᵢ)|. No importa el sentido de giro.
    """
    if len(xs) != len(ys):
        raise ValueError("xs y ys deben tener el mismo número de vértices.")
    n = len(xs)
    suma = sum(xs[i] * ys[(i + 1) % n] - xs[(i + 1) % n] * ys[i] for i in range(n))
    return abs(suma) / 2


def area_m2(anillos):
    """Superficie del polígono en metros cuadrados: borde exterior menos huecos."""
    poligono = validar_poligono(anillos)
    centro = poligono.centroid
    transformador = proyeccion_local(centro.x, centro.y)

    def area_del_anillo(anillo):
        longitudes, latitudes = zip(*anillo.coords, strict=True)
        xs, ys = transformador.transform(longitudes, latitudes)
        return area_green(xs, ys)

    huecos = sum(area_del_anillo(hueco) for hueco in poligono.interiors)
    return area_del_anillo(poligono.exterior) - huecos


def area_hectareas(anillos):
    return area_m2(anillos) / M2_POR_HECTAREA


def contiene(anillos, longitud, latitud):
    """Indica si la posición está dentro del polígono o sobre su borde."""
    longitud, latitud = validar_coordenada(longitud, latitud)
    return validar_poligono(anillos).covers(Point(longitud, latitud))
