from django.urls import path

from . import views

urlpatterns = [
    path("respaldos/", views.Respaldos.as_view(), name="respaldos"),
    path(
        "respaldos/<str:nombre>",
        views.DescargarRespaldo.as_view(),
        name="descargar_respaldo",
    ),
]
