from django.urls import path

from . import views

app_name = "terreno"

urlpatterns = [
    path("", views.ModeloElevacionListView.as_view(), name="lista"),
    path("importar/", views.ImportarGeoTIFFView.as_view(), name="importar"),
    path("descargar/", views.DescargarDEMView.as_view(), name="descargar"),
    path("<int:pk>/", views.ModeloElevacionDetailView.as_view(), name="detalle"),
]
