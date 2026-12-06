from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("", views.IndiceReportes.as_view(), name="indice"),
    path("precipitacion/", views.ReportePrecipitacionView.as_view(), name="precipitacion"),
    path("topografia/", views.ReporteTopografiaView.as_view(), name="topografia"),
    path("pendientes/", views.ReportePendientesView.as_view(), name="pendientes"),
    path("flujo/", views.ReporteFlujoView.as_view(), name="flujo"),
    path("susceptibilidad/", views.ReporteSusceptibilidadView.as_view(), name="susceptibilidad"),
    path("volumen/", views.ReporteVolumenView.as_view(), name="volumen"),
]
