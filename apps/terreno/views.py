import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from apps.comun.plotly import URL_PLOTLY_JS
from apps.cuentas.permisos import PuedeAnalizarMixin, exigir_analisis
from apps.parcelas.activa import CLAVE_SESION

from . import analisis, exportar, mapas, servicios, visor3d
from .forms import AnalizarForm, DescargarDEMForm, GenerarDesdePuntosForm, ImportarGeoTIFFForm
from .models import ModeloElevacion

logger = logging.getLogger(__name__)


class ModelosVisiblesMixin(LoginRequiredMixin):
    """Limita las vistas a los modelos de las parcelas que el usuario puede ver."""

    def get_queryset(self):
        return ModeloElevacion.objects.visibles_para(self.request.user).select_related(
            "parcela"
        )


class ModeloElevacionListView(ModelosVisiblesMixin, ListView):
    model = ModeloElevacion
    template_name = "terreno/lista.html"
    context_object_name = "modelos"


class ModeloElevacionDetailView(ModelosVisiblesMixin, DetailView):
    model = ModeloElevacion
    template_name = "terreno/detalle.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        # Tamaño de celda en metros, aunque el DEM esté en grados (EPSG:4326)
        contexto["paso_m"] = self.object.grid.paso_en_metros()
        contexto["analisis"] = self.object.analisis.first()
        contexto["puede_editar"] = self.request.user.puede_analizar_de(
            self.object.parcela.propietario_id
        )
        contexto["form_analisis"] = AnalizarForm(
            initial={"umbral_celdas": analisis.umbral_sugerido(self.object)}
        )
        if self.object.crs:
            contexto["datos_mapa"] = datos_del_mapa(self.object, contexto["analisis"])
        return contexto


def datos_del_mapa(modelo, analisis_reciente):
    """Lo que necesita static/js/terreno.js: capas en PNG, leyendas, rutas y parcela."""
    variables = []
    for variable in mapas.disponibles(analisis_reciente):
        try:
            valores = mapas.matriz_de(variable.clave, modelo, analisis_reciente)
            leyenda = mapas.leyenda(variable.clave, valores)
        except ValueError:  # la variable no tiene datos en este DEM (p. ej. sin depresiones)
            continue
        variables.append(
            {
                "clave": variable.clave,
                "nombre": variable.nombre,
                "descripcion": variable.descripcion,
                "url": reverse("terreno:mapa", args=[modelo.pk, variable.clave]),
                "url_exportar": reverse("terreno:exportar_mapa", args=[modelo.pk, variable.clave]),
                "leyenda": {
                    "titulo": leyenda.titulo,
                    "unidad": leyenda.unidad,
                    "colores": leyenda.colores,
                    "logaritmica": leyenda.logaritmica,
                },
            }
        )
    return {
        "parcela": modelo.parcela.geometria,
        "limites": mapas.limites(modelo.grid),
        "variables": variables,
        "rutas": analisis_reciente.rutas if analisis_reciente else None,
    }


class MapaPNGView(ModelosVisiblesMixin, View):
    """Una variable del DEM como imagen PNG para L.imageOverlay (RF-07)."""

    def get(self, request, pk, variable):
        modelo = get_object_or_404(self.get_queryset(), pk=pk)
        if variable not in mapas.VARIABLES:
            raise Http404("Variable desconocida.")
        try:
            contenido, _, _ = mapas.png(variable, modelo, modelo.analisis.first())
        except ValueError as error:
            raise Http404(str(error)) from None
        respuesta = HttpResponse(contenido, content_type="image/png")
        respuesta["Content-Disposition"] = f'inline; filename="{variable}-{modelo.pk}.png"'
        return respuesta


class ExportarMapaView(ModelosVisiblesMixin, View):
    """Lámina del mapa para descargar en PNG o PDF (RF-07.10)."""

    def get(self, request, pk, variable):
        modelo = get_object_or_404(self.get_queryset(), pk=pk)
        if variable not in mapas.VARIABLES:
            raise Http404("Variable desconocida.")
        formato = request.GET.get("formato", "png")
        if formato not in ("png", "pdf"):
            raise Http404("Formato desconocido.")
        try:
            lamina = exportar.lamina(
                modelo, modelo.analisis.first(), variable, rutas=request.GET.get("rutas") != "0"
            )
        except ValueError as error:
            raise Http404(str(error)) from None
        if formato == "pdf":
            titulo = f"{mapas.VARIABLES[variable].nombre} · {modelo.parcela.nombre}"
            contenido, tipo = exportar.pdf_bytes(lamina, titulo), "application/pdf"
        else:
            contenido, tipo = exportar.png_bytes(lamina), "image/png"
        respuesta = HttpResponse(contenido, content_type=tipo)
        respuesta["Content-Disposition"] = (
            f'attachment; filename="mapa-{variable}-{modelo.pk}.{formato}"'
        )
        return respuesta


