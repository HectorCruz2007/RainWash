"""Pruebas del conector de OpenTopography: nunca llaman a internet."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from motor.fuentes.base import FuenteNoDisponible
from motor.fuentes.opentopography import (
    FaltaLlave,
    crear_cliente,
    descargar_dem,
    recuadro_de_poligono,
)

GEOTIFF = (
    Path(__file__).parents[1] / "fixtures" / "opentopography" / "cop30_demo.tif"
).read_bytes()
PARCELA = [
    [
        [-99.097, 19.492],
        [-99.092, 19.492],
        [-99.092, 19.496],
        [-99.097, 19.496],
        [-99.097, 19.492],
    ]
]
RECUADRO = {"west": -99.1, "south": 19.489, "east": -99.089, "north": 19.5}
LLAVE = "llave-super-secreta"
AHORA = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


class RespuestaFalsa:
    def __init__(self, estado=200, contenido=b"", encabezados=None):
        self.status_code = estado
        self.content = contenido
        self.headers = encabezados or {}


class SesionFalsa:
    """Reemplaza a requests.Session: guarda las consultas y devuelve respuestas fijas."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.consultas = []

    def get(self, url, params=None, timeout=None):
        self.consultas.append((url, dict(params), timeout))
        return self.respuestas.pop(0)


def cliente_de(tmp_path, sesion):
    return crear_cliente(
        tmp_path, sesion=sesion, dormir=lambda s: None, ahora=lambda: AHORA
    )


# --- recuadro_de_poligono ---


def test_recuadro_agrega_el_margen_a_cada_lado():
    recuadro = recuadro_de_poligono(PARCELA, margen=0.01)
    assert recuadro == {
        "west": -99.107,
        "south": 19.482,
        "east": -99.082,
        "north": 19.506,
    }


def test_recuadro_usa_solo_el_anillo_exterior_y_redondea():
    con_hueco = [
        *PARCELA,
        [[-99.095, 19.493], [-99.094, 19.493], [-99.094, 19.494], [-99.095, 19.493]],
    ]
    assert recuadro_de_poligono(con_hueco, margen=0) == recuadro_de_poligono(
        PARCELA, margen=0
    )
    pegado = recuadro_de_poligono([[[0.12345678, 0.1], [0.2, 0.3]]], margen=0)
    assert pegado["west"] == 0.123457


def test_recuadro_no_sale_de_los_limites_del_planeta():
    recuadro = recuadro_de_poligono(
        [[[179.999, 89.999], [179.9995, 89.9995]]], margen=0.5
    )
    assert recuadro["east"] == 180.0 and recuadro["north"] == 90.0


@pytest.mark.parametrize(
    "coordenadas", [[], [[]], None, [[["a", 1]]], [[[float("nan"), 1]]]]
)
def test_recuadro_rechaza_coordenadas_invalidas(coordenadas):
    with pytest.raises(ValueError):
        recuadro_de_poligono(coordenadas)


# --- descargar_dem ---


def test_descarga_el_geotiff_con_la_consulta_correcta(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, GEOTIFF))
    respuesta = descargar_dem(
        RECUADRO, LLAVE, tmp_path, cliente=cliente_de(tmp_path, sesion)
    )

    assert respuesta.contenido == GEOTIFF
    assert respuesta.fuente == "OpenTopography · Copernicus GLO-30"
    assert respuesta.fecha_consulta == AHORA
    assert respuesta.desde_cache is False

    ((url, params, timeout),) = sesion.consultas
    assert url == "https://portal.opentopography.org/API/globaldem"
    assert params == {
        "demtype": "COP30",
        "south": "19.489000",
        "north": "19.500000",
        "west": "-99.100000",
        "east": "-99.089000",
        "outputFormat": "GTiff",
        "API_Key": LLAVE,
    }
    assert timeout == 120


def test_la_llave_no_queda_en_la_url_ni_en_la_cache(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, GEOTIFF))
    respuesta = descargar_dem(
        RECUADRO, LLAVE, tmp_path, cliente=cliente_de(tmp_path, sesion)
    )
    assert LLAVE not in respuesta.url
    for archivo in tmp_path.iterdir():
        if archivo.suffix == ".json":  # la procedencia guardada
            assert LLAVE not in archivo.read_text(encoding="utf-8")


