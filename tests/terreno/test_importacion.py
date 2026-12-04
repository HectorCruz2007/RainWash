"""Pruebas de la importación de GeoTIFF: orientación, recorte, reproyección y errores."""

from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import Affine, from_origin

from apps.terreno import importacion
from apps.terreno.importacion import ImportacionInvalida, leer_geotiff
from motor.topografia import gradiente

DEM = Path(__file__).parents[1] / "fixtures" / "opentopography" / "cop30_demo.tif"
# Rectángulo dentro del DEM de ejemplo (40 × 40 celdas de 1 segundo de arco)
PARCELA = [
    [
        [-99.097, 19.492],
        [-99.092, 19.492],
        [-99.092, 19.496],
        [-99.097, 19.496],
        [-99.097, 19.492],
    ]
]


def escribir_tif(ruta, z, transformacion, crs="EPSG:32614", nodata=None):
    with rasterio.open(
        ruta,
        "w",
        driver="GTiff",
        height=z.shape[0],
        width=z.shape[1],
        count=1,
        dtype=z.dtype,
        crs=crs,
        transform=transformacion,
        nodata=nodata,
    ) as destino:
        destino.write(z, 1)
    return ruta


# --- Lectura completa y orientación ---


def test_lee_el_archivo_completo_con_la_geometria_correcta():
    grid = leer_geotiff(DEM)
    assert grid.shape == (40, 40)
    assert grid.crs == "EPSG:4326"
    assert grid.dx == pytest.approx(1 / 3600)
    assert grid.dy == pytest.approx(1 / 3600)
    # La celda (0, 0) es la del suroeste: su centro está media celda dentro de la esquina
    assert grid.origen[0] == pytest.approx(-99.1 + 0.5 / 3600)
    assert grid.origen[1] == pytest.approx(19.5 - 39.5 / 3600)


def test_las_filas_quedan_orientadas_al_norte():
    # La colina del archivo de ejemplo está desplazada 300 m al norte
    grid = leer_geotiff(DEM)
    assert grid.z[-1].max() > grid.z[0].max() + 5  # la última fila (norte) es más alta
    _, y = grid.coordenadas()
    assert y[-1, 0] > y[0, 0]
    fila_cima = np.nanargmax(np.nanmax(grid.z, axis=1))
    assert fila_cima > grid.shape[0] / 2


def test_el_nodata_pasa_a_nan():
    grid = leer_geotiff(DEM)
    # La celda sin dato está en la fila 5 desde el norte, es decir, la fila 34 desde el sur
    assert np.isnan(grid.z[34, 5])
    assert np.isnan(grid.z).sum() == 1
    assert np.isnan(grid.nodata)


def test_acepta_bytes_rutas_y_archivos_abiertos():
    esperado = leer_geotiff(DEM).z
    contenido = DEM.read_bytes()
    for origen in (contenido, str(DEM), BytesIO(contenido)):
        np.testing.assert_array_equal(leer_geotiff(origen).z, esperado)


# --- Recorte al polígono ---


def test_recorta_a_la_parcela_con_un_margen_de_una_celda():
    grid = leer_geotiff(DEM, PARCELA)
    completo = leer_geotiff(DEM)
    assert grid.shape[0] < completo.shape[0] and grid.shape[1] < completo.shape[1]

    x, y = grid.coordenadas()
    dentro = (-99.097 <= x) & (x <= -99.092) & (19.492 <= y) & (y <= 19.496)
    assert dentro.sum() > 150
    # Dentro del polígono todo es dato; el margen conserva datos también
    assert np.isfinite(grid.z[dentro]).all()
    # Las celdas a más de ~1.5 celdas del polígono son NaN
    lejos = (x < -99.097 - 2 / 3600) | (x > -99.092 + 2 / 3600)
    assert np.isnan(grid.z[lejos]).all()


def test_los_valores_recortados_coinciden_con_el_original():
    grid = leer_geotiff(DEM, PARCELA)
    completo = leer_geotiff(DEM)
    x, y = grid.coordenadas()
    columnas = np.rint((x - completo.origen[0]) / completo.dx).astype(int)
    filas = np.rint((y - completo.origen[1]) / completo.dy).astype(int)
    validos = np.isfinite(grid.z)
    np.testing.assert_allclose(
        grid.z[validos], completo.z[filas[validos], columnas[validos]]
    )


def test_el_gradiente_es_valido_en_todo_el_poligono():
    # Es la razón del margen: sin él, el borde de la parcela no tendría gradiente
    grid = leer_geotiff(DEM, PARCELA)
    fx, fy = gradiente(grid)
    x, y = grid.coordenadas()
    dentro = (-99.097 <= x) & (x <= -99.092) & (19.492 <= y) & (y <= 19.496)
    assert np.isfinite(fx[dentro]).all() and np.isfinite(fy[dentro]).all()


def test_sin_margen_el_borde_pierde_el_gradiente():
    grid = leer_geotiff(DEM, PARCELA, margen_celdas=0)
    fx, _ = gradiente(grid)
    x, y = grid.coordenadas()
    dentro = (-99.097 <= x) & (x <= -99.092) & (19.492 <= y) & (y <= 19.496)
    assert np.isnan(fx[dentro]).any()


def test_polygono_fuera_del_archivo():
    lejos = [
        [[-98.0, 19.0], [-97.9, 19.0], [-97.9, 19.1], [-98.0, 19.1], [-98.0, 19.0]]
    ]
    with pytest.raises(ImportacionInvalida, match="no cubre"):
        leer_geotiff(DEM, lejos)


