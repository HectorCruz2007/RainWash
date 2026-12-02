"""Cliente HTTP común para las fuentes de datos externas.

Cada conector (OpenTopography, Open-Meteo, SoilGrids, WorldCover) descarga a través de
ClienteFuente, que se encarga de lo que todos necesitan:

- tiempo límite y reintentos con espera creciente ante fallas temporales;
- un intervalo mínimo entre consultas, para respetar el límite de cada servicio;
- caché en disco, para no repetir descargas y para que la demo funcione sin internet;
- la procedencia de cada respuesta: fuente, URL y fecha de consulta.

Los parámetros secretos (llaves de API) se envían al servicio, pero nunca aparecen en
la URL guardada, en la caché ni en los mensajes de error.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import requests

# Respuestas que indican una falla pasajera: vale la pena volver a intentar.
ESTADOS_TEMPORALES = {429, 500, 502, 503, 504}


class FuenteNoDisponible(Exception):
    """La fuente externa no respondió con datos después de los reintentos."""


@dataclass(frozen=True)
class Respuesta:
    contenido: bytes
    fuente: str
    url: str
    fecha_consulta: datetime
    desde_cache: bool

    def json(self):
        return json.loads(self.contenido)


class ClienteFuente:
    """Descarga de una fuente externa con reintentos, límite de frecuencia y caché.

    `sesion`, `dormir`, `reloj` y `ahora` se pueden reemplazar en las pruebas para no
    usar la red ni esperar de verdad.
    """

    def __init__(
        self,
        fuente,
        url_base,
        carpeta_cache,
        *,
        timeout=30,
        reintentos=3,
        espera_inicial=1.0,
        intervalo_minimo=0.0,
        parametros_secretos=(),
        sesion=None,
        dormir=time.sleep,
        reloj=time.monotonic,
        ahora=None,
    ):
        self.fuente = fuente
        self.url_base = url_base.rstrip("/")
        self.carpeta_cache = Path(carpeta_cache)
        self.timeout = timeout
        self.reintentos = reintentos
        self.espera_inicial = espera_inicial
        self.intervalo_minimo = intervalo_minimo
        self.parametros_secretos = set(parametros_secretos)
        self.sesion = sesion or requests.Session()
        self.dormir = dormir
        self.reloj = reloj
        self.ahora = ahora or (lambda: datetime.now(UTC))
        self._ultima_consulta = None

    def obtener(self, ruta="", params=None, *, refrescar=False):
        """Devuelve la respuesta de `url_base/ruta`, desde la caché si ya se descargó.

        Con `refrescar=True` se ignora la caché y se descarga de nuevo.
        """
        url = f"{self.url_base}/{ruta.lstrip('/')}" if ruta else self.url_base
        params = dict(params or {})
        url_publica = self._url_publica(url, params)
        cuerpo, meta = self._rutas_cache(url_publica)

        if not refrescar and cuerpo.exists() and meta.exists():
            datos = json.loads(meta.read_text(encoding="utf-8"))
            return Respuesta(
                contenido=cuerpo.read_bytes(),
                fuente=self.fuente,
                url=url_publica,
                fecha_consulta=datetime.fromisoformat(datos["fecha_consulta"]),
                desde_cache=True,
            )

        contenido = self._descargar(url, params, url_publica)
        fecha = self.ahora()
        self._guardar(cuerpo, contenido)
        self._guardar(
            meta,
            json.dumps(
                {"fuente": self.fuente, "url": url_publica, "fecha_consulta": fecha.isoformat()},
                ensure_ascii=False,
            ).encode("utf-8"),
        )
        return Respuesta(contenido, self.fuente, url_publica, fecha, desde_cache=False)

    def _url_publica(self, url, params):
        """La URL con sus parámetros en orden fijo y sin los secretos (las listas se repiten)."""
        publicos = sorted((k, v) for k, v in params.items() if k not in self.parametros_secretos)
        return f"{url}?{urlencode(publicos, doseq=True)}" if publicos else url

    def _rutas_cache(self, url_publica):
        clave = hashlib.sha256(url_publica.encode("utf-8")).hexdigest()
        return self.carpeta_cache / f"{clave}.bin", self.carpeta_cache / f"{clave}.json"

    @staticmethod
    def _guardar(ruta, contenido):
        """Escribe primero un archivo temporal, para no dejar una caché a medias si algo falla."""
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_name(ruta.name + ".tmp")
        temporal.write_bytes(contenido)
        temporal.replace(ruta)

    def _esperar_turno(self):
        if self.intervalo_minimo and self._ultima_consulta is not None:
            transcurrido = self.reloj() - self._ultima_consulta
            if transcurrido < self.intervalo_minimo:
                self.dormir(self.intervalo_minimo - transcurrido)
        self._ultima_consulta = self.reloj()

    def _descargar(self, url, params, url_publica):
        ultimo_problema = "sin respuesta"
        espera = 0.0
        for intento in range(self.reintentos + 1):
            if intento:
                self.dormir(espera)
            self._esperar_turno()
            espera = self.espera_inicial * 2**intento
            try:
                respuesta = self.sesion.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as error:
                # El texto de la excepción incluye la URL con la llave: solo se usa su tipo.
                ultimo_problema = type(error).__name__
                continue
            if 200 <= respuesta.status_code < 300:
                return respuesta.content
            if respuesta.status_code not in ESTADOS_TEMPORALES:
                raise FuenteNoDisponible(
                    f"{self.fuente} rechazó la consulta (HTTP {respuesta.status_code}): "
                    f"{url_publica}"
                )
            ultimo_problema = f"HTTP {respuesta.status_code}"
            espera = max(espera, _segundos_retry_after(respuesta))
        intentos = self.reintentos + 1
        raise FuenteNoDisponible(
            f"{self.fuente} no respondió tras {intentos} intento{'s' if intentos > 1 else ''} "
            f"({ultimo_problema}): {url_publica}"
        )


def _segundos_retry_after(respuesta):
    """Segundos que pide esperar el servicio en la cabecera Retry-After, o 0 si no la envía."""
    valor = respuesta.headers.get("Retry-After", "")
    return float(valor) if valor.replace(".", "", 1).isdigit() else 0.0