def test_la_segunda_descarga_sale_de_la_cache_sin_consultar(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, GEOTIFF))
    cliente = cliente_de(tmp_path, sesion)
    descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente)
    otra = descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente)

    assert otra.desde_cache is True
    assert otra.contenido == GEOTIFF
    assert otra.fecha_consulta == AHORA  # conserva la fecha de la descarga original
    assert len(sesion.consultas) == 1


def test_refrescar_vuelve_a_descargar(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, GEOTIFF), RespuestaFalsa(200, GEOTIFF))
    cliente = cliente_de(tmp_path, sesion)
    descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente)
    descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente, refrescar=True)
    assert len(sesion.consultas) == 2


def test_distinta_llave_misma_consulta_comparten_cache(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, GEOTIFF))
    cliente = cliente_de(tmp_path, sesion)
    descargar_dem(RECUADRO, "llave-uno", tmp_path, cliente=cliente)
    descargar_dem(RECUADRO, "llave-dos", tmp_path, cliente=cliente)
    assert len(sesion.consultas) == 1


@pytest.mark.parametrize(
    "contenido", [b"", b"<html>Error</html>", b'{"error": "sin datos"}']
)
def test_si_no_llega_un_geotiff_falla_y_no_se_guarda_en_la_cache(tmp_path, contenido):
    sesion = SesionFalsa(RespuestaFalsa(200, contenido), RespuestaFalsa(200, GEOTIFF))
    cliente = cliente_de(tmp_path, sesion)
    with pytest.raises(FuenteNoDisponible, match="no devolvió un GeoTIFF") as error:
        descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente)
    assert LLAVE not in str(error.value)
    assert list(tmp_path.iterdir()) == []

    # Como la caché quedó limpia, el siguiente intento vuelve a consultar y funciona
    assert (
        descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente).contenido == GEOTIFF
    )


def test_llave_invalida_da_un_error_sin_exponer_la_llave(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(401, b"Unauthorized"))
    with pytest.raises(FuenteNoDisponible, match="HTTP 401") as error:
        descargar_dem(RECUADRO, LLAVE, tmp_path, cliente=cliente_de(tmp_path, sesion))
    assert LLAVE not in str(error.value)
    assert len(sesion.consultas) == 1  # un 401 no se reintenta


def test_reintenta_ante_una_falla_pasajera(tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(503), RespuestaFalsa(200, GEOTIFF))
    respuesta = descargar_dem(
        RECUADRO, LLAVE, tmp_path, cliente=cliente_de(tmp_path, sesion)
    )
    assert respuesta.contenido == GEOTIFF
    assert len(sesion.consultas) == 2


@pytest.mark.parametrize("llave", ["", "   ", None])
def test_sin_llave_no_consulta(tmp_path, llave):
    sesion = SesionFalsa()
    with pytest.raises(FaltaLlave):
        descargar_dem(RECUADRO, llave, tmp_path, cliente=cliente_de(tmp_path, sesion))
    assert sesion.consultas == []


@pytest.mark.parametrize(
    "recuadro",
    [
        {"west": -99.1, "south": 19.5, "east": -99.2, "north": 19.6},  # invertido
        {"west": -99.1, "south": 19.5, "east": -99.0},  # falta un lado
        {"west": -99.1, "south": 19.5, "east": -99.0, "north": float("nan")},
        {"west": -199.0, "south": 19.5, "east": -99.0, "north": 19.6},  # fuera de rango
        {
            "west": -100.5,
            "south": 19.0,
            "east": -99.0,
            "north": 19.2,
        },  # más de 1° de ancho
    ],
)
def test_rechaza_recuadros_invalidos_sin_consultar(tmp_path, recuadro):
    sesion = SesionFalsa()
    with pytest.raises(ValueError):
        descargar_dem(recuadro, LLAVE, tmp_path, cliente=cliente_de(tmp_path, sesion))
    assert sesion.consultas == []


def test_rechaza_un_demtype_desconocido(tmp_path):
    with pytest.raises(ValueError, match="demtype"):
        descargar_dem(RECUADRO, LLAVE, tmp_path, demtype="OTRO")
