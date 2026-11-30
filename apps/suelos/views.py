from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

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


class SueloDetailView(SuelosVisiblesMixin, DetailView):
    model = Suelo
    template_name = "suelos/detalle.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["historial"] = self.object.history.all()
        return contexto


class SueloCreateView(FormularioSueloMixin, CreateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")


class SueloUpdateView(FormularioSueloMixin, UpdateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")
