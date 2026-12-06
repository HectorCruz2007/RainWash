"""Reporte de zonas susceptibles a inundación y erosión (RF-10.6, RF-08.10)."""

from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.reportes import excel, pdf, susceptibilidad

from ..terreno.test_exportar import dueno, hash_rapido, modelo  # noqa: F401

pytestmark = pytest.mark.django_db


def test_reporte(dueno, modelo):  # noqa: F811
    reporte = susceptibilidad.reporte_susceptibilidad(modelo, dueno, generado_por="dueno")
    temas = {fila[0] for fila in reporte.filas}
    assert {"Riesgo potencial", "Inundación", "Erosión", "Zonas bajas"} <= temas
    for tema in ("Riesgo potencial", "Inundación", "Erosión"):
        porcentajes = [f[4] for f in reporte.filas if f[0] == tema]
        assert sum(porcentajes) == pytest.approx(100, abs=0.1)
    assert any(f[0] == "Salida de agua" for f in reporte.filas)
    assert any("Salidas de agua" in nota for nota in reporte.notas)  # recomendación
    assert len(reporte.graficas[0].series) == 3 and len(reporte.imagenes) == 3
    assert pdf.exportar(reporte).startswith(b"%PDF")
    hojas = load_workbook(BytesIO(excel.exportar(reporte))).sheetnames
    assert hojas == ["Reporte", "Datos", "Gráficas", "Mapas"]


def test_vista(client, dueno, modelo):  # noqa: F811
    client.force_login(dueno)
    url = reverse("reportes:susceptibilidad")
    assert client.get(url, {"modelo": modelo.pk}).context["reporte"] is not None
    respuesta = client.get(url, {"modelo": modelo.pk, "formato": "pdf"})
    assert respuesta["Content-Type"] == "application/pdf"
    indice = client.get(reverse("reportes:indice")).content.decode()
    assert reverse("reportes:susceptibilidad") in indice
