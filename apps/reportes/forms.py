from django import forms

from apps.comun.forms import BootstrapMixin
from apps.lluvia.models import Estacion


class FiltroPrecipitacionForm(BootstrapMixin, forms.Form):
    estacion = forms.ModelChoiceField(queryset=Estacion.objects.none(), label="Estación")
    desde = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    hasta = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estacion"].queryset = Estacion.objects.visibles_para(usuario)

    def clean(self):
        limpios = super().clean()
        desde, hasta = limpios.get("desde"), limpios.get("hasta")
        if desde and hasta and desde > hasta:
            self.add_error("hasta", "La fecha final no puede ser anterior a la inicial.")
        return limpios
