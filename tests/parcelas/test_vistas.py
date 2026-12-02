import json

import pytest
from django.urls import reverse

from apps.cuentas.models import Rol
from apps.parcelas.models import Parcela, Punto

pytestmark = pytest.mark.django_db

CUADRADO = {
    "type": "Polygon",
    "coordinates": [[[-99.0, 19.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.001],
                     [-99.0, 19.0]]],
}


@pytest.fixture
def ana(django_user_model):
    return django_user_model.objects.create_user("ana", rol=Rol.PRODUCTOR)


@pytest.fixture
def luis(django_user_model):
    return django_user_model.objects.create_user("luis", rol=Rol.PRODUCTOR)


@pytest.fixture
def parcela(ana):
    return Parcela.objects.create(nombre="El Encino", propietario=ana, geometria=CUADRADO)


@pytest.fixture
def cliente_ana(client, ana):
    client.force_login(ana)
    return client


def datos_parcela(**cambios):
    datos = {"nombre": "La Loma", "descripcion": "Maíz de temporal",
             "superficie_declarada_ha": "1.2", "geometria": json.dumps(CUADRADO)}
    datos.update(cambios)
    return datos


# --- Acceso ---


@pytest.mark.parametrize("nombre", ["parcelas:lista", "parcelas:crear"])
def test_las_paginas_piden_iniciar_sesion(client, nombre):
    respuesta = client.get(reverse(nombre))
    assert respuesta.status_code == 302
    assert respuesta.url.startswith(reverse("login"))


def test_la_lista_muestra_solo_las_parcelas_del_usuario(cliente_ana, parcela, luis):
    Parcela.objects.create(nombre="Ajena", propietario=luis, geometria=CUADRADO)
    respuesta = cliente_ana.get(reverse("parcelas:lista"))
    assert list(respuesta.context["parcelas"]) == [parcela]
    mapa = respuesta.context["mapa"]
    assert [f["properties"]["nombre"] for f in mapa["features"]] == ["El Encino"]
    assert not respuesta.context["muestra_propietario"]


def test_el_administrador_ve_todas_con_su_propietario(client, django_user_model, parcela, luis):
    Parcela.objects.create(nombre="Ajena", propietario=luis)
    client.force_login(django_user_model.objects.create_user("jefa", rol=Rol.ADMINISTRADOR))
    respuesta = client.get(reverse("parcelas:lista"))
    assert len(respuesta.context["parcelas"]) == 2
    assert respuesta.context["muestra_propietario"]


@pytest.mark.parametrize(
    "nombre, argumentos",
    [
        ("parcelas:detalle", lambda p: [p.pk]),
        ("parcelas:editar", lambda p: [p.pk]),
        ("parcelas:borrar", lambda p: [p.pk]),
        ("parcelas:crear_punto", lambda p: [p.pk]),
    ],
)
def test_la_parcela_de_otro_usuario_no_existe_para_mi(client, luis, parcela, nombre, argumentos):
    client.force_login(luis)
    assert client.get(reverse(nombre, args=argumentos(parcela))).status_code == 404


# --- Parcelas ---


def test_registrar_una_parcela_calcula_su_superficie(cliente_ana, ana):
    respuesta = cliente_ana.post(reverse("parcelas:crear"), datos_parcela())
    parcela = Parcela.objects.get(nombre="La Loma")
    assert respuesta.url == parcela.get_absolute_url()
    assert parcela.propietario == ana
    assert parcela.superficie_calculada_ha == pytest.approx(1.1, abs=0.1)


def test_la_parcela_se_puede_registrar_sin_poligono(cliente_ana):
    cliente_ana.post(reverse("parcelas:crear"), datos_parcela(geometria=""))
    assert Parcela.objects.get(nombre="La Loma").geometria is None


def test_un_poligono_invalido_se_explica_en_el_formulario(cliente_ana):
    moño = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    datos = datos_parcela(geometria=json.dumps(moño))
    respuesta = cliente_ana.post(reverse("parcelas:crear"), datos)
    assert respuesta.status_code == 200
    assert "se cruza consigo mismo" in respuesta.content.decode()
    assert not Parcela.objects.exists()


def test_no_se_repite_el_nombre_de_una_parcela_propia(cliente_ana, parcela):
    respuesta = cliente_ana.post(reverse("parcelas:crear"), datos_parcela(nombre="el encino"))
    assert respuesta.context["form"].errors["nombre"] == ["Ya tienes una parcela con ese nombre."]


def test_editar_conserva_el_nombre_y_recalcula_la_superficie(cliente_ana, parcela):
    grande = {"type": "Polygon", "coordinates": [[[-99.0, 19.0], [-98.998, 19.0],
                                                  [-98.998, 19.002], [-99.0, 19.002],
                                                  [-99.0, 19.0]]]}
    antes = parcela.superficie_calculada_ha
    url = reverse("parcelas:editar", args=[parcela.pk])
    cliente_ana.post(url, datos_parcela(nombre="El Encino", geometria=json.dumps(grande)))
    parcela.refresh_from_db()
    # Lados del doble de largo: cuatro veces la superficie.
    assert parcela.superficie_calculada_ha == pytest.approx(4 * antes, rel=1e-3)


