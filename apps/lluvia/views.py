from datetime import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView

from apps.cuentas.permisos import PuedeRegistrarMixin

from .forms import EstacionForm, EventoLluviaForm, ImportarEventosForm
from .importacion import importar_eventos
from .models import Estacion, EventoLluvia
from .openmeteo import importar_open_meteo


class EstacionesVisiblesMixin(LoginRequiredMixin):
    """Limita las vistas a las estaciones que el usuario puede ver."""

    def estaciones_visibles(self):
        return Estacion.objects.visibles_para(self.request.user)

    def estaciones_editables(self):
        return Estacion.objects.editables_para(self.request.user)


class UsuarioEnFormularioMixin:
    """Pasa el usuario al formulario para que limite sus opciones."""

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["usuario"] = self.request.user
        return kwargs


class EstacionListView(EstacionesVisiblesMixin, ListView):
    model = Estacion
    template_name = "lluvia/lista_estaciones.html"
    context_object_name = "estaciones"

    def get_queryset(self):
        return self.estaciones_visibles()


class EstacionCreateView(
    LoginRequiredMixin, PuedeRegistrarMixin, UsuarioEnFormularioMixin, CreateView
):
    model = Estacion
    form_class = EstacionForm
    template_name = "lluvia/formulario_estacion.html"
    success_url = reverse_lazy("lluvia:estaciones")

    def get_initial(self):
        inicial = super().get_initial()
        activa = self.request.session.get("parcela_activa")
        if activa:
            inicial["parcela"] = activa
        return inicial

    def form_valid(self, form):
        form.instance.propietario = self.request.user
        return super().form_valid(form)


class EstacionDetailView(EstacionesVisiblesMixin, DetailView):
    model = Estacion
    template_name = "lluvia/detalle_estacion.html"

    def get_queryset(self):
        return self.estaciones_visibles()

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
        contexto["puede_editar"] = self.estaciones_editables().filter(pk=self.object.pk).exists()
        contexto["filtros"] = {"dia": dia or "", "mes": mes or "", "anio": anio or ""}
        return contexto


class EventoCreateView(
    LoginRequiredMixin, PuedeRegistrarMixin, UsuarioEnFormularioMixin, CreateView
):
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


class ImportarEventosView(LoginRequiredMixin, PuedeRegistrarMixin, View):
    template_name = "lluvia/importar_eventos.html"

    def get(self, request):
        inicial = {}
        estacion = request.GET.get("estacion")
        if estacion:
            inicial["estacion"] = estacion
        formulario = ImportarEventosForm(initial=inicial, usuario=request.user)
        return render(request, self.template_name, {"form": formulario})

    def post(self, request):
        form = ImportarEventosForm(request.POST, request.FILES, usuario=request.user)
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


class ImportarOpenMeteoView(EstacionesVisiblesMixin, View):
    template_name = "lluvia/importar_openmeteo.html"

    def get(self, request, pk):
        estacion = get_object_or_404(self.estaciones_editables(), pk=pk)
        return render(request, self.template_name, {"estacion": estacion})

    def post(self, request, pk):
        estacion = get_object_or_404(self.estaciones_editables(), pk=pk)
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
