"""Estaciones y eventos de lluvia (RF-04)."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.comun.models import ProcedenciaMixin


class Estacion(ProcedenciaMixin):
    """Punto donde se registra o consulta la lluvia."""

    nombre = models.CharField(max_length=120)
    parcela = models.ForeignKey(
        "parcelas.Parcela",
        on_delete=models.CASCADE,
        related_name="estaciones_lluvia",
        null=True,
        blank=True,
    )
    latitud = models.FloatField(
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitud = models.FloatField(
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    descripcion = models.TextField("descripción", blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "estación de lluvia"
        verbose_name_plural = "estaciones de lluvia"

    def __str__(self):
        return self.nombre


class EventoLluvia(ProcedenciaMixin):
    """Un evento de lluvia registrado para una estación."""

    estacion = models.ForeignKey(
        Estacion,
        on_delete=models.CASCADE,
        related_name="eventos",
    )
    inicio = models.DateTimeField("inicio")
    fin = models.DateTimeField("fin")
    precipitacion_mm = models.FloatField(
        "precipitación (mm)",
        validators=[MinValueValidator(0)],
    )
    intensidad_mm_h = models.FloatField(
        "intensidad (mm/h)",
        validators=[MinValueValidator(0)],
    )
    duracion_horas = models.FloatField(
        "duración (h)",
        validators=[MinValueValidator(0)],
    )

    class Meta:
        ordering = ["-inicio"]
        verbose_name = "evento de lluvia"
        verbose_name_plural = "eventos de lluvia"

    def __str__(self):
        return f"{self.estacion} · {self.inicio:%Y-%m-%d %H:%M}"
