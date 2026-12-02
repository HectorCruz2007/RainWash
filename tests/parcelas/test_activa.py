"""Parcela activa (RF-01.9)."""

import pytest
from django.urls import reverse

from apps.cuentas.models import Rol
from apps.parcelas.models import Parcela

pytestmark = pytest.mark.django_db


@pytest.fixture
def ana(django_user_model):
    return django_user_model.objects.create_user("ana", rol=Rol.PRODUCTOR)


@pytest.fixture
def parcela(ana):
    return Parcela.objects.create(nombre="El Encino", propietario=ana)


@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def elegir(cliente, parcela_pk, siguiente="/suelos/"):
    return cliente.post(reverse("parcelas:elegir_activa"),
                        {"parcela": parcela_pk, "siguiente": siguiente})


def test_elegir_la_parcela_activa_y_volver_a_la_pagina(cliente, parcela):
    respuesta = elegir(cliente, parcela.pk)
    assert respuesta.url == "/suelos/"
    pagina = cliente.get(reverse("parcelas:lista"))
    assert pagina.context["parcela_activa"] == parcela
    assert "Activa" in pagina.content.decode()


def test_quitar_la_parcela_activa(cliente, parcela):
    elegir(cliente, parcela.pk)
    elegir(cliente, "")
    assert cliente.get(reverse("parcelas:lista")).context["parcela_activa"] is None


def test_no_se_puede_activar_una_parcela_ajena(cliente, django_user_model):
    luis = django_user_model.objects.create_user("luis", rol=Rol.PRODUCTOR)
    ajena = Parcela.objects.create(nombre="Ajena", propietario=luis)
    assert elegir(cliente, ajena.pk).status_code == 404


def test_no_redirige_a_otro_sitio(cliente, parcela):
    respuesta = elegir(cliente, parcela.pk, siguiente="https://ejemplo.com/")
    assert respuesta.url == reverse("parcelas:lista")


def test_si_la_parcela_se_borra_deja_de_estar_activa(cliente, parcela):
    elegir(cliente, parcela.pk)
    parcela.delete()
    assert cliente.get(reverse("parcelas:lista")).context["parcela_activa"] is None


def test_la_parcela_activa_es_el_valor_inicial_de_suelos_y_estaciones(cliente, parcela):
    elegir(cliente, parcela.pk)
    suelo = cliente.get(reverse("suelos:nuevo")).context["form"]
    estacion = cliente.get(reverse("lluvia:nueva_estacion")).context["form"]
    assert suelo["parcela"].value() == parcela.pk
    assert estacion["parcela"].value() == parcela.pk


def test_el_selector_de_la_barra_lista_las_parcelas_visibles(cliente, parcela):
    html = cliente.get(reverse("inicio")).content.decode()
    assert 'id="parcela-activa"' in html
    assert "El Encino" in html
