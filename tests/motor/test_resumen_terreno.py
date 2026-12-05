import numpy as np
import pytest

from motor import resumen_terreno
from motor.grid import Grid


def test_estadisticas_ignoran_nan():
    resumen = resumen_terreno.estadisticas([1.0, 2.0, np.nan, 3.0])
    assert (resumen.minimo, resumen.maximo, resumen.media) == (1.0, 3.0, 2.0)


def test_estadisticas_sin_datos():
    with pytest.raises(ValueError):
        resumen_terreno.estadisticas([np.nan])


def test_clases_de_pendiente_suman_cien():
    pendientes = np.array([1.0, 3.0, 7.0, 12.0, 20.0, 45.0, 80.0, np.nan])
    clases = resumen_terreno.clases_de_pendiente(pendientes, 100.0)
    assert [c.area_m2 for c in clases] == [100.0] * 7
    assert sum(c.porcentaje for c in clases) == pytest.approx(100)
    assert clases[-1].etiqueta.endswith("(> 60 %)")


def test_bandas_de_elevacion_incluyen_el_maximo():
    z = np.arange(10.0).reshape(2, 5)
    bandas = resumen_terreno.bandas_de_elevacion(Grid(z, 2, 2), n=3)
    assert len(bandas) == 3
    assert sum(b.area_m2 for b in bandas) == pytest.approx(10 * 4)


def test_bandas_de_terreno_plano():
    bandas = resumen_terreno.bandas_de_elevacion(Grid(np.full((3, 3), 5.0), 1, 1))
    assert len(bandas) == 1 and bandas[0].porcentaje == 100
