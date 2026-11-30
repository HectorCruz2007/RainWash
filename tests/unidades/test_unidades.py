import math

import pytest

from motor.unidades import (
    hectareas_a_metros_cuadrados,
    metros_a_milimetros,
    metros_cuadrados_a_hectareas,
    milimetros_a_metros,
    milimetros_por_hora_a_metros_por_segundo,
    validar_fraccion,
    validar_no_negativo,
    validar_positivo,
)


def test_longitudes_y_areas_en_sistemas_internacionales():
    assert milimetros_a_metros(2500) == pytest.approx(2.5)
    assert metros_a_milimetros(2.5) == pytest.approx(2500)
    assert hectareas_a_metros_cuadrados(1.5) == pytest.approx(15000)
    assert metros_cuadrados_a_hectareas(15000) == pytest.approx(1.5)


def test_intensidad_de_lluvia_en_metros_por_segundo():
    assert milimetros_por_hora_a_metros_por_segundo(3600) == pytest.approx(0.001)


@pytest.mark.parametrize("valor", [0, 3, 2.5])
def test_validar_no_negativo_acepta_cero_y_positivos(valor):
    assert validar_no_negativo(valor, "valor") == pytest.approx(valor)


@pytest.mark.parametrize("valor", [-1, math.nan, math.inf, "3", True])
def test_validar_no_negativo_rechaza_valores_invalidos(valor):
    esperado = TypeError if isinstance(valor, (str, bool)) else ValueError
    with pytest.raises(esperado):
        validar_no_negativo(valor, "valor")


@pytest.mark.parametrize("valor", [-1, 0])
def test_validar_positivo_rechaza_cero_y_negativos(valor):
    with pytest.raises(ValueError):
        validar_positivo(valor, "valor")


@pytest.mark.parametrize("valor", [0, 0.5, 1])
def test_validar_fraccion_acepta_el_intervalo_cerrado(valor):
    assert validar_fraccion(valor, "valor") == pytest.approx(valor)


@pytest.mark.parametrize("valor", [-0.1, 1.1])
def test_validar_fraccion_rechaza_fuera_del_intervalo(valor):
    with pytest.raises(ValueError):
        validar_fraccion(valor, "valor")
