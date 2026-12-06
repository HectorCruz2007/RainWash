import numpy as np
import pytest

from motor.grid import Grid
from motor.sinteticos import ColinaGaussiana, Paraboloide, Plano
from motor.susceptibilidad import (
    NIVELES,
    SIN_DATO,
    TAN_BETA_MINIMA,
    Umbrales,
    area_de_aporte,
    clasificar,
    evaluar,
    evaluar_dem,
    indices,
    superficie_por_nivel,
    umbrales_por_percentil,
)


def grid_de(superficie, n=21, paso=10.0):
    lado = (n - 1) * paso / 2
    base = Grid(np.zeros((n, n)), dx=paso, dy=paso, origen=(-lado, -lado))
    x, y = base.coordenadas()
    base.z = superficie.z(x, y)
    return base


def valle_en_v(n=21, paso=10.0, inclinacion=0.2, caida=0.05):
    """Dos laderas que bajan hacia x = 0 y un valle que baja hacia el sur (y = menor)."""
    lado = (n - 1) * paso / 2
    base = Grid(np.zeros((n, n)), dx=paso, dy=paso, origen=(-lado, -lado))
    x, y = base.coordenadas()
    base.z = inclinacion * np.abs(x) + caida * y
    return base


# --- Fórmulas ---


def test_area_de_aporte_es_celdas_por_el_lado_de_la_celda():
    # 4 celdas de 10 × 10 m aportan 400 m² sobre un contorno de 10 m: 40 m²/m
    assert area_de_aporte(np.array([4.0]), 10, 10)[0] == pytest.approx(40.0)
    # En celdas no cuadradas el ancho de contorno es √(dx·dy)
    assert area_de_aporte(np.array([1.0]), 10, 40)[0] == pytest.approx(20.0)


def test_twi_y_spi_siguen_las_formulas_del_plan():
    acumulacion = np.array([[1.0, 4.0], [9.0, 25.0]])
    pendiente = np.array([[10.0, 10.0], [50.0, 50.0]])  # tan β = 0.1 y 0.5
    twi, spi = indices(acumulacion, pendiente, 10, 10)
    a = acumulacion * 10  # m²/m
    np.testing.assert_allclose(twi, np.log(a / (pendiente / 100)))
    np.testing.assert_allclose(spi, a * (pendiente / 100))
    # Ejemplo a mano: a = 40 m²/m y tan β = 0.1 → TWI = ln 400 y SPI = 4
    assert twi[0, 1] == pytest.approx(np.log(400))
    assert spi[0, 1] == pytest.approx(4.0)


def test_en_terreno_plano_el_twi_es_finito_y_el_spi_es_cero():
    twi, spi = indices(np.array([5.0]), np.array([0.0]), 10, 10)
    assert np.isfinite(twi[0])
    assert twi[0] == pytest.approx(np.log(50.0 / TAN_BETA_MINIMA))
    assert spi[0] == 0.0


def test_las_celdas_sin_dato_dan_nan():
    twi, spi = indices(np.array([np.nan, 2.0]), np.array([5.0, np.nan]), 10, 10)
    assert np.isnan(twi).all() and np.isnan(spi).all()


def test_mas_acumulacion_sube_twi_y_spi_y_mas_pendiente_baja_twi():
    base = indices(np.array([4.0]), np.array([10.0]), 10, 10)
    mas_agua = indices(np.array([16.0]), np.array([10.0]), 10, 10)
    mas_pendiente = indices(np.array([4.0]), np.array([30.0]), 10, 10)
    assert mas_agua[0] > base[0] and mas_agua[1] > base[1]
    assert mas_pendiente[0] < base[0] and mas_pendiente[1] > base[1]


# --- Clasificación y umbrales ---


def test_clasificar_respeta_los_umbrales_y_el_sin_dato():
    niveles = clasificar([1.0, 5.0, 5.1, 9.0, 9.1, np.nan], 5.0, 9.0)
    np.testing.assert_array_equal(niveles, [0, 1, 1, 2, 2, SIN_DATO])
    assert niveles.dtype == np.int8


def test_los_umbrales_por_percentil_reparten_las_celdas():
    rng = np.random.default_rng(0)
    twi = rng.normal(10, 2, (50, 50))
    spi = rng.exponential(5, (50, 50))
    umbrales = umbrales_por_percentil(twi, spi, p_medio=70, p_alto=90)
    niveles = clasificar(twi, umbrales.twi_medio, umbrales.twi_alto)
    fracciones = [np.mean(niveles == k) for k in range(3)]
    assert fracciones == pytest.approx([0.70, 0.20, 0.10], abs=0.01)


def test_los_umbrales_por_percentil_respetan_la_mascara():
    twi = np.array([[1.0, 2.0, 100.0]])
    spi = np.array([[1.0, 2.0, 100.0]])
    umbrales = umbrales_por_percentil(
        twi, spi, mascara=[[True, True, False]], p_alto=100
    )
    assert umbrales.twi_alto == 2.0  # el 100 de la celda enmascarada no cuenta


@pytest.mark.parametrize("percentiles", [(90, 70), (-1, 50), (50, 101)])
def test_percentiles_invalidos(percentiles):
    with pytest.raises(ValueError):
        umbrales_por_percentil(
            np.ones((2, 2)),
            np.ones((2, 2)),
            p_medio=percentiles[0],
            p_alto=percentiles[1],
        )


def test_sin_celdas_con_dato_no_hay_umbrales():
    with pytest.raises(ValueError):
        umbrales_por_percentil(np.full((2, 2), np.nan), np.full((2, 2), np.nan))


def test_umbral_medio_mayor_que_el_alto_se_rechaza():
    with pytest.raises(ValueError):
        Umbrales(twi_medio=10, twi_alto=5, spi_medio=1, spi_alto=2)


