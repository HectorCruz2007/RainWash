from datetime import UTC, datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.comun.models import Origen
from apps.lluvia.importacion import importar_eventos
from apps.lluvia.models import Estacion, EventoLluvia
from apps.lluvia.openmeteo import guardar_eventos_open_meteo
from apps.parcelas.models import Parcela
from motor.fuentes.base import Respuesta

pytestmark = pytest.mark.django_db


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user("ana", password="clave-de-prueba-123")


@pytest.fixture
def parcela(usuario):
    return Parcela.objects.create(nombre="Parcela Norte", propietario=usuario)


@pytest.fixture
def estacion(parcela):
    return Estacion.objects.create(
        nombre="Estación 1",
        parcela=parcela,
        latitud=19.4,
        longitud=-99.1,
    )


def crear_evento(estacion, inicio, fin, mm=10, intensidad=10, duracion=1):
    return EventoLluvia.objects.create(
        estacion=estacion,
        inicio=inicio,
        fin=fin,
        precipitacion_mm=mm,
        intensidad_mm_h=intensidad,
        duracion_horas=duracion,
    )


def test_crear_evento_desde_vista(client, usuario, estacion):
    client.force_login(usuario)
    respuesta = client.post(
        reverse("lluvia:nuevo_evento"),
        {
            "estacion": estacion.pk,
            "inicio": "2026-06-01T10:00",
            "fin": "2026-06-01T11:00",
            "precipitacion_mm": "12",
            "intensidad_mm_h": "12",
            "duracion_horas": "1",
            "origen": Origen.MANUAL,
            "es_estimado": "",
        },
    )
    assert respuesta.status_code == 302
    evento = EventoLluvia.objects.get(estacion=estacion)
    assert evento.precipitacion_mm == 12


def test_filtro_por_mes_en_detalle(client, usuario, estacion):
    crear_evento(
        estacion,
        datetime(2026, 5, 1, 10, tzinfo=UTC),
        datetime(2026, 5, 1, 11, tzinfo=UTC),
    )
    crear_evento(
        estacion,
        datetime(2026, 6, 1, 10, tzinfo=UTC),
        datetime(2026, 6, 1, 11, tzinfo=UTC),
    )
    client.force_login(usuario)
    respuesta = client.get(reverse("lluvia:detalle_estacion", args=[estacion.pk]), {"mes": "6"})
    eventos = list(respuesta.context["eventos"])
    assert len(eventos) == 1
    assert eventos[0].inicio.month == 6


def test_importar_csv_crea_eventos(estacion):
    contenido = (
        "inicio,fin,precipitacion_mm,intensidad_mm_h,duracion_horas\n"
        "2026-06-01T10:00:00+00:00,2026-06-01T11:00:00+00:00,5,5,1\n"
    )
    archivo = SimpleUploadedFile("lluvia.csv", contenido.encode("utf-8"), content_type="text/csv")
    creados = importar_eventos(estacion, archivo)
    assert len(creados) == 1
    assert EventoLluvia.objects.filter(estacion=estacion, origen=Origen.ARCHIVO).count() == 1


def test_importar_open_meteo_agrupa_horas_consecutivas(estacion):
    datos = {
        "hourly": {
            "time": [
                "2026-06-01T00:00",
                "2026-06-01T01:00",
                "2026-06-01T02:00",
                "2026-06-01T05:00",
                "2026-06-01T06:00",
            ],
            "precipitation": [1.0, 2.0, 0.0, 3.5, 0.0],
        }
    }
    respuesta = Respuesta(
        contenido=b"{}",
        fuente="Open-Meteo",
        url="https://archive-api.open-meteo.com/v1/archive",
        fecha_consulta=datetime(2026, 6, 2, tzinfo=UTC),
        desde_cache=True,
    )
    creados = guardar_eventos_open_meteo(estacion, datos, respuesta)
    assert len(creados) == 2
    primero, segundo = EventoLluvia.objects.order_by("inicio")
    assert primero.precipitacion_mm == pytest.approx(3.0)
    assert primero.duracion_horas == pytest.approx(2.0)
    assert segundo.precipitacion_mm == pytest.approx(3.5)
    assert primero.origen == Origen.EXTERNA
