from datetime import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView

from .forms import EstacionForm, EventoLluviaForm, ImportarEventosForm
from .importacion import importar_eventos
from .models import Estacion, EventoLluvia
from .openmeteo import importar_open_meteo


class EstacionListView(LoginRequiredMixin, ListView):
    model = Estacion
    template_name = "lluvia/lista_estaciones.html"
    context_object_name = "estaciones"


class EstacionCreateView(LoginRequiredMixin, CreateView):
    model = Estacion
    form_class = EstacionForm
    template_name = "lluvia/formulario_estacion.html"
    success_url = reverse_lazy("lluvia:estaciones")


class EstacionDetailView(LoginRequiredMixin, DetailView):
    model = Estacion
    template_name = "lluvia/detalle_estacion.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        eventos = self.object.eventos.all()
        dia = self.request.GET.get("dia")
        mes = self.request.GET.get("mes")
        anio = self.request.GET.get("anio")
        if dia:
            eventos = eventos.filter(inicio__day=dia)
        if mes:
            eventos = eventos.filter(inicio__month=mes)
        if anio:
            eventos = eventos.filter(inicio__year=anio)
        contexto["eventos"] = eventos
        contexto["filtros"] = {"dia": dia or "", "mes": mes or "", "anio": anio or ""}
        return contexto


class EventoCreateView(LoginRequiredMixin, CreateView):
    model = EventoLluvia
    form_class = EventoLluviaForm
    template_name = "lluvia/formulario_evento.html"

    def get_initial(self):
        inicial = super().get_initial()
        estacion = self.request.GET.get("estacion")
        if estacion:
            inicial["estacion"] = estacion
        return inicial

    def get_success_url(self):
        return reverse_lazy("lluvia:detalle_estacion", args=[self.object.estacion_id])


class ImportarEventosView(LoginRequiredMixin, View):
    template_name = "lluvia/importar_eventos.html"

    def get(self, request):
        inicial = {}
        estacion = request.GET.get("estacion")
        if estacion:
            inicial["estacion"] = estacion
        return render(request, self.template_name, {"form": ImportarEventosForm(initial=inicial)})

    def post(self, request):
        form = ImportarEventosForm(request.POST, request.FILES)
        if form.is_valid():
            estacion = form.cleaned_data["estacion"]
            try:
                creados = importar_eventos(estacion, form.cleaned_data["archivo"])
            except Exception as error:
                form.add_error("archivo", str(error))
            else:
                messages.success(request, f"Se importaron {len(creados)} evento(s).")
                return redirect("lluvia:detalle_estacion", pk=estacion.pk)
        return render(request, self.template_name, {"form": form})


class ImportarOpenMeteoView(LoginRequiredMixin, View):
    template_name = "lluvia/importar_openmeteo.html"

    def get(self, request, pk):
        estacion = get_object_or_404(Estacion, pk=pk)
        return render(request, self.template_name, {"estacion": estacion})

    def post(self, request, pk):
        estacion = get_object_or_404(Estacion, pk=pk)
        try:
            inicio = datetime.strptime(request.POST["inicio"], "%Y-%m-%d").date()
            fin = datetime.strptime(request.POST["fin"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            messages.error(request, "Indica fechas de inicio y fin válidas (YYYY-MM-DD).")
            return render(request, self.template_name, {"estacion": estacion})
        if fin < inicio:
            messages.error(request, "La fecha final no puede ser anterior a la inicial.")
            return render(request, self.template_name, {"estacion": estacion})
        try:
            creados = importar_open_meteo(estacion, inicio, fin)
        except Exception as error:
            messages.error(request, f"No se pudo consultar Open-Meteo: {error}")
            return render(request, self.template_name, {"estacion": estacion})
        messages.success(request, f"Se importaron {len(creados)} evento(s) desde Open-Meteo.")
        return redirect("lluvia:detalle_estacion", pk=estacion.pk)