# --- Evaluación sobre terrenos conocidos ---


def test_en_un_valle_el_eje_tiene_el_twi_mas_alto_y_las_cumbres_el_mas_bajo():
    resultado = evaluar_dem(valle_en_v())
    twi = resultado.twi
    eje = twi[:, 10]  # la columna del fondo del valle
    cumbres = np.concatenate([twi[:, 0], twi[:, -1]])
    assert np.nanmin(eje[2:-2]) > np.nanmax(cumbres)
    # y el fondo del valle es la zona de mayor riesgo de inundación
    assert (resultado.nivel_inundacion[2:-2, 10] == 2).all()
    assert (resultado.nivel_inundacion[:, 0] == 0).all()


def test_en_un_plano_inclinado_el_twi_crece_cuesta_abajo():
    grid = grid_de(Plano(a=0.0, b=0.1))  # sube hacia el norte: el agua baja al sur
    twi = evaluar_dem(grid).twi
    # en cada columna interior, el TWI aumenta hacia el sur (filas bajas), salvo el borde
    columna = twi[1:-1, 10]
    assert np.all(np.diff(columna) < 0)  # fila 1 (sur) > fila 2 > ... (norte)


def test_el_spi_es_mayor_donde_se_junta_el_agua_en_laderas_empinadas():
    resultado = evaluar_dem(valle_en_v(inclinacion=0.5, caida=0.3))
    spi = resultado.spi
    assert spi[3, 10] > spi[3, 3]  # el eje tiene más aporte que la ladera
    # el SPI máximo cae en el eje del valle y ahí la erosión es alta
    fila, columna = np.unravel_index(np.nanargmax(spi), spi.shape)
    assert abs(columna - 10) <= 1
    assert resultado.nivel_erosion[fila, columna] == 2


def test_el_riesgo_es_el_mayor_de_inundacion_y_erosion():
    resultado = evaluar_dem(valle_en_v())
    np.testing.assert_array_equal(
        resultado.nivel_riesgo,
        np.maximum(resultado.nivel_inundacion, resultado.nivel_erosion),
    )


def test_una_depresion_es_nivel_alto_y_zona_baja():
    # Una cuenca cerrada: el paraboloide invertido en el borde para que se estanque
    grid = grid_de(Paraboloide(a=0.01, b=0.01))
    resultado = evaluar_dem(grid)
    centro = (10, 10)
    assert resultado.nivel_inundacion[centro] == 2
    assert resultado.zonas_bajas[centro]
    assert (
        resultado.zonas_bajas.sum() > 50
    )  # toda la cuenca se llena, no solo el centro


def test_una_colina_no_tiene_depresiones_en_la_cima():
    grid = grid_de(ColinaGaussiana(altura=20, sx=40, sy=40))
    resultado = evaluar_dem(grid)
    assert not resultado.zonas_bajas[10, 10]


def test_los_umbrales_absolutos_se_aplican_tal_cual():
    grid = valle_en_v()
    todo_alto = evaluar_dem(grid, Umbrales(-1e9, -1e9, -1e9, -1e9))
    todo_bajo = evaluar_dem(grid, Umbrales(1e9, 1e9, 1e9, 1e9))
    validos = np.isfinite(todo_alto.twi)
    assert (todo_alto.nivel_riesgo[validos] == 2).all()
    # con umbrales altísimos solo quedan altas las depresiones (aquí no hay)
    assert (todo_bajo.nivel_riesgo[validos] == 0).all()
    assert todo_alto.umbrales == Umbrales(-1e9, -1e9, -1e9, -1e9)


def test_la_mascara_deja_fuera_las_celdas_ajenas():
    grid = valle_en_v()
    mascara = np.zeros(grid.shape, dtype=bool)
    mascara[5:15, 5:15] = True
    resultado = evaluar_dem(grid, mascara=mascara)
    fuera = ~mascara
    assert (resultado.nivel_riesgo[fuera] == SIN_DATO).all()
    assert np.isnan(resultado.twi[fuera]).all()
    assert not resultado.zonas_bajas[fuera].any()
    assert (resultado.nivel_riesgo[mascara] >= 0).all()


def test_matrices_de_formas_distintas_se_rechazan():
    with pytest.raises(ValueError):
        evaluar(np.ones((3, 3)), np.ones((3, 3)), np.zeros((2, 2)), np.ones((3, 3)))


# --- Superficie por nivel ---


def test_la_superficie_por_nivel_suma_las_celdas_con_dato():
    resultado = evaluar_dem(valle_en_v())
    superficie = superficie_por_nivel(resultado.nivel_riesgo, area_celda_m2=100.0)
    assert list(superficie) == list(NIVELES)
    validas = int((resultado.nivel_riesgo != SIN_DATO).sum())
    assert sum(superficie.values()) == pytest.approx(validas * 100.0)


def test_superficie_con_niveles_conocidos():
    niveles = np.array([[0, 0, 1], [2, SIN_DATO, 2]])
    assert superficie_por_nivel(niveles, 4.0) == {
        "bajo": 8.0,
        "medio": 4.0,
        "alto": 8.0,
    }


def test_las_pendientes_pronunciadas_se_marcan_por_umbral_y_mascara():
    grid = valle_en_v(inclinacion=0.5)  # laderas de 50 %
    resultado = evaluar_dem(grid)
    assert resultado.pendientes_pronunciadas[10, 3]
    suave = evaluar_dem(valle_en_v(inclinacion=0.05, caida=0.01))
    assert not suave.pendientes_pronunciadas.any()
    mascara = np.zeros(grid.shape, dtype=bool)
    mascara[:, :10] = True
    acotado = evaluar_dem(grid, mascara=mascara)
    assert not acotado.pendientes_pronunciadas[:, 10:].any()
