from django import forms

from apps.comun.models import Origen
from apps.parcelas.models import Parcela

from .models import Suelo


class SueloForm(forms.ModelForm):
    """Formulario de caracterización del suelo, con procedencia obligatoria si es externa."""

    class Meta:
        model = Suelo
        fields = (
            "parcela",
            "tipo",
            "textura",
            "grupo_hidrologico",
            "infiltracion_mm_h",
            "permeabilidad",
            "cultivo",
            "cobertura",
            "superficie_predominante",
            "condicion_hidrologica",
            "practica_agricola",
            "detalle_practicas",
            "observaciones",
            "origen",
            "fuente",
            "fecha_consulta",
            "es_estimado",
        )
        widgets = {
            # El campo datetime-local del navegador solo acepta el formato con "T".
            "fecha_consulta": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo se puede elegir entre las parcelas que el usuario puede modificar.
        self.fields["parcela"].queryset = Parcela.objects.editables_para(usuario)

    def clean(self):
        limpios = super().clean()
        if limpios.get("origen") == Origen.EXTERNA and not limpios.get("fuente"):
            self.add_error("fuente", "Indica la fuente cuando el dato viene de una fuente externa.")
        return limpios
