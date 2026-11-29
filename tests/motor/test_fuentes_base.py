from datetime import UTC, datetime

import pytest
import requests

from motor.fuentes.base import ClienteFuente, FuenteNoDisponible

FECHA = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
LLAVE = "llave-super-secreta"


class RespuestaFalsa:
    def __init__(self, estado=200, contenido=b"{}", cabeceras=None):
        self.status_code = estado
        self.content = contenido
        self.headers = cabeceras or {}


class SesionFalsa:
    """Devuelve, en orden, las respuestas o excepciones que se le dan. Nunca usa la red."""

    def __init__(self, *resultados):
        self.resultados = list(resultados)
        self.llamadas = []

    def get(self, url, params, timeout):
        self.llamadas.append({"url": url, "params": params, "timeout": timeout})
        resultado = self.resultados.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


@pytest.fixture
def esperas():
    return []


def cliente(tmp_path, sesion, esperas, **opciones):
    return ClienteFuente(
        "Servicio de prueba",
        "https://api.ejemplo.org/v1/",
        tmp_path / "cache",
        sesion=sesion,
        dormir=esperas.append,
        reloj=lambda: 0.0,
        ahora=lambda: FECHA,
        **opciones,
    )


def test_descarga_y_registra_la_procedencia(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa(contenido=b'{"lluvia": [1, 2]}'))
    respuesta = cliente(tmp_path, sesion, esperas).obtener("datos", {"lat": 19, "lon": -99})

    assert respuesta.json() == {"lluvia": [1, 2]}
    assert respuesta.fuente == "Servicio de prueba"
    assert respuesta.url == "https://api.ejemplo.org/v1/datos?lat=19&lon=-99"
    assert respuesta.fecha_consulta == FECHA
    assert not respuesta.desde_cache
    assert sesion.llamadas[0]["timeout"] == 30


def test_la_segunda_consulta_sale_de_la_cache_sin_usar_la_red(tmp_path, esperas):
    primera = cliente(tmp_path, SesionFalsa(RespuestaFalsa(contenido=b"[1]")), esperas)
    primera.obtener("datos", {"lat": 19})

    sin_red = SesionFalsa()
    respuesta = cliente(tmp_path, sin_red, esperas).obtener("datos", {"lat": 19})

    assert respuesta.desde_cache
    assert respuesta.contenido == b"[1]"
    assert respuesta.fecha_consulta == FECHA
    assert sin_red.llamadas == []


def test_el_orden_de_los_parametros_no_cambia_la_cache(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa())
    fuente = cliente(tmp_path, sesion, esperas)
    fuente.obtener("datos", {"a": 1, "b": 2})
    assert fuente.obtener("datos", {"b": 2, "a": 1}).desde_cache


def test_refrescar_ignora_la_cache(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa(contenido=b"viejo"), RespuestaFalsa(contenido=b"nuevo"))
    fuente = cliente(tmp_path, sesion, esperas)
    fuente.obtener("datos")
    respuesta = fuente.obtener("datos", refrescar=True)
    assert respuesta.contenido == b"nuevo"
    assert not respuesta.desde_cache


def test_la_llave_se_envia_pero_nunca_se_guarda(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa())
    fuente = cliente(tmp_path, sesion, esperas, parametros_secretos=["API_Key"])
    respuesta = fuente.obtener("dem", {"API_Key": LLAVE, "south": 19})

    assert sesion.llamadas[0]["params"]["API_Key"] == LLAVE
    assert LLAVE not in respuesta.url
    for archivo in (tmp_path / "cache").iterdir():
        assert LLAVE.encode() not in archivo.read_bytes()


def test_reintenta_una_falla_temporal_con_espera_creciente(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa(503), RespuestaFalsa(502), RespuestaFalsa(contenido=b"ok"))
    respuesta = cliente(tmp_path, sesion, esperas).obtener("datos")
    assert respuesta.contenido == b"ok"
    assert esperas == [1.0, 2.0]


def test_respeta_la_espera_que_pide_el_servicio(tmp_path, esperas):
    limite = RespuestaFalsa(429, cabeceras={"Retry-After": "12"})
    cliente(tmp_path, SesionFalsa(limite, RespuestaFalsa()), esperas).obtener("datos")
    assert esperas == [12.0]


def test_un_error_definitivo_no_se_reintenta(tmp_path, esperas):
    sesion = SesionFalsa(RespuestaFalsa(401))
    fuente = cliente(tmp_path, sesion, esperas, parametros_secretos=["key"])
    with pytest.raises(FuenteNoDisponible, match="HTTP 401") as error:
        fuente.obtener("datos", {"key": LLAVE})
    assert len(sesion.llamadas) == 1
    assert LLAVE not in str(error.value)


def test_sin_conexion_se_rinde_tras_los_reintentos_sin_mostrar_la_llave(tmp_path, esperas):
    caida = requests.ConnectionError(f"https://api.ejemplo.org/v1/datos?key={LLAVE}")
    sesion = SesionFalsa(caida, caida, caida)
    fuente = cliente(tmp_path, sesion, esperas, reintentos=2, parametros_secretos=["key"])
    with pytest.raises(FuenteNoDisponible, match="3 intentos") as error:
        fuente.obtener("datos", {"key": LLAVE})
    assert LLAVE not in str(error.value)
    assert not (tmp_path / "cache").exists()


def test_el_intervalo_minimo_espacia_las_consultas(tmp_path, esperas):
    # Primera consulta en t=0; la segunda llega en t=5 y debe esperar hasta t=12.
    tiempos = iter([0.0, 5.0, 12.0])
    fuente = ClienteFuente(
        "Lenta",
        "https://api.ejemplo.org",
        tmp_path,
        intervalo_minimo=12.0,
        sesion=SesionFalsa(RespuestaFalsa(), RespuestaFalsa()),
        dormir=esperas.append,
        reloj=lambda: next(tiempos),
        ahora=lambda: FECHA,
    )
    fuente.obtener("a")
    fuente.obtener("b")
    assert esperas == [7.0]
