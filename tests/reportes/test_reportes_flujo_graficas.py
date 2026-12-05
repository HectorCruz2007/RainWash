"""Reporte de flujo (RF-10.4) y gráficas y mapas dentro de los reportes (RF-10.7, 10.8)."""

from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.reportes import excel, flujo, pdf
from apps.reportes.documento import Grafica, Imagen, Reporte
from apps.terreno import exportar

from ..terreno.test_exportar import dueno, hash_rapido, modelo  # noqa: F401

pytestmark = pytest.mark.django_db


def test_reporte_de_flujo(modelo):  # noqa: F811
    reporte = flujo.reporte_flujo(modelo, modelo.analisis.first(), generado_por="dueno")
    assert reporte.filas and reporte.filas[0][1] == "Salida de la parcela"
    latitud, longitud = (float(v) for v in reporte.filas[0][2].split(", "))
    assert 19.39 < latitud < 19.41 and -99.11 < longitud < -99.09
    porcentajes = reporte.graficas[0].series[0][1]
    assert len(porcentajes) == 8 and sum(porcentajes) == pytest.approx(100, abs=0.1)
    assert [i.titulo for i in reporte.imagenes] == [
        "Mapa de acumulación de flujo con rutas", "Mapa de dirección del flujo (D8)"
    ]


def test_exportadores_incluyen_graficas_e_imagenes(modelo):  # noqa: F811
    reporte = Reporte(
        titulo="Prueba",
        nombre_archivo="prueba",
        encabezados=["A"],
        filas=[[1]],
        graficas=[Grafica("Barras", ["x", "y"], [("Serie 1", [1, 2]), ("Serie 2", [3, 4])], "u")],
        imagenes=[Imagen("Mapa", exportar.imagen_para_reporte(modelo, None, "elevacion"))],
    )
    libro = load_workbook(BytesIO(excel.exportar(reporte)))
    assert libro.sheetnames == ["Reporte", "Datos", "Gráficas", "Mapas"]
    assert len(libro["Gráficas"]._charts) == 1 and len(libro["Mapas"]._images) == 1
    assert libro["Gráficas"]["B2"].value == "Serie 1"
    contenido = pdf.exportar(reporte)
    assert contenido.startswith(b"%PDF") and b"/Subtype /Image" in contenido


def test_vista_flujo_solo_ofrece_dem_analizados(client, dueno, modelo):  # noqa: F811
    client.force_login(dueno)
    url = reverse("reportes:flujo")
    formulario = client.get(url).context["form"]
    assert list(formulario.fields["modelo"].queryset) == [modelo]
    pagina = client.get(url, {"modelo": modelo.pk})
    assert len(pagina.context["imagenes"]) == 2 and len(pagina.context["graficas"]) == 1
    respuesta = client.get(url, {"modelo": modelo.pk, "formato": "xlsx"})
    assert respuesta["Content-Disposition"].startswith("attachment")
