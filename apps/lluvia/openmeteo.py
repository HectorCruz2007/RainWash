import json
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils.dateparse import parse_datetime

from apps.comun.models import Origen
from motor.fuentes.base import ClienteFuente
from motor.lluvia import agrupar_horas_consecutivas

from .models import EventoLluvia


def cliente_open_meteo(*, sesion=None, dormir=None, reloj=None, ahora=None):
    carpeta = settings.DATOS_CACHE_DIR / "open_meteo"
    return ClienteFuente(
        "Open-Meteo",
        "https://archive-api.open-meteo.com/v1/archive",
        carpeta,
        parametros_secretos=(),
        sesion=sesion,
        dormir=dormir,
        reloj=reloj,
        ahora=ahora,
    )


def importar_open_meteo(estacion, inicio, fin, *, cliente=None):
    """Descarga lluvia horaria y crea eventos por horas consecutivas con lluvia."""
    cliente = cliente or cliente_open_meteo()
    params = {
        "latitude": estacion.latitud,
        "longitude": estacion.longitud,
        "start_date": inicio.strftime("%Y-%m-%d"),
        "end_date": fin.strftime("%Y-%m-%d"),
        "hourly": "precipitation",
        "timezone": "UTC",
    }
    respuesta = cliente.obtener(params=params)
    return guardar_eventos_open_meteo(estacion, respuesta.json(), respuesta)


def guardar_eventos_open_meteo(estacion, datos, respuesta):
    horas = datos.get("hourly", {}).get("time", [])
    precipitaciones = datos.get("hourly", {}).get("precipitation", [])
    por_hora = {}
    for hora, precipitacion in zip(horas, precipitaciones, strict=False):
        fecha = parse_datetime(hora)
        if fecha is None:
            continue
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=UTC)
        por_hora[fecha] = float(precipitacion or 0)

    horas_lluvia = [
        fecha.timestamp() / 3600 for fecha, valor in por_hora.items() if valor > 0
    ]
    grupos = agrupar_horas_consecutivas(horas_lluvia, separacion_max_horas=1)

    # Para no duplicar eventos si se importa dos veces el mismo periodo.
    existentes = set(
        EventoLluvia.objects.filter(estacion=estacion, fuente=respuesta.fuente).values_list(
            "inicio", "fin"
        )
    )
    eventos = []
    for grupo in grupos:
        fechas = [datetime.fromtimestamp(h * 3600, tz=UTC) for h in grupo]
        # En Open-Meteo, el valor de cada hora es la lluvia de la hora anterior:
        # el dato de las 15:00 cubre de 14:00 a 15:00. Por eso el evento empieza
        # una hora antes de su primera marca de tiempo.
        inicio_evento = min(fechas) - timedelta(hours=1)
        fin_evento = max(fechas)
        if (inicio_evento, fin_evento) in existentes:
            continue
        precipitacion = sum(por_hora.get(fecha, 0.0) for fecha in fechas)
        duracion = float(len(fechas))
        eventos.append(
            EventoLluvia(
                estacion=estacion,
                inicio=inicio_evento,
                fin=fin_evento,
                precipitacion_mm=precipitacion,
                intensidad_mm_h=(precipitacion / duracion) if duracion else 0.0,
                duracion_horas=duracion,
                origen=Origen.EXTERNA,
                fuente=respuesta.fuente,
                fecha_consulta=respuesta.fecha_consulta,
                # El archivo histórico de Open-Meteo es un reanálisis (ERA5): sale de
                # un modelo que combina observaciones, no de un pluviómetro.
                es_estimado=True,
            )
        )

    with transaction.atomic():
        creados = EventoLluvia.objects.bulk_create(eventos)
    return creados


def guardar_fixture_open_meteo(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
