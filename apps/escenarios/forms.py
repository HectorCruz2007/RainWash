from django import forms

from apps.comun.forms import BootstrapMixin
from apps.lluvia.models import EventoLluvia
from apps.parcelas.models import Parcela
from apps.simulacion.models import Simulacion
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion

from .models import Escenario, PeriodoAgricola

MAXIMO_DE_LLUVIAS = 10


class PeriodoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = PeriodoAgricola
        fields = ["parcela", "nombre", "cultivo", "inicio", "fin"]
        widgets = {
            "inicio": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "fin": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parcela"].queryset = Parcela.objects.analizables_para(usuario)


class EscenarioForm(BootstrapMixin, forms.ModelForm):
    """Datos del escenario y qué simulaciones ya hechas incluye (RF-09.8)."""

    class Meta:
        model = Escenario
        fields = ["parcela", "nombre", "periodo", "descripcion", "simulaciones"]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 2}),
            "simulaciones": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        parcelas = Parcela.objects.analizables_para(usuario)
        self.fields["parcela"].queryset = parcelas
        self.fields["periodo"].queryset = PeriodoAgricola.objects.filter(parcela__in=parcelas)
        self.fields["simulaciones"].queryset = Simulacion.objects.filter(
            parcela__in=parcelas
        ).select_related("parcela")
        # BootstrapMixin pone form-control; las casillas usan form-check-input.
        self.fields["simulaciones"].widget.attrs["class"] = "form-check-input"
        self.fields["simulaciones"].label_from_instance = (
            lambda s: f"{s.parcela.nombre} · {s.precipitacion_mm:.1f} mm · "
            f"{s.volumen_m3:,.1f} m³ · {s.creado:%Y-%m-%d %H:%M}"
        )

    def clean(self):
        limpios = super().clean()
        parcela = limpios.get("parcela")
        if parcela:
            periodo = limpios.get("periodo")
            if periodo and periodo.parcela_id != parcela.pk:
                self.add_error("periodo", "El periodo no es de esta parcela.")
            ajenas = [s for s in limpios.get("simulaciones", []) if s.parcela_id != parcela.pk]
            if ajenas:
                self.add_error("simulaciones", "Solo puedes incluir simulaciones de esta parcela.")
        return limpios


class GenerarEscenarioForm(BootstrapMixin, forms.Form):
    """Genera un escenario con varias lluvias sobre el mismo DEM y suelo (RF-09.2, 09.3)."""

    NIVELES = "niveles"
    LISTA = "lista"

    parcela = forms.ModelChoiceField(queryset=Parcela.objects.none())
    nombre = forms.CharField(max_length=120)
    periodo = forms.ModelChoiceField(
        queryset=PeriodoAgricola.objects.none(), required=False, label="Periodo agrícola"
    )
    modelo_elevacion = forms.ModelChoiceField(
        queryset=ModeloElevacion.objects.none(), label="Modelo de elevación (DEM)"
    )
    suelo = forms.ModelChoiceField(queryset=Suelo.objects.none())
    modo = forms.ChoiceField(
        label="Lluvias a simular",
        choices=[
            (NIVELES, "Baja, media y alta (80, 100 y 120 % de una lluvia base)"),
            (LISTA, "Lista de lluvias en mm"),
        ],
        initial=NIVELES,
        widget=forms.RadioSelect,
    )
    evento = forms.ModelChoiceField(
        queryset=EventoLluvia.objects.none(),
        required=False,
        label="Evento registrado como base",
        help_text="Toma su precipitación y duración (RF-09.1). Si no, escribe la lluvia base.",
    )
    lluvia_base_mm = forms.FloatField(
        required=False, min_value=0.1, label="Lluvia base (mm)"
    )
    lluvias = forms.CharField(
        required=False,
        label="Lluvias (mm)",
        help_text="Separadas por comas, p. ej. 10, 25, 50.",
    )
    duracion_horas = forms.FloatField(
        required=False, min_value=0.01, label="Duración (h)", initial=1
    )
    descripcion = forms.CharField(
        required=False, label="Descripción", widget=forms.Textarea(attrs={"rows": 2})
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        parcelas = Parcela.objects.analizables_para(usuario)
        self.fields["modo"].widget.attrs["class"] = "form-check-input"
        self.fields["parcela"].queryset = parcelas
        self.fields["periodo"].queryset = PeriodoAgricola.objects.filter(parcela__in=parcelas)
        self.fields["modelo_elevacion"].queryset = ModeloElevacion.objects.filter(
            parcela__in=parcelas
        )
        self.fields["suelo"].queryset = Suelo.objects.filter(parcela__in=parcelas)
        self.fields["evento"].queryset = EventoLluvia.objects.filter(
            estacion__parcela__in=parcelas
        ).select_related("estacion")

    def clean(self):
        limpios = super().clean()
        parcela = limpios.get("parcela")
        if parcela:
            for campo in ("periodo", "modelo_elevacion", "suelo"):
                objeto = limpios.get(campo)
                if objeto and objeto.parcela_id != parcela.pk:
                    self.add_error(campo, "No es de esta parcela.")
            evento = limpios.get("evento")
            if evento and evento.estacion.parcela_id not in (None, parcela.pk):
                self.add_error("evento", "El evento no es de esta parcela.")

        evento = limpios.get("evento")
        if limpios.get("modo") == self.LISTA:
            limpios["lluvias_mm"] = self._leer_lista(limpios.get("lluvias", ""))
        else:
            base = evento.precipitacion_mm if evento else limpios.get("lluvia_base_mm")
            if not base:
                self.add_error("lluvia_base_mm", "Escribe la lluvia base o elige un evento.")
            limpios["lluvia_base_mm"] = base
        duracion = evento.duracion_horas if evento else limpios.get("duracion_horas")
        if not duracion:
            self.add_error("duracion_horas", "Escribe la duración o elige un evento.")
        limpios["duracion_horas"] = duracion
        return limpios

    def _leer_lista(self, texto):
        try:
            lluvias = [float(v) for v in texto.replace(";", ",").split(",") if v.strip()]
        except ValueError:
            self.add_error("lluvias", "Escribe solo números separados por comas.")
            return []
        if not lluvias:
            self.add_error("lluvias", "Escribe al menos una lluvia.")
        elif any(v <= 0 for v in lluvias):
            self.add_error("lluvias", "Todas las lluvias deben ser mayores que cero.")
        elif len(lluvias) > MAXIMO_DE_LLUVIAS:
            self.add_error("lluvias", f"Máximo {MAXIMO_DE_LLUVIAS} lluvias por escenario.")
        return sorted(set(lluvias))
