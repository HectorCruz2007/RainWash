import numpy as np
import pytest

from motor import escenarios
from motor.grid import Grid


def terreno_con_hoyo():
    """Plano inclinado de 10 × 10 celdas de 10 m con un hoyo de 4 celdas."""
    x, y = np.meshgrid(np.arange(10.0), np.arange(10.0))
    z = 0.1 * x + 0.1 * y
    z[4:6, 4:6] -= 1.0
    return Grid(z, 10, 10)


def test_depresiones_del_hoyo():
    hoyos = escenarios.depresiones(terreno_con_hoyo())
    assert hoyos.mascara.sum() == 4
    assert hoyos.area_m2 == pytest.approx(400)
    assert hoyos.capacidad_m3 > 0


def test_acumulacion_llena_primero_lo_mas_profundo():
    hoyos = escenarios.depresiones(terreno_con_hoyo())
    poca = escenarios.acumulacion(hoyos, 1.0)
    assert poca.area_inundada_m2 == pytest.approx(100)  # una sola celda
    assert poca.volumen_retenido_m3 == pytest.approx(1.0)
    profundidades = hoyos.profundidad_m[poca.mascara]
    assert profundidades.max() == pytest.approx(hoyos.profundidad_m.max())


def test_lo_que_no_cabe_sale():
    hoyos = escenarios.depresiones(terreno_con_hoyo())
    mucha = escenarios.acumulacion(hoyos, hoyos.capacidad_m3 + 50)
    assert mucha.area_inundada_m2 == pytest.approx(hoyos.area_m2)
    assert mucha.volumen_que_sale_m3 == pytest.approx(50)


def test_sin_volumen_no_se_moja_nada():
    hoyos = escenarios.depresiones(terreno_con_hoyo())
    assert escenarios.acumulacion(hoyos, 0).area_inundada_m2 == 0


def test_terreno_sin_depresiones():
    x, y = np.meshgrid(np.arange(5.0), np.arange(5.0))
    hoyos = escenarios.depresiones(Grid(x + y, 1, 1))
    resultado = escenarios.acumulacion(hoyos, 10)
    assert (resultado.area_inundada_m2, resultado.volumen_que_sale_m3) == (0, 10)


def test_volumen_negativo():
    with pytest.raises(ValueError):
        escenarios.acumulacion(escenarios.depresiones(terreno_con_hoyo()), -1)


def test_curva_scs():
    # CN 80: S = 63.5 mm, Ia = 12.7 mm; con P = 100 mm, Q = 87.3² / 150.8 = 50.54 mm.
    lluvias, escurrimientos = escenarios.curva_lluvia_escurrimiento(80, 100, puntos=5)
    assert escurrimientos[0] == 0
    assert escurrimientos[-1] == pytest.approx(50.54, abs=0.01)
    assert (np.diff(escurrimientos) >= 0).all()


def test_coeficiente():
    assert escenarios.coeficiente_de_escurrimiento(25, 100) == 0.25
    assert escenarios.coeficiente_de_escurrimiento(0, 0) == 0.0
