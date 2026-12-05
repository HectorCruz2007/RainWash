"""Cambios de rutas entre escenarios (RF-09.6)."""

import numpy as np
import pytest
from django.urls import reverse

from apps.escenarios import servicios
from motor import escenarios, flujo
from motor.grid import Grid

from .datos import crear_parcela

pytestmark = pytest.mark.django_db


def valle():
    x, y = np.meshgrid(np.arange(21.0), np.arange(15.0))
    return Grid(np.abs(x - 10) + 0.5 * y, 10, 10)


def test_mas_lluvia_activa_mas_rutas():
    grid = valle()
    relleno = flujo.rellenar_depresiones(grid)
    direccion = flujo.direccion_d8(relleno)
    poca, _ = escenarios.red_activa(relleno, direccion, np.full(grid.shape, 1.0), 5.0)
    mucha, volumen = escenarios.red_activa(relleno, direccion, np.full(grid.shape, 10.0), 5.0)
    assert poca.sum() < mucha.sum()
    assert not (poca & ~mucha).any()  # lo que ya corría sigue corriendo
    # 315 celdas de 100 m² con 10 mm: 315 m³ llegan a la salida.
    assert np.nanmax(volumen) == pytest.approx(315)
    cambio = escenarios.cambios_respecto_a(poca, mucha, 10)
    assert cambio.nuevas == mucha.sum() - poca.sum() and cambio.perdidas == 0
    assert cambio.longitud_m == mucha.sum() * 10


def test_umbral_invalido():
    grid = valle()
    with pytest.raises(ValueError):
        escenarios.red_activa(grid, flujo.direccion_d8(grid), np.ones(grid.shape), 0)


@pytest.fixture
def escenario(django_user_model):
    dueno = django_user_model.objects.create_user("dueno", password="x", rol="productor")
    parcela, modelo, suelo, _ = crear_parcela(dueno)
    return dueno, servicios.crear_con_simulaciones(
        parcela=parcela, nombre="Temporal", modelo_elevacion=modelo, suelo=suelo,
        lluvias_mm=[20, 60, 120], duracion_horas=2,
    )


def test_servicio_compara_con_la_menor_lluvia(escenario):
    _, escenario = escenario
    cambios = servicios.cambios_de_rutas(escenario)
    celdas = [f.cambio.celdas for f in cambios.filas]
    assert celdas == sorted(celdas) and celdas[-1] > celdas[0]
    assert cambios.filas[0].cambio.nuevas == 0
    assert cambios.umbral_m3 == pytest.approx(
        servicios.umbral_sugerido_m3([f.simulacion for f in cambios.filas])
    )
    assert cambios.filas[0].geojson is None  # el DEM de prueba no tiene coordenadas


def test_vista_con_umbral_propio(client, escenario):
    dueno, escenario = escenario
    client.force_login(dueno)
    url = reverse("escenarios:detalle", args=[escenario.pk])
    rutas = client.get(url, {"umbral_m3": "3.5"}).context["rutas"]
    assert rutas["cambios"].umbral_m3 == 3.5 and rutas["mapa"] is None
    assert client.get(url, {"umbral_m3": "x"}).status_code == 200
