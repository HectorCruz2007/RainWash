from django import forms

from apps.comun.forms import BootstrapMixin
from apps.escenarios.models import Escenario
from apps.lluvia.models import Estacion
from apps.parcelas.models import Parcela
from apps.terreno.models import ModeloElevacion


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


class FiltroTerrenoForm(BootstrapMixin, forms.Form):
    modelo = forms.ModelChoiceField(
        queryset=ModeloElevacion.objects.none(), label="Modelo de elevación (DEM)"
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["modelo"].queryset = ModeloElevacion.objects.filter(
            parcela__in=Parcela.objects.visibles_para(usuario)
        ).select_related("parcela")
        self.fields["modelo"].label_from_instance = lambda m: f"{m.parcela.nombre} · {m.nombre}"


class FiltroFlujoForm(FiltroTerrenoForm):
    """Solo los DEM que ya tienen análisis de flujo."""

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, usuario=usuario, **kwargs)
        self.fields["modelo"].queryset = self.fields["modelo"].queryset.filter(
            analisis__isnull=False
        ).distinct()
        self.fields["modelo"].help_text = "Solo los DEM ya analizados (Terreno → Analizar)."


class FiltroVolumenForm(BootstrapMixin, forms.Form):
    """Un escenario, o una parcela con sus simulaciones de un periodo."""

    escenario = forms.ModelChoiceField(queryset=Escenario.objects.none(), required=False)
    parcela = forms.ModelChoiceField(queryset=Parcela.objects.none(), required=False)
    desde = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    hasta = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["escenario"].queryset = Escenario.objects.visibles_para(usuario)
        self.fields["parcela"].queryset = Parcela.objects.visibles_para(usuario)
        self.fields["escenario"].help_text = "Elige un escenario, o una parcela y fechas."

    def clean(self):
        limpios = super().clean()
        if not limpios.get("escenario") and not limpios.get("parcela"):
            self.add_error("escenario", "Elige un escenario o una parcela.")
        desde, hasta = limpios.get("desde"), limpios.get("hasta")
        if desde and hasta and desde > hasta:
            self.add_error("hasta", "La fecha final no puede ser anterior a la inicial.")
        return limpios
