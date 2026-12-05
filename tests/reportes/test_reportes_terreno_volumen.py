"""Reportes de topografía, pendientes y volumen (RF-10.1, 10.2, 10.5)."""

from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.escenarios import servicios
from apps.reportes import excel, pdf, terreno, volumen
from apps.simulacion.servicios import ejecutar_simulacion

from ..escenarios.datos import crear_parcela

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user("dueno", password="x", rol="productor")


@pytest.fixture
def datos(dueno):
    return crear_parcela(dueno)


def test_reporte_topografia(datos):
    modelo = datos[1]
    reporte = terreno.reporte_topografia(modelo, generado_por="dueno")
    valores = {(f[0], f[1]): f[2] for f in reporte.filas}
    assert valores[("Elevación", "Mínima")] == pytest.approx(modelo.elevacion_min, abs=0.01)
    assert valores[("Depresiones", "Área donde se acumula agua")] == pytest.approx(900)
    assert valores[("Puntos críticos", "Mínimos locales")] >= 1
    assert sum(1 for f in reporte.filas if f[0] == "Extremos") == 6


def test_reporte_pendientes_suma_cien_por_grupo(datos):
    reporte = terreno.reporte_pendientes(datos[1])
    for grupo in ("Pendiente", "Elevación"):
        assert sum(f[4] for f in reporte.filas if f[0] == grupo) == pytest.approx(100)
    assert dict(reporte.resumen)["Pendiente media"].endswith("%)")


def test_reporte_volumen_de_escenario(datos):
    parcela, modelo, suelo, _ = datos
    escenario = servicios.crear_con_simulaciones(
        parcela=parcela, nombre="Temporal", modelo_elevacion=modelo, suelo=suelo,
        lluvias_mm=[30, 90], duracion_horas=1,
    )
    reporte = volumen.reporte_de_escenario(escenario)
    assert len(reporte.filas) == 2 and len(reporte.encabezados) == len(reporte.filas[0])
    assert dict(reporte.resumen)["Simulaciones"] == 2
    assert pdf.exportar(reporte).startswith(b"%PDF")
    assert load_workbook(BytesIO(excel.exportar(reporte)))["Datos"].max_row == 3


def test_reporte_volumen_de_parcela(datos):
    parcela, modelo, suelo, _ = datos
    ejecutar_simulacion(
        parcela=parcela, modelo_elevacion=modelo, suelo=suelo,
        intensidad_mm_h=20, duracion_horas=2,
    )
    reporte = volumen.reporte_de_parcela(parcela, parcela.simulaciones.all())
    assert len(reporte.filas) == 1 and reporte.filas[0][2] == 40


@pytest.mark.parametrize("nombre", ["topografia", "pendientes"])
def test_vistas_de_terreno_descargan(client, dueno, datos, nombre):
    client.force_login(dueno)
    url = reverse(f"reportes:{nombre}")
    assert client.get(url, {"modelo": datos[1].pk}).context["reporte"] is not None
    respuesta = client.get(url, {"modelo": datos[1].pk, "formato": "xlsx"})
    assert respuesta["Content-Disposition"].startswith("attachment")


def test_vista_volumen_pide_escenario_o_parcela(client, dueno, datos):
    client.force_login(dueno)
    url = reverse("reportes:volumen")
    respuesta = client.get(url, {"desde": "2026-01-01", "escenario": "", "parcela": ""})
    assert respuesta.context["reporte"] is None
    respuesta = client.get(url, {"parcela": datos[0].pk, "formato": "pdf"})
    assert respuesta["Content-Type"] == "application/pdf"


def test_otro_productor_no_puede_pedir_el_reporte(client, django_user_model, datos):
    otro = django_user_model.objects.create_user("otro", password="x", rol="productor")
    client.force_login(otro)
    respuesta = client.get(reverse("reportes:topografia"), {"modelo": datos[1].pk})
    assert respuesta.context["reporte"] is None
    assert "modelo" in respuesta.context["form"].errors


def test_indice(client, dueno):
    client.force_login(dueno)
    contenido = client.get(reverse("reportes:indice")).content.decode()
    for nombre in ("topografia", "pendientes", "precipitacion", "volumen"):
        assert reverse(f"reportes:{nombre}") in contenido


def test_pdf_cambia_simbolos_que_la_fuente_no_tiene():
    assert pdf._texto("V = ∬ Q dA, β = arctan|∇z|, 5 − 3") == (
        "V = integral doble de  Q dA, beta = arctan|grad z|, 5 - 3"
    )
    assert pdf._texto("área 12 m² · <b>") == "área 12 m² · &lt;b&gt;"
