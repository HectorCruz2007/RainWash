"""Sesión (RF-11.1), usuarios y contraseñas (RF-11.2) y roles (RF-11.3)."""

from django.contrib.auth import views as vistas_auth
from django.urls import path

from . import views

urlpatterns = [
    path("entrar/", vistas_auth.LoginView.as_view(), name="login"),
    path("salir/", vistas_auth.LogoutView.as_view(), name="logout"),
    path("contrasena/", views.CambiarMiContrasena.as_view(), name="mi_contrasena"),
    path("roles/", views.RolesYPermisos.as_view(), name="roles"),
    path("usuarios/", views.ListaUsuarios.as_view(), name="usuarios"),
    path("usuarios/nuevo/", views.CrearUsuario.as_view(), name="usuario_nuevo"),
    path("usuarios/<int:pk>/editar/", views.EditarUsuario.as_view(), name="usuario_editar"),
    path(
        "usuarios/<int:pk>/contrasena/",
        views.CambiarContrasenaDeUsuario.as_view(),
        name="usuario_contrasena",
    ),
]
