import numpy as np
import pytest

from motor.sinteticos import colina, paraboloide, plano, silla

SUPERFICIES = [plano(), paraboloide(), silla(), colina()]


def gradiente_numerico(grid):
    """Diferencias centrales sobre la rejilla: (f_x, f_y)."""
    f_y, f_x = np.gradient(grid.z, grid.dy, grid.dx)
    return f_x, f_y


@pytest.mark.parametrize("superficie", SUPERFICIES, ids=lambda s: s.nombre)
def test_la_rejilla_queda_centrada_en_el_origen(superficie):
    grid = superficie.rejilla(celdas=11, semiancho=5.0)
    x, y = grid.coordenadas()
    assert grid.shape == (11, 11)
    assert (x[5, 5], y[5, 5]) == (0.0, 0.0)
    assert grid.z[5, 5] == pytest.approx(float(superficie.f(np.array(0.0), np.array(0.0))))


@pytest.mark.parametrize("superficie", SUPERFICIES, ids=lambda s: s.nombre)
def test_el_gradiente_exacto_coincide_con_diferencias_centrales(superficie):
    grid = superficie.rejilla(celdas=201, semiancho=50.0)
    x, y = grid.coordenadas()
    f_x, f_y = gradiente_numerico(grid)
    exacto_x, exacto_y = superficie.gradiente(x, y)
    interior = (slice(1, -1), slice(1, -1))
    escala = max(np.abs(exacto_x).max(), np.abs(exacto_y).max(), 1e-12)
    assert np.abs(f_x - exacto_x)[interior].max() / escala < 1e-3
    assert np.abs(f_y - exacto_y)[interior].max() / escala < 1e-3


@pytest.mark.parametrize("superficie", SUPERFICIES, ids=lambda s: s.nombre)
def test_la_hessiana_exacta_coincide_con_segundas_diferencias(superficie):
    grid = superficie.rejilla(celdas=201, semiancho=50.0)
    x, y = grid.coordenadas()
    f_x, f_y = gradiente_numerico(grid)
    f_xy_num, f_xx_num = np.gradient(f_x, grid.dy, grid.dx)
    f_yy_num, _ = np.gradient(f_y, grid.dy, grid.dx)
    f_xx, f_xy, f_yy = superficie.hessiana(x, y)
    interior = (slice(2, -2), slice(2, -2))
    escala = max(np.abs(f_xx).max(), np.abs(f_yy).max(), 1e-12)
    for numerica, exacta in [(f_xx_num, f_xx), (f_xy_num, f_xy), (f_yy_num, f_yy)]:
        # Margen absoluto pequeño para el plano, cuya Hessiana es cero.
        assert np.abs(numerica - exacta)[interior].max() < 1e-2 * escala + 1e-9


@pytest.mark.parametrize(
    "superficie, tipo",
    [(paraboloide(), "minimo"), (colina(), "maximo"), (silla(), "silla")],
    ids=["paraboloide", "colina", "silla"],
)
def test_el_criterio_de_la_hessiana_clasifica_el_punto_critico(superficie, tipo):
    origen = (np.array(0.0), np.array(0.0))
    assert [float(v) for v in superficie.gradiente(*origen)] == [0.0, 0.0]
    f_xx, f_xy, f_yy = (float(v) for v in superficie.hessiana(*origen))
    discriminante = f_xx * f_yy - f_xy**2
    if tipo == "silla":
        assert discriminante < 0
    else:
        assert discriminante > 0
        assert (f_xx > 0) == (tipo == "minimo")


def test_el_plano_tiene_pendiente_uniforme():
    superficie = plano(a=0.1, b=-0.05)
    grid = superficie.rejilla(celdas=21, semiancho=10.0)
    f_x, f_y = gradiente_numerico(grid)
    assert np.allclose(f_x, 0.1)
    assert np.allclose(f_y, -0.05)


def test_una_rejilla_demasiado_pequena_se_rechaza():
    with pytest.raises(ValueError):
        plano().rejilla(celdas=2)
