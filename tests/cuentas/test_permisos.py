"""Matriz de permisos por rol (RF-11.3) aplicada en parcelas, suelos y lluvia."""

import json

import pytest
from django.urls import reverse

from apps.cuentas.models import Rol
from apps.lluvia.models import Estacion
from apps.parcelas.models import Parcela

pytestmark = pytest.mark.django_db

CUADRADO = {
    "type": "Polygon",
    "coordinates": [[[-99.0, 19.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.001],
                     [-99.0, 19.0]]],
}


@pytest.fixture
def usuarios(django_user_model):
    return {rol: django_user_model.objects.create_user(rol, rol=rol) for rol in Rol.values}


@pytest.fixture
def parcela_del_productor(usuarios):
    return Parcela.objects.create(
        nombre="El Encino", propietario=usuarios[Rol.PRODUCTOR], geometria=CUADRADO
    )


@pytest.mark.parametrize(
    "rol, ve_todo, registra, edita_todo",
    [
        (Rol.ADMINISTRADOR, True, True, True),
        (Rol.TECNICO, True, True, True),
        (Rol.ANALISTA, True, False, False),
        (Rol.PRODUCTOR, False, True, False),
        (Rol.CONSULTA, True, False, False),
    ],
)
def test_matriz_de_permisos(usuarios, rol, ve_todo, registra, edita_todo):
    usuario = usuarios[rol]
    assert (usuario.ve_todo, usuario.puede_registrar, usuario.edita_todo) == (
        ve_todo, registra, edita_todo
    )


def test_el_productor_edita_solo_lo_suyo(usuarios):
    productor = usuarios[Rol.PRODUCTOR]
    assert productor.puede_editar(productor.pk)
    assert not productor.puede_editar(usuarios[Rol.TECNICO].pk)


@pytest.mark.parametrize("rol", [Rol.ANALISTA, Rol.CONSULTA])
def test_los_roles_de_consulta_ven_pero_no_modifican(client, usuarios, parcela_del_productor, rol):
    client.force_login(usuarios[rol])
    detalle = client.get(parcela_del_productor.get_absolute_url())
    assert detalle.status_code == 200
    assert not detalle.context["puede_editar"]
    assert "Editar parcela" not in detalle.content.decode()
    assert detalle.context["mapa"]["puntos"] == []

    pk = parcela_del_productor.pk
    for url in [reverse("parcelas:crear"), reverse("parcelas:editar", args=[pk]),
                reverse("parcelas:borrar", args=[pk]), reverse("parcelas:crear_punto", args=[pk]),
                reverse("suelos:nuevo"), reverse("lluvia:nueva_estacion"),
                reverse("lluvia:nuevo_evento"), reverse("lluvia:importar_eventos")]:
        assert client.get(url).status_code == 403, url
    assert client.post(reverse("parcelas:borrar", args=[pk])).status_code == 403
    assert Parcela.objects.filter(pk=pk).exists()


def test_el_tecnico_registra_una_parcela_a_nombre_del_productor(client, usuarios):
    client.force_login(usuarios[Rol.TECNICO])
    productor = usuarios[Rol.PRODUCTOR]
    client.post(reverse("parcelas:crear"), {
        "nombre": "La Loma", "geometria": json.dumps(CUADRADO), "propietario": productor.pk,
    })
    assert Parcela.objects.get(nombre="La Loma").propietario == productor


def test_el_tecnico_edita_parcelas_ajenas(client, usuarios, parcela_del_productor):
    client.force_login(usuarios[Rol.TECNICO])
    url = reverse("parcelas:editar", args=[parcela_del_productor.pk])
    assert client.get(url).status_code == 200


def test_el_productor_no_ve_el_selector_de_propietario(client, usuarios):
    client.force_login(usuarios[Rol.PRODUCTOR])
    formulario = client.get(reverse("parcelas:crear")).context["form"]
    assert "propietario" not in formulario.fields


def test_el_productor_no_puede_ligar_su_estacion_a_una_parcela_ajena(client, usuarios):
    ajena = Parcela.objects.create(nombre="Ajena", propietario=usuarios[Rol.TECNICO])
    client.force_login(usuarios[Rol.PRODUCTOR])
    respuesta = client.post(reverse("lluvia:nueva_estacion"), {
        "nombre": "Mía", "parcela": ajena.pk, "latitud": "19", "longitud": "-99",
        "origen": "manual",
    })
    assert "parcela" in respuesta.context["form"].errors
    assert not Estacion.objects.exists()


def test_la_pagina_de_roles_explica_cada_rol(client, usuarios):
    client.force_login(usuarios[Rol.CONSULTA])
    respuesta = client.get(reverse("roles"))
    assert len(respuesta.context["roles"]) == 5
    assert "Técnico agrícola" in respuesta.content.decode()
