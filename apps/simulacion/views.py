from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import DetailView, ListView

from apps.comun.plotly import URL_PLOTLY_JS
from apps.cuentas.permisos import PuedeRegistrarMixin
from apps.lluvia.models import EventoLluvia
from apps.parcelas.models import Parcela
from apps.terreno.mapas import limites as limites_geo

from . import mapas, visor3d
from .forms import EscenariosEventoForm, SimulacionForm
from .models import Simulacion
from .servicios import (
    SimulacionInvalida,
    comparar_escenarios_de_evento,
    ejecutar_escenarios_de_evento,
    ejecutar_simulacion,
)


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


class EscenariosEventoView(LoginRequiredMixin, PuedeRegistrarMixin, View):
    """Ejecuta los escenarios bajo, medio y alto de un evento de lluvia."""

    template_name = "simulacion/escenarios.html"

    def get(self, request):
        form = EscenariosEventoForm(usuario=request.user)
        evento = request.GET.get("evento")
        if evento:
            form.fields["evento"].initial = evento
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = EscenariosEventoForm(request.POST, usuario=request.user)
        if form.is_valid():
            try:
                simulaciones = ejecutar_escenarios_de_evento(
                    evento=form.cleaned_data["evento"],
                    parcela=form.cleaned_data["parcela"],
                    modelo_elevacion=form.cleaned_data["modelo_elevacion"],
                    suelo=form.cleaned_data["suelo"],
                )
            except SimulacionInvalida as error:
                form.add_error(None, str(error))
            else:
                messages.success(
                    request, f"Se ejecutaron {len(simulaciones)} escenarios."
                )
                url = reverse("simulacion:comparar")
                evento = form.cleaned_data["evento"]
                parcela = form.cleaned_data["parcela"]
                return redirect(f"{url}?evento={evento.pk}&parcela={parcela.pk}")
        return render(request, self.template_name, {"form": form})


class SimulacionCompararView(LoginRequiredMixin, View):
    """Compara las últimas simulaciones de los escenarios de un evento."""

    template_name = "simulacion/comparar.html"

    def get(self, request):
        evento_id = request.GET.get("evento")
        parcela_id = request.GET.get("parcela")
        if not evento_id or not parcela_id:
            messages.info(request, "Elige un evento para comparar sus escenarios.")
            return redirect("simulacion:escenarios")

        evento = get_object_or_404(EventoLluvia, pk=evento_id)
        parcela = get_object_or_404(
            Parcela.objects.visibles_para(request.user), pk=parcela_id
        )
        if evento.estacion.parcela_id not in (None, parcela.pk):
            raise Http404
        comparacion, simulaciones = comparar_escenarios_de_evento(
            evento=evento,
            parcela=parcela,
            usuario=request.user,
        )
        filas = (
            list(zip(comparacion.filas, simulaciones, strict=True))
            if comparacion
            else []
        )
        return render(
            request,
            self.template_name,
            {
                "evento": evento,
                "parcela": parcela,
                "comparacion": comparacion,
                "filas": filas,
            },
        )

def _datos_mapa_simulacion(simulacion):
    grid = simulacion.grid_escurrimiento
    if not grid.crs:
        return None
    variables = []
    for clave in mapas.disponibles(simulacion):
        try:
            valores = mapas.matriz_de(clave, simulacion)
            leyenda = mapas.leyenda(clave, valores)
        except ValueError:
            continue
        definicion = mapas.VARIABLES[clave]
        variables.append(
            {
                "clave": clave,
                "nombre": definicion["nombre"],
                "descripcion": definicion["descripcion"],
                "url": reverse("simulacion:mapa_png", args=[simulacion.pk, clave]),
                "leyenda": {
                    "titulo": leyenda.titulo,
                    "unidad": leyenda.unidad,
                    "colores": leyenda.colores,
                    "logaritmica": leyenda.logaritmica,
                },
            }
        )
    if not variables:
        return None
    return {
        "parcela": simulacion.parcela.geometria,
        "limites": limites_geo(grid),
        "variables": variables,
        "rutas": None,
    }


class SimulacionMapaPNGView(SimulacionesVisiblesMixin, View):
    """Resultado de la simulación como PNG para el mapa (RF-06.11)."""

    def get(self, request, pk, variable):
        simulacion = get_object_or_404(self.get_queryset(), pk=pk)
        if variable not in mapas.VARIABLES:
            raise Http404("Variable desconocida.")
        if variable == "acumulacion_escurrimiento" and not simulacion.resultado_acumulacion:
            raise Http404("La simulación no tiene acumulación de escurrimiento.")
        try:
            contenido, _, _ = mapas.png(variable, simulacion)
        except ValueError as error:
            raise Http404(str(error)) from None
        respuesta = HttpResponse(contenido, content_type="image/png")
        nombre = f"{variable}-sim-{simulacion.pk}.png"
        respuesta["Content-Disposition"] = f"inline; filename=\"{nombre}\""
        return respuesta


class SimulacionMapaView(SimulacionesVisiblesMixin, DetailView):
    """Mapa de escurrimiento de una simulación (RF-06.11)."""

    model = Simulacion
    template_name = "simulacion/mapa.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        contexto["datos_mapa"] = _datos_mapa_simulacion(self.object)
        contexto["variables"] = [
            dict(mapas.VARIABLES[c], clave=c) for c in mapas.disponibles(self.object)
        ]
        return contexto


class SimulacionVisor3DView(SimulacionesVisiblesMixin, View):
    """Resultado de la simulación en 3D (RF-06.12)."""

    def get(self, request, pk):
        simulacion = get_object_or_404(self.get_queryset(), pk=pk)
        disponibles = mapas.disponibles(simulacion)
        color = request.GET.get("color", "escurrimiento")
        if color not in disponibles:
            color = "escurrimiento"
        try:
            exageracion = min(max(float(request.GET["exageracion"]), 0.5), 20.0)
        except (KeyError, ValueError):
            exageracion = None
        try:
            figura = visor3d.figura(simulacion, color=color, exageracion=exageracion)
        except ValueError as error:
            raise Http404(str(error)) from None
        return render(
            request,
            "simulacion/visor3d.html",
            {
                "object": simulacion,
                "variables": [dict(mapas.VARIABLES[c], clave=c) for c in disponibles],
                "color": color,
                "exageracion": exageracion or 1.0,
                "grafica": visor3d.html(figura),
                "url_plotly": URL_PLOTLY_JS,
            },
        )
