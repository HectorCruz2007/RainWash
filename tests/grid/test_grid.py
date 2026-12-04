import numpy as np
import pytest

from motor.grid import Grid


def crear_grid(**cambios):
    datos = {
        "z": np.arange(12, dtype=float).reshape(3, 4),
        "dx": 2.0,
        "dy": 3.0,
        "origen": (100.0, 200.0),
        "crs": "EPSG:32614",
    }
    datos.update(cambios)
    return Grid(**datos)


def test_guarda_una_copia_en_float():
    original = np.arange(6).reshape(2, 3)
    grid = Grid(original, dx=1, dy=1)
    original[0, 0] = 99
    assert grid.z.dtype == float
    assert grid.z[0, 0] == 0
    assert grid.shape == (2, 3)


@pytest.mark.parametrize(
    "cambios",
    [
        {"z": np.zeros(5)},
        {"z": np.zeros((0, 3))},
        {"dx": 0},
        {"dy": -1},
        {"dx": np.nan},
        {"origen": (1.0,)},
        {"origen": (np.inf, 0.0)},
    ],
)
def test_rechaza_datos_invalidos(cambios):
    with pytest.raises(ValueError):
        crear_grid(**cambios)


def test_coordenadas_x_por_columna_y_por_fila():
    x, y = crear_grid().coordenadas()
    assert x.shape == y.shape == (3, 4)
    np.testing.assert_allclose(x[0], [100, 102, 104, 106])
    np.testing.assert_allclose(y[:, 0], [200, 203, 206])


@pytest.mark.parametrize("nodata", [np.nan, -9999.0])
def test_mascara_de_datos_validos(nodata):
    z = np.array([[1.0, nodata], [np.nan, 4.0]])
    grid = Grid(z, dx=1, dy=1, nodata=nodata)
    np.testing.assert_array_equal(grid.validos, [[True, False], [False, True]])
    np.testing.assert_array_equal(grid.z_con_nan(), [[1, np.nan], [np.nan, 4]])


def test_paso_en_metros_proyectado_no_cambia():
    assert crear_grid().paso_en_metros() == (2.0, 3.0)


def test_paso_en_metros_geografico():
    # La latitud central es 60°, donde cos = 0.5
    grid = Grid(
        np.zeros((3, 3)),
        dx=0.001,
        dy=0.001,
        origen=(-99.0, 59.999),
        crs="EPSG:4326",
    )
    dx_m, dy_m = grid.paso_en_metros()
    assert dx_m == pytest.approx(55.66)
    assert dy_m == pytest.approx(110.574)


def test_a_bytes_y_desde_bytes_conservan_todo():
    original = crear_grid(nodata=-9999.0)
    copia = Grid.desde_bytes(original.a_bytes())
    np.testing.assert_array_equal(copia.z, original.z)
    assert (copia.dx, copia.dy, copia.origen) == (
        original.dx,
        original.dy,
        original.origen,
    )
    assert (copia.crs, copia.nodata) == (original.crs, original.nodata)


def test_desde_bytes_acepta_memoryview():
    # Algunas bases de datos devuelven los campos binarios como memoryview
    original = crear_grid()
    copia = Grid.desde_bytes(memoryview(original.a_bytes()))
    np.testing.assert_array_equal(copia.z, original.z)


@pytest.mark.parametrize("nodata", [np.nan, -9999.0])
def test_guardar_y_cargar(tmp_path, nodata):
    original = crear_grid(nodata=nodata)
    original.z[1, 1] = nodata
    ruta = original.guardar(tmp_path / "sub" / "terreno")
    copia = Grid.cargar(ruta)

    assert ruta.suffix == ".npz"
    np.testing.assert_array_equal(copia.z, original.z)
    assert (copia.dx, copia.dy) == (original.dx, original.dy)
    assert copia.origen == original.origen
    assert copia.crs == original.crs
    np.testing.assert_equal(copia.nodata, original.nodata)
