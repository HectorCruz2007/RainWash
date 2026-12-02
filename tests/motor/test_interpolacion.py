import numpy as np
import pytest

from motor.geodesia import GeometriaInvalida, proyeccion_local
from motor.interpolacion import DatosInsuficientes, generar_dem, interpolador
from motor.sinteticos import Paraboloide, Plano

CENTRO = (-99.0, 19.0)
# Parcela de unos 210 m × 220 m alrededor del centro, en [longitud, latitud].
PARCELA = [[[-99.001, 18.999], [-98.999, 18.999], [-98.999, 19.001], [-99.001, 19.001],
            [-99.001, 18.999]]]


def puntos_de(superficie, cantidad=60, semilla=7):
    """Puntos al azar dentro de la parcela, con la elevación de una superficie conocida.

    La superficie se evalúa en metros, en la proyección local centrada en CENTRO.
    """
    azar = np.random.default_rng(semilla)
    lon = azar.uniform(-99.001, -98.999, cantidad)
    lat = azar.uniform(18.999, 19.001, cantidad)
    # Las cuatro esquinas, para que el DEM no tenga que extrapolar.
    lon = np.concatenate([lon, [-99.001, -98.999, -98.999, -99.001]])
    lat = np.concatenate([lat, [18.999, 18.999, 19.001, 19.001]])
    x, y = proyeccion_local(*CENTRO).transform(lon, lat)
    return lon, lat, superficie.z(x, y)


def dem_de(superficie, **opciones):
    return generar_dem(*puntos_de(superficie), centro=CENTRO, **opciones)


def test_el_spline_pasa_exactamente_por_los_puntos():
    x = np.array([0.0, 10.0, 0.0, 10.0, 5.0])
    y = np.array([0.0, 0.0, 10.0, 10.0, 5.0])
    z = np.array([100.0, 102.0, 101.0, 104.0, 99.0])
    assert interpolador(x, y, z)(x, y) == pytest.approx(z, abs=1e-8)


def test_un_plano_se_reproduce_exactamente():
    plano = Plano(a=0.02, b=-0.01, c=2240.0)
    grid = dem_de(plano)
    x, y = grid.coordenadas()
    assert np.abs(grid.z - plano.z(x, y)).max() < 1e-6


def test_un_paraboloide_se_reproduce_con_error_pequeno():
    paraboloide = Paraboloide(a=0.0005, b=0.0008, c=2240.0)
    grid = dem_de(paraboloide)
    x, y = grid.coordenadas()
    exacto = paraboloide.z(x, y)
    rango = exacto.max() - exacto.min()
    assert np.abs(grid.z - exacto).max() < 0.02 * rango


def test_la_hessiana_del_dem_se_parece_a_la_exacta():
    # Esto es lo que usará la topografía: segundas derivadas por diferencias finitas.
    paraboloide = Paraboloide(a=0.0005, b=0.0008, c=2240.0)
    grid = dem_de(paraboloide)
    f_y, f_x = np.gradient(grid.z, grid.dy, grid.dx)
    _, f_xx = np.gradient(f_x, grid.dy, grid.dx)
    f_yy, _ = np.gradient(f_y, grid.dy, grid.dx)
    centro = (slice(40, -40), slice(40, -40))
    assert np.median(f_xx[centro]) == pytest.approx(2 * 0.0005, rel=0.1)
    assert np.median(f_yy[centro]) == pytest.approx(2 * 0.0008, rel=0.1)


def test_el_dem_queda_en_metros_y_con_el_paso_pedido():
    grid = dem_de(Plano(a=0.01, b=0.0, c=100.0), paso_m=5.0)
    assert grid.crs.startswith("+proj=laea")
    assert grid.paso_en_metros() == (5.0, 5.0)
    assert grid.shape == (45, 43)  # unos 220 m / 5 m y 210 m / 5 m


def test_el_paso_automatico_limita_el_tamano_del_dem():
    grid = dem_de(Plano(a=0.01, b=0.0, c=100.0))
    assert max(grid.shape) <= 200
    assert grid.dx >= 1.0


def test_fuera_del_poligono_no_hay_dato():
    triangulo = [[[-99.001, 18.999], [-98.999, 18.999], [-99.001, 19.001], [-99.001, 18.999]]]
    grid = generar_dem(*puntos_de(Plano(a=0.01, b=0.0, c=100.0)), poligono=triangulo)
    validos = grid.validos
    assert validos[0, 0]  # esquina suroeste: dentro del triángulo
    assert not validos[-1, -1]  # esquina noreste: fuera
    assert 0.4 < validos.mean() < 0.6  # el triángulo es la mitad del rectángulo


def test_sin_poligono_cubre_el_rectangulo_de_los_puntos():
    grid = dem_de(Plano(a=0.01, b=0.0, c=100.0))
    assert grid.validos.all()


def test_un_punto_repetido_con_la_misma_elevacion_se_acepta():
    lon, lat, z = puntos_de(Plano(a=0.01, b=0.0, c=100.0), cantidad=10)
    generar_dem(np.append(lon, lon[0]), np.append(lat, lat[0]), np.append(z, z[0]))


@pytest.mark.parametrize(
    "longitudes, latitudes, elevaciones, mensaje",
    [
        ([-99.0, -99.001], [19.0, 19.0], [10, 11], "al menos 3"),
        ([-99.0, -99.001, -99.002], [19.0, 19.0, 19.0], [10, 11, 12], "alineados"),
        ([-99.0, -99.0, -99.001, -99.0], [19.0, 19.0, 19.0, 19.001], [10, 12, 11, 13],
         "elevaciones distintas"),
        ([-99.0, -99.001, -99.0], [19.0, 19.0, 19.001], [10, float("nan"), 12], "vacíos"),
    ],
)
def test_datos_que_no_alcanzan_para_una_superficie(longitudes, latitudes, elevaciones, mensaje):
    with pytest.raises(DatosInsuficientes, match=mensaje):
        generar_dem(longitudes, latitudes, elevaciones)


def test_posiciones_imposibles_se_rechazan():
    with pytest.raises(GeometriaInvalida):
        generar_dem([-99.0, -99.001, -99.0], [95.0, 19.0, 19.001], [10, 11, 12])
