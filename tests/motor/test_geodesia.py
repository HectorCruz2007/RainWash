import math

import pytest
from pyproj import Geod

from motor.geodesia import (
    GeometriaInvalida,
    area_green,
    area_hectareas,
    area_m2,
    contiene,
    proyeccion_local,
    validar_coordenada,
    validar_elevacion,
    validar_poligono,
)

# Una parcela de unos 110 m × 105 m en el centro de México, en orden [longitud, latitud].
PARCELA = [[[-99.0, 19.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.001], [-99.0, 19.0]]]

ELIPSOIDE = Geod(ellps="WGS84")


def area_geodesica(anillo):
    """Área exacta sobre el elipsoide, calculada por pyproj: la referencia de las pruebas."""
    longitudes, latitudes = zip(*anillo, strict=True)
    area, _ = ELIPSOIDE.polygon_area_perimeter(longitudes, latitudes)
    return abs(area)


# --- Teorema de Green en el plano ---


def test_green_de_un_cuadrado_unitario():
    assert area_green([0, 1, 1, 0], [0, 0, 1, 1]) == 1


def test_green_de_un_triangulo_es_base_por_altura_entre_dos():
    assert area_green([0, 4, 0], [0, 0, 3]) == 6


def test_green_no_depende_del_sentido_de_giro():
    xs, ys = [0, 2, 3, 1], [0, 0, 2, 3]
    assert area_green(xs, ys) == area_green(xs[::-1], ys[::-1])


def test_green_ignora_el_vertice_repetido_que_cierra_el_anillo():
    assert area_green([0, 1, 1, 0, 0], [0, 0, 1, 1, 0]) == 1


def test_green_de_un_poligono_regular_se_acerca_al_circulo():
    n, r = 360, 10.0
    xs = [r * math.cos(2 * math.pi * k / n) for k in range(n)]
    ys = [r * math.sin(2 * math.pi * k / n) for k in range(n)]
    assert area_green(xs, ys) == pytest.approx(math.pi * r**2, rel=1e-4)


# --- Proyección y superficie de una parcela real ---


def test_la_proyeccion_pone_el_centro_en_el_origen():
    x, y = proyeccion_local(-99.0, 19.0).transform(-99.0, 19.0)
    assert x == pytest.approx(0, abs=1e-6)
    assert y == pytest.approx(0, abs=1e-6)


def test_un_grado_de_latitud_mide_unos_110_km():
    _, y = proyeccion_local(-99.0, 19.0).transform(-99.0, 20.0)
    assert y == pytest.approx(110_700, rel=0.01)


def test_area_de_la_parcela_coincide_con_el_area_geodesica():
    assert area_m2(PARCELA) == pytest.approx(area_geodesica(PARCELA[0]), rel=1e-6)


@pytest.mark.parametrize("latitud", [0.0, 19.0, 45.0, 70.0])
def test_el_area_es_correcta_en_cualquier_latitud(latitud):
    anillo = [[10.0, latitud], [10.01, latitud], [10.01, latitud + 0.01], [10.0, latitud + 0.01],
              [10.0, latitud]]
    assert area_m2([anillo]) == pytest.approx(area_geodesica(anillo), rel=1e-6)


def test_un_hueco_resta_su_superficie():
    hueco = [[-98.9997, 19.0003], [-98.9993, 19.0003], [-98.9993, 19.0007], [-98.9997, 19.0007],
             [-98.9997, 19.0003]]
    esperado = area_geodesica(PARCELA[0]) - area_geodesica(hueco)
    assert area_m2([PARCELA[0], hueco]) == pytest.approx(esperado, rel=1e-6)


def test_area_en_hectareas():
    assert area_hectareas(PARCELA) == pytest.approx(area_m2(PARCELA) / 10_000)
    assert area_hectareas(PARCELA) == pytest.approx(1.1, abs=0.1)


def test_el_anillo_puede_venir_sin_cerrar():
    abierto = [PARCELA[0][:-1]]
    assert area_m2(abierto) == pytest.approx(area_m2(PARCELA))


# --- Validación de ubicaciones (RF-01.8) ---


def test_coordenada_valida_se_devuelve_como_float():
    assert validar_coordenada(-99, 19) == (-99.0, 19.0)


@pytest.mark.parametrize(
    "longitud, latitud",
    [(0, 90.1), (0, -91), (180.5, 0), (-181, 0), (float("nan"), 0), (0, float("inf")),
     ("-99", 19), (True, 19), (None, 19)],
)
def test_coordenadas_imposibles_se_rechazan(longitud, latitud):
    with pytest.raises(GeometriaInvalida):
        validar_coordenada(longitud, latitud)


def test_los_extremos_del_rango_son_validos():
    assert validar_coordenada(-180, -90) == (-180.0, -90.0)
    assert validar_coordenada(180, 90) == (180.0, 90.0)


@pytest.mark.parametrize("elevacion", [-430, 0, 2240.5, 8849])
def test_elevaciones_posibles(elevacion):
    assert validar_elevacion(elevacion) == float(elevacion)


@pytest.mark.parametrize("elevacion", [-431, 8850, float("nan"), "100"])
def test_elevaciones_imposibles_se_rechazan(elevacion):
    with pytest.raises(GeometriaInvalida):
        validar_elevacion(elevacion)


@pytest.mark.parametrize(
    "anillos, mensaje",
    [
        ([], "borde exterior"),
        ([[[-99.0, 19.0], [-98.999, 19.0], [-99.0, 19.0]]], "3 vértices distintos"),
        ([[[-99.0, 19.0], [-98.999, 19.0], [-98.998, 19.0], [-99.0, 19.0]]], "alineados"),
        ([[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]], "se cruza consigo mismo"),
        ([[[-99.0, 95.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.0]]], "latitud"),
        ([[[-99.0, 19.0], [-98.999], [-98.999, 19.001], [-99.0, 19.0]]], "[longitud, latitud]"),
        ([5], "lista de posiciones"),
    ],
)
def test_poligonos_invalidos_se_rechazan_con_un_mensaje_claro(anillos, mensaje):
    with pytest.raises(GeometriaInvalida, match=mensaje.replace("[", r"\[").replace("]", r"\]")):
        validar_poligono(anillos)


def test_un_hueco_fuera_del_borde_se_rechaza():
    fuera = [[-98.0, 18.0], [-97.999, 18.0], [-97.999, 18.001], [-98.0, 18.0]]
    with pytest.raises(GeometriaInvalida, match="no es válido"):
        validar_poligono([PARCELA[0], fuera])


# --- Punto dentro del polígono ---


def test_punto_dentro_fuera_y_sobre_el_borde():
    assert contiene(PARCELA, -98.9995, 19.0005)
    assert not contiene(PARCELA, -98.99, 19.0005)
    assert contiene(PARCELA, -99.0, 19.0005)
