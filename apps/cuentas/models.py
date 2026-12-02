"""Usuarios de la plataforma y sus roles (RF-11)."""

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Rol(models.TextChoices):
    """Los cinco tipos de usuario que define el documento del proyecto."""

    ADMINISTRADOR = "administrador", "Administrador"
    TECNICO = "tecnico", "Técnico agrícola"
    ANALISTA = "analista", "Analista hidrológico"
    PRODUCTOR = "productor", "Productor agrícola"
    CONSULTA = "consulta", "Usuario de consulta"


# Matriz de permisos por rol (RF-11.3). Las vistas de parcelas, suelos y lluvia la
# consultan a través de las propiedades de Usuario; no hay que repetirla en ningún lado.
ROLES_QUE_VEN_TODO = {Rol.ADMINISTRADOR, Rol.TECNICO, Rol.ANALISTA, Rol.CONSULTA}
ROLES_QUE_EDITAN_TODO = {Rol.ADMINISTRADOR, Rol.TECNICO}
ROLES_QUE_REGISTRAN = ROLES_QUE_EDITAN_TODO | {Rol.PRODUCTOR}

# Lo mismo en palabras, para la página de roles y permisos.
DESCRIPCION_DE_ROLES = {
    Rol.ADMINISTRADOR: "Ve y edita todo, y administra usuarios, roles y contraseñas.",
    Rol.TECNICO: "Ve todo; registra y edita parcelas, suelos y lluvia de cualquier usuario.",
    Rol.ANALISTA: "Ve todo en modo de consulta; procesa el terreno y ejecuta simulaciones.",
    Rol.PRODUCTOR: "Ve, registra y edita solo sus propias parcelas, suelos y lluvia.",
    Rol.CONSULTA: "Ve mapas, datos y resultados de todos, sin modificar nada.",
}


class GestorUsuarios(UserManager):
    def create_superuser(self, username, email=None, password=None, **campos):
        campos.setdefault("rol", Rol.ADMINISTRADOR)
        return super().create_superuser(username, email, password, **campos)


class Usuario(AbstractUser):
    """Usuario de Django con un rol. Un usuario nuevo empieza con el rol de menor acceso."""

    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.CONSULTA)

    objects = GestorUsuarios()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    @property
    def es_administrador(self):
        return self.is_superuser or self.rol == Rol.ADMINISTRADOR

    @property
    def ve_todo(self):
        """Ve los datos de todos los usuarios; si no, solo los suyos."""
        return self.is_superuser or self.rol in ROLES_QUE_VEN_TODO

    @property
    def edita_todo(self):
        """Edita los datos de cualquier usuario."""
        return self.is_superuser or self.rol in ROLES_QUE_EDITAN_TODO

    @property
    def puede_registrar(self):
        """Puede crear parcelas, suelos, estaciones y eventos de lluvia."""
        return self.is_superuser or self.rol in ROLES_QUE_REGISTRAN

    def puede_editar(self, propietario_id):
        """Puede modificar un dato cuyo dueño es el usuario con ese id."""
        return self.edita_todo or (self.puede_registrar and propietario_id == self.pk)
