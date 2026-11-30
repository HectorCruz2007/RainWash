from django.urls import path

from . import views

app_name = "lluvia"

urlpatterns = [
    path("", views.EstacionListView.as_view(), name="estaciones"),
    path("nueva/", views.EstacionCreateView.as_view(), name="nueva_estacion"),
    path("<int:pk>/", views.EstacionDetailView.as_view(), name="detalle_estacion"),
    path("eventos/nuevo/", views.EventoCreateView.as_view(), name="nuevo_evento"),
    path("eventos/importar/", views.ImportarEventosView.as_view(), name="importar_eventos"),
    path(
        "<int:pk>/importar-openmeteo/",
        views.ImportarOpenMeteoView.as_view(),
        name="importar_openmeteo",
    ),
]
