"""Administración de usuarios, roles y contraseñas (RF-11.2, RF-11.3)."""

from django.contrib import messages
from django.contrib.auth import views as vistas_auth
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import CreateView, FormView, ListView, TemplateView, UpdateView

from apps.comun.forms import BootstrapMixin

from .forms import EditarUsuarioForm, NuevoUsuarioForm
from .models import (
    DESCRIPCION_DE_ROLES,
    ROLES_QUE_ANALIZAN_TODO,
    ROLES_QUE_EDITAN_TODO,
    ROLES_QUE_REGISTRAN,
    ROLES_QUE_VEN_TODO,
    Rol,
    Usuario,
)
from .permisos import SoloAdministradorMixin


class AdministracionMixin(LoginRequiredMixin, SoloAdministradorMixin):
    success_url = reverse_lazy("usuarios")


class ListaUsuarios(AdministracionMixin, ListView):
    model = Usuario
    template_name = "cuentas/usuario_list.html"
    context_object_name = "usuarios"
    ordering = ["username"]


class CrearUsuario(AdministracionMixin, CreateView):
    form_class = NuevoUsuarioForm
    template_name = "cuentas/usuario_form.html"

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, f"Se creó el usuario «{self.object}».")
        return respuesta


class EditarUsuario(AdministracionMixin, UpdateView):
    model = Usuario
    form_class = EditarUsuarioForm
    template_name = "cuentas/usuario_form.html"
    context_object_name = "usuario_editado"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["editor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, f"Se guardaron los cambios de «{self.object}».")
        return respuesta


class ContrasenaForm(BootstrapMixin, SetPasswordForm):
    pass


class CambiarContrasenaDeUsuario(AdministracionMixin, FormView):
    """El administrador asigna una contraseña nueva, por ejemplo si alguien la olvidó."""

    form_class = ContrasenaForm
    template_name = "cuentas/contrasena_form.html"

    def usuario(self):
        return get_object_or_404(Usuario, pk=self.kwargs["pk"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.usuario()
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["usuario_editado"] = self.usuario()
        return contexto

    def form_valid(self, form):
        form.save()
        messages.success(self.request, f"Se cambió la contraseña de «{form.user}».")
        return super().form_valid(form)


class ContrasenaPropiaForm(BootstrapMixin, vistas_auth.PasswordChangeForm):
    pass


class CambiarMiContrasena(vistas_auth.PasswordChangeView):
    """Cada usuario cambia su propia contraseña; la sesión sigue abierta."""

    form_class = ContrasenaPropiaForm
    template_name = "cuentas/contrasena_form.html"
    success_url = reverse_lazy("inicio")

    def form_valid(self, form):
        messages.success(self.request, "Se cambió tu contraseña.")
        return super().form_valid(form)


class RolesYPermisos(LoginRequiredMixin, TemplateView):
    """Tabla de lo que puede hacer cada rol (RF-11.3)."""

    template_name = "cuentas/roles.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["roles"] = [
            {
                "nombre": rol.label,
                "descripcion": DESCRIPCION_DE_ROLES[rol],
                "ve_todo": rol in ROLES_QUE_VEN_TODO,
                "registra": rol in ROLES_QUE_REGISTRAN,
                "edita_todo": rol in ROLES_QUE_EDITAN_TODO,
                "analiza_todo": rol in ROLES_QUE_ANALIZAN_TODO,
                "analiza": rol in ROLES_QUE_ANALIZAN_TODO or rol in ROLES_QUE_REGISTRAN,
                "administra": rol == Rol.ADMINISTRADOR,
            }
            for rol in Rol
        ]
        return contexto
