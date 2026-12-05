"""Datos de prueba compartidos por las pruebas de escenarios y de reportes."""

from datetime import UTC, datetime

import numpy as np

from apps.comun.models import Origen
from apps.lluvia.models import Estacion, EventoLluvia
from apps.parcelas.models import Parcela
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion
from motor.grid import Grid

SUELO = {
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


def crear_parcela(usuario, nombre="Norte"):
    """Parcela con DEM (plano con un hoyo), suelo, estación y un evento de 40 mm en 2 h."""
    parcela = Parcela.objects.create(nombre=nombre, propietario=usuario)
    x, y = np.meshgrid(np.arange(20.0), np.arange(20.0))
    z = 100 + 0.2 * x + 0.1 * y
    z[8:11, 8:11] -= 1.5
    modelo = ModeloElevacion.desde_grid(
        Grid(z, 10, 10), parcela, "DEM de prueba", origen=Origen.CALCULADO
    )
    modelo.save()
    suelo = Suelo.objects.create(parcela=parcela, **SUELO)
    estacion = Estacion.objects.create(
        nombre=f"Estación {nombre}", propietario=usuario, parcela=parcela,
        latitud=19.4, longitud=-99.1,
    )
    evento = EventoLluvia.objects.create(
        estacion=estacion,
        inicio=datetime(2026, 7, 10, 15, tzinfo=UTC),
        fin=datetime(2026, 7, 10, 17, tzinfo=UTC),
        precipitacion_mm=40,
        intensidad_mm_h=20,
        duracion_horas=2,
    )
    return parcela, modelo, suelo, evento
