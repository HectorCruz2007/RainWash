from django.urls import path

from . import views

app_name = "simulacion"

urlpatterns = [
    path("", views.SimulacionListView.as_view(), name="lista"),
    path("nueva/", views.SimulacionCreateView.as_view(), name="nueva"),
    path("<int:pk>/", views.SimulacionDetailView.as_view(), name="detalle"),
]
