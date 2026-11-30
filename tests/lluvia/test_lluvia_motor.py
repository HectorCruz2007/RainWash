import math

import pytest

from motor.lluvia import (
    agrupar_horas_consecutivas,
    escenarios_lluvia,
    hietograma_acumulado,
    intensidad_media,
    precipitacion_total,
)


def test_precipitacion_total_es_integral_del_hietograma():
    assert precipitacion_total([10, 20, 0, 30], 4) == pytest.approx(60.0)


def test_intensidad_media_y_acumulado():
    intensidades = [10, 20, 0, 30]
    assert intensidad_media(intensidades, 4) == pytest.approx(15.0)
    assert hietograma_acumulado(intensidades, 4) == pytest.approx([10, 30, 30, 60])


@pytest.mark.parametrize(
    ("intensidades", "duracion"),
    [([], 1), ([10, -1], 2), ([math.inf], 1), ([10], 0), ([10], -2)],
)
def test_hietograma_invalido(intensidades, duracion):
    with pytest.raises(ValueError):
        precipitacion_total(intensidades, duracion)


def test_escenarios_lluvia_por_defecto():
    assert escenarios_lluvia(50) == pytest.approx(
        {"bajo": 40.0, "medio": 50.0, "alto": 60.0}
    )


def test_agrupar_horas_consecutivas_con_precipitacion():
    grupos = agrupar_horas_consecutivas([1, 2, 3, 10, 11, 15])
    assert grupos == [[1, 2, 3], [10, 11], [15]]
