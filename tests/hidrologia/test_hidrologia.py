import math

import pytest

from motor.hidrologia import (
    almacenamiento_maximo,
    curva_numero,
    escurrimiento,
    escurrimientos,
    infiltracion,
    kirpich,
    metodo_racional,
    retraccion_inicial,
)


@pytest.mark.parametrize(
    ("grupo", "uso", "esperado"),
    [("a", "cultivo", 72), ("B", "pastizal", 79), (" c ", "Bosque", 82)],
)
def test_curva_numero_acepta_mayusculas_y_espacios(grupo, uso, esperado):
    assert curva_numero(grupo, uso) == esperado


@pytest.mark.parametrize(
    ("grupo", "uso", "mensaje"),
    [("A", "huerta", "Uso de suelo"), ("Z", "cultivo", "Grupo de suelo")],
)
def test_curva_numero_rechaza_valores_desconocidos(grupo, uso, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        curva_numero(grupo, uso)


def test_almacenamiento_y_retraccion_en_milimetros():
    assert almacenamiento_maximo(80) == pytest.approx(63.5)
    assert retraccion_inicial(80) == pytest.approx(12.7)
    assert almacenamiento_maximo(100) == 0
    assert retraccion_inicial(100) == 0


@pytest.mark.parametrize("lluvia", [0, 5, 12.7])
def test_lluvia_menor_o_igual_a_la_retraccion_no_escurre(lluvia):
    assert escurrimiento(lluvia, 80) == 0


@pytest.mark.parametrize(
    ("lluvia", "cn", "esperado"),
    [
        (20, 80, 0.7526836158192088),
        (50, 80, 13.802480158730157),
        (100, 50, 7.983641160949866),
    ],
)
def test_escurrimiento_sigue_la_ecuacion_de_la_curva_numero(lluvia, cn, esperado):
    assert escurrimiento(lluvia, cn) == pytest.approx(esperado, rel=1e-9)


def test_cn_cien_escurre_toda_la_lluvia():
    assert escurrimiento(20, 100) == 20


def test_escurrimientos_devuelve_un_valor_por_evento():
    assert escurrimientos([0, 20, 50], 80) == pytest.approx(
        [0, 0.7526836158192088, 13.802480158730157], rel=1e-9
    )


@pytest.mark.parametrize("cn", [0, 101, math.nan, math.inf, "80", True])
def test_cn_no_valida(cn):
    esperado = TypeError if isinstance(cn, (str, bool)) else ValueError
    with pytest.raises(esperado):
        almacenamiento_maximo(cn)


@pytest.mark.parametrize("lluvia", [-1, math.nan, math.inf, "20", True])
def test_lluvia_no_valida(lluvia):
    esperado = TypeError if isinstance(lluvia, (str, bool)) else ValueError
    with pytest.raises(esperado):
        escurrimiento(lluvia, 80)


@pytest.mark.parametrize(
    ("condicion", "esperado"), [("buena", 78), ("normal", 81), ("mala", 85)]
)
def test_curva_numero_segun_condicion_de_la_superficie(condicion, esperado):
    assert curva_numero("B", "cultivo", condicion) == esperado


def test_curva_numero_rechaza_condicion_desconocida():
    with pytest.raises(ValueError, match="Condición desconocida"):
        curva_numero("B", "cultivo", "excelente")


def test_infiltracion_es_lluvia_menos_escurrimiento():
    assert infiltracion(50, 80) == pytest.approx(50 - 13.802480158730157, rel=1e-9)
    assert infiltracion(12.7, 80) == pytest.approx(12.7)


def test_metodo_racional_en_metros_cubicos_por_segundo():
    assert metodo_racional(0.5, 50, 2) == pytest.approx(13.88888888888889)


@pytest.mark.parametrize(
    ("coeficiente", "intensidad", "area"),
    [(-0.1, 50, 2), (1.1, 50, 2), (0.5, -1, 2), (0.5, 50, -2)],
)
def test_metodo_racional_valida_sus_entradas(coeficiente, intensidad, area):
    with pytest.raises(ValueError):
        metodo_racional(coeficiente, intensidad, area)


def test_kirpich_en_minutos():
    assert kirpich(1000, 0.05) == pytest.approx(12.616275373211387, rel=1e-9)


@pytest.mark.parametrize(("longitud", "pendiente"), [(0, 0.05), (1000, 0), (-1, 0.05)])
def test_kirpich_valida_longitud_y_pendiente(longitud, pendiente):
    with pytest.raises(ValueError):
        kirpich(longitud, pendiente)


def test_regular_es_la_condicion_intermedia():
    assert curva_numero("B", "cultivo", "regular") == curva_numero("B", "cultivo", "normal")


@pytest.mark.parametrize(
    ("uso", "esperado"), [("desnudo", (77, 86, 91, 94)), ("urbano", (98, 98, 98, 98))]
)
@pytest.mark.parametrize("condicion", ["buena", "normal", "mala"])
def test_suelo_desnudo_y_urbano_segun_tr55(uso, esperado, condicion):
    obtenido = tuple(curva_numero(grupo, uso, condicion) for grupo in "ABCD")
    assert obtenido == esperado
