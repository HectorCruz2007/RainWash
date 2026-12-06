from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import render
from django.views import View
from django.views.generic import TemplateView

from apps.comun.plotly import URL_PLOTLY_JS
from apps.simulacion.models import Simulacion

from . import excel, flujo, pdf, susceptibilidad, terreno, volumen
from .forms import (
    FiltroFlujoForm,
    FiltroPrecipitacionForm,
    FiltroTerrenoForm,
    FiltroVolumenForm,
)
from .precipitacion import reporte_precipitacion
from .vista_previa import graficas_html, imagenes_html

# Formato pedido en ?formato= -> (exportador, tipo MIME, extensión).
EXPORTADORES = {
    "pdf": (pdf.exportar, "application/pdf", "pdf"),
    "xlsx": (
        excel.exportar,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xlsx",
    ),
}


def descargar(reporte, formato):
    exportar, tipo, extension = EXPORTADORES[formato]
    respuesta = HttpResponse(exportar(reporte), content_type=tipo)
    respuesta["Content-Disposition"] = (
        f'attachment; filename="{reporte.nombre_archivo}.{extension}"'
    )
    return respuesta


class IndiceReportes(LoginRequiredMixin, TemplateView):
    template_name = "reportes/indice.html"


class VistaDeReporte(LoginRequiredMixin, View):
    """Filtra con un formulario; muestra la vista previa o descarga PDF/Excel (RF-10.8).

    Cada reporte define su formulario, el campo que indica que ya se filtró, su
    título y cómo armar el Reporte con los datos limpios.
    """

    form_class = None
    campo_requerido = None
    titulo = ""
    template_name = "reportes/reporte.html"

    def construir(self, datos):
        raise NotImplementedError

    def get(self, request):
        filtrado = any(request.GET.get(campo) for campo in self.campos_que_filtran())
        form = self.form_class(request.GET if filtrado else None, usuario=request.user)
        reporte = None
        if form.is_bound and form.is_valid():
            reporte = self.construir(form.cleaned_data)
            formato = request.GET.get("formato")
            if formato in EXPORTADORES:
                return descargar(reporte, formato)
        contexto = {"form": form, "reporte": reporte, "titulo": self.titulo}
        if reporte is not None:
            contexto["graficas"] = graficas_html(reporte.graficas)
            contexto["imagenes"] = imagenes_html(reporte.imagenes)
            contexto["url_plotly"] = URL_PLOTLY_JS
        return render(request, self.template_name, contexto)

    def campos_que_filtran(self):
        return [self.campo_requerido]

    @property
    def usuario(self):
        return self.request.user.get_username()


class ReportePrecipitacionView(VistaDeReporte):
    """RF-10.3."""

    form_class = FiltroPrecipitacionForm
    campo_requerido = "estacion"
    titulo = "Reporte de precipitación"

    def construir(self, datos):
        return reporte_precipitacion(
            datos["estacion"], datos["desde"], datos["hasta"], generado_por=self.usuario
        )


class ReporteTopografiaView(VistaDeReporte):
    """RF-10.1."""

    form_class = FiltroTerrenoForm
    campo_requerido = "modelo"
    titulo = "Reporte topográfico"

    def construir(self, datos):
        return terreno.reporte_topografia(datos["modelo"], generado_por=self.usuario)


class ReportePendientesView(ReporteTopografiaView):
    """RF-10.2."""

    titulo = "Reporte de pendientes y elevaciones"

    def construir(self, datos):
        return terreno.reporte_pendientes(datos["modelo"], generado_por=self.usuario)


class ReporteFlujoView(VistaDeReporte):
    """RF-10.4."""

    form_class = FiltroFlujoForm
    campo_requerido = "modelo"
    titulo = "Reporte de dirección y acumulación del flujo"

    def construir(self, datos):
        modelo = datos["modelo"]
        return flujo.reporte_flujo(modelo, modelo.analisis.first(), generado_por=self.usuario)


class ReporteSusceptibilidadView(ReporteTopografiaView):
    """RF-10.6, RF-08.10."""

    titulo = "Reporte de zonas susceptibles a inundación y erosión"

    def construir(self, datos):
        return susceptibilidad.reporte_susceptibilidad(
            datos["modelo"], self.request.user, generado_por=self.usuario
        )


class ReporteVolumenView(VistaDeReporte):
    """RF-10.5: de un escenario, o de las simulaciones de una parcela en un periodo."""

    form_class = FiltroVolumenForm
    titulo = "Reporte de volumen escurrido"

    def campos_que_filtran(self):
        return ["escenario", "parcela"]

    def construir(self, datos):
        if datos["escenario"]:
            return volumen.reporte_de_escenario(datos["escenario"], generado_por=self.usuario)
        simulaciones = Simulacion.objects.filter(parcela=datos["parcela"]).order_by("creado")
        if datos["desde"]:
            simulaciones = simulaciones.filter(creado__date__gte=datos["desde"])
        if datos["hasta"]:
            simulaciones = simulaciones.filter(creado__date__lte=datos["hasta"])
        return volumen.reporte_de_parcela(
            datos["parcela"],
            simulaciones.select_related("parcela"),
            datos["desde"],
            datos["hasta"],
            generado_por=self.usuario,
        )
