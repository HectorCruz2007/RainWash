import numpy as np
import pytest

from motor.flujo import (
    DESPLAZAMIENTOS,
    SIN_DIRECCION,
    direccion_d8,
    rellenar_depresiones,
)
from motor.grid import Grid
from motor.sinteticos import Paraboloide, Plano


def grid_de(superficie, n=11, paso=1.0):
    lado = (n - 1) * paso / 2  # el origen (0, 0) queda en la celda central
    base = Grid(np.zeros((n, n)), dx=paso, dy=paso, origen=(-lado, -lado))
    x, y = base.coordenadas()
    base.z = superficie.z(x, y)
    return base


def terreno_aleatorio(n=40, semilla=0):
    """Terreno rugoso con muchas depresiones."""
    rng = np.random.default_rng(semilla)
    return Grid(rng.random((n, n)) * 10, dx=1, dy=1)


def test_un_pozo_se_rellena_hasta_su_punto_de_derrame():
    z = np.full((5, 5), 10.0)
    z[2, 4] = 3.0  # única salida, en el borde
    z[1:4, 1:4] = 5.0  # anillo
    z[2, 2] = 1.0  # pozo
    lleno = rellenar_depresiones(Grid(z, 1, 1), epsilon=0)
    assert lleno.z[2, 2] == 5.0  # sube al nivel del anillo, no al del borde
    assert lleno.z[2, 4] == 3.0  # la salida no se toca


def test_la_rejilla_original_no_se_modifica():
    grid = terreno_aleatorio()
    antes = grid.z.copy()
    rellenar_depresiones(grid)
    np.testing.assert_array_equal(grid.z, antes)


@pytest.mark.parametrize("epsilon", [0, 1e-5])
def test_rellenar_nunca_baja_el_terreno_y_es_idempotente(epsilon):
    grid = terreno_aleatorio()
    lleno = rellenar_depresiones(grid, epsilon)
    assert (lleno.z >= grid.z).all()
    de_nuevo = rellenar_depresiones(lleno, epsilon)
    np.testing.assert_allclose(de_nuevo.z, lleno.z, atol=1e-12)


def test_un_terreno_sin_depresiones_no_cambia():
    for superficie in (Plano(a=1, b=0.5), Paraboloide(a=0.1, b=0.1, x0=-20, y0=-20)):
        grid = grid_de(superficie)
        np.testing.assert_allclose(rellenar_depresiones(grid).z, grid.z)


def test_las_celdas_junto_a_un_hueco_de_datos_son_salidas():
    z = np.full((5, 5), 10.0)
    z[2, 2] = 1.0  # pozo...
    z[2, 3] = np.nan  # ...junto a una celda sin dato
    lleno = rellenar_depresiones(Grid(z, 1, 1), epsilon=0)
    assert lleno.z[2, 2] == 1.0
    assert np.isnan(lleno.z[2, 3])


def test_se_conservan_los_valores_nodata():
    z = np.full((5, 5), 10.0)
    z[2, 2] = -9999.0
    lleno = rellenar_depresiones(Grid(z, 1, 1, nodata=-9999.0))
    assert lleno.z[2, 2] == -9999.0
    assert lleno.nodata == -9999.0


def test_rechaza_epsilon_negativo():
    with pytest.raises(ValueError):
        rellenar_depresiones(terreno_aleatorio(5), epsilon=-1)


@pytest.mark.parametrize(
    ("plano", "esperado"),
    [
        (Plano(a=1, b=0), 4),  # sube al este: baja al oeste
        (Plano(a=-1, b=0), 0),  # baja al este
        (Plano(a=0, b=1), 6),  # sube al norte: baja al sur
        (Plano(a=0, b=-1), 2),  # baja al norte
        (Plano(a=1, b=1), 5),  # baja al suroeste
        (Plano(a=-1, b=-1), 1),  # baja al noreste
    ],
)
def test_d8_en_planos_inclinados(plano, esperado):
    direccion = direccion_d8(grid_de(plano))
    assert direccion.dtype == np.int8
    interior = direccion[1:-1, 1:-1]
    assert (interior == esperado).all()


def test_d8_en_un_plano_horizontal_no_tiene_direccion():
    assert (direccion_d8(grid_de(Plano(a=0, b=0))) == SIN_DIRECCION).all()


def test_d8_usa_distancias_en_metros_en_celdas_no_cuadradas():
    # z cae 1 m por metro hacia el oeste y 0.3 m por metro hacia el sur.
    # Con celdas de 1 × 2 m, el oeste (1.0) vence al suroeste (1.6 / 2.236 = 0.72).
    # Si se tomara una distancia de 1 por celda, el suroeste ganaría (1.6 / 1.414).
    grid = Grid(np.zeros((7, 7)), dx=1.0, dy=2.0)
    x, y = grid.coordenadas()
    grid.z = 1.0 * x + 0.3 * y
    assert (direccion_d8(grid)[1:-1, 1:-1] == 4).all()


def test_d8_en_un_paraboloide_apunta_al_centro():
    grid = grid_de(Paraboloide(a=1, b=1))  # mínimo en la celda (5, 5)
    direccion = direccion_d8(grid)
    assert direccion[5, 5] == SIN_DIRECCION
    di, dj = DESPLAZAMIENTOS[direccion[5, 8]]  # tres columnas al este
    assert (di, dj) == (0, -1)
    di, dj = DESPLAZAMIENTOS[direccion[2, 5]]  # tres filas al sur
    assert (di, dj) == (1, 0)


def test_celdas_sin_dato_no_tienen_direccion_ni_reciben_flujo():
    grid = grid_de(Plano(a=1, b=0), n=5)
    grid.z[2, 2] = np.nan
    direccion = direccion_d8(grid)
    assert direccion[2, 2] == SIN_DIRECCION
    assert direccion[2, 3] != 4  # el vecino al este no vierte hacia el hueco


def test_tras_rellenar_toda_celda_llega_a_una_salida_sin_ciclos():
    lleno = rellenar_depresiones(terreno_aleatorio(40, semilla=3))
    direccion = direccion_d8(lleno)
    filas, columnas = lleno.shape
    # Salvo las celdas del borde (salidas), todas tienen dirección
    interior = direccion[1:-1, 1:-1]
    assert (interior != SIN_DIRECCION).all()

    for i0 in range(filas):
        for j0 in range(columnas):
            i, j = i0, j0
            for _ in range(filas * columnas):
                k = direccion[i, j]
                if k == SIN_DIRECCION:
                    break
                di, dj = DESPLAZAMIENTOS[k]
                i, j = i + di, j + dj
                assert 0 <= i < filas and 0 <= j < columnas
            else:
                pytest.fail("el recorrido no termina: hay un ciclo")
            assert i in (0, filas - 1) or j in (0, columnas - 1)