def test_el_administrador_edita_sin_quitarle_la_parcela_al_dueno(client, django_user_model,
                                                                  parcela, ana):
    client.force_login(django_user_model.objects.create_user("jefa", rol=Rol.ADMINISTRADOR))
    # El administrador ve el selector de propietario, que viene con el dueño actual.
    formulario = client.get(reverse("parcelas:editar", args=[parcela.pk])).context["form"]
    assert formulario["propietario"].value() == ana.pk
    datos = datos_parcela(nombre="Renombrada", propietario=ana.pk)
    client.post(reverse("parcelas:editar", args=[parcela.pk]), datos)
    parcela.refresh_from_db()
    assert parcela.nombre == "Renombrada"
    assert parcela.propietario == ana


def test_borrar_una_parcela(cliente_ana, parcela):
    respuesta = cliente_ana.post(reverse("parcelas:borrar", args=[parcela.pk]))
    assert respuesta.url == reverse("parcelas:lista")
    assert not Parcela.objects.exists()


def test_las_paginas_de_parcelas_se_muestran(cliente_ana, parcela):
    Punto.objects.create(parcela=parcela, latitud=19.0005, longitud=-98.9995, elevacion_msnm=2240)
    for url in [reverse("parcelas:lista"), reverse("parcelas:crear"),
                reverse("parcelas:detalle", args=[parcela.pk]),
                reverse("parcelas:editar", args=[parcela.pk]),
                reverse("parcelas:borrar", args=[parcela.pk])]:
        assert cliente_ana.get(url).status_code == 200, url


# --- Puntos ---


def test_agregar_un_punto_dentro_de_la_parcela(cliente_ana, parcela):
    url = reverse("parcelas:crear_punto", args=[parcela.pk])
    respuesta = cliente_ana.post(url, {"latitud": "19.0005", "longitud": "-98.9995",
                                       "elevacion_msnm": "2240.5"}, follow=True)
    punto = parcela.puntos.get()
    assert punto.elevacion_msnm == 2240.5
    assert respuesta.redirect_chain[-1][0] == parcela.get_absolute_url()
    mensajes = [str(m) for m in respuesta.context["messages"]]
    assert not any("fuera del polígono" in m for m in mensajes)
    assert respuesta.context["mapa"]["puntos"][0]["dentro"] is True


def test_un_punto_fuera_se_guarda_con_aviso(cliente_ana, parcela):
    url = reverse("parcelas:crear_punto", args=[parcela.pk])
    respuesta = cliente_ana.post(url, {"latitud": "19.01", "longitud": "-98.9995",
                                       "elevacion_msnm": "2250"}, follow=True)
    assert parcela.puntos.count() == 1
    assert any("fuera del polígono" in str(m) for m in respuesta.context["messages"])


def test_un_punto_imposible_muestra_el_error(cliente_ana, parcela):
    url = reverse("parcelas:crear_punto", args=[parcela.pk])
    respuesta = cliente_ana.post(url, {"latitud": "95", "longitud": "-99", "elevacion_msnm": "10"})
    assert respuesta.status_code == 200
    assert "latitud" in respuesta.context["form"].errors
    assert "is-invalid" in respuesta.content.decode()
    assert not Punto.objects.exists()


def test_editar_y_borrar_un_punto(cliente_ana, parcela):
    punto = Punto.objects.create(parcela=parcela, latitud=19.0005, longitud=-98.9995,
                                 elevacion_msnm=2240)
    editar = reverse("parcelas:editar_punto", args=[parcela.pk, punto.pk])
    assert cliente_ana.get(editar).status_code == 200
    cliente_ana.post(editar, {"latitud": "19.0005", "longitud": "-98.9995",
                              "elevacion_msnm": "2242", "descripcion": "Esquina norte"})
    punto.refresh_from_db()
    assert punto.elevacion_msnm == 2242
    assert punto.descripcion == "Esquina norte"

    borrar = reverse("parcelas:borrar_punto", args=[parcela.pk, punto.pk])
    assert cliente_ana.get(borrar).status_code == 200
    respuesta = cliente_ana.post(borrar)
    assert respuesta.url == parcela.get_absolute_url()
    assert not Punto.objects.exists()


def test_no_se_edita_un_punto_por_la_url_de_otra_parcela(cliente_ana, ana, parcela):
    otra = Parcela.objects.create(nombre="Otra", propietario=ana)
    punto = Punto.objects.create(parcela=parcela, latitud=19, longitud=-99, elevacion_msnm=10)
    url = reverse("parcelas:editar_punto", args=[otra.pk, punto.pk])
    assert cliente_ana.get(url).status_code == 404
