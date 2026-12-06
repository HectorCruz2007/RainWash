"""El analista hidrológico procesa el terreno y simula sobre cualquier parcela, pero no
modifica los datos de campo (sección 3 del documento: "procesa información topográfica,
ejecuta simulaciones y genera mapas de escurrimiento")."""

import numpy as np
import pytest
from django.urls import reverse

from apps.comun.models import Origen
from apps.escenarios.models import Escenario
from apps.parcelas.models import Parcela
from apps.simulacion.models import Simulacion
from apps.terreno.models import AnalisisTopografico, ModeloElevacion
from motor.grid import Grid

from ..escenarios.datos import crear_parcela

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def datos(django_user_model):
    productor = django_user_model.objects.create_user("ana", password="x", rol="productor")
    return crear_parcela(productor)


@pytest.fixture
def analista(client, django_user_model):
    usuario = django_user_model.objects.create_user("hidro", password="x", rol="analista")
    client.force_login(usuario)
    return usuario


def test_permisos_del_rol(analista):
    assert analista.analiza_todo and analista.puede_analizar
    assert analista.puede_analizar_de(propietario_id=12345)
    assert not analista.puede_registrar and not analista.puede_editar(12345)


def test_analiza_el_terreno_de_otra_persona(client, analista, datos):
    modelo = datos[1]
    respuesta = client.post(reverse("terreno:analizar", args=[modelo.pk]), {"umbral_celdas": "5"})
    assert respuesta.status_code == 302
    assert AnalisisTopografico.objects.filter(modelo_elevacion=modelo).exists()
    pagina = client.get(reverse("terreno:detalle", args=[modelo.pk]))
    assert pagina.context["puede_editar"]


def test_importa_un_dem_para_otra_parcela(client, analista, datos):
    formulario = client.get(reverse("terreno:importar")).context["form"]
    assert datos[0] in formulario.fields["parcela"].queryset


def test_genera_escenarios_y_simulaciones(client, analista, datos):
    parcela, modelo, suelo, _ = datos
    respuesta = client.post(
        reverse("escenarios:generar"),
        {
            "parcela": parcela.pk, "nombre": "Del analista", "modelo_elevacion": modelo.pk,
            "suelo": suelo.pk, "modo": "lista", "lluvias": "20, 60", "duracion_horas": "1",
        },
    )
    assert respuesta.status_code == 302
    assert Escenario.objects.get().simulaciones.count() == 2
    assert Simulacion.objects.count() == 2
    escenario = Escenario.objects.get()
    assert client.get(reverse("escenarios:editar", args=[escenario.pk])).status_code == 200


def test_no_modifica_datos_de_campo(client, analista, datos):
    parcela, _, suelo, _ = datos
    assert client.get(reverse("parcelas:crear")).status_code == 403
    assert client.get(reverse("parcelas:editar", args=[parcela.pk])).status_code == 403
    assert client.get(reverse("suelos:nuevo")).status_code == 403
    assert client.get(reverse("suelos:editar", args=[suelo.pk])).status_code == 403
    assert client.get(reverse("lluvia:nueva_estacion")).status_code == 403


def test_consulta_sigue_sin_poder_analizar(client, django_user_model, datos):
    lector = django_user_model.objects.create_user("lector", password="x", rol="consulta")
    client.force_login(lector)
    assert client.post(reverse("terreno:analizar", args=[datos[1].pk])).status_code == 403
    assert client.get(reverse("escenarios:generar")).status_code == 403
    assert client.get(reverse("simulacion:nueva")).status_code == 403


def test_productor_solo_analiza_lo_suyo(client, django_user_model, datos):
    otro = django_user_model.objects.create_user("beto", password="x", rol="productor")
    propia = Parcela.objects.create(nombre="Mía", propietario=otro)
    x, y = np.meshgrid(np.arange(5.0), np.arange(5.0))
    ModeloElevacion.desde_grid(Grid(x + y, 1, 1), propia, "Mío", origen=Origen.CALCULADO).save()
    client.force_login(otro)
    formulario = client.get(reverse("terreno:importar")).context["form"]
    assert list(formulario.fields["parcela"].queryset) == [propia]
    assert client.post(reverse("terreno:analizar", args=[datos[1].pk])).status_code == 404


def test_pagina_de_roles(client, analista):
    contenido = client.get(reverse("roles")).content.decode()
    assert "Procesa terreno y simula" in contenido and "Sí, de todos" in contenido
