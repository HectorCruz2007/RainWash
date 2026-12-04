"""Pruebas del balance de escurrimiento distribuido (sin Django)."""

import numpy as np
import pytest

from motor import balance, hidrologia
from motor.grid import Grid


def rejilla(z=None, dx=2.0, dy=3.0):
    if z is None:
        z = np.arange(16, dtype=float).reshape(4, 4)
    return Grid(z=z, dx=dx, dy=dy, origen=(0.0, 0.0), crs="EPSG:32614")


# --- Curva Número por celda ---


def test_el_cn_escalar_se_difunde_a_toda_la_rejilla():
    cn = balance.cn_por_celda(rejilla(), 80)
    assert cn.shape == (4, 4)
    np.testing.assert_allclose(cn, 80)


def test_el_cn_matriz_se_respeta_y_las_celdas_sin_dato_son_nan():
    z = np.ones((2, 2))
    z[0, 1] = np.nan
    grid = rejilla(z=z, dx=1.0, dy=1.0)
    cn = balance.cn_por_celda(grid, np.array([[70.0, 75.0], [80.0, 85.0]]))
    assert np.isnan(cn[0, 1])
    assert cn[1, 1] == 85


@pytest.mark.parametrize("cn", [0, -5, 101])
def test_el_cn_fuera_de_rango_falla(cn):
    with pytest.raises(ValueError, match="curva número"):
        balance.cn_por_celda(rejilla(), cn)


def test_un_cn_de_otro_tamano_falla():
    with pytest.raises(ValueError, match="matriz del tamaño"):
        balance.cn_por_celda(rejilla(), np.full((2, 2), 80.0))


# --- Escurrimiento e infiltración ---


def test_sin_lluvia_suficiente_no_escurre():
    cn = 80
    retraccion = hidrologia.retraccion_inicial(cn)
    q = float(balance.escurrimiento_por_celda(retraccion * 0.5, cn))
    assert q == pytest.approx(0.0)


@pytest.mark.parametrize("lluvia", [0, 5, 20, 100, 250])
@pytest.mark.parametrize("cn", [30, 60, 80, 95, 100])
def test_el_escurrimiento_coincide_con_hidrologia(lluvia, cn):
    q = balance.escurrimiento_por_celda(lluvia, cn)
    assert float(q) == pytest.approx(hidrologia.escurrimiento(lluvia, cn), abs=1e-9)


def test_la_infiltracion_es_la_lluvia_menos_el_escurrimiento():
    lluvia = 42.0
    q = balance.escurrimiento_por_celda(lluvia, 75)
    f = balance.infiltracion_por_celda(lluvia, q)
    assert float(f) == pytest.approx(lluvia - float(q))


def test_las_celdas_sin_cn_quedan_en_nan():
    cn = np.array([80.0, np.nan])
    q = balance.escurrimiento_por_celda(50.0, cn)
    assert np.isfinite(q[0])
    assert np.isnan(q[1])


# --- Volumen ---


def test_el_volumen_es_la_suma_de_riemann():
    campo = np.array([[10 + 2 * i for _ in range(4)] for i in range(4)], dtype=float)
    volumen = balance.volumen_de_campo(campo, 2.0, 3.0)
    assert volumen == pytest.approx(np.sum(campo) / 1000.0 * 2.0 * 3.0)


def test_el_volumen_coincide_con_la_integral_exacta_de_un_campo_lineal():
    # Q(x, y) = a + b·x en mm sobre un rectángulo. La regla del punto medio es
    # exacta para una función lineal, así que la suma de Riemann da la integral.
    grid = rejilla(dx=2.0, dy=3.0)
    x, _ = grid.coordenadas()
    a, b = 10.0, 0.5
    campo = a + b * x
    volumen = balance.volumen_de_campo(campo, grid.dx, grid.dy)

    x0 = x.min() - grid.dx / 2
    x1 = x.max() + grid.dx / 2
    _, y = grid.coordenadas()
    y0 = y.min() - grid.dy / 2
    y1 = y.max() + grid.dy / 2
    integral_mm_m2 = (a * (x1 - x0) + b / 2 * (x1**2 - x0**2)) * (y1 - y0)
    assert volumen == pytest.approx(integral_mm_m2 / 1000.0)


def test_el_volumen_ignora_las_celdas_sin_dato():
    campo = np.array([[10.0, np.nan], [20.0, 30.0]])
    assert balance.volumen_de_campo(campo, 1.0, 1.0) == pytest.approx(60 / 1000.0)


# --- Balance completo ---


def test_el_balance_arma_las_laminas_el_area_y_el_volumen():
    grid = rejilla(dx=1.0, dy=1.0)
    resultado = balance.balance_distribuido(grid, 50.0, 80)
    assert resultado.escurrimiento_mm.shape == grid.shape
    assert resultado.area_m2 == pytest.approx(16.0)
    assert resultado.volumen_m3 == pytest.approx(
        float(np.sum(resultado.escurrimiento_mm)) / 1000.0
    )
    np.testing.assert_allclose(
        resultado.infiltracion_mm, 50.0 - resultado.escurrimiento_mm
    )


def test_el_balance_no_cuenta_las_celdas_sin_dato():
    z = np.array([[1.0, 1.0], [1.0, np.nan]])
    grid = rejilla(z=z, dx=1.0, dy=1.0)
    resultado = balance.balance_distribuido(grid, 50.0, 80)
    assert np.isnan(resultado.escurrimiento_mm[1, 1])
    assert resultado.area_m2 == pytest.approx(3.0)
    assert resultado.volumen_m3 == pytest.approx(
        3 * float(resultado.escurrimiento_mm[0, 0]) / 1000.0
    )


def test_una_lluvia_negativa_falla():
    with pytest.raises(ValueError, match="lluvia"):
        balance.balance_distribuido(rejilla(), -1.0, 80)
