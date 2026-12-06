from django import forms

from apps.lluvia.models import EventoLluvia
from apps.parcelas.models import Parcela
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion


class SimulacionForm(forms.Form):
    """Entradas de una simulación: parcela, DEM, suelo, intensidad y duración."""

    parcela = forms.ModelChoiceField(queryset=Parcela.objects.none())
    modelo_elevacion = forms.ModelChoiceField(
        queryset=ModeloElevacion.objects.none(),
        label="Modelo de elevación (DEM)",
    )
    suelo = forms.ModelChoiceField(queryset=Suelo.objects.none())
    intensidad_mm_h = forms.FloatField(
        min_value=0.01, label="Intensidad (mm/h)"
    )
    duracion_horas = forms.FloatField(
        min_value=0.01, label="Duración (h)"
    )
    evento = forms.ModelChoiceField(
        queryset=EventoLluvia.objects.none(),
        required=False,
        label="Evento de lluvia (opcional)",
        help_text="Si lo eliges, queda asociado al resultado.",
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        parcelas = Parcela.objects.analizables_para(usuario)
        self.fields["parcela"].queryset = parcelas
        self.fields["modelo_elevacion"].queryset = ModeloElevacion.objects.filter(
            parcela__in=parcelas
        )
        self.fields["suelo"].queryset = Suelo.objects.filter(parcela__in=parcelas)
        self.fields["evento"].queryset = EventoLluvia.objects.filter(
            estacion__parcela__in=parcelas
        )

    def clean(self):
        limpios = super().clean()
        parcela = limpios.get("parcela")
        modelo = limpios.get("modelo_elevacion")
        suelo = limpios.get("suelo")
        evento = limpios.get("evento")
        if parcela and modelo and modelo.parcela_id != parcela.pk:
            self.add_error(
                "modelo_elevacion", "El modelo de elevación no es de esta parcela."
            )
        if parcela and suelo and suelo.parcela_id != parcela.pk:
            self.add_error("suelo", "El suelo no es de esta parcela.")
        if parcela and evento and evento.estacion.parcela_id not in (None, parcela.pk):
            self.add_error("evento", "El evento no es de esta parcela.")
        return limpios


class EscenariosEventoForm(forms.Form):
    """Entradas para simular bajo, medio y alto desde un evento registrado."""

    parcela = forms.ModelChoiceField(queryset=Parcela.objects.none())
    evento = forms.ModelChoiceField(
        queryset=EventoLluvia.objects.none(),
        label="Evento de lluvia",
        help_text="Se escala su precipitación al 80 %, 100 % y 120 %.",
    )
    modelo_elevacion = forms.ModelChoiceField(
        queryset=ModeloElevacion.objects.none(),
        label="Modelo de elevación (DEM)",
    )
    suelo = forms.ModelChoiceField(queryset=Suelo.objects.none())

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        parcelas = Parcela.objects.analizables_para(usuario)
        self.fields["parcela"].queryset = parcelas
        self.fields["evento"].queryset = EventoLluvia.objects.filter(
            estacion__parcela__in=parcelas
        )
        self.fields["modelo_elevacion"].queryset = ModeloElevacion.objects.filter(
            parcela__in=parcelas
        )
        self.fields["suelo"].queryset = Suelo.objects.filter(parcela__in=parcelas)

    def clean(self):
        limpios = super().clean()
        parcela = limpios.get("parcela")
        evento = limpios.get("evento")
        modelo = limpios.get("modelo_elevacion")
        suelo = limpios.get("suelo")
        if parcela and evento and evento.estacion.parcela_id not in (None, parcela.pk):
            self.add_error("evento", "El evento no es de esta parcela.")
        if parcela and modelo and modelo.parcela_id != parcela.pk:
            self.add_error(
                "modelo_elevacion", "El modelo de elevación no es de esta parcela."
            )
        if parcela and suelo and suelo.parcela_id != parcela.pk:
            self.add_error("suelo", "El suelo no es de esta parcela.")
        return limpios
