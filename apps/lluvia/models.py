"""Estaciones y eventos de lluvia (RF-04)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.comun.models import ProcedenciaMixin


class EstacionQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """El administrador ve todas; los demás, las suyas y las ligadas a sus parcelas."""
        if usuario.ve_todo:
            return self.all()
        return self.filter(Q(propietario=usuario) | Q(parcela__propietario=usuario)).distinct()


class Estacion(ProcedenciaMixin):
    """Punto donde se registra o consulta la lluvia."""

    nombre = models.CharField(max_length=120)
    propietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="estaciones_lluvia",
        null=True,
        blank=True,
        help_text="Quien registró la estación.",
    )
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

    objects = EstacionQuerySet.as_manager()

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
