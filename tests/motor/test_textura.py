import pytest

from motor.textura import (
    Granulometria,
    TexturaInvalida,
    clase_textural,
    propiedades_hidrologicas,
)


@pytest.mark.parametrize(
    ("arena", "limo", "arcilla", "clase"),
    [
        (92, 4, 4, "arena"),
        (82, 10, 8, "arena_franca"),
        (65, 25, 10, "franca_arenosa"),
        (40, 40, 20, "franca"),
        (20, 65, 15, "franca_limosa"),
        (5, 88, 7, "limo"),
        (60, 12, 28, "franca_arcillo_arenosa"),
        (33, 34, 33, "franca_arcillosa"),
        (10, 55, 35, "franca_limo_arcillosa"),
        (50, 5, 45, "arcilla_arenosa"),
        (5, 45, 50, "arcilla_limosa"),
        (20, 20, 60, "arcilla"),
    ],
)
def test_clase_textural_usda(arena, limo, arcilla, clase):
    assert clase_textural(Granulometria.normalizada(arena, limo, arcilla)) == clase


def test_normaliza_a_cien():
    g = Granulometria.normalizada(40, 40, 21)
    assert g.arena + g.limo + g.arcilla == pytest.approx(100)


@pytest.mark.parametrize("valores", [(-1, 50, 51), (0, 0, 0)])
def test_porcentajes_invalidos(valores):
    with pytest.raises(TexturaInvalida):
        Granulometria.normalizada(*valores)


def test_propiedades_de_suelo_arcilloso_son_las_de_grupo_d():
    p = propiedades_hidrologicas(Granulometria.normalizada(20, 20, 60))
    assert (p.grupo_hidrologico, p.permeabilidad, p.infiltracion_mm_h) == ("D", "lenta", 0.6)


def test_propiedades_de_suelo_arenoso_son_las_de_grupo_a():
    p = propiedades_hidrologicas(Granulometria.normalizada(92, 4, 4))
    assert (p.grupo_hidrologico, p.permeabilidad) == ("A", "rapida")
