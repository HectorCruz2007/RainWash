"""Formularios de terreno: importar un GeoTIFF y descargar el DEM de una parcela."""

from pathlib import Path

from django import forms
from django.db.models import Count

from apps.parcelas.models import Parcela

EXTENSIONES = {".tif", ".tiff"}
TAMANO_MAXIMO_MB = 100


class _ConEstiloBootstrap(forms.Form):
    """Pone las clases de Bootstrap a los campos, como en el resto de la plataforma."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.CheckboxInput):
                clase = "form-check-input"
            elif isinstance(campo.widget, forms.Select):
                clase = "form-select"
            else:
                clase = "form-control"
            campo.widget.attrs.setdefault("class", clase)


class ImportarGeoTIFFForm(_ConEstiloBootstrap):
    parcela = forms.ModelChoiceField(Parcela.objects.none(), label="Parcela")
    archivo = forms.FileField(
        label="Archivo GeoTIFF",
        help_text=(
            f"Extensión .tif o .tiff, de hasta {TAMANO_MAXIMO_MB} MB, "
            "con la elevación en metros."
        ),
        widget=forms.ClearableFileInput(attrs={"accept": ".tif,.tiff"}),
    )
    nombre = forms.CharField(
        label="Nombre del modelo",
        max_length=120,
        required=False,
        help_text="Opcional. Si lo dejas vacío se usa el nombre del archivo.",
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parcela"].queryset = Parcela.objects.analizables_para(usuario)

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if Path(archivo.name).suffix.lower() not in EXTENSIONES:
            raise forms.ValidationError(
                "El archivo debe ser un GeoTIFF (.tif o .tiff)."
            )
        if archivo.size > TAMANO_MAXIMO_MB * 1024 * 1024:
            raise forms.ValidationError(
                f"El archivo pesa más de {TAMANO_MAXIMO_MB} MB."
            )
        return archivo


class DescargarDEMForm(_ConEstiloBootstrap):
    parcela = forms.ModelChoiceField(Parcela.objects.none(), label="Parcela")
    nombre = forms.CharField(
        label="Nombre del modelo",
        max_length=120,
        required=False,
        help_text="Opcional.",
    )
    refrescar = forms.BooleanField(
        label="Descargar de nuevo aunque ya esté en la caché",
        required=False,
        help_text="La llave gratuita de OpenTopography tiene un límite diario de consultas.",
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        # Sin polígono no se sabe qué zona descargar
        self.fields["parcela"].queryset = Parcela.objects.analizables_para(
            usuario
        ).exclude(geometria=None)


class AnalizarForm(_ConEstiloBootstrap):
    umbral_celdas = forms.IntegerField(
        label="Umbral de cauce (celdas)",
        min_value=1,
        required=False,
        help_text="Celdas que deben drenar a una celda para marcarla como cauce. "
        "Vacío: 5 % de las celdas.",
    )


class GenerarDesdePuntosForm(_ConEstiloBootstrap):
    parcela = forms.ModelChoiceField(Parcela.objects.none(), label="Parcela")
    paso_m = forms.FloatField(
        label="Tamaño de celda (m)",
        min_value=1,
        required=False,
        help_text="Opcional. Si lo dejas vacío se elige según el tamaño de la parcela.",
    )
    nombre = forms.CharField(
        label="Nombre del modelo", max_length=120, required=False, help_text="Opcional."
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo parcelas con al menos 3 puntos de elevación
        self.fields["parcela"].queryset = (
            Parcela.objects.analizables_para(usuario)
            .annotate(total_puntos=Count("puntos"))
            .filter(total_puntos__gte=3)
        )
