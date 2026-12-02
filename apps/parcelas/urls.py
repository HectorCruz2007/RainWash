from django.urls import path

from . import activa, views

app_name = "parcelas"

urlpatterns = [
    path("", views.ListaParcelas.as_view(), name="lista"),
    path("nueva/", views.CrearParcela.as_view(), name="crear"),
    path("activa/", activa.ElegirParcelaActiva.as_view(), name="elegir_activa"),
    path("<int:pk>/", views.DetalleParcela.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.EditarParcela.as_view(), name="editar"),
    path("<int:pk>/borrar/", views.BorrarParcela.as_view(), name="borrar"),
    path("<int:parcela_pk>/puntos/nuevo/", views.CrearPunto.as_view(), name="crear_punto"),
    path("<int:parcela_pk>/importar/", views.ImportarArchivo.as_view(), name="importar"),
    path(
        "<int:parcela_pk>/puntos/<int:pk>/editar/",
        views.EditarPunto.as_view(),
        name="editar_punto",
    ),
    path(
        "<int:parcela_pk>/puntos/<int:pk>/borrar/",
        views.BorrarPunto.as_view(),
        name="borrar_punto",
    ),
]
