"""Comprobaciones de permisos por rol (RF-11.3) para usar en las vistas.

La matriz de permisos está en apps/cuentas/models.py (ROLES_QUE_...); aquí solo se
traduce a lo que necesitan las vistas.
"""

from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied


class PuedeRegistrarMixin(UserPassesTestMixin):
    """Para vistas que crean datos: solo administrador, técnico y productor.

    Un visitante sin sesión va al inicio de sesión; un usuario sin permiso recibe 403.
    """

    def test_func(self):
        return self.request.user.puede_registrar


class PuedeAnalizarMixin(UserPassesTestMixin):
    """Para vistas que procesan el terreno o simulan: también el analista hidrológico."""

    def test_func(self):
        return self.request.user.puede_analizar


class SoloAdministradorMixin(UserPassesTestMixin):
    """Para vistas de administración de usuarios."""

    def test_func(self):
        return self.request.user.es_administrador


def exigir_edicion(usuario, propietario_id):
    """Lanza 403 si el usuario no puede modificar un dato de ese propietario."""
    if not usuario.puede_editar(propietario_id):
        raise PermissionDenied("Tu rol no permite modificar este dato.")


def exigir_analisis(usuario, propietario_id):
    """Lanza 403 si el usuario no puede procesar ni simular sobre datos de ese propietario."""
    if not usuario.puede_analizar_de(propietario_id):
        raise PermissionDenied("Tu rol no permite procesar este dato.")