def test_poligono_demasiado_pequeno_para_el_dem():
    chico = [
        [
            [-99.0950, 19.4940],
            [-99.0949, 19.4940],
            [-99.0949, 19.4941],
            [-99.0950, 19.4941],
            [-99.0950, 19.4940],
        ]
    ]
    with pytest.raises(ImportacionInvalida, match="muy pocas celdas"):
        leer_geotiff(DEM, chico, margen_celdas=0)


@pytest.mark.parametrize("poligono", [[], [[]], "no", [[[1, 2]]]])
def test_poligono_invalido(poligono):
    with pytest.raises(ImportacionInvalida):
        leer_geotiff(DEM, poligono)


# --- Otros sistemas de coordenadas y orientaciones ---


def test_dem_proyectado_se_recorta_con_un_poligono_en_lon_lat(tmp_path):
    # 100 × 100 celdas de 30 m en UTM 14N, con un plano que sube 0.5 m por cada metro al este
    x0, y0 = 499_000, 2_158_000
    columnas = np.arange(100)
    z = np.tile(2000 + 0.5 * 30 * columnas, (100, 1)).astype("float32")
    ruta = escribir_tif(
        tmp_path / "utm.tif", z, from_origin(x0, y0, 30, 30), nodata=-9999
    )

    a_lonlat = Transformer.from_crs("EPSG:32614", "EPSG:4326", always_xy=True)
    oeste, sur = a_lonlat.transform(x0 + 900, y0 - 2100)
    este, norte = a_lonlat.transform(x0 + 2100, y0 - 900)
    poligono = [
        [[oeste, sur], [este, sur], [este, norte], [oeste, norte], [oeste, sur]]
    ]

    grid = leer_geotiff(ruta, poligono)
    assert grid.crs == "EPSG:32614"
    assert (grid.dx, grid.dy) == (30.0, 30.0)
    assert grid.shape[0] < 100
    fx, fy = gradiente(grid)
    centro = grid.shape[0] // 2, grid.shape[1] // 2
    assert fx[centro] == pytest.approx(0.5)
    assert fy[centro] == pytest.approx(0.0, abs=1e-9)
    # Las coordenadas de las celdas siguen siendo UTM: dentro del recuadro pedido
    x, _ = grid.coordenadas()
    assert x.min() >= x0 + 900 - 60 and x.max() <= x0 + 2100 + 60


def test_dem_con_la_fila_cero_al_sur(tmp_path):
    z = np.tile(np.arange(10, dtype="float32")[:, None], (1, 10))  # sube hacia el norte
    transformacion = Affine(
        30.0, 0, 499_000, 0, 30.0, 2_157_000
    )  # e > 0: fila 0 al sur
    ruta = escribir_tif(tmp_path / "sur.tif", z, transformacion)
    grid = leer_geotiff(ruta)
    np.testing.assert_array_equal(grid.z, z)  # no se voltea
    assert grid.origen == (499_015.0, 2_157_015.0)


def test_dem_con_la_fila_cero_al_norte_se_voltea(tmp_path):
    z = np.tile(np.arange(10, dtype="float32")[:, None], (1, 10))  # baja hacia el sur
    ruta = escribir_tif(
        tmp_path / "norte.tif", z, from_origin(499_000, 2_157_000, 30, 30)
    )
    grid = leer_geotiff(ruta)
    np.testing.assert_array_equal(grid.z, z[::-1])
    assert grid.origen == (499_015.0, 2_157_000 - 10 * 30 + 15.0)
    _, fy = gradiente(grid)
    assert fy[5, 5] == pytest.approx(-1 / 30)  # sube hacia el sur: dz/dy negativo


def test_dem_rotado_se_rechaza(tmp_path):
    z = np.zeros((10, 10), dtype="float32")
    ruta = escribir_tif(
        tmp_path / "rotado.tif", z, Affine(30, 5, 499_000, 5, -30, 2_157_000)
    )
    with pytest.raises(ImportacionInvalida, match="rotado"):
        leer_geotiff(ruta)


def test_dem_sin_crs_se_rechaza(tmp_path):
    z = np.zeros((10, 10), dtype="float32")
    ruta = escribir_tif(tmp_path / "sin_crs.tif", z, from_origin(0, 10, 1, 1), crs=None)
    with pytest.raises(ImportacionInvalida, match="sistema de coordenadas"):
        leer_geotiff(ruta)


def test_dem_en_pies_se_rechaza(tmp_path):
    z = np.zeros((10, 10), dtype="float32")
    ruta = escribir_tif(
        tmp_path / "pies.tif", z, from_origin(0, 10, 1, 1), crs="EPSG:2229"
    )
    with pytest.raises(ImportacionInvalida, match="no son metros"):
        leer_geotiff(ruta)


@pytest.mark.parametrize("contenido", [b"", b"esto no es un tif", b"<html></html>"])
def test_archivo_que_no_es_geotiff(contenido):
    with pytest.raises(ImportacionInvalida, match="GeoTIFF"):
        leer_geotiff(contenido)


def test_dem_demasiado_grande_pide_dibujar_el_poligono(monkeypatch):
    monkeypatch.setattr(importacion, "MAX_CELDAS", 100)
    with pytest.raises(ImportacionInvalida, match="demasiado grande"):
        leer_geotiff(DEM)
    # Con polígono basta con leer la parte recortada
    monkeypatch.setattr(importacion, "MAX_CELDAS", 600)
    assert leer_geotiff(DEM, PARCELA).shape[0] < 40
