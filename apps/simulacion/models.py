"""Resultados de simulación de escurrimiento superficial (RF-06)."""

from functools import cached_property

from django.core.validators import MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from apps.comun.models import Origen, ProcedenciaMixin
from apps.lluvia.models import EventoLluvia
from apps.parcelas.models import Parcela
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion
from motor.grid import Grid


class SimulacionQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Las simulaciones de las parcelas que el usuario puede ver."""
        return self.filter(parcela__in=Parcela.objects.visibles_para(usuario))

    def editables_para(self, usuario):
        """Las simulaciones de las parcelas que el usuario puede modificar (RF-11.3)."""
        return self.filter(parcela__in=Parcela.objects.editables_para(usuario))


class Simulacion(ProcedenciaMixin):
    """Una corrida de escurrimiento sobre un DEM y un suelo (RF-06).

    Guarda las entradas (intensidad, duración y lluvia) y los resultados
    (CN, láminas y volumen). La rejilla de escurrimiento Q(x, y) se conserva en
    `resultado` para graficarla o compararla sin recalcular (RF-06.11, 06.12).
    Un resultado calculado es siempre una estimación (consideración de RF-06).
    """

    parcela = models.ForeignKey(
        Parcela, on_delete=models.CASCADE, related_name="simulaciones"
    )
    modelo_elevacion = models.ForeignKey(
        ModeloElevacion, on_delete=models.PROTECT, related_name="simulaciones"
    )
    suelo = models.ForeignKey(
        Suelo, on_delete=models.PROTECT, related_name="simulaciones"
    )
    evento = models.ForeignKey(
        EventoLluvia,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="simulaciones",
        help_text="Evento de lluvia que originó la simulación, si aplica.",
    )
    escenario = models.CharField(
        max_length=20,
        blank=True,
        default="",
        help_text="Nombre del escenario de lluvia (bajo, medio, alto), si aplica.",
    )
    factor_escenario = models.FloatField(
        "factor de escenario",
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Factor aplicado a la lluvia del evento, por ejemplo 0.8.",
    )
    intensidad_mm_h = models.FloatField(
        "intensidad (mm/h)", validators=[MinValueValidator(0)]
    )
    duracion_horas = models.FloatField(
        "duración (h)", validators=[MinValueValidator(0)]
    )
    precipitacion_mm = models.FloatField(
        "precipitación (mm)", validators=[MinValueValidator(0)]
    )
    cn = models.FloatField("curva número")
    almacenamiento_mm = models.FloatField("almacenamiento S (mm)")
    retraccion_mm = models.FloatField("retracción Ia (mm)")
    escurrimiento_medio_mm = models.FloatField("escurrimiento medio Q (mm)")
    infiltracion_media_mm = models.FloatField("infiltración media F (mm)")
    area_m2 = models.FloatField("área (m²)")
    volumen_m3 = models.FloatField("volumen escurrido (m³)")
    acumulacion_maxima_m3 = models.FloatField(
        "acumulación máxima (m³)",
        default=0.0,
        validators=[MinValueValidator(0)],
    )
    celdas_aportantes_max = models.PositiveIntegerField(
        "celdas aportantes máximas", default=0
    )
    area_aportacion_m2 = models.FloatField(
        "área aportante (m²)", default=0.0, validators=[MinValueValidator(0)]
    )
    longitud_flujo_m = models.FloatField(
        "longitud del flujo (m)", default=0.0, validators=[MinValueValidator(0)]
    )
    pendiente_flujo_m_m = models.FloatField(
        "pendiente del flujo (m/m)",
        default=0.0,
        validators=[MinValueValidator(0)],
    )
    tiempo_concentracion_min = models.FloatField(
        "tiempo de concentración (min)",
        default=0.0,
        validators=[MinValueValidator(0)],
    )
    coeficiente_escurrimiento = models.FloatField(
        "coeficiente de escurrimiento",
        default=0.0,
        validators=[MinValueValidator(0)],
    )
    caudal_pico_m3_s = models.FloatField(
        "caudal pico (m³/s)", default=0.0, validators=[MinValueValidator(0)]
    )
    resultado = models.BinaryField(
        editable=False, help_text="Rejilla Q(x, y) guardada en formato .npz."
    )
    resultado_acumulacion = models.BinaryField(
        null=True,
        blank=True,
        editable=False,
        help_text="Rejilla de volumen acumulado (m³) guardada en formato .npz.",
    )
    creado = models.DateTimeField(auto_now_add=True)

    history = HistoricalRecords()
    objects = SimulacionQuerySet.as_manager()

    class Meta:
        ordering = ["-creado", "-id"]
        verbose_name = "simulación"
        verbose_name_plural = "simulaciones"

    def __str__(self):
        return f"{self.parcela} · {self.creado:%Y-%m-%d %H:%M}"

    def save(self, *args, **kwargs):
        # Un resultado calculado se marca como estimado siempre (consideración de RF-06).
        self.origen = Origen.CALCULADO
        self.es_estimado = True
        super().save(*args, **kwargs)

    @cached_property
    def grid_escurrimiento(self) -> Grid:
        """La rejilla Q(x, y) guardada, lista para graficar."""
        return Grid.desde_bytes(self.resultado)

    @cached_property
    def grid_acumulacion(self) -> Grid | None:
        """La rejilla de volumen acumulado guardada, si existe."""
        if not self.resultado_acumulacion:
            return None
        return Grid.desde_bytes(self.resultado_acumulacion)
