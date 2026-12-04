"""Pruebas de acumulación, cauces, convergencias, rutas y depresiones (RF-05, RF-02.9)."""

import numpy as np
import pytest

from motor import flujo
from motor.geodesia import crs_local
from motor.grid import Grid


def valle(filas=15, columnas=21, crs=""):
    """Valle en V que baja hacia la columna central y, por ella, hacia la fila 0."""
    x, y = np.meshgrid(np.arange(float(columnas)), np.arange(float(filas)))
    return Grid(np.abs(x - columnas // 2) + 0.5 * y, 10, 10, origen=(0, 0), crs=crs)


def analizar(grid, umbral=20):
    direccion = flujo.direccion_d8(flujo.rellenar_depresiones(grid))
    acumulado = flujo.acumulacion(flujo.rellenar_depresiones(grid), direccion)
    return direccion, acumulado, flujo.cauces(acumulado, umbral)


def test_receptores_de_un_plano_inclinado_al_este():
    z = -np.tile(np.arange(4.0), (3, 1))  # baja hacia el este
    direccion = flujo.direccion_d8(Grid(z, 1, 1))
    receptor = flujo.receptores(direccion).reshape(3, 4)
    assert receptor[1, 0] == 1 * 4 + 1  # la celda (1, 0) drena a (1, 1)
    assert (receptor[:, -1] == -1).all()  # el borde este es salida


def test_toda_el_agua_llega_a_la_salida_del_valle():
    grid = valle()
    _, acumulado, _ = analizar(grid)
    assert np.nanmax(acumulado) == grid.z.size
    assert acumulado[0, 10] == grid.z.size  # la salida está al pie de la columna central


def test_acumulacion_con_pesos_suma_los_pesos():
    grid = valle()
    direccion, _, _ = analizar(grid)
    pesos = np.full(grid.shape, 2.5)
    acumulado = flujo.acumulacion(flujo.rellenar_depresiones(grid), direccion, pesos)
    assert np.nanmax(acumulado) == pytest.approx(2.5 * grid.z.size)


def test_celdas_sin_dato_no_acumulan():
    grid = valle()
    grid.z[5, 3] = np.nan
    _, acumulado, _ = analizar(grid)
    assert np.isnan(acumulado[5, 3])


def test_cauce_principal_es_la_columna_central():
    _, _, red = analizar(valle())
    assert red[:, 10].sum() >= 10
    assert not red[:, 0].any()


def test_umbral_invalido():
    with pytest.raises(ValueError):
        flujo.cauces(np.ones((3, 3)), 0)


def test_convergencia_donde_se_juntan_dos_cauces():
    # Dos valles laterales que se unen en el central: forma de Y.
    x, y = np.meshgrid(np.arange(21.0), np.arange(21.0))
    z = np.minimum(np.abs(x - y), np.abs(x + y - 20)) + 0.3 * y
    z[y < 10] = np.abs(x[y < 10] - 10) + 0.3 * y[y < 10]
    direccion, acumulado, red = analizar(Grid(z, 10, 10), umbral=8)
    juntas = flujo.convergencias(direccion, red)
    assert juntas.any()
    assert (flujo.donantes(direccion, red)[juntas] >= 2).all()


def test_punto_de_concentracion_principal_es_la_salida():
    grid = valle()
    direccion, acumulado, _ = analizar(grid)
    puntos = flujo.puntos_de_concentracion(grid, direccion, acumulado, n=3)
    assert (puntos[0].i, puntos[0].j, puntos[0].tipo) == (0, 10, "salida")
    assert puntos[0].acumulacion == grid.z.size


def test_rutas_siguen_el_cauce_y_bajan():
    grid = valle()
    direccion, acumulado, red = analizar(grid)
    tramos = flujo.rutas(grid, direccion, acumulado, red)
    assert tramos
    for tramo in tramos:
        assert len(tramo.coordenadas) >= 2
    principal = max(tramos, key=lambda t: t.acumulacion_maxima)
    ys = [y for _, y in principal.coordenadas]
    assert ys == sorted(ys, reverse=True)  # siempre hacia la salida (y = 0)


def test_profundidad_de_un_hoyo():
    grid = valle()
    grid.z[7, 10] -= 3.0
    profundidad = flujo.profundidad_de_depresiones(grid)
    assert profundidad[7, 10] == pytest.approx(2.5)  # se llena hasta el vecino de salida
    assert np.nansum(profundidad > 0) == 1


def test_geojson_en_longitud_y_latitud():
    grid = valle(crs=crs_local(-99.1, 19.4))
    direccion, acumulado, red = analizar(grid)
    datos = flujo.a_geojson(
        grid,
        flujo.rutas(grid, direccion, acumulado, red),
        flujo.puntos_de_concentracion(grid, direccion, acumulado, n=1),
    )
    tipos = {f["geometry"]["type"] for f in datos["features"]}
    assert tipos == {"LineString", "Point"}
    lon, lat = datos["features"][-1]["geometry"]["coordinates"]
    assert -99.2 < lon < -99.0 and 19.3 < lat < 19.5


def test_geojson_sin_sistema_de_coordenadas():
    with pytest.raises(ValueError):
        flujo.a_geojson(valle(), [])
