"""Pruebas del ruteo, caudal pico y comparación de escenarios (sin Django)."""

import numpy as np
import pytest

from motor import balance
from motor.grid import Grid


def rejilla(z=None, dx=1.0, dy=1.0):
    if z is None:
        z = [[5.0, 4.0, 3.0, 2.0, 1.0]]
    return Grid(z=np.array(z, dtype=float), dx=dx, dy=dy, origen=(0.0, 0.0))


def escenario(nombre, factor, lluvia, volumen, caudal, acumulacion=1.0, tc=10.0):
    return balance.ResultadoEscenario(
        nombre=nombre,
        factor=factor,
        lluvia_mm=lluvia,
        volumen_m3=volumen,
        acumulacion_maxima_m3=acumulacion,
        caudal_pico_m3_s=caudal,
        tiempo_concentracion_min=tc,
    )


def test_la_acumulacion_conserva_el_volumen_en_una_salida():
    grid = rejilla()
    escurrimiento = np.full(grid.shape, 10.0)
    acumulado = balance.acumulacion_de_escurrimiento(grid, escurrimiento)

    total = balance.volumen_de_campo(escurrimiento, 1.0, 1.0)
    assert np.nanmax(acumulado) == pytest.approx(total)


def test_la_acumulacion_ignora_las_celdas_sin_dato():
    z = np.array([[np.nan, 4.0, 3.0, 2.0, 1.0]])
    grid = rejilla(z)
    escurrimiento = np.full(grid.shape, 10.0)
    acumulado = balance.acumulacion_de_escurrimiento(grid, escurrimiento)

    assert np.isnan(acumulado[0, 0])
    total = balance.volumen_de_campo(escurrimiento, 1.0, 1.0, grid.validos)
    assert np.nanmax(acumulado) == pytest.approx(total)


def test_la_acumulacion_acepta_un_escurrimiento_escalar():
    grid = rejilla()
    acumulado = balance.acumulacion_de_escurrimiento(grid, 10.0)
    assert acumulado.shape == grid.shape
    assert np.nanmax(acumulado) == pytest.approx(5 * 10 / 1000.0)


def test_la_acumulacion_rechaza_escurrimientos_negativos():
    with pytest.raises(ValueError, match="escurrimiento"):
        balance.acumulacion_de_escurrimiento(rejilla(), -1.0)


def test_el_ruteo_calcula_caudal_pico_y_tiempo_de_concentracion():
    grid = rejilla()
    escurrimiento = np.full(grid.shape, 10.0)
    resultado = balance.ruteo_distribuido(
        grid,
        escurrimiento,
        lluvia_mm=50.0,
        intensidad_mm_h=25.0,
    )

    assert resultado.acumulacion_maxima_m3 == pytest.approx(5 * 10 / 1000.0)
    assert resultado.celdas_aportantes_max == 5
    assert resultado.area_aportacion_m2 == pytest.approx(5.0)
    assert resultado.area_total_m2 == pytest.approx(5.0)
    assert resultado.coeficiente_escurrimiento == pytest.approx(0.2)
    assert resultado.caudal_pico_m3_s == pytest.approx(0.2 * 25 * 5e-6 / 3.6)
    assert resultado.tiempo_concentracion_min > 0
    assert resultado.longitud_flujo_m == pytest.approx(4.0)
    assert resultado.pendiente_flujo_m_m == pytest.approx(1.0)


def test_el_ruteo_usa_el_area_aportante_maxima():
    grid = rejilla()
    escurrimiento = np.full(grid.shape, 10.0)
    resultado = balance.ruteo_distribuido(
        grid,
        escurrimiento,
        lluvia_mm=50.0,
        intensidad_mm_h=25.0,
    )
    assert resultado.area_aportacion_m2 <= resultado.area_total_m2
    assert resultado.celdas_aportantes_max == 5


def test_el_ruteo_en_terreno_plano_no_falla():
    grid = Grid(
        z=np.full((3, 3), 10.0),
        dx=1.0,
        dy=1.0,
        origen=(0.0, 0.0),
        crs="EPSG:32614",
    )
    resultado = balance.ruteo_distribuido(
        grid,
        np.full(grid.shape, 10.0),
        lluvia_mm=50.0,
        intensidad_mm_h=25.0,
    )
    assert resultado.pendiente_flujo_m_m == pytest.approx(balance.PENDIENTE_MINIMA)
    assert resultado.tiempo_concentracion_min > 0
    assert resultado.caudal_pico_m3_s > 0


def test_el_ruteo_rechaza_una_rejilla_sin_datos():
    grid = Grid(
        z=np.full((2, 2), np.nan),
        dx=1.0,
        dy=1.0,
        origen=(0.0, 0.0),
    )
    with pytest.raises(ValueError, match="no tiene celdas"):
        balance.ruteo_distribuido(
            grid,
            np.full(grid.shape, 10.0),
            lluvia_mm=50.0,
            intensidad_mm_h=25.0,
        )


def test_la_comparacion_usa_medio_como_base_y_calcula_deltas():
    comparacion = balance.comparar_escenarios(
        [
            escenario("bajo", 0.8, 40.0, 80.0, 8.0),
            escenario("medio", 1.0, 50.0, 100.0, 10.0),
            escenario("alto", 1.2, 60.0, 130.0, 13.0),
        ]
    )

    assert comparacion.base == "medio"
    por_nombre = {fila.nombre: fila for fila in comparacion.filas}
    assert por_nombre["medio"].delta_volumen_m3 == pytest.approx(0)
    assert por_nombre["alto"].delta_volumen_m3 == pytest.approx(30)
    assert por_nombre["alto"].delta_volumen_pct == pytest.approx(30)
    assert por_nombre["bajo"].delta_caudal_pico_pct == pytest.approx(-20)


def test_la_comparacion_permite_otra_base():
    comparacion = balance.comparar_escenarios(
        [escenario("bajo", 0.8, 40.0, 80.0, 8.0), escenario("alto", 1.2, 60.0, 130.0, 13.0)],
        base="alto",
    )
    assert comparacion.base == "alto"
    assert comparacion.filas[0].delta_volumen_m3 == pytest.approx(-50)


def test_la_comparacion_no_divide_por_una_base_cero():
    comparacion = balance.comparar_escenarios(
        [escenario("bajo", 0.8, 0.0, 0.0, 0.0), escenario("alto", 1.2, 0.0, 0.0, 0.0)],
        base="bajo",
    )
    assert comparacion.filas[1].delta_volumen_pct is None
    assert comparacion.filas[1].delta_caudal_pico_pct is None


def test_la_comparacion_falla_sin_escenarios():
    with pytest.raises(ValueError, match="al menos un escenario"):
        balance.comparar_escenarios([])


def test_la_comparacion_falla_con_una_base_inexistente():
    with pytest.raises(ValueError, match="no existe"):
        balance.comparar_escenarios([escenario("medio", 1.0, 50.0, 100.0, 10.0)], base="alto")
