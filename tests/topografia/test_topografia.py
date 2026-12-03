import numpy as np
import pytest

from motor.grid import Grid
from motor.sinteticos import ColinaGaussiana, Paraboloide, Plano, Silla
from motor.topografia import (
    aspecto,
    extremos,
    gradiente,
    hessiana,
    pendiente,
    puntos_criticos,
)


def grid_de(superficie, n=21, paso=0.5):
    """Grid cuadrado centrado en el origen, con la superficie evaluada."""
    lado = (n - 1) * paso / 2
    base = Grid(np.zeros((n, n)), dx=paso, dy=paso, origen=(-lado, -lado))
    x, y = base.coordenadas()
    base.z = superficie.z(x, y)
    return base


@pytest.mark.parametrize(
    "superficie",
    [
        Plano(a=0.3, b=-0.7, c=4.0),
        Paraboloide(a=0.05, b=0.02, c=1.0, x0=1.0, y0=-1.0),
        Silla(a=0.04, b=0.03),
    ],
)
def test_gradiente_y_hessiana_exactos_en_polinomios(superficie):
    # Las diferencias centrales y de segundo orden son exactas hasta grado 2,
    # también en los bordes.
    grid = grid_de(superficie)
    x, y = grid.coordenadas()
    fx, fy = gradiente(grid)
    esperado_x, esperado_y = superficie.gradiente(x, y)
    np.testing.assert_allclose(fx, esperado_x, atol=1e-10)
    np.testing.assert_allclose(fy, esperado_y, atol=1e-10)

    fxx, fxy, fyy = hessiana(grid)
    esperado = superficie.hessiana(x, y)
    for obtenido, referencia in zip((fxx, fxy, fyy), esperado, strict=True):
        np.testing.assert_allclose(obtenido, referencia, atol=1e-10)


def test_gradiente_de_la_colina_gaussiana_es_de_segundo_orden():
    colina = ColinaGaussiana(altura=10.0, sx=2.0, sy=3.0, x0=0.3, y0=-0.2)
    errores = []
    for paso in (0.5, 0.25):
        grid = grid_de(colina, n=int(10 / paso) + 1, paso=paso)
        x, y = grid.coordenadas()
        fx, fy = gradiente(grid)
        ex, ey = colina.gradiente(x, y)
        errores.append(max(np.abs(fx - ex).max(), np.abs(fy - ey).max()))
        maximo = np.hypot(ex, ey).max()
    assert errores[1] < errores[0] / 3  # al dividir el paso, el error cae ~4×
    assert errores[1] < 0.01 * maximo  # menos de 1% de la pendiente máxima


def test_pendiente_en_grados_y_porcentaje():
    grid = grid_de(Plano(a=0.5, b=0.0))
    grados, porcentaje = pendiente(grid)
    np.testing.assert_allclose(porcentaje, 50.0)
    np.testing.assert_allclose(grados, np.degrees(np.arctan(0.5)))


@pytest.mark.parametrize(
    ("plano", "azimut"),
    [
        (Plano(a=1, b=0), 270.0),  # sube al este, baja al oeste
        (Plano(a=-1, b=0), 90.0),  # baja al este
        (Plano(a=0, b=1), 180.0),  # sube al norte, baja al sur
        (Plano(a=0, b=-1), 0.0),  # baja al norte
        (Plano(a=1, b=1), 225.0),  # baja al suroeste
    ],
)
def test_aspecto_apunta_hacia_donde_baja_el_terreno(plano, azimut):
    np.testing.assert_allclose(aspecto(grid_de(plano)), azimut)


def test_aspecto_es_nan_en_terreno_plano():
    assert np.isnan(aspecto(grid_de(Plano(a=0, b=0)))).all()


def test_el_gradiente_usa_metros_en_crs_geografico():
    # z sube 5 m por columna; a 60° de latitud 0.001° de longitud ≈ 55.66 m
    z = 5.0 * np.arange(5)[None, :] * np.ones((5, 1))
    grid = Grid(z, dx=0.001, dy=0.001, origen=(-99.0, 59.998), crs="EPSG:4326")
    dx_m, _ = grid.paso_en_metros()
    fx, fy = gradiente(grid)
    np.testing.assert_allclose(fx, 5.0 / dx_m)
    np.testing.assert_allclose(fy, 0.0, atol=1e-12)


def test_las_celdas_sin_dato_dan_nan_en_su_vecindad():
    grid = grid_de(Plano(a=1.0, b=0.0), n=7)
    grid.z[3, 3] = np.nan
    fx, _ = gradiente(grid)
    assert np.isnan(fx[3, 2]) and np.isnan(fx[3, 4])
    assert np.isfinite(fx[0, 0])


@pytest.mark.parametrize(
    ("superficie", "tipo"),
    [
        (Paraboloide(a=1, b=2), "minimo"),
        (Paraboloide(a=-1, b=-2), "maximo"),
        (Silla(), "silla"),
        (ColinaGaussiana(altura=10, sx=2, sy=3), "maximo"),
    ],
)
def test_puntos_criticos_en_superficies_con_centro_en_una_celda(superficie, tipo):
    grid = grid_de(superficie)  # n impar: el origen es el centro de una celda
    criticos = puntos_criticos(grid)
    assert len(criticos) == 1
    punto = criticos[0]
    assert punto.tipo == tipo
    assert (punto.i, punto.j) == (10, 10)
    assert (punto.x, punto.y) == (0.0, 0.0)


def test_el_plano_no_tiene_puntos_criticos():
    assert puntos_criticos(grid_de(Plano(a=1, b=2))) == []


def test_puntos_mas_altos_y_mas_bajos():
    grid = Grid(
        np.array([[5.0, 2.0, 9.0], [4.0, np.nan, 3.0], [1.0, 8.0, 7.0]]),
        dx=1,
        dy=1,
        origen=(10.0, 20.0),
    )
    resultado = extremos(grid, n=2)
    assert [p.z for p in resultado["altos"]] == [9.0, 8.0]
    assert [p.z for p in resultado["bajos"]] == [1.0, 2.0]
    alto = resultado["altos"][0]
    assert (alto.i, alto.j, alto.x, alto.y, alto.tipo) == (0, 2, 12.0, 20.0, "alto")


def test_rechaza_rejillas_pequenas_y_n_invalido():
    chica = Grid(np.zeros((2, 5)), dx=1, dy=1)
    with pytest.raises(ValueError):
        gradiente(chica)
    with pytest.raises(ValueError):
        puntos_criticos(chica)
    with pytest.raises(ValueError):
        extremos(Grid(np.zeros((3, 3)), dx=1, dy=1), n=0)
