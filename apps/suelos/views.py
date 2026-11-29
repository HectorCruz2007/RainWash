from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import SueloForm
from .models import Suelo


class SueloListView(LoginRequiredMixin, ListView):
    model = Suelo
    template_name = "suelos/lista.html"
    context_object_name = "suelos"


class SueloDetailView(LoginRequiredMixin, DetailView):
    model = Suelo
    template_name = "suelos/detalle.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["historial"] = self.object.history.all()
        return contexto


class SueloCreateView(LoginRequiredMixin, CreateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")


class SueloUpdateView(LoginRequiredMixin, UpdateView):
    model = Suelo
    form_class = SueloForm
    template_name = "suelos/formulario.html"
    success_url = reverse_lazy("suelos:lista")
