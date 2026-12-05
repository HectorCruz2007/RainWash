from datetime import UTC, date, datetime
from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.comun.models import Origen
from apps.lluvia.models import Estacion, EventoLluvia
from apps.reportes import excel, pdf
from apps.reportes.documento import Reporte
from apps.reportes.precipitacion import reporte_precipitacion

pytestmark = pytest.mark.django_db


@pytest.fixture
def productor(django_user_model):
    return django_user_model.objects.create_user(
        "ana", password="clave-de-prueba-123", rol="productor"
    )


@pytest.fixture
def estacion(productor):
    estacion = Estacion.objects.create(
        nombre="Estación Ñuñoa", propietario=productor, latitud=19.4, longitud=-99.1
    )
    for dia, mm, estimado in [(1, 10, False), (5, 30, True), (20, 4, False)]:
        EventoLluvia.objects.create(
            estacion=estacion,
            inicio=datetime(2026, 11, dia, 12, tzinfo=UTC),
            fin=datetime(2026, 11, dia, 14, tzinfo=UTC),
            precipitacion_mm=mm,
            intensidad_mm_h=mm / 2,
            duracion_horas=2,
            origen=Origen.EXTERNA if estimado else Origen.MANUAL,
            fuente="Open-Meteo" if estimado else "",
            es_estimado=estimado,
        )
    return estacion


def test_filtra_por_periodo_y_resume(estacion):
    reporte = reporte_precipitacion(estacion, date(2026, 11, 2), date(2026, 11, 30))
    assert len(reporte.filas) == 2
    resumen = dict(reporte.resumen)
    assert resumen["Precipitación total (mm)"] == 34
    assert resumen["Eventos estimados"] == 1
    assert reporte.notas  # advierte que hay datos estimados


def test_sin_eventos_no_tiene_resumen(estacion):
    reporte = reporte_precipitacion(estacion, date(2025, 1, 1), date(2025, 1, 31))
    assert reporte.filas == [] and reporte.resumen == []


def test_exportadores_con_texto_en_espanol(estacion):
    reporte = reporte_precipitacion(estacion)
    assert pdf.exportar(reporte).startswith(b"%PDF")
    libro = load_workbook(BytesIO(excel.exportar(reporte)))
    assert libro.sheetnames == ["Reporte", "Datos", "Gráficas"]  # RF-10.7
    assert libro["Reporte"]["A1"].value == "Reporte de precipitación · Estación Ñuñoa"
    assert libro["Datos"].max_row == 4  # encabezado + 3 eventos


def test_exportadores_aceptan_reporte_vacio():
    vacio = Reporte(titulo="Vacío", nombre_archivo="vacio", encabezados=["A"])
    assert pdf.exportar(vacio).startswith(b"%PDF")
    assert load_workbook(BytesIO(excel.exportar(vacio)))["Datos"]["A1"].value == "A"


@pytest.mark.parametrize(
    ("formato", "tipo"),
    [("pdf", "application/pdf"), ("xlsx", "application/vnd.openxmlformats")],
)
def test_vista_descarga(client, productor, estacion, formato, tipo):
    client.force_login(productor)
    respuesta = client.get(
        reverse("reportes:precipitacion"), {"estacion": estacion.pk, "formato": formato}
    )
    assert respuesta["Content-Type"].startswith(tipo)
    assert f'filename="precipitacion-estacion-nunoa.{formato}"' in respuesta["Content-Disposition"]


def test_vista_previa_y_fechas_invertidas(client, productor, estacion):
    client.force_login(productor)
    url = reverse("reportes:precipitacion")
    assert client.get(url, {"estacion": estacion.pk}).context["reporte"] is not None
    filtros = {"estacion": estacion.pk, "desde": "2026-12-01", "hasta": "2026-11-01"}
    respuesta = client.get(url, filtros)
    assert respuesta.context["reporte"] is None
    assert "hasta" in respuesta.context["form"].errors


def test_no_se_ve_la_estacion_de_otro_productor(client, django_user_model, estacion):
    otro = django_user_model.objects.create_user(
        "otro", password="clave-de-prueba-123", rol="productor"
    )
    client.force_login(otro)
    respuesta = client.get(reverse("reportes:precipitacion"), {"estacion": estacion.pk})
    assert respuesta.context["reporte"] is None
    assert "estacion" in respuesta.context["form"].errors


def test_consulta_ve_todas_las_estaciones(client, django_user_model, estacion):
    consulta = django_user_model.objects.create_user(
        "lectora", password="clave-de-prueba-123", rol="consulta"
    )
    client.force_login(consulta)
    respuesta = client.get(reverse("reportes:precipitacion"), {"estacion": estacion.pk})
    assert respuesta.context["reporte"] is not None


def test_requiere_sesion(client):
    assert client.get(reverse("reportes:precipitacion")).status_code == 302
