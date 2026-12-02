import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.suelos.forms import SueloForm
from apps.suelos.models import Cobertura, CondicionHidrologica, GrupoHidrologico, Suelo
from motor.hidrologia import curva_numero

pytestmark = pytest.mark.django_db

DATOS_SUELO = {
    "tipo": "mineral",
    "textura": "franca",
    "grupo_hidrologico": "B",
    "infiltracion_mm_h": 12.5,
    "permeabilidad": "moderada",
    "cultivo": "maíz",
    "cobertura": "cultivo",
    "superficie_predominante": "vegetacion",
    "condicion_hidrologica": "regular",
    "practica_agricola": "terrazas",
}


@pytest.fixture
def parcela(django_user_model):
    dueno = django_user_model.objects.create_user(
        "dueno", password="clave-de-prueba-123", rol="productor"
    )
    return Parcela.objects.create(nombre="Parcela Norte", propietario=dueno)


@pytest.fixture
def suelo(parcela):
    return Suelo.objects.create(parcela=parcela, **DATOS_SUELO)


def datos_formulario(parcela, **cambios):
    datos = {"parcela": parcela.pk, **DATOS_SUELO, "origen": Origen.MANUAL}
    datos.update(cambios)
    return datos


def test_suelo_hereda_procedencia_y_es_medido_por_defecto(suelo):
    assert suelo.origen == Origen.MANUAL
    assert suelo.es_estimado is False
    assert suelo.parcela.nombre == "Parcela Norte"


def test_historial_registra_creacion_y_modificacion(suelo):
    suelo.infiltracion_mm_h = 8
    suelo.save()
    tipos = list(suelo.history.order_by("history_id").values_list("history_type", flat=True))
    assert tipos == ["+", "~"]


def test_infiltracion_negativa_no_valida(parcela):
    suelo = Suelo(parcela=parcela, **{**DATOS_SUELO, "infiltracion_mm_h": -1})
    with pytest.raises(ValidationError):
        suelo.full_clean()


def test_formulario_guarda_un_suelo(parcela):
    formulario = SueloForm(data=datos_formulario(parcela), usuario=parcela.propietario)
    assert formulario.is_valid(), formulario.errors
    guardado = formulario.save()
    assert guardado.textura == "franca"
    assert guardado.history.count() == 1


def test_formulario_exige_fuente_cuando_el_origen_es_externo(parcela):
    formulario = SueloForm(
        data=datos_formulario(parcela, origen=Origen.EXTERNA, fuente=""),
        usuario=parcela.propietario,
    )
    assert not formulario.is_valid()
    assert "fuente" in formulario.errors


def test_listado_pide_sesion_y_muestra_los_suelos(client, parcela, suelo):
    assert client.get(reverse("suelos:lista")).status_code == 302
    client.force_login(parcela.propietario)
    respuesta = client.get(reverse("suelos:lista"))
    assert respuesta.status_code == 200
    assert "Parcela Norte" in respuesta.content.decode()


def test_detalle_muestra_estimado_y_su_historial(client, parcela):
    suelo = Suelo.objects.create(parcela=parcela, es_estimado=True, **DATOS_SUELO)
    client.force_login(parcela.propietario)
    respuesta = client.get(reverse("suelos:detalle", args=[suelo.pk]))
    assert respuesta.status_code == 200
    assert "Estimado" in respuesta.content.decode()
    assert len(respuesta.context["historial"]) == 1


def test_crear_suelo_desde_la_interfaz(client, parcela):
    client.force_login(parcela.propietario)
    respuesta = client.post(reverse("suelos:nuevo"), datos_formulario(parcela))
    assert respuesta.status_code == 302
    assert Suelo.objects.filter(parcela=parcela).count() == 1


# --- Correcciones: Curva Número, visibilidad y RF-03.7 ---


@pytest.mark.parametrize("grupo", GrupoHidrologico.values)
@pytest.mark.parametrize("cobertura", Cobertura.values)
@pytest.mark.parametrize("condicion", CondicionHidrologica.values)
def test_toda_opcion_del_formulario_tiene_curva_numero(grupo, cobertura, condicion):
    assert 0 < curva_numero(grupo, cobertura, condicion) <= 100


def test_el_suelo_registra_superficie_y_condicion_hidrologica_por_separado(suelo):
    assert suelo.get_superficie_predominante_display() == "Vegetación"
    assert suelo.get_condicion_hidrologica_display() == "Regular"


def test_cada_usuario_ve_solo_los_suelos_de_sus_parcelas(client, django_user_model, suelo):
    intruso = django_user_model.objects.create_user("intruso", rol="productor")
    client.force_login(intruso)
    assert list(client.get(reverse("suelos:lista")).context["suelos"]) == []
    assert client.get(reverse("suelos:detalle", args=[suelo.pk])).status_code == 404
    assert client.get(reverse("suelos:editar", args=[suelo.pk])).status_code == 404


def test_el_formulario_solo_ofrece_parcelas_propias(django_user_model, parcela):
    intruso = django_user_model.objects.create_user("intruso", rol="productor")
    propia = Parcela.objects.create(nombre="Propia", propietario=intruso)
    formulario = SueloForm(usuario=intruso)
    assert list(formulario.fields["parcela"].queryset) == [propia]
    ajena = SueloForm(data=datos_formulario(parcela), usuario=intruso)
    assert "parcela" in ajena.errors
