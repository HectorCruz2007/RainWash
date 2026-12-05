"""Exportar mapas como PNG o PDF (RF-07.10)."""

from io import BytesIO

import numpy as np
import pytest
from django.urls import reverse
from PIL import Image

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.terreno import analisis, exportar
from apps.terreno.models import ModeloElevacion
from motor.geodesia import crs_local
from motor.grid import Grid

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user("dueno", password="x", rol="productor")


@pytest.fixture
def modelo(dueno):
    parcela = Parcela.objects.create(
        nombre="Valle",
        propietario=dueno,
        geometria={
            "type": "Polygon",
            "coordinates": [[[-99.101, 19.399], [-99.099, 19.399], [-99.099, 19.401],
                             [-99.101, 19.401], [-99.101, 19.399]]],
        },
    )
    x, y = np.meshgrid(np.arange(30.0), np.arange(20.0))
    grid = Grid(100 + np.abs(x - 15) * 0.4 + 0.2 * y, 10, 10, origen=(-150, -100),
                crs=crs_local(-99.1, 19.4))
    modelo = ModeloElevacion.desde_grid(grid, parcela, "Valle", origen=Origen.CALCULADO)
    modelo.save()
    analisis.analizar(modelo, umbral_celdas=10)
    return modelo


def test_barra_de_escala_es_un_numero_redondo():
    metros, pixeles = exportar._barra_de_escala(0.7)  # 0.7 m por píxel
    assert metros in (100, 50, 20) and pixeles <= 180
    assert metros == 100


def test_lamina_con_rutas_y_leyenda(modelo):
    imagen = exportar.lamina(modelo, modelo.analisis.first(), "acumulacion")
    assert imagen.mode == "RGB" and imagen.width > exportar.ANCHO_MAPA
    # Las rutas se dibujan en azul sobre el mapa.
    pixeles = np.asarray(imagen)
    azul = np.all(pixeles == exportar.AZUL_RUTA, axis=-1)
    assert azul.sum() > 50


def test_pdf_de_una_pagina(modelo):
    contenido = exportar.pdf_bytes(exportar.lamina(modelo, None, "elevacion"), "Prueba")
    assert contenido.startswith(b"%PDF") and contenido.count(b"/Type /Page\n") <= 1


@pytest.mark.parametrize(("formato", "tipo"), [("png", "image/png"), ("pdf", "application/pdf")])
def test_vista_exportar(client, dueno, modelo, formato, tipo):
    client.force_login(dueno)
    url = reverse("terreno:exportar_mapa", args=[modelo.pk, "pendiente"])
    respuesta = client.get(url, {"formato": formato})
    assert respuesta["Content-Type"] == tipo
    assert f'filename="mapa-pendiente-{modelo.pk}.{formato}"' in respuesta["Content-Disposition"]
    if formato == "png":
        assert Image.open(BytesIO(respuesta.content)).format == "PNG"


def test_vista_exportar_rechaza_formato_y_variable(client, dueno, modelo):
    client.force_login(dueno)
    url = reverse("terreno:exportar_mapa", args=[modelo.pk, "pendiente"])
    assert client.get(url, {"formato": "gif"}).status_code == 404
    url = reverse("terreno:exportar_mapa", args=[modelo.pk, "nada"])
    assert client.get(url).status_code == 404


def test_detalle_trae_enlaces_de_exportacion(client, dueno, modelo):
    client.force_login(dueno)
    datos = client.get(reverse("terreno:detalle", args=[modelo.pk])).context["datos_mapa"]
    assert all(v["url_exportar"].endswith("/exportar/") for v in datos["variables"])
