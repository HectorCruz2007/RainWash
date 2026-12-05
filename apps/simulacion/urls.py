from django.urls import path

from . import views

app_name = "simulacion"

urlpatterns = [
    path("", views.SimulacionListView.as_view(), name="lista"),
    path("nueva/", views.SimulacionCreateView.as_view(), name="nueva"),
    path("escenarios/", views.EscenariosEventoView.as_view(), name="escenarios"),
    path("comparar/", views.SimulacionCompararView.as_view(), name="comparar"),
    path("<int:pk>/", views.SimulacionDetailView.as_view(), name="detalle"),
]
