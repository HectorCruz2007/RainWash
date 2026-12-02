from django import forms

from apps.comun.models import Origen
from apps.parcelas.models import Parcela

from .models import Estacion, EventoLluvia


class EstacionForm(forms.ModelForm):
    class Meta:
        model = Estacion
        fields = (
            "nombre",
            "parcela",
            "latitud",
            "longitud",
            "descripcion",
            "origen",
            "fuente",
            "fecha_consulta",
            "es_estimado",
        )
        widgets = {
            "fecha_consulta": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parcela"].queryset = Parcela.objects.editables_para(usuario)

    def clean(self):
        limpios = super().clean()
        if limpios.get("origen") == Origen.EXTERNA and not limpios.get("fuente"):
            self.add_error("fuente", "Indica la fuente cuando el dato viene de una fuente externa.")
        return limpios


class EventoLluviaForm(forms.ModelForm):
    class Meta:
        model = EventoLluvia
        fields = (
            "estacion",
            "inicio",
            "fin",
            "precipitacion_mm",
            "intensidad_mm_h",
            "duracion_horas",
            "origen",
            "fuente",
            "fecha_consulta",
            "es_estimado",
        )
        widgets = {
            "inicio": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "fin": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "fecha_consulta": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estacion"].queryset = Estacion.objects.editables_para(usuario)

    def clean(self):
        limpios = super().clean()
        inicio = limpios.get("inicio")
        fin = limpios.get("fin")
        if inicio and fin and fin < inicio:
            self.add_error("fin", "El fin del evento no puede ser anterior al inicio.")
        if limpios.get("origen") == Origen.EXTERNA and not limpios.get("fuente"):
            self.add_error("fuente", "Indica la fuente cuando el dato viene de una fuente externa.")
        return limpios


class ImportarEventosForm(forms.Form):
    estacion = forms.ModelChoiceField(queryset=Estacion.objects.none())
    archivo = forms.FileField(help_text="Archivo CSV o Excel (.xlsx) con los eventos.")

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estacion"].queryset = Estacion.objects.editables_para(usuario)
