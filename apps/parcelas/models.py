"""Parcelas agrícolas y puntos de elevación que se analizan en la plataforma (RF-01)."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.comun.models import ProcedenciaMixin
from motor import geodesia


def validar_poligono_geojson(valor):
    """Revisa que el valor sea un polígono GeoJSON en una ubicación válida (RF-01.8)."""
    if not isinstance(valor, dict) or valor.get("type") != "Polygon":
        raise ValidationError('La geometría debe ser un GeoJSON de tipo "Polygon".')
    try:
        geodesia.validar_poligono(valor.get("coordinates"))
    except geodesia.GeometriaInvalida as error:
        raise ValidationError(str(error)) from error


class ParcelaQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Las parcelas que el usuario puede ver: todas, o solo las suyas (productor)."""
        if usuario.ve_todo:
            return self.all()
        return self.filter(propietario=usuario)

    def analizables_para(self, usuario):
        """Las parcelas sobre las que el usuario puede procesar el terreno y simular."""
        if usuario.analiza_todo:
            return self.all()
        if usuario.puede_registrar:
            return self.filter(propietario=usuario)
        return self.none()

    def editables_para(self, usuario):
        """Las parcelas que el usuario puede modificar, según su rol (RF-11.3)."""
        if usuario.edita_todo:
            return self.all()
        if usuario.puede_registrar:
            return self.filter(propietario=usuario)
        return self.none()


class Parcela(models.Model):
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField("descripción", blank=True)
    propietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="parcelas",
    )
    geometria = models.JSONField(
        "geometría",
        null=True,
        blank=True,
        validators=[validar_poligono_geojson],
        help_text="Polígono GeoJSON en longitud y latitud (WGS 84).",
    )
    # La superficie declarada la escribe el usuario (RF-01.6); la calculada
    # la obtiene el sistema a partir del polígono (RF-01.7).
    superficie_declarada_ha = models.FloatField(
        "superficie declarada (ha)",
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    superficie_calculada_ha = models.FloatField(
        "superficie calculada (ha)",
        null=True,
        blank=True,
        editable=False,
    )
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    objects = ParcelaQuerySet.as_manager()

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["propietario", "nombre"],
                name="parcela_nombre_unico_por_propietario",
            ),
        ]

    def __str__(self):
        return self.nombre

    def get_absolute_url(self):
        return reverse("parcelas:detalle", args=[self.pk])

    @property
    def diferencia_superficie_pct(self):
        """Cuánto se aleja la superficie calculada de la declarada, en porcentaje."""
        if not self.superficie_declarada_ha or self.superficie_calculada_ha is None:
            return None
        diferencia = self.superficie_calculada_ha - self.superficie_declarada_ha
        return 100 * diferencia / self.superficie_declarada_ha

    def save(self, *args, **kwargs):
        # La superficie calculada siempre corresponde al polígono que se guarda (RF-01.7).
        self.superficie_calculada_ha = (
            geodesia.area_hectareas(self.geometria["coordinates"]) if self.geometria else None
        )
        super().save(*args, **kwargs)


class Punto(ProcedenciaMixin):
    """Una posición con su elevación, registrada dentro de una parcela (RF-01.1, RF-01.2).

    Se acepta aunque quede fuera del polígono: los puntos cercanos al borde mejoran la
    interpolación del terreno en las orillas. `dentro_de_parcela` permite avisarlo.
    """

    parcela = models.ForeignKey(Parcela, on_delete=models.CASCADE, related_name="puntos")
    latitud = models.FloatField(
        validators=[
            MinValueValidator(geodesia.LATITUD_MIN),
            MaxValueValidator(geodesia.LATITUD_MAX),
        ],
    )
    longitud = models.FloatField(
        validators=[
            MinValueValidator(geodesia.LONGITUD_MIN),
            MaxValueValidator(geodesia.LONGITUD_MAX),
        ],
    )
    elevacion_msnm = models.FloatField(
        "elevación (m.s.n.m.)",
        validators=[
            MinValueValidator(geodesia.ELEVACION_MIN_MSNM),
            MaxValueValidator(geodesia.ELEVACION_MAX_MSNM),
        ],
    )
    descripcion = models.CharField("descripción", max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado", "id"]

    def __str__(self):
        return f"({self.latitud:.6f}, {self.longitud:.6f}) · {self.elevacion_msnm:g} m"

    @property
    def dentro_de_parcela(self):
        """True o False según el polígono de la parcela; None si aún no tiene polígono."""
        if not self.parcela.geometria:
            return None
        return geodesia.contiene(self.parcela.geometria["coordinates"], self.longitud, self.latitud)