class Visor3DView(ModelosVisiblesMixin, View):
    """El terreno en 3D con la variable y las capas elegidas (RF-02.4, 02.5, 02.10, 05.10)."""

    CAPAS = {
        "extremos": "Picos y valles",
        "rutas": "Rutas de escurrimiento",
        "concentracion": "Puntos de concentración",
    }

    def get(self, request, pk):
        modelo = get_object_or_404(self.get_queryset(), pk=pk)
        analisis_reciente = modelo.analisis.first()
        # La dirección D8 es categórica: en 3D se entiende mejor con las rutas.
        disponibles = [v for v in mapas.disponibles(analisis_reciente) if not v.categorica]
        color = request.GET.get("color", "elevacion")
        if color not in {v.clave for v in disponibles}:
            color = "elevacion"
        capas = request.GET.getlist("capas") if "color" in request.GET else ["extremos", "rutas"]
        capas = [c for c in capas if c in self.CAPAS]
        try:
            exageracion = min(max(float(request.GET["exageracion"]), 0.5), 20.0)
        except (KeyError, ValueError):
            exageracion = visor3d.exageracion_automatica(modelo.grid)
        figura = visor3d.figura(
            modelo, analisis_reciente, color=color, exageracion=exageracion, capas=capas
        )
        contexto = {
            "object": modelo,
            "analisis": analisis_reciente,
            "variables": disponibles,
            "color": color,
            "capas": capas,
            "opciones_capas": self.CAPAS,
            "exageracion": exageracion,
            "grafica": visor3d.html(figura),
            "url_plotly": URL_PLOTLY_JS,
        }
        return render(request, "terreno/visor3d.html", contexto)


class AnalizarView(LoginRequiredMixin, View):
    """Calcula el análisis topográfico de un DEM (RF-05) y vuelve a su página."""

    def post(self, request, pk):
        modelo = get_object_or_404(ModeloElevacion.objects.visibles_para(request.user), pk=pk)
        exigir_analisis(request.user, modelo.parcela.propietario_id)
        form = AnalizarForm(request.POST)
        if form.is_valid():
            resultado = analisis.analizar(modelo, form.cleaned_data["umbral_celdas"])
            messages.success(
                request,
                f"Análisis terminado: {resultado.celdas_de_cauce} celdas de cauce y "
                f"{resultado.convergencias} "
                f"{'punto' if resultado.convergencias == 1 else 'puntos'} de convergencia.",
            )
        else:
            messages.error(request, "El umbral debe ser un número entero mayor que cero.")
        return redirect("terreno:detalle", pk=modelo.pk)


class _FormularioDeParcelaMixin(LoginRequiredMixin, PuedeAnalizarMixin):
    """Lo común de las dos pantallas que crean un modelo de elevación."""

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["usuario"] = self.request.user
        return kwargs

    def get_initial(self):
        inicial = super().get_initial()
        activa = self.request.session.get(CLAVE_SESION)
        # RF-01.9: la parcela activa es el valor inicial
        if activa:
            inicial["parcela"] = activa
        return inicial

    def _terminar(self, modelo):
        messages.success(
            self.request,
            f"Modelo de elevación «{modelo.nombre}» guardado "
            f"({modelo.filas} × {modelo.columnas} celdas).",
        )
        return redirect("terreno:detalle", pk=modelo.pk)


class ImportarGeoTIFFView(_FormularioDeParcelaMixin, FormView):
    form_class = ImportarGeoTIFFForm
    template_name = "terreno/importar.html"

    def form_valid(self, form):
        archivo = form.cleaned_data["archivo"]
        try:
            modelo = servicios.importar_geotiff(
                form.cleaned_data["parcela"],
                archivo,
                archivo.name,
                nombre=form.cleaned_data["nombre"] or None,
            )
        except servicios.ImportacionInvalida as error:
            form.add_error("archivo", str(error))
            return self.form_invalid(form)
        return self._terminar(modelo)


class DescargarDEMView(_FormularioDeParcelaMixin, FormView):
    form_class = DescargarDEMForm
    template_name = "terreno/descargar.html"

    def form_valid(self, form):
        try:
            modelo = servicios.descargar_dem_opentopography(
                form.cleaned_data["parcela"],
                nombre=form.cleaned_data["nombre"] or None,
                refrescar=form.cleaned_data["refrescar"],
            )
        except servicios.FaltaLlave:
            form.add_error(
                None,
                "El servidor no tiene configurada la llave de OpenTopography. "
                "Avisa a quien administra la plataforma.",
            )
        except servicios.FuenteNoDisponible as error:
            logger.warning("Descarga de OpenTopography fallida: %s", error)
            form.add_error(
                None,
                "OpenTopography no entregó el DEM (puede estar caído, sin datos para esa "
                "zona o con el límite diario agotado). Inténtalo más tarde o importa un GeoTIFF.",
            )
        except ValueError as error:
            # ImportacionInvalida, ParcelaSinPoligono o un recuadro inválido
            form.add_error(None, str(error))
        else:
            return self._terminar(modelo)
        return self.form_invalid(form)


class GenerarDesdePuntosView(_FormularioDeParcelaMixin, FormView):
    """Botón "Generar DEM desde puntos": interpola los puntos de la parcela (RF-02.3)."""

    form_class = GenerarDesdePuntosForm
    template_name = "terreno/generar.html"

    def form_valid(self, form):
        try:
            modelo = analisis.generar_desde_puntos(
                form.cleaned_data["parcela"],
                paso_m=form.cleaned_data["paso_m"],
                nombre=form.cleaned_data["nombre"] or None,
            )
        except ValueError as error:  # DatosInsuficientes o un tamaño de celda inválido
            form.add_error(None, str(error))
            return self.form_invalid(form)
        return self._terminar(modelo)
