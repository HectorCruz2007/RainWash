"""Suelo, cultivo y cobertura de las parcelas (RF-03)."""

from django.core.validators import MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from apps.comun.models import ProcedenciaMixin
from apps.parcelas.models import Parcela


class TipoSuelo(models.TextChoices):
    MINERAL = "mineral", "Mineral"
    ORGANICO = "organico", "Orgánico"
    ROCOSO = "rocoso", "Rocoso"


class Textura(models.TextChoices):
    ARENA = "arena", "Arena"
    ARENA_FRANCA = "arena_franca", "Arena franca"
    FRANCA_ARENOSA = "franca_arenosa", "Franca arenosa"
    FRANCA = "franca", "Franca"
    FRANCA_LIMOSA = "franca_limosa", "Franca limosa"
    LIMO = "limo", "Limo"
    FRANCA_ARCILLO_ARENOSA = "franca_arcillo_arenosa", "Franca arcillo arenosa"
    FRANCA_ARCILLOSA = "franca_arcillosa", "Franca arcillosa"
    FRANCA_LIMO_ARCILLOSA = "franca_limo_arcillosa", "Franca limo arcillosa"
    ARCILLA_ARENOSA = "arcilla_arenosa", "Arcilla arenosa"
    ARCILLA_LIMOSA = "arcilla_limosa", "Arcilla limosa"
    ARCILLA = "arcilla", "Arcilla"


class GrupoHidrologico(models.TextChoices):
    A = "A", "A · infiltración alta"
    B = "B", "B · infiltración moderada"
    C = "C", "C · infiltración baja"
    D = "D", "D · infiltración muy baja"


class Permeabilidad(models.TextChoices):
    LENTA = "lenta", "Lenta"
    MODERADA = "moderada", "Moderada"
    RAPIDA = "rapida", "Rápida"


class Cobertura(models.TextChoices):
    CULTIVO = "cultivo", "Cultivo"
    PASTIZAL = "pastizal", "Pastizal"
    BOSQUE = "bosque", "Bosque"
    DESNUDO = "desnudo", "Suelo desnudo"
    URBANO = "urbano", "Urbano"


class SuperficiePredominante(models.TextChoices):
    """Lo que cubre la mayor parte del terreno (RF-03.7)."""

    DESNUDO = "desnudo", "Suelo desnudo"
    VEGETACION = "vegetacion", "Vegetación"
    CAMINOS = "caminos", "Caminos"
    OTRA = "otra", "Otras coberturas"


class CondicionHidrologica(models.TextChoices):
    """Estado de la cobertura para la Curva Número: buena, regular o mala."""

    BUENA = "buena", "Buena"
    REGULAR = "regular", "Regular"
    MALA = "mala", "Mala"


class PracticaAgricola(models.TextChoices):
    NINGUNA = "ninguna", "Ninguna"
    SIEMBRA_DIRECTA = "siembra_directa", "Siembra directa"
    LABRANZA_MINIMA = "labranza_minima", "Labranza mínima"
    TERRAZAS = "terrazas", "Terrazas"
    CURVAS_NIVEL = "curvas_nivel", "Curvas a nivel"
    OTRA = "otra", "Otra"


class SueloQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Los suelos de las parcelas que el usuario puede ver."""
        return self.filter(parcela__in=Parcela.objects.visibles_para(usuario))

    def editables_para(self, usuario):
        """Los suelos de las parcelas que el usuario puede modificar (RF-11.3)."""
        return self.filter(parcela__in=Parcela.objects.editables_para(usuario))


class Suelo(ProcedenciaMixin):
    """Caracterización de un suelo para usarla en la Curva Número (RF-03)."""

    parcela = models.ForeignKey(
        "parcelas.Parcela",
        on_delete=models.CASCADE,
        related_name="suelos",
    )
    tipo = models.CharField(max_length=20, choices=TipoSuelo.choices)
    textura = models.CharField(max_length=30, choices=Textura.choices)
    grupo_hidrologico = models.CharField(max_length=1, choices=GrupoHidrologico.choices)
    infiltracion_mm_h = models.FloatField(
        "infiltración (mm/h)",
        validators=[MinValueValidator(0)],
    )
    permeabilidad = models.CharField(max_length=20, choices=Permeabilidad.choices)
    cultivo = models.CharField(max_length=80)
    cobertura = models.CharField(max_length=20, choices=Cobertura.choices)
    superficie_predominante = models.CharField(
        max_length=20,
        choices=SuperficiePredominante.choices,
        default=SuperficiePredominante.VEGETACION,
    )
    condicion_hidrologica = models.CharField(
        "condición hidrológica", max_length=20, choices=CondicionHidrologica.choices
    )
    practica_agricola = models.CharField(max_length=30, choices=PracticaAgricola.choices)
    detalle_practicas = models.TextField("detalle de prácticas", blank=True)
    observaciones = models.TextField(blank=True)
    fecha_registro = models.DateField(auto_now_add=True)

    history = HistoricalRecords()

    objects = SueloQuerySet.as_manager()

    class Meta:
        ordering = ["parcela", "-fecha_registro"]
        verbose_name = "suelo"
        verbose_name_plural = "suelos"

    def __str__(self):
        return f"{self.parcela} · {self.get_textura_display()} · {self.fecha_registro}"
