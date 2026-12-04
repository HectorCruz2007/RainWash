from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import DetailView, ListView

from apps.cuentas.permisos import PuedeRegistrarMixin

from .forms import SimulacionForm
from .models import Simulacion
from .servicios import SimulacionInvalida, ejecutar_simulacion


class SimulacionesVisiblesMixin(LoginRequiredMixin):
    """Limita las vistas a las simulaciones que el usuario puede ver."""

    def get_queryset(self):
        return Simulacion.objects.visibles_para(self.request.user).select_related(
            "parcela", "modelo_elevacion", "suelo", "evento"
        )


class SimulacionListView(SimulacionesVisiblesMixin, ListView):
    model = Simulacion
    template_name = "simulacion/lista.html"
    context_object_name = "simulaciones"


class SimulacionDetailView(SimulacionesVisiblesMixin, DetailView):
    model = Simulacion
    template_name = "simulacion/detalle.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["historial"] = self.object.history.all()
        return contexto


class SimulacionCreateView(LoginRequiredMixin, PuedeRegistrarMixin, View):
    template_name = "simulacion/formulario.html"

    def get(self, request):
        return render(request, self.template_name, {"form": self._formulario(request)})

    def post(self, request):
        form = SimulacionForm(request.POST, usuario=request.user)
        if form.is_valid():
            try:
                simulacion = ejecutar_simulacion(
                    parcela=form.cleaned_data["parcela"],
                    modelo_elevacion=form.cleaned_data["modelo_elevacion"],
                    suelo=form.cleaned_data["suelo"],
                    intensidad_mm_h=form.cleaned_data["intensidad_mm_h"],
                    duracion_horas=form.cleaned_data["duracion_horas"],
                    evento=form.cleaned_data.get("evento"),
                )
            except SimulacionInvalida as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, "Simulación terminada.")
                return redirect("simulacion:detalle", pk=simulacion.pk)
        return render(request, self.template_name, {"form": form})

    def _formulario(self, request):
        inicial = {}
        activa = request.session.get("parcela_activa")
        if activa:
            inicial["parcela"] = activa
        return SimulacionForm(initial=inicial, usuario=request.user)
