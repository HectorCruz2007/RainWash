from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import render
from django.views import View

from . import excel, pdf
from .forms import FiltroPrecipitacionForm
from .precipitacion import reporte_precipitacion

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


class ReportePrecipitacionView(LoginRequiredMixin, View):
    """Filtra por estación y fechas; muestra la vista previa o descarga PDF/Excel."""

    def get(self, request):
        form = FiltroPrecipitacionForm(
            request.GET if "estacion" in request.GET else None, usuario=request.user
        )
        reporte = None
        if form.is_bound and form.is_valid():
            datos = form.cleaned_data
            reporte = reporte_precipitacion(
                datos["estacion"],
                datos["desde"],
                datos["hasta"],
                generado_por=request.user.get_username(),
            )
            formato = request.GET.get("formato")
            if formato in EXPORTADORES:
                return descargar(reporte, formato)
        return render(request, "reportes/precipitacion.html", {"form": form, "reporte": reporte})
