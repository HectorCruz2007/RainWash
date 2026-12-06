"""Carga una demo reproducible de simulación sin usar internet.

Usa el DEM cacheado en datos_cache/opentopography y datos de lluvia/suelo
coherentes con los fixtures locales. Crea usuario, parcela, DEM, suelo, evento
y una simulación calculada.
"""

from datetime import timedelta
from pathlib import Path

import rasterio
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.comun.models import Origen
from apps.lluvia.models import Estacion, EventoLluvia
from apps.parcelas.models import Parcela
from apps.simulacion.servicios import ejecutar_simulacion
from apps.suelos.models import Suelo
from apps.terreno.importacion import leer_geotiff
from apps.terreno.models import ModeloElevacion

NOMBRE_PARCELA = "Parcela demo escurrimiento"
NOMBRE_DEM = "DEM demo Copernicus (cache)"


class Command(BaseCommand):
    help = "Carga una demo local de simulación de escurrimiento (offline)."

    def add_arguments(self, parser):
        parser.add_argument("--usuario", default="demo_c")
        parser.add_argument("--password", default="demo12345")

    @transaction.atomic
    def handle(self, *args, **options):
        ruta_dem = self._ruta_dem()
        usuario = self._usuario(options["usuario"], options["password"])
        parcela = self._parcela(usuario, ruta_dem)
        modelo = self._modelo(parcela, ruta_dem)
        suelo = self._suelo(parcela)
        evento = self._evento(parcela)
        simulacion = ejecutar_simulacion(
            parcela=parcela,
            modelo_elevacion=modelo,
            suelo=suelo,
            intensidad_mm_h=evento.intensidad_mm_h,
            duracion_horas=evento.duracion_horas,
            evento=evento,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo lista. Simulación #{simulacion.pk} ({simulacion.parcela})."
            )
        )

    def _ruta_dem(self):
        candidatos = [
            Path(settings.DATOS_CACHE_DIR) / "opentopography" / "cop30_demo.tif",
            Path(settings.BASE_DIR) / "tests" / "fixtures" / "opentopography" / "cop30_demo.tif",
        ]
        for ruta in candidatos:
            if ruta.exists():
                return ruta
        raise CommandError(
            "No se encontró el DEM de demo. Se esperaba en "
            "datos_cache/opentopography/cop30_demo.tif o "
            "tests/fixtures/opentopography/cop30_demo.tif."
        )

    def _usuario(self, username, password):
        modelo = get_user_model()
        usuario, creado = modelo.objects.get_or_create(
            username=username,
            defaults={"rol": "productor", "is_active": True},
        )
        if creado:
            usuario.set_password(password)
            usuario.save(update_fields=["password"])
        return usuario

    def _geometria_desde_dem(self, ruta_dem):
        with rasterio.open(ruta_dem) as ds:
            limites = ds.bounds
        oeste, sur, este, norte = limites.left, limites.bottom, limites.right, limites.top
        return {
            "type": "Polygon",
            "coordinates": [
                [
                    [oeste, sur],
                    [este, sur],
                    [este, norte],
                    [oeste, norte],
                    [oeste, sur],
                ]
            ],
        }

    def _parcela(self, usuario, ruta_dem):
        parcela, _ = Parcela.objects.get_or_create(
            nombre=NOMBRE_PARCELA,
            propietario=usuario,
            defaults={"geometria": self._geometria_desde_dem(ruta_dem)},
        )
        if not parcela.geometria:
            parcela.geometria = self._geometria_desde_dem(ruta_dem)
            parcela.save(update_fields=["geometria"])
        return parcela

    def _modelo(self, parcela, ruta_dem):
        existente = ModeloElevacion.objects.filter(
            parcela=parcela, nombre=NOMBRE_DEM
        ).first()
        if existente:
            return existente
        with ruta_dem.open("rb") as archivo:
            grid = leer_geotiff(
                archivo,
                parcela.geometria["coordinates"] if parcela.geometria else None,
            )
        modelo = ModeloElevacion.desde_grid(
            grid,
            parcela,
            NOMBRE_DEM,
            origen=Origen.EXTERNA,
            fuente="Cache local OpenTopography/cop30_demo.tif",
            fecha_consulta=timezone.now(),
        )
        modelo.save()
        return modelo

    def _suelo(self, parcela):
        suelo, _ = Suelo.objects.get_or_create(
            parcela=parcela,
            cultivo="maíz",
            defaults={
                "tipo": "mineral",
                "textura": "franca",
                "grupo_hidrologico": "B",
                "infiltracion_mm_h": 12.0,
                "permeabilidad": "moderada",
                "cobertura": "cultivo",
                "superficie_predominante": "vegetacion",
                "condicion_hidrologica": "regular",
                "practica_agricola": "curvas_a_nivel",
            },
        )
        return suelo

    def _evento(self, parcela):
        estacion, _ = Estacion.objects.get_or_create(
            nombre="Estación demo",
            parcela=parcela,
            defaults={"latitud": 19.359, "longitud": -99.169},
        )
        inicio = timezone.now() - timedelta(days=1)
        evento, _ = EventoLluvia.objects.get_or_create(
            estacion=estacion,
            inicio=inicio,
            defaults={
                "fin": inicio + timedelta(hours=2),
                "precipitacion_mm": 40.0,
                "intensidad_mm_h": 20.0,
                "duracion_horas": 2.0,
            },
        )
        return evento

