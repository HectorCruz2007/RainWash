"""Modelos de elevación del terreno de una parcela (RF-02)."""

from functools import cached_property

import numpy as np
from django.db import models

from apps.comun.models import ProcedenciaMixin
from apps.parcelas.models import Parcela
from motor.grid import Grid


class ModeloElevacionQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Los modelos de las parcelas que el usuario puede ver."""
        return self.filter(parcela__in=Parcela.objects.visibles_para(usuario))

    def editables_para(self, usuario):
        """Los modelos de las parcelas que el usuario puede modificar, según su rol."""
        return self.filter(parcela__in=Parcela.objects.editables_para(usuario))


class ModeloElevacion(ProcedenciaMixin):
    """Un DEM de una parcela: la rejilla de elevaciones y de dónde salió.

    La rejilla (motor.grid.Grid) se guarda completa en `datos`, en formato .npz, y se
    recupera con la propiedad `grid`. Los demás campos son un resumen para mostrar la
    lista sin tener que cargar la rejilla.

    Un DEM importado o descargado es un dato medido (`es_estimado=False`). Uno generado
    por interpolación de puntos (RF-02.3) debe guardarse con origen CALCULADO y
    `es_estimado=True`.
    """

    parcela = models.ForeignKey(
        Parcela, on_delete=models.CASCADE, related_name="modelos_elevacion"
    )
    nombre = models.CharField(max_length=120)
    datos = models.BinaryField(editable=False)
    filas = models.PositiveIntegerField(editable=False)
    columnas = models.PositiveIntegerField(editable=False)
    # Tamaño de celda en las unidades del sistema de coordenadas (metros o grados)
    dx = models.FloatField(editable=False)
    dy = models.FloatField(editable=False)
    crs = models.CharField("sistema de coordenadas", max_length=60, editable=False)
    celdas_validas = models.PositiveIntegerField(editable=False)
    elevacion_min = models.FloatField("elevación mínima (m)", null=True, editable=False)
    elevacion_max = models.FloatField("elevación máxima (m)", null=True, editable=False)
    creado = models.DateTimeField(auto_now_add=True)

    objects = ModeloElevacionQuerySet.as_manager()

    class Meta:
        ordering = ["-creado", "-id"]
        verbose_name = "modelo de elevación"
        verbose_name_plural = "modelos de elevación"

    def __str__(self):
        return f"{self.nombre} ({self.parcela})"

    @classmethod
    def desde_grid(
        cls,
        grid: Grid,
        parcela,
        nombre,
        *,
        origen,
        fuente="",
        fecha_consulta=None,
        **extra,
    ):
        """Un ModeloElevacion (sin guardar) con la rejilla empaquetada y su resumen."""
        validas = grid.validos
        hay_datos = bool(validas.any())
        return cls(
            parcela=parcela,
            nombre=nombre,
            origen=origen,
            fuente=fuente,
            fecha_consulta=fecha_consulta,
            datos=grid.a_bytes(),
            filas=grid.shape[0],
            columnas=grid.shape[1],
            dx=grid.dx,
            dy=grid.dy,
            crs=grid.crs,
            celdas_validas=int(validas.sum()),
            elevacion_min=float(np.min(grid.z[validas])) if hay_datos else None,
            elevacion_max=float(np.max(grid.z[validas])) if hay_datos else None,
            **extra,
        )

    @cached_property
    def grid(self) -> Grid:
        """La rejilla de elevaciones (se lee una sola vez por instancia)."""
        return Grid.desde_bytes(self.datos)
    