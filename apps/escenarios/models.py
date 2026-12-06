"""Escenarios de lluvia y periodos agrícolas para comparar simulaciones (RF-09)."""

from django.core.exceptions import ValidationError
from django.db import models

from apps.parcelas.models import Parcela
from apps.simulacion.models import Simulacion


class DeParcelaQuerySet(models.QuerySet):
    """Visibilidad heredada de la parcela, como en las demás apps (RF-11.4)."""

    def visibles_para(self, usuario):
        return self.filter(parcela__in=Parcela.objects.visibles_para(usuario))

    def editables_para(self, usuario):
        """Los escenarios y periodos son análisis: los edita quien puede analizar la parcela."""
        return self.filter(parcela__in=Parcela.objects.analizables_para(usuario))


class PeriodoAgricola(models.Model):
    """Un ciclo de cultivo de la parcela, p. ej. "Primavera-verano 2026" (RF-09.9)."""

    parcela = models.ForeignKey(
        Parcela, on_delete=models.CASCADE, related_name="periodos_agricolas"
    )
    nombre = models.CharField(max_length=120)
    inicio = models.DateField()
    fin = models.DateField()
    cultivo = models.CharField(max_length=120, blank=True)

    objects = DeParcelaQuerySet.as_manager()

    class Meta:
        ordering = ["parcela", "-inicio"]
        verbose_name = "periodo agrícola"
        verbose_name_plural = "periodos agrícolas"

    def __str__(self):
        return f"{self.nombre} ({self.inicio:%Y-%m-%d} a {self.fin:%Y-%m-%d})"

    def clean(self):
        if self.inicio and self.fin and self.fin < self.inicio:
            raise ValidationError({"fin": "El fin no puede ser anterior al inicio."})


class Escenario(models.Model):
    """Un grupo de simulaciones de la misma parcela que se comparan entre sí (RF-09)."""

    parcela = models.ForeignKey(Parcela, on_delete=models.CASCADE, related_name="escenarios")
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField("descripción", blank=True)
    periodo = models.ForeignKey(
        PeriodoAgricola,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="escenarios",
        verbose_name="periodo agrícola",
    )
    simulaciones = models.ManyToManyField(Simulacion, related_name="escenarios", blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    objects = DeParcelaQuerySet.as_manager()

    class Meta:
        ordering = ["-creado", "-id"]
        verbose_name = "escenario"
        verbose_name_plural = "escenarios"

    def __str__(self):
        return f"{self.nombre} ({self.parcela})"

    def clean(self):
        if self.periodo_id and self.parcela_id and self.periodo.parcela_id != self.parcela_id:
            raise ValidationError({"periodo": "El periodo no es de esta parcela."})
