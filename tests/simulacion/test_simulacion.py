"""Pruebas de la app simulacion: servicio, formulario, permisos y vistas."""

import numpy as np
import pytest
from django.urls import reverse

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.simulacion.forms import SimulacionForm
from apps.simulacion.models import Simulacion
from apps.simulacion.servicios import SimulacionInvalida, ejecutar_simulacion
from apps.suelos.models import Suelo
from apps.terreno.models import ModeloElevacion
from motor.hidrologia import curva_numero
from motor.sinteticos import Plano, muestrear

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
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        "carla", password="clave-de-prueba-123", rol="productor"
    )


@pytest.fixture
def parcela(usuario):
    return Parcela.objects.create(nombre="Parcela C", propietario=usuario)


@pytest.fixture
def modelo(parcela):
    grid = muestrear(Plano(a=0.1, b=0.2), celdas=5, semiancho=10)
    modelo = ModeloElevacion.desde_grid(
        grid, parcela, "DEM sintético", origen=Origen.CALCULADO
    )
    modelo.save()
    return modelo


@pytest.fixture
def suelo(parcela):
    return Suelo.objects.create(parcela=parcela, **DATOS_SUELO)


@pytest.fixture
def simulacion(parcela, modelo, suelo):
    return ejecutar_simulacion(
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
        intensidad_mm_h=20,
        duracion_horas=2,
    )


def datos_para(parcela, modelo, suelo, **cambios):
    datos = {
        "parcela": parcela.pk,
        "modelo_elevacion": modelo.pk,
        "suelo": suelo.pk,
        "intensidad_mm_h": "20",
        "duracion_horas": "2",
    }
    datos.update(cambios)
    return datos


# --- Servicio ---


def test_el_servicio_guarda_un_resultado_estimado(parcela, modelo, suelo):
    simulacion = ejecutar_simulacion(
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
        intensidad_mm_h=20,
        duracion_horas=2,
    )
    assert simulacion.es_estimado is True
    assert simulacion.origen == Origen.CALCULADO
    assert simulacion.precipitacion_mm == pytest.approx(40.0)
    assert simulacion.cn == pytest.approx(curva_numero("B", "cultivo", "regular"))
    assert simulacion.volumen_m3 > 0
    assert simulacion.area_m2 > 0
    assert Simulacion.objects.filter(pk=simulacion.pk).exists()


def test_la_rejilla_de_escurrimiento_se_guarda_y_recupera(simulacion, modelo):
    grid = simulacion.grid_escurrimiento
    assert grid.shape == modelo.grid.shape
    assert grid.dx == pytest.approx(modelo.grid.dx)
    assert np.isfinite(grid.z).any()


def test_el_historial_registra_la_simulacion(simulacion):
    assert simulacion.history.count() == 1


def test_el_servicio_rechaza_un_dem_de_otra_parcela(
    django_user_model, parcela, modelo, suelo
):
    dueno = django_user_model.objects.create_user("otro", rol="productor")
    otra = Parcela.objects.create(nombre="Otra", propietario=dueno)
    grid = muestrear(Plano(), celdas=5, semiancho=10)
    ajeno = ModeloElevacion.desde_grid(grid, otra, "Ajeno", origen=Origen.CALCULADO)
    ajeno.save()
    with pytest.raises(SimulacionInvalida, match="no pertenece"):
        ejecutar_simulacion(
            parcela=parcela,
            modelo_elevacion=ajeno,
            suelo=suelo,
            intensidad_mm_h=10,
            duracion_horas=1,
        )


def test_un_dem_sin_datos_no_permite_simular(parcela, suelo):
    grid = muestrear(Plano(), celdas=3, semiancho=1)
    grid.z = np.full(grid.shape, np.nan)
    vacio = ModeloElevacion.desde_grid(grid, parcela, "Vacío", origen=Origen.CALCULADO)
    vacio.save()
    with pytest.raises(SimulacionInvalida, match="no tiene celdas"):
        ejecutar_simulacion(
            parcela=parcela,
            modelo_elevacion=vacio,
            suelo=suelo,
            intensidad_mm_h=10,
            duracion_horas=1,
        )


# --- Formulario ---


def test_el_formulario_solo_ofrece_parcelas_propias(django_user_model, parcela):
    intruso = django_user_model.objects.create_user("intruso", rol="productor")
    formulario = SimulacionForm(usuario=intruso)
    assert list(formulario.fields["parcela"].queryset) == []
    assert list(formulario.fields["modelo_elevacion"].queryset) == []
    assert list(formulario.fields["suelo"].queryset) == []


def test_el_formulario_rechaza_un_dem_de_otra_parcela(
    django_user_model, parcela, modelo, suelo
):
    dueno = django_user_model.objects.create_user("ana", rol="productor")
    otra = Parcela.objects.create(nombre="Lejana", propietario=dueno)
    grid = muestrear(Plano(), celdas=5, semiancho=10)
    ajeno = ModeloElevacion.desde_grid(grid, otra, "Ajeno", origen=Origen.CALCULADO)
    ajeno.save()
    formulario = SimulacionForm(
        data=datos_para(parcela, ajeno, suelo), usuario=dueno
    )
    # El usuario no es dueño de la parcela elegida, así que el formulario no valida.
    assert not formulario.is_valid()


def test_el_formulario_valido_permite_simular(parcela, modelo, suelo):
    formulario = SimulacionForm(
        data=datos_para(parcela, modelo, suelo), usuario=parcela.propietario
    )
    assert formulario.is_valid(), formulario.errors


# --- Vistas ---


def test_la_lista_pide_sesion(client):
    assert client.get(reverse("simulacion:lista")).status_code == 302


def test_el_detalle_muestra_la_etiqueta_estimado(client, usuario, simulacion):
    client.force_login(usuario)
    respuesta = client.get(reverse("simulacion:detalle", args=[simulacion.pk]))
    assert respuesta.status_code == 200
    assert "Estimado" in respuesta.content.decode()


def test_crear_simulacion_desde_la_interfaz(client, usuario, parcela, modelo, suelo):
    client.force_login(usuario)
    respuesta = client.post(
        reverse("simulacion:nueva"), datos_para(parcela, modelo, suelo)
    )
    assert respuesta.status_code == 302
    assert Simulacion.objects.filter(parcela=parcela).count() == 1


def test_cada_usuario_ve_solo_sus_simulaciones(
    client, django_user_model, simulacion
):
    intruso = django_user_model.objects.create_user("intruso", rol="productor")
    client.force_login(intruso)
    assert list(client.get(reverse("simulacion:lista")).context["simulaciones"]) == []
    assert (
        client.get(reverse("simulacion:detalle", args=[simulacion.pk])).status_code
        == 404
    )
