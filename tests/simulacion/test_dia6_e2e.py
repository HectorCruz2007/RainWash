"""Prueba punta a punta de Día 6 (C): simulación -> mapa/3D (DEM sintético)."""

import numpy as np
import pytest
from django.urls import reverse

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.simulacion.servicios import ejecutar_simulacion
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion
from motor.sinteticos import Plano, muestrear

pytestmark = pytest.mark.django_db

DATOS_SUELO = {
    "tipo": "mineral",
    "textura": "franca",
    "grupo_hidrologico": "B",
    "infiltracion_mm_h": 12.5,
    "permeabilidad": "moderada",
    "cultivo": "maíz",
    "cobertura": "cultivo",
    "superficie_predominante": "vegetacion",
    "condicion_hidrologica": "regular",
    "practica_agricola": "terrazas",
}


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        "demo", password="x" * 12, rol="productor"
    )


@pytest.fixture
def simulacion(usuario):
    parcela = Parcela.objects.create(
        nombre="Parcela E2E",
        propietario=usuario,
        geometria={
            "type": "Polygon",
            "coordinates": [
                [
                    [-99.2, 19.3],
                    [-99.1, 19.3],
                    [-99.1, 19.4],
                    [-99.2, 19.4],
                    [-99.2, 19.3],
                ]
            ],
        },
    )
    grid = muestrear(Plano(a=-0.01, b=-0.02), celdas=16, semiancho=50)
    # ubicamos el grid sintético en coordenadas locales con CRS para que el mapa funcione
    grid = grid.__class__(
        z=grid.z,
        dx=grid.dx,
        dy=grid.dy,
        origen=(-99.2, 19.3),
        crs="EPSG:4326",
        nodata=grid.nodata,
    )
    modelo = ModeloElevacion.desde_grid(
        grid, parcela, "DEM sintético", origen=Origen.CALCULADO
    )
    modelo.save()
    suelo = Suelo.objects.create(parcela=parcela, **DATOS_SUELO)
    return ejecutar_simulacion(
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
        intensidad_mm_h=30,
        duracion_horas=1,
    )


def test_e2e_simulacion_genera_resultados_y_mapas(simulacion, client, usuario):
    assert simulacion.es_estimado is True
    assert simulacion.volumen_m3 > 0
    assert simulacion.caudal_pico_m3_s >= 0
    assert simulacion.acumulacion_maxima_m3 > 0

    q = simulacion.grid_escurrimiento
    acum = simulacion.grid_acumulacion
    assert q.shape == simulacion.modelo_elevacion.grid.shape
    assert acum is not None
    assert np.isfinite(q.z).any()
    assert np.nanmax(acum.z) > 0

    client.force_login(usuario)
    detalle = client.get(reverse("simulacion:detalle", args=[simulacion.pk]))
    assert detalle.status_code == 200
    assert b"Estimado" in detalle.content

    mapa = client.get(reverse("simulacion:mapa", args=[simulacion.pk]))
    assert mapa.status_code == 200
    assert b"Estimado" in mapa.content

    png = client.get(
        reverse("simulacion:mapa_png", args=[simulacion.pk, "escurrimiento"])
    )
    assert png.status_code == 200
    assert png["Content-Type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")

    visor = client.get(reverse("simulacion:visor3d", args=[simulacion.pk]))
    assert visor.status_code == 200
    contenido = visor.content.decode()
    assert "Estimado" in contenido
    assert "plotly" in contenido.lower()
