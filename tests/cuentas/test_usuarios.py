"""Administración de usuarios y contraseñas (RF-11.2) y asignación de roles (RF-11.3)."""

import pytest
from django.urls import reverse

from apps.cuentas.models import Rol, Usuario

pytestmark = pytest.mark.django_db

CLAVE = "Clave-segura-2026"


@pytest.fixture
def jefa(django_user_model):
    return django_user_model.objects.create_user("jefa", password=CLAVE, rol=Rol.ADMINISTRADOR)


@pytest.fixture
def ana(django_user_model):
    return django_user_model.objects.create_user("ana", password=CLAVE, rol=Rol.PRODUCTOR)


@pytest.fixture
def cliente_jefa(client, jefa):
    client.force_login(jefa)
    return client


@pytest.mark.parametrize("nombre", ["usuarios", "usuario_nuevo"])
def test_solo_el_administrador_gestiona_usuarios(client, ana, nombre):
    client.force_login(ana)
    assert client.get(reverse(nombre)).status_code == 403


def test_crear_un_usuario_con_su_rol(cliente_jefa):
    respuesta = cliente_jefa.post(reverse("usuario_nuevo"), {
        "username": "luis", "first_name": "Luis", "rol": Rol.TECNICO,
        "password1": CLAVE, "password2": CLAVE,
    })
    assert respuesta.url == reverse("usuarios")
    luis = Usuario.objects.get(username="luis")
    assert luis.rol == Rol.TECNICO
    assert luis.check_password(CLAVE)
    assert not luis.is_staff


def test_asignar_el_rol_de_administrador_da_acceso_al_panel(cliente_jefa, ana):
    cliente_jefa.post(reverse("usuario_editar", args=[ana.pk]), {
        "rol": Rol.ADMINISTRADOR, "is_active": "on",
    })
    ana.refresh_from_db()
    assert ana.rol == Rol.ADMINISTRADOR
    assert ana.is_staff


def test_desactivar_una_cuenta_impide_iniciar_sesion(client, cliente_jefa, ana):
    cliente_jefa.post(reverse("usuario_editar", args=[ana.pk]), {"rol": Rol.PRODUCTOR})
    ana.refresh_from_db()
    assert not ana.is_active
    client.logout()
    assert not client.login(username="ana", password=CLAVE)


def test_el_administrador_no_se_quita_el_acceso_a_si_mismo(cliente_jefa, jefa):
    respuesta = cliente_jefa.post(reverse("usuario_editar", args=[jefa.pk]), {
        "rol": Rol.CONSULTA,
    })
    errores = respuesta.context["form"].errors
    assert "rol" in errores and "is_active" in errores
    jefa.refresh_from_db()
    assert jefa.rol == Rol.ADMINISTRADOR and jefa.is_active


def test_el_administrador_asigna_una_contrasena_nueva(cliente_jefa, ana):
    nueva = "Otra-clave-2026"
    cliente_jefa.post(reverse("usuario_contrasena", args=[ana.pk]), {
        "new_password1": nueva, "new_password2": nueva,
    })
    ana.refresh_from_db()
    assert ana.check_password(nueva)


def test_cada_usuario_cambia_su_propia_contrasena(client, ana):
    client.force_login(ana)
    nueva = "Mi-clave-nueva-2026"
    respuesta = client.post(reverse("mi_contrasena"), {
        "old_password": CLAVE, "new_password1": nueva, "new_password2": nueva,
    })
    assert respuesta.url == reverse("inicio")
    ana.refresh_from_db()
    assert ana.check_password(nueva)
    # La sesión sigue abierta después del cambio.
    assert client.get(reverse("inicio")).status_code == 200


def test_las_paginas_de_usuarios_se_muestran(cliente_jefa, ana):
    for url in [reverse("usuarios"), reverse("usuario_nuevo"),
                reverse("usuario_editar", args=[ana.pk]),
                reverse("usuario_contrasena", args=[ana.pk]), reverse("mi_contrasena"),
                reverse("roles")]:
        assert cliente_jefa.get(url).status_code == 200, url
