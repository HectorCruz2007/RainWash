from django.urls import path

from . import views

app_name = "escenarios"

urlpatterns = [
    path("", views.ListaEscenarios.as_view(), name="lista"),
    path("generar/", views.GenerarEscenario.as_view(), name="generar"),
    path("nuevo/", views.CrearEscenario.as_view(), name="nuevo"),
    path("<int:pk>/", views.DetalleEscenario.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.EditarEscenario.as_view(), name="editar"),
    path("<int:pk>/borrar/", views.BorrarEscenario.as_view(), name="borrar"),
    path("periodos/", views.CompararPeriodos.as_view(), name="periodos"),
    path("periodos/nuevo/", views.CrearPeriodo.as_view(), name="periodo_nuevo"),
    path("periodos/<int:pk>/editar/", views.EditarPeriodo.as_view(), name="periodo_editar"),
    path("periodos/<int:pk>/borrar/", views.BorrarPeriodo.as_view(), name="periodo_borrar"),
]
