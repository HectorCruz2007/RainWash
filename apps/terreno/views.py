import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from apps.cuentas.permisos import PuedeRegistrarMixin, exigir_edicion
from apps.parcelas.activa import CLAVE_SESION

from . import analisis, servicios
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
        contexto["puede_editar"] = self.request.user.puede_editar(
            self.object.parcela.propietario_id
        )
        contexto["form_analisis"] = AnalizarForm(
            initial={"umbral_celdas": analisis.umbral_sugerido(self.object)}
        )
        if contexto["analisis"]:
            contexto["datos_mapa"] = {
                "parcela": self.object.parcela.geometria,
                "rutas": contexto["analisis"].rutas,
            }
        return contexto


class AnalizarView(LoginRequiredMixin, View):
    """Calcula el análisis topográfico de un DEM (RF-05) y vuelve a su página."""

    def post(self, request, pk):
        modelo = get_object_or_404(ModeloElevacion.objects.visibles_para(request.user), pk=pk)
        exigir_edicion(request.user, modelo.parcela.propietario_id)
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


class _FormularioDeParcelaMixin(LoginRequiredMixin, PuedeRegistrarMixin):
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
