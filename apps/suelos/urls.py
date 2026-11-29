from django.urls import path

from . import views

app_name = "suelos"

urlpatterns = [
    path("", views.SueloListView.as_view(), name="lista"),
    path("nuevo/", views.SueloCreateView.as_view(), name="nuevo"),
    path("<int:pk>/", views.SueloDetailView.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.SueloUpdateView.as_view(), name="editar"),
]
