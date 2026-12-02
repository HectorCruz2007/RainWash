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
    return django_user_model.objects.create_user(
        "ana", password="clave-de-prueba-123", rol="productor"
    )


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


def respuesta_open_meteo():
    return Respuesta(
        contenido=b"{}",
        fuente="Open-Meteo",
        url="https://archive-api.open-meteo.com/v1/archive",
        fecha_consulta=datetime(2026, 6, 2, tzinfo=UTC),
        desde_cache=True,
    )


DOS_HORAS_DE_LLUVIA = {
    "hourly": {
        "time": ["2026-06-01T14:00", "2026-06-01T15:00", "2026-06-01T16:00"],
        "precipitation": [0.0, 2.0, 4.0],
    }
}


def test_open_meteo_es_estimado_porque_es_reanalisis(estacion):
    evento = guardar_eventos_open_meteo(estacion, DOS_HORAS_DE_LLUVIA, respuesta_open_meteo())[0]
    assert evento.es_estimado is True


def test_open_meteo_el_evento_empieza_una_hora_antes_del_primer_dato(estacion):
    # El dato de las 15:00 es la lluvia de 14:00 a 15:00.
    evento = guardar_eventos_open_meteo(estacion, DOS_HORAS_DE_LLUVIA, respuesta_open_meteo())[0]
    assert evento.inicio == datetime(2026, 6, 1, 14, tzinfo=UTC)
    assert evento.fin == datetime(2026, 6, 1, 16, tzinfo=UTC)
    assert (evento.fin - evento.inicio).total_seconds() / 3600 == evento.duracion_horas == 2


def test_open_meteo_no_duplica_si_se_importa_dos_veces(estacion):
    guardar_eventos_open_meteo(estacion, DOS_HORAS_DE_LLUVIA, respuesta_open_meteo())
    repetidos = guardar_eventos_open_meteo(estacion, DOS_HORAS_DE_LLUVIA, respuesta_open_meteo())
    assert repetidos == []
    assert EventoLluvia.objects.filter(estacion=estacion).count() == 1


# --- Visibilidad ---


def test_cada_usuario_ve_solo_sus_estaciones(client, django_user_model, estacion):
    intruso = django_user_model.objects.create_user("intruso", rol="productor")
    client.force_login(intruso)
    assert list(client.get(reverse("lluvia:estaciones")).context["estaciones"]) == []
    detalle = reverse("lluvia:detalle_estacion", args=[estacion.pk])
    assert client.get(detalle).status_code == 404
    importar = reverse("lluvia:importar_openmeteo", args=[estacion.pk])
    assert client.get(importar).status_code == 404


def test_no_se_registran_eventos_en_estaciones_ajenas(client, django_user_model, estacion):
    client.force_login(django_user_model.objects.create_user("intruso", rol="productor"))
    respuesta = client.post(reverse("lluvia:nuevo_evento"), {
        "estacion": estacion.pk, "inicio": "2026-06-01T10:00", "fin": "2026-06-01T11:00",
        "precipitacion_mm": "12", "intensidad_mm_h": "12", "duracion_horas": "1",
        "origen": Origen.MANUAL,
    })
    assert "estacion" in respuesta.context["form"].errors
    assert not EventoLluvia.objects.exists()


def test_la_estacion_nueva_queda_de_quien_la_crea(client, usuario):
    client.force_login(usuario)
    client.post(reverse("lluvia:nueva_estacion"), {
        "nombre": "Regional", "latitud": "19.4", "longitud": "-99.1", "origen": Origen.MANUAL,
    })
    estacion = Estacion.objects.get(nombre="Regional")
    assert estacion.propietario == usuario
    assert list(Estacion.objects.visibles_para(usuario)) == [estacion]


def test_el_administrador_ve_todas_las_estaciones(django_user_model, estacion):
    jefa = django_user_model.objects.create_superuser("jefa", password="clave-de-prueba-123")
    assert list(Estacion.objects.visibles_para(jefa)) == [estacion]
