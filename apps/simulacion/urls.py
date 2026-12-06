from django.urls import path

from . import views

app_name = "simulacion"

urlpatterns = [
    path("", views.SimulacionListView.as_view(), name="lista"),
    path("nueva/", views.SimulacionCreateView.as_view(), name="nueva"),
    path("escenarios/", views.EscenariosEventoView.as_view(), name="escenarios"),
    path("comparar/", views.SimulacionCompararView.as_view(), name="comparar"),
    path("<int:pk>/", views.SimulacionDetailView.as_view(), name="detalle"),
    path("<int:pk>/mapa/", views.SimulacionMapaView.as_view(), name="mapa"),
    path(
        "<int:pk>/mapa/<slug:variable>.png",
        views.SimulacionMapaPNGView.as_view(),
        name="mapa_png",
    ),
    path("<int:pk>/3d/", views.SimulacionVisor3DView.as_view(), name="visor3d"),
]
