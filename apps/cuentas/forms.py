"""Formularios para administrar usuarios y contraseñas (RF-11.2, RF-11.3)."""

from django import forms
from django.contrib.auth.forms import UserCreationForm

from apps.comun.forms import BootstrapMixin

from .models import Rol, Usuario


class DatosDeUsuarioMixin:
    """Mantiene el acceso al panel de Django en sintonía con el rol de administrador."""

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.is_staff = usuario.is_superuser or usuario.rol == Rol.ADMINISTRADOR
        if commit:
            usuario.save()
        return usuario


class NuevoUsuarioForm(DatosDeUsuarioMixin, BootstrapMixin, UserCreationForm):
    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "email", "rol"]


class EditarUsuarioForm(DatosDeUsuarioMixin, BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "email", "rol", "is_active"]
        labels = {"is_active": "Cuenta activa"}
        help_texts = {
            "is_active": "Una cuenta inactiva no puede iniciar sesión. Sus datos se conservan.",
        }

    def __init__(self, *args, editor, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor

    def clean(self):
        # Que el administrador no se quite el acceso a sí mismo por error.
        limpios = super().clean()
        if self.instance.pk == self.editor.pk:
            if limpios.get("is_active") is False:
                self.add_error("is_active", "No puedes desactivar tu propia cuenta.")
            if limpios.get("rol") != Rol.ADMINISTRADOR and not self.instance.is_superuser:
                self.add_error("rol", "No puedes quitarte el rol de administrador.")
        return limpios
