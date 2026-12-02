import numpy as np
import pytest

from motor.sinteticos import ColinaGaussiana, Paraboloide, Plano, Silla, muestrear

SUPERFICIES = [
    Plano(a=2.0, b=-3.0, c=5.0),
    Paraboloide(a=0.5, b=2.0, c=1.0, x0=1.0, y0=-1.0),
    Silla(a=1.5, b=0.5, c=2.0, x0=-0.5, y0=0.5),
    ColinaGaussiana(altura=8.0, sx=1.5, sy=0.8, x0=0.3, y0=-0.2, base=100.0),
]

X, Y = np.meshgrid(np.linspace(-2, 2, 9), np.linspace(-1.5, 1.5, 7))
H = 1e-5  # paso de las diferencias finitas


@pytest.mark.parametrize("sup", SUPERFICIES)
def test_gradiente_coincide_con_diferencias_finitas(sup):
    fx, fy = sup.gradiente(X, Y)
    fx_num = (sup.z(X + H, Y) - sup.z(X - H, Y)) / (2 * H)
    fy_num = (sup.z(X, Y + H) - sup.z(X, Y - H)) / (2 * H)
    np.testing.assert_allclose(fx, fx_num, atol=1e-6)
    np.testing.assert_allclose(fy, fy_num, atol=1e-6)


@pytest.mark.parametrize("sup", SUPERFICIES)
def test_hessiana_coincide_con_diferencias_del_gradiente(sup):
    fxx, fxy, fyy = sup.hessiana(X, Y)
    fx_este, _ = sup.gradiente(X + H, Y)
    fx_oeste, _ = sup.gradiente(X - H, Y)
    fx_norte, fy_norte = sup.gradiente(X, Y + H)
    fx_sur, fy_sur = sup.gradiente(X, Y - H)
    np.testing.assert_allclose(fxx, (fx_este - fx_oeste) / (2 * H), atol=1e-6)
    np.testing.assert_allclose(fxy, (fx_norte - fx_sur) / (2 * H), atol=1e-6)
    np.testing.assert_allclose(fyy, (fy_norte - fy_sur) / (2 * H), atol=1e-6)


@pytest.mark.parametrize("sup", SUPERFICIES)
def test_todas_las_salidas_conservan_la_forma(sup):
    salidas = [sup.z(X, Y), *sup.gradiente(X, Y), *sup.hessiana(X, Y)]
    assert all(salida.shape == X.shape for salida in salidas)


def test_plano_valores_conocidos():
    plano = Plano(a=2.0, b=-3.0, c=5.0)
    assert plano.z(1.0, 1.0) == 4.0
    assert plano.gradiente(7.0, -4.0) == (2.0, -3.0)


@pytest.mark.parametrize(
    ("sup", "signo_d", "signo_fxx"),
    [
        (Paraboloide(a=1, b=2, x0=3, y0=4), 1, 1),  # mínimo
        (Paraboloide(a=-1, b=-2, x0=3, y0=4), 1, -1),  # máximo
        (Silla(x0=3, y0=4), -1, 1),  # punto silla
        (ColinaGaussiana(x0=3, y0=4), 1, -1),  # máximo
    ],
)
def test_clasificacion_del_punto_critico(sup, signo_d, signo_fxx):
    np.testing.assert_allclose(sup.gradiente(3, 4), (0, 0))
    fxx, fxy, fyy = sup.hessiana(3, 4)
    assert np.sign(fxx * fyy - fxy**2) == signo_d
    assert np.sign(fxx) == signo_fxx


@pytest.mark.parametrize(
    "crear",
    [
        lambda: Paraboloide(a=1, b=-1),
        lambda: Paraboloide(a=0),
        lambda: Silla(b=-1),
        lambda: ColinaGaussiana(sx=0),
    ],
)
def test_rechaza_parametros_invalidos(crear):
    with pytest.raises(ValueError):
        crear()


# --- Superficies muestreadas en un Grid ---

EN_METROS = [
    Plano(a=0.1, b=-0.05, c=100.0),
    Paraboloide(a=0.01, b=0.02, c=100.0),
    Silla(a=0.01, b=0.01, c=100.0),
    ColinaGaussiana(altura=20.0, sx=15.0, sy=10.0, base=100.0),
]


@pytest.mark.parametrize("sup", EN_METROS)
def test_muestrear_centra_la_rejilla_en_el_origen(sup):
    grid = muestrear(sup, celdas=11, semiancho=5.0)
    x, y = grid.coordenadas()
    assert grid.shape == (11, 11)
    assert (x[5, 5], y[5, 5]) == (0.0, 0.0)
    assert grid.z[5, 5] == pytest.approx(float(sup.z(0.0, 0.0)))


@pytest.mark.parametrize("sup", EN_METROS)
def test_el_gradiente_por_diferencias_sobre_el_grid_coincide_con_el_exacto(sup):
    grid = muestrear(sup, celdas=201, semiancho=50.0)
    x, y = grid.coordenadas()
    fy_num, fx_num = np.gradient(grid.z, grid.dy, grid.dx)
    fx, fy = sup.gradiente(x, y)
    interior = (slice(1, -1), slice(1, -1))
    escala = max(np.abs(fx).max(), np.abs(fy).max())
    assert np.abs(fx_num - fx)[interior].max() < 1e-3 * escala
    assert np.abs(fy_num - fy)[interior].max() < 1e-3 * escala


def test_muestrear_rechaza_una_rejilla_demasiado_pequena():
    with pytest.raises(ValueError):
        muestrear(Plano(), celdas=2)
