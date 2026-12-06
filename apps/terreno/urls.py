from django.urls import path

from apps.terreno import views_riesgo

from . import views

app_name = "terreno"

urlpatterns = [
    path("", views.ModeloElevacionListView.as_view(), name="lista"),
    path("importar/", views.ImportarGeoTIFFView.as_view(), name="importar"),
    path("descargar/", views.DescargarDEMView.as_view(), name="descargar"),
    path("generar/", views.GenerarDesdePuntosView.as_view(), name="generar"),
    path("<int:pk>/", views.ModeloElevacionDetailView.as_view(), name="detalle"),
    path("<int:pk>/analizar/", views.AnalizarView.as_view(), name="analizar"),
    path("<int:pk>/3d/", views.Visor3DView.as_view(), name="visor3d"),
    path("<int:pk>/mapa/<slug:variable>.png", views.MapaPNGView.as_view(), name="mapa"),
    path(
        "<int:pk>/susceptibilidad/",
        views_riesgo.SusceptibilidadView.as_view(),
        name="susceptibilidad",
    ),
    path(
        "<int:pk>/mapa/<slug:variable>/exportar/",
        views.ExportarMapaView.as_view(),
        name="exportar_mapa",
    ),
]
