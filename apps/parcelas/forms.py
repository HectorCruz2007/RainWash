from django import forms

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

    def __init__(self, *args, propietario, **kwargs):
        super().__init__(*args, **kwargs)
        self.propietario = propietario

    def clean_nombre(self):
        # El propietario no es un campo del formulario, así que Django no revisaría
        # esta regla antes de guardar: se revisa aquí para dar un mensaje claro.
        nombre = self.cleaned_data["nombre"].strip()
        repetida = Parcela.objects.filter(propietario=self.propietario, nombre__iexact=nombre)
        if repetida.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Ya tienes una parcela con ese nombre.")
        return nombre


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
