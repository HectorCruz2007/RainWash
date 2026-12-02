from django import forms
from django.contrib.auth import get_user_model

from apps.comun.forms import BootstrapMixin

from .models import Parcela, Punto


class ParcelaForm(BootstrapMixin, forms.ModelForm):
    """Datos de la parcela (RF-01.6). El polígono lo escribe el mapa en el campo oculto."""

    class Meta:
        model = Parcela
        fields = ["nombre", "descripcion", "superficie_declarada_ha", "geometria"]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "superficie_declarada_ha": forms.NumberInput(attrs={"step": "any"}),
            "geometria": forms.HiddenInput(),
        }
        help_texts = {
            "superficie_declarada_ha": "La que conoce el productor; el sistema calcula la suya.",
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        actual = self.instance.propietario if self.instance.pk else usuario
        if usuario.edita_todo:
            # Administrador y técnico registran parcelas a nombre de otros usuarios.
            self.fields["propietario"] = forms.ModelChoiceField(
                queryset=get_user_model().objects.filter(is_active=True).order_by("username"),
                initial=actual,
                help_text="El usuario dueño de la parcela.",
                widget=forms.Select(attrs={"class": "form-select"}),
            )
        self._propietario_fijo = actual

    def propietario_elegido(self):
        return self.cleaned_data.get("propietario", self._propietario_fijo)

    def clean(self):
        # El dueño puede venir del formulario o ser fijo, así que la regla "un nombre por
        # propietario" se revisa aquí para dar un mensaje claro en vez de un error de la base.
        limpios = super().clean()
        nombre = (limpios.get("nombre") or "").strip()
        propietario = self.propietario_elegido()
        if nombre and propietario:
            repetida = Parcela.objects.filter(propietario=propietario, nombre__iexact=nombre)
            if repetida.exclude(pk=self.instance.pk).exists():
                mensaje = (
                    "Ya tienes una parcela con ese nombre."
                    if propietario == self.usuario
                    else f"{propietario} ya tiene una parcela con ese nombre."
                )
                self.add_error("nombre", mensaje)
            limpios["nombre"] = nombre
        return limpios

    def save(self, commit=True):
        self.instance.propietario = self.propietario_elegido()
        return super().save(commit)


class ImportarArchivoForm(BootstrapMixin, forms.Form):
    """Archivo con puntos y, opcionalmente, el polígono de la parcela (RF-01.3)."""

    archivo = forms.FileField(
        help_text="CSV o Excel (.xlsx) con puntos; GeoJSON, KML o KMZ con puntos y polígono.",
        widget=forms.ClearableFileInput(
            attrs={"accept": ".csv,.xlsx,.geojson,.json,.kml,.kmz"}
        ),
    )
    reemplazar_poligono = forms.BooleanField(
        required=False,
        label="Reemplazar el polígono",
        help_text="Si el archivo trae un polígono y la parcela ya tiene uno.",
    )


class PuntoForm(BootstrapMixin, forms.ModelForm):
    """Posición y elevación de un punto (RF-01.1, RF-01.2). Un clic en el mapa llena la posición."""

    class Meta:
        model = Punto
        fields = ["latitud", "longitud", "elevacion_msnm", "descripcion"]
        widgets = {
            "latitud": forms.NumberInput(attrs={"step": "any", "placeholder": "19.432608"}),
            "longitud": forms.NumberInput(attrs={"step": "any", "placeholder": "-99.133209"}),
            "elevacion_msnm": forms.NumberInput(attrs={"step": "any", "placeholder": "2240"}),
        }
