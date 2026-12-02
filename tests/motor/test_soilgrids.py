import json
from pathlib import Path

import pytest

from motor.fuentes import soilgrids
from motor.fuentes.base import FuenteNoDisponible

FIXTURE = Path(__file__).parents[1] / "fixtures" / "soilgrids_textura.json"


class RespuestaFalsa:
    def __init__(self, contenido, estado=200):
        self.content = contenido
        self.status_code = estado
        self.headers = {}


class SesionFalsa:
    def __init__(self, respuesta):
        self.respuesta = respuesta
        self.consultas = []

    def get(self, url, params=None, timeout=None):
        self.consultas.append(params)
        return self.respuesta


def cliente(tmp_path, respuesta):
    sesion = SesionFalsa(respuesta)
    return soilgrids.cliente(tmp_path, sesion=sesion, dormir=lambda s: None), sesion


def test_promedio_ponderado_de_0_a_30_cm():
    g = soilgrids.leer_granulometria(json.loads(FIXTURE.read_text(encoding="utf-8")))
    # Arena: (5·42 + 10·40 + 15·38) / 30 = 39.33 %; los tres suman 100.
    assert g.arena == pytest.approx(39.33, abs=0.01)
    assert g.arena + g.limo + g.arcilla == pytest.approx(100)


def test_consulta_pide_las_tres_propiedades_y_guarda_procedencia(tmp_path):
    c, sesion = cliente(tmp_path, RespuestaFalsa(FIXTURE.read_bytes()))
    resultado = soilgrids.consultar(-99.123456, 19.4, c)
    assert sesion.consultas[0]["property"] == ["sand", "silt", "clay"]
    assert sesion.consultas[0]["lon"] == -99.1235
    assert resultado.fuente == soilgrids.FUENTE
    assert "property=sand&property=silt&property=clay" in resultado.url
    # La segunda consulta sale de la caché, sin red.
    soilgrids.consultar(-99.123456, 19.4, c)
    assert len(sesion.consultas) == 1


def test_sin_prediccion_en_el_punto():
    datos = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for profundidad in datos["properties"]["layers"][0]["depths"]:
        profundidad["values"]["mean"] = None
    with pytest.raises(soilgrids.SinDatosDeSuelo):
        soilgrids.leer_granulometria(datos)


def test_servicio_caido(tmp_path):
    c, _ = cliente(tmp_path, RespuestaFalsa(b"", estado=503))
    with pytest.raises(FuenteNoDisponible):
        soilgrids.consultar(-99.1, 19.4, c)


def test_limite_de_tiempo_corto(tmp_path):
    assert soilgrids.cliente(tmp_path).timeout <= 20


# --- Lectura de los mapas (files.isric.org), con rasters falsos en memoria ---

HOMOLOSINA = "+proj=igh +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +no_defs"
# g/kg por propiedad y profundidad (0-5, 5-15, 15-30): arena ~39 %, limo ~37 %, arcilla ~23 %.
VALORES = {"sand": [420, 400, 380], "silt": [380, 380, 370], "clay": [200, 220, 250]}


def mapa_falso(valor, nodata=-32768):
    """Raster de 250 m en homolosina que cubre el punto (-99.1, 19.4)."""
    import numpy as np
    from pyproj import Transformer
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin

    x, y = Transformer.from_crs("EPSG:4326", HOMOLOSINA, always_xy=True).transform(-99.1, 19.4)
    memoria = MemoryFile()
    with memoria.open(
        driver="GTiff",
        height=20,
        width=20,
        count=1,
        dtype="int16",
        nodata=nodata,
        crs=HOMOLOSINA,
        transform=from_origin(x - 2500, y + 2500, 250, 250),
    ) as escritura:
        escritura.write(np.full((20, 20), valor, dtype="int16"), 1)
    return memoria.open()


def abrir_falso(urls, valores=VALORES):
    def abrir(url):
        urls.append(url)
        nombre = url.rsplit("/", 1)[1]  # p. ej. sand_5-15cm_mean.vrt
        propiedad, profundidad, _ = nombre.split("_")
        indice = list(soilgrids.PROFUNDIDADES_CM).index(profundidad)
        return mapa_falso(valores[propiedad][indice])

    return abrir


def test_archivos_dan_la_misma_granulometria_que_la_api(tmp_path):
    urls = []
    resultado = soilgrids.consultar_archivos(-99.1, 19.4, tmp_path, abrir=abrir_falso(urls))
    esperado = soilgrids.leer_granulometria(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert resultado.granulometria.arena == pytest.approx(esperado.arena)
    assert resultado.granulometria.arcilla == pytest.approx(esperado.arcilla)
    assert len(urls) == 9
    assert soilgrids.url_archivo("sand", "0-5cm") in urls


def test_archivos_usan_la_cache(tmp_path):
    urls = []
    soilgrids.consultar_archivos(-99.1, 19.4, tmp_path, abrir=abrir_falso(urls))
    segunda = soilgrids.consultar_archivos(-99.1, 19.4, tmp_path, abrir=abrir_falso(urls))
    assert len(urls) == 9
    assert segunda.granulometria.arena + segunda.granulometria.limo == pytest.approx(
        100 - segunda.granulometria.arcilla
    )


def test_archivos_sin_prediccion(tmp_path):
    sin_dato = {p: [-32768] * 3 for p in VALORES}
    with pytest.raises(soilgrids.SinDatosDeSuelo):
        soilgrids.consultar_archivos(-99.1, 19.4, tmp_path, abrir=abrir_falso([], sin_dato))


def test_punto_fuera_del_mapa(tmp_path):
    with mapa_falso(300) as dataset:
        assert soilgrids.valor_en_punto(dataset, 10.0, 50.0) is None


def test_archivos_caidos(tmp_path):
    def abrir(url):
        raise OSError("HTTP 503")

    with pytest.raises(FuenteNoDisponible):
        soilgrids.consultar_archivos(-99.1, 19.4, tmp_path, abrir=abrir)
