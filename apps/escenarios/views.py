from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from apps.cuentas.permisos import PuedeAnalizarMixin, exigir_analisis
from apps.parcelas.models import Parcela
from apps.simulacion.servicios import SimulacionInvalida

from . import graficas, servicios
from .forms import EscenarioForm, GenerarEscenarioForm, PeriodoForm
from .models import Escenario, PeriodoAgricola

PLANTILLA_BORRADO = "componentes/confirmar_borrado.html"


class ConUsuarioEnFormularioMixin:
    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "usuario": self.request.user}

    def get_initial(self):
        inicial = super().get_initial()
        activa = self.request.session.get("parcela_activa")
        if activa and "parcela" not in inicial:
            inicial["parcela"] = activa
        return inicial


class EdicionMixin(LoginRequiredMixin):
    """Visible o 404; editable por el rol o 403 (como en parcelas)."""

    def get_queryset(self):
        return self.model.objects.visibles_para(self.request.user).select_related("parcela")

    def get_object(self, queryset=None):
        objeto = super().get_object(queryset)
        exigir_analisis(self.request.user, objeto.parcela.propietario_id)
        return objeto


# --- Escenarios ---


class ListaEscenarios(LoginRequiredMixin, ListView):
    template_name = "escenarios/lista.html"
    context_object_name = "escenarios"

    def get_queryset(self):
        return (
            Escenario.objects.visibles_para(self.request.user)
            .select_related("parcela", "periodo")
            .prefetch_related("simulaciones")
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["periodos"] = PeriodoAgricola.objects.visibles_para(
            self.request.user
        ).select_related("parcela")
        return contexto


class DetalleEscenario(LoginRequiredMixin, DetailView):
    template_name = "escenarios/detalle.html"
    context_object_name = "escenario"

    def get_queryset(self):
        return Escenario.objects.visibles_para(self.request.user).select_related(
            "parcela", "periodo"
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        comparacion = servicios.comparar(self.object)
        contexto["comparacion"] = comparacion
        contexto["puede_editar"] = self.request.user.puede_analizar_de(
            self.object.parcela.propietario_id
        )
        if comparacion.filas:
            contexto["rutas"] = self._rutas()
            contexto["url_plotly"] = graficas.URL_PLOTLY_JS
            contexto["graficas"] = [
                graficas.lluvia_contra_escurrimiento(comparacion),
                graficas.curva_scs(comparacion),
                graficas.volumenes_y_areas(comparacion),
            ]
        return contexto


    def _rutas(self):
        """Cambios de rutas entre las simulaciones (RF-09.6) y los datos del mapa."""
        try:
            umbral = float(self.request.GET.get("umbral_m3", "")) or None
        except ValueError:
            umbral = None
        cambios = servicios.cambios_de_rutas(self.object, umbral)
        capas = [
            {
                "nombre": f"P = {fila.simulacion.precipitacion_mm:.1f} mm "
                f"({fila.cambio.celdas} {'celda' if fila.cambio.celdas == 1 else 'celdas'})",
                "geojson": fila.geojson,
            }
            for fila in cambios.filas
            if fila.geojson
        ]
        return {
            "cambios": cambios,
            "mapa": {"parcela": self.object.parcela.geometria, "capas": capas} if capas else None,
        }


class GenerarEscenario(LoginRequiredMixin, PuedeAnalizarMixin, View):
    """Genera las simulaciones de varias lluvias y las agrupa en un escenario."""

    template_name = "escenarios/generar.html"

    def get(self, request):
        inicial = {}
        if request.session.get("parcela_activa"):
            inicial["parcela"] = request.session["parcela_activa"]
        form = GenerarEscenarioForm(initial=inicial, usuario=request.user)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = GenerarEscenarioForm(request.POST, usuario=request.user)
        if form.is_valid():
            datos = form.cleaned_data
            if datos["modo"] == GenerarEscenarioForm.LISTA:
                lluvias = datos["lluvias_mm"]
            else:
                lluvias = list(servicios.lluvias_por_nivel(datos["lluvia_base_mm"]).values())
            try:
                escenario = servicios.crear_con_simulaciones(
                    parcela=datos["parcela"],
                    nombre=datos["nombre"],
                    modelo_elevacion=datos["modelo_elevacion"],
                    suelo=datos["suelo"],
                    lluvias_mm=lluvias,
                    duracion_horas=datos["duracion_horas"],
                    periodo=datos["periodo"],
                    descripcion=datos["descripcion"],
                    evento=datos["evento"],
                )
            except (SimulacionInvalida, ValueError) as error:
                form.add_error(None, str(error))
            else:
                messages.success(
                    request, f"Escenario creado con {len(lluvias)} simulaciones."
                )
                return redirect("escenarios:detalle", pk=escenario.pk)
        return render(request, self.template_name, {"form": form})


class FormularioEscenarioMixin(ConUsuarioEnFormularioMixin):
    model = Escenario
    form_class = EscenarioForm
    template_name = "escenarios/formulario.html"

    def get_success_url(self):
        return reverse("escenarios:detalle", args=[self.object.pk])


class CrearEscenario(LoginRequiredMixin, PuedeAnalizarMixin, FormularioEscenarioMixin, CreateView):
    pass


class EditarEscenario(FormularioEscenarioMixin, EdicionMixin, UpdateView):
    pass


class BorrarEscenario(EdicionMixin, DeleteView):
    model = Escenario
    template_name = PLANTILLA_BORRADO
    success_url = reverse_lazy("escenarios:lista")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["aviso"] = "Las simulaciones no se borran; solo se desagrupan."
        contexto["url_cancelar"] = reverse("escenarios:detalle", args=[self.object.pk])
        return contexto


# --- Periodos agrícolas ---


class FormularioPeriodoMixin(ConUsuarioEnFormularioMixin):
    model = PeriodoAgricola
    form_class = PeriodoForm
    template_name = "escenarios/periodo_formulario.html"
    success_url = reverse_lazy("escenarios:lista")


class CrearPeriodo(LoginRequiredMixin, PuedeAnalizarMixin, FormularioPeriodoMixin, CreateView):
    pass


class EditarPeriodo(FormularioPeriodoMixin, EdicionMixin, UpdateView):
    pass


class BorrarPeriodo(EdicionMixin, DeleteView):
    model = PeriodoAgricola
    template_name = PLANTILLA_BORRADO
    success_url = reverse_lazy("escenarios:lista")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["aviso"] = "Los escenarios del periodo se conservan, sin periodo."
        contexto["url_cancelar"] = reverse("escenarios:lista")
        return contexto


class CompararPeriodos(LoginRequiredMixin, View):
    """Lluvia registrada y resultados simulados por periodo de una parcela (RF-09.9)."""

    def get(self, request):
        parcelas = Parcela.objects.visibles_para(request.user).filter(
            periodos_agricolas__isnull=False
        ).distinct()
        elegida = request.GET.get("parcela") or request.session.get("parcela_activa")
        parcela = None
        if elegida and str(elegida).isdigit():
            parcela = parcelas.filter(pk=elegida).first()
        parcela = parcela or parcelas.first()
        contexto = {"parcelas": parcelas, "parcela": parcela}
        if parcela:
            resumenes = servicios.comparar_periodos(
                parcela.periodos_agricolas.order_by("inicio")
            )
            contexto["resumenes"] = resumenes
            contexto["url_plotly"] = graficas.URL_PLOTLY_JS
            contexto["grafica"] = graficas.periodos(resumenes)
        return render(request, "escenarios/periodos.html", contexto)

