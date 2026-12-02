from datetime import UTC, datetime

import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from motor.fuentes import worldcover
from motor.fuentes.base import FuenteNoDisponible

PIXEL = 1 / 12000  # 0.3 segundos de arco, como WorldCover
OESTE, NORTE = -99.0, 19.0


def rectangulo(col_ini, fila_ini, col_fin, fila_fin):
    """Polígono GeoJSON que cubre esas columnas y filas del raster de prueba."""
    x0, x1 = OESTE + col_ini * PIXEL, OESTE + col_fin * PIXEL
    y0, y1 = NORTE - fila_ini * PIXEL, NORTE - fila_fin * PIXEL
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]


@pytest.fixture
def raster():
    """300×300 píxeles: cultivos (40) a la izquierda, pastizal (30) a la derecha,
    y las 10 filas de arriba sin dato."""
    clases = np.full((300, 300), 40, dtype="uint8")
    clases[:, 150:] = 30
    clases[:10, :] = worldcover.SIN_DATO
    with MemoryFile() as memoria:
        perfil = {
            "driver": "GTiff",
            "height": 300,
            "width": 300,
            "count": 1,
            "dtype": "uint8",
            "crs": "EPSG:4326",
            "transform": from_origin(OESTE, NORTE, PIXEL, PIXEL),
        }
        with memoria.open(**perfil) as escritura:
            escritura.write(clases, 1)
        yield memoria


@pytest.mark.parametrize(
    ("lon", "lat", "nombre"),
    [(-99.1, 19.4, "N18W102"), (2.3, -0.5, "S03E000"), (-0.1, 0.1, "N00W003")],
)
def test_nombre_del_mosaico_es_su_esquina_suroeste(lon, lat, nombre):
    assert worldcover.nombre_mosaico(lon, lat) == nombre
    assert nombre in worldcover.url_mosaico(lon, lat)


def test_fracciones_cuentan_solo_pixeles_dentro_del_poligono(raster):
    with raster.open() as dataset:
        fracciones = worldcover.fracciones_en_poligono(dataset, rectangulo(10, 20, 200, 100))
    assert fracciones == pytest.approx({40: 140 / 190, 30: 50 / 190})


def test_poligono_menor_que_un_pixel_usa_el_pixel_del_centro(raster):
    with raster.open() as dataset:
        anillos = rectangulo(5.2, 50.2, 5.4, 50.4)
        assert worldcover.fracciones_en_poligono(dataset, anillos) == {40: 1.0}


def test_sin_dato(raster):
    with raster.open() as dataset, pytest.raises(worldcover.SinDatosDeCobertura):
        worldcover.fracciones_en_poligono(dataset, rectangulo(5, 1, 50, 8))


def test_consulta_guarda_en_cache(raster, tmp_path):
    aperturas = []

    def abrir(url):
        aperturas.append(url)
        return raster.open()

    fecha = datetime(2026, 12, 1, tzinfo=UTC)
    anillos = rectangulo(10, 20, 100, 100)
    primera = worldcover.consultar(anillos, tmp_path, abrir=abrir, ahora=lambda: fecha)
    segunda = worldcover.consultar(anillos, tmp_path, abrir=abrir)
    assert primera.clase_dominante == segunda.clase_dominante == 40
    assert segunda.fecha_consulta == fecha
    assert len(aperturas) == 1 and "N18W102" not in aperturas[0]  # el raster está en W099


def test_error_de_lectura_es_fuente_no_disponible(tmp_path):
    def abrir(url):
        raise OSError("HTTP 403")

    with pytest.raises(FuenteNoDisponible):
        worldcover.consultar(rectangulo(10, 20, 100, 100), tmp_path, abrir=abrir)


def test_gdal_tiene_limite_de_tiempo():
    from motor.fuentes.raster import OPCIONES_GDAL

    assert OPCIONES_GDAL["GDAL_HTTP_TIMEOUT"] <= 20
    assert OPCIONES_GDAL["GDAL_HTTP_MAX_RETRY"] == 0
