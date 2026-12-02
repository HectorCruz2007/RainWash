from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.cuentas.permisos import PuedeRegistrarMixin, exigir_edicion
from apps.parcelas.models import Parcela

from . import prellenado
from .forms import SueloForm
from .models import Suelo


class SuelosVisiblesMixin(LoginRequiredMixin):
    """Limita las vistas a los suelos de las parcelas que el usuario puede ver."""

    def get_queryset(self):
        return Suelo.objects.visibles_para(self.request.user).select_related("parcela")


class FormularioSueloMixin(SuelosVisiblesMixin):
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["usuario"] = self.request.user
        return kwargs


class SueloListView(SuelosVisiblesMixin, ListView):
    model = Suelo
    template_name = "suelos/lista.html"
    context_object_name = "suelos"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        # Para mostrar "Editar" solo en las filas que el rol permite modificar.
        contexto["editables"] = set(
            Suelo.objects.editables_para(self.request.user).values_list("pk", flat=True)
        )
        return contexto


class SueloDetailView(SuelosVisiblesMixin, DetailView):
    model = Suelo
    template_name = "suelos/detalle.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["historial"] = self.object.history.all()
        contexto["puede_editar"] = self.request.user.puede_editar(
            self.object.parcela.propietario_id
        )
        return contexto


class SueloCreateView(PuedeRegistrarMixin, FormularioSueloMixin, CreateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")

    def get(self, request, *args, **kwargs):
        # ?prellenar=<parcela> consulta SoilGrids y WorldCover; solo en GET, para no
        # volver a consultar al guardar.
        self.externos = {}
        if request.GET.get("prellenar"):
            parcela = get_object_or_404(
                Parcela.objects.editables_para(request.user), pk=request.GET["prellenar"]
            )
            self.externos, avisos = prellenado.prellenar(parcela)
            self.externos["parcela"] = parcela.pk
            for aviso in avisos:
                messages.warning(request, aviso)
            if self.externos.get("fuente"):
                messages.info(
                    request,
                    "Datos prellenados desde fuentes externas (estimados). "
                    "Revísalos antes de guardar.",
                )
        return super().get(request, *args, **kwargs)

    def get_initial(self):
        inicial = super().get_initial()
        activa = self.request.session.get("parcela_activa")
        if activa:
            inicial["parcela"] = activa
        inicial.update(getattr(self, "externos", {}))
        return inicial

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["parcelas_para_prellenar"] = Parcela.objects.editables_para(
            self.request.user
        ).exclude(geometria=None)
        return contexto


class SueloUpdateView(FormularioSueloMixin, UpdateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")

    def get_object(self, queryset=None):
        suelo = super().get_object(queryset)
        exigir_edicion(self.request.user, suelo.parcela.propietario_id)
        return suelo
