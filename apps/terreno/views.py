import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.views.generic import DetailView, FormView, ListView

from apps.cuentas.permisos import PuedeRegistrarMixin
from apps.parcelas.activa import CLAVE_SESION

from . import servicios
from .forms import DescargarDEMForm, ImportarGeoTIFFForm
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
        return contexto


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
    