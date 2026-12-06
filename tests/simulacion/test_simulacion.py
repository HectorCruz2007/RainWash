"""Pruebas de la app simulacion: servicio, formulario, permisos y vistas."""

from datetime import timedelta

import numpy as np
import pytest
from django.urls import reverse
from django.utils import timezone

from apps.comun.models import Origen
from apps.lluvia.models import Estacion, EventoLluvia
from apps.parcelas.models import Parcela
from apps.simulacion.forms import EscenariosEventoForm, SimulacionForm
from apps.simulacion.models import Simulacion
from apps.simulacion.servicios import (
    SimulacionInvalida,
    comparar_escenarios_de_evento,
    ejecutar_escenarios_de_evento,
    ejecutar_simulacion,
)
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


@pytest.fixture
def estacion(parcela):
    return Estacion.objects.create(
        nombre="Estación C",
        parcela=parcela,
        latitud=19.0,
        longitud=-99.0,
    )


@pytest.fixture
def evento(estacion):
    inicio = timezone.now()
    return EventoLluvia.objects.create(
        estacion=estacion,
        inicio=inicio,
        fin=inicio + timedelta(hours=2),
        precipitacion_mm=40.0,
        intensidad_mm_h=20.0,
        duracion_horas=2.0,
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


def datos_escenarios_para(parcela, evento, modelo, suelo):
    return {
        "parcela": parcela.pk,
        "evento": evento.pk,
        "modelo_elevacion": modelo.pk,
        "suelo": suelo.pk,
    }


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


# --- Ruteo y escenarios (Día 5) ---


def test_el_servicio_guarda_el_ruteo_y_la_rejilla_acumulada(simulacion, modelo):
    assert simulacion.caudal_pico_m3_s > 0
    assert simulacion.tiempo_concentracion_min > 0
    assert simulacion.acumulacion_maxima_m3 > 0
    assert simulacion.area_aportacion_m2 > 0
    assert simulacion.resultado_acumulacion

    grid = simulacion.grid_acumulacion
    assert grid.shape == modelo.grid.shape
    assert np.nanmax(grid.z) == pytest.approx(simulacion.acumulacion_maxima_m3)


def test_ejecutar_escenarios_crea_bajo_medio_alto(evento, parcela, modelo, suelo):
    simulaciones = ejecutar_escenarios_de_evento(
        evento=evento,
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
    )

    assert [simulacion.escenario for simulacion in simulaciones] == [
        "bajo",
        "medio",
        "alto",
    ]
    assert [simulacion.factor_escenario for simulacion in simulaciones] == pytest.approx(
        [0.8, 1.0, 1.2]
    )
    assert [simulacion.precipitacion_mm for simulacion in simulaciones] == pytest.approx(
        [32.0, 40.0, 48.0]
    )
    assert [simulacion.intensidad_mm_h for simulacion in simulaciones] == pytest.approx(
        [16.0, 20.0, 24.0]
    )
    assert all(simulacion.evento_id == evento.pk for simulacion in simulaciones)
    assert all(simulacion.es_estimado for simulacion in simulaciones)
    assert all(simulacion.caudal_pico_m3_s > 0 for simulacion in simulaciones)


def test_la_comparacion_toma_la_ultima_corrida_por_escenario(
    evento, parcela, modelo, suelo
):
    ejecutar_escenarios_de_evento(
        evento=evento,
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
    )
    ejecutar_simulacion(
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
        intensidad_mm_h=40,
        duracion_horas=2,
        evento=evento,
        escenario="medio",
        factor_escenario=1.0,
    )

    comparacion, simulaciones = comparar_escenarios_de_evento(
        evento=evento,
        parcela=parcela,
        usuario=parcela.propietario,
    )

    assert comparacion.base == "medio"
    assert len(comparacion.filas) == 3
    medio = next(fila for fila in comparacion.filas if fila.nombre == "medio")
    assert medio.lluvia_mm == pytest.approx(80.0)
    assert [simulacion.escenario for simulacion in simulaciones] == [
        "bajo",
        "medio",
        "alto",
    ]
    assert simulaciones[1].precipitacion_mm == pytest.approx(80.0)


def test_el_servicio_de_escenarios_rechaza_un_evento_de_otra_parcela(
    django_user_model, parcela, modelo, suelo
):
    dueno = django_user_model.objects.create_user("dueno-evento", rol="productor")
    otra = Parcela.objects.create(nombre="Otra parcela", propietario=dueno)
    estacion = Estacion.objects.create(
        nombre="Estación ajena",
        parcela=otra,
        latitud=20.0,
        longitud=-100.0,
    )
    inicio = timezone.now()
    ajeno = EventoLluvia.objects.create(
        estacion=estacion,
        inicio=inicio,
        fin=inicio + timedelta(hours=1),
        precipitacion_mm=10.0,
        intensidad_mm_h=10.0,
        duracion_horas=1.0,
    )
    with pytest.raises(SimulacionInvalida, match="evento no pertenece"):
        ejecutar_escenarios_de_evento(
            evento=ajeno,
            parcela=parcela,
            modelo_elevacion=modelo,
            suelo=suelo,
        )


def test_el_servicio_de_escenarios_rechaza_un_evento_sin_lluvia(
    evento, parcela, modelo, suelo
):
    evento.precipitacion_mm = 0
    evento.intensidad_mm_h = 0
    evento.save()
    with pytest.raises(SimulacionInvalida, match="precipitación"):
        ejecutar_escenarios_de_evento(
            evento=evento,
            parcela=parcela,
            modelo_elevacion=modelo,
            suelo=suelo,
        )


def test_el_servicio_de_escenarios_rechaza_un_evento_sin_duracion(
    evento, parcela, modelo, suelo
):
    evento.duracion_horas = 0
    evento.fin = evento.inicio
    evento.save()
    with pytest.raises(SimulacionInvalida, match="duración"):
        ejecutar_escenarios_de_evento(
            evento=evento,
            parcela=parcela,
            modelo_elevacion=modelo,
            suelo=suelo,
        )


def test_el_formulario_de_escenarios_solo_ofrece_datos_propios(
    django_user_model, parcela, evento, modelo, suelo
):
    intruso = django_user_model.objects.create_user("intruso-escenarios", rol="productor")
    formulario = EscenariosEventoForm(usuario=intruso)
    assert list(formulario.fields["parcela"].queryset) == []
    assert list(formulario.fields["evento"].queryset) == []
    assert list(formulario.fields["modelo_elevacion"].queryset) == []
    assert list(formulario.fields["suelo"].queryset) == []


def test_el_formulario_de_escenarios_rechaza_un_evento_ajeno(
    django_user_model, parcela, modelo, suelo
):
    dueno = django_user_model.objects.create_user("dueno-form", rol="productor")
    otra = Parcela.objects.create(nombre="Parcela ajena", propietario=dueno)
    estacion = Estacion.objects.create(
        nombre="Estación ajena",
        parcela=otra,
        latitud=20.0,
        longitud=-100.0,
    )
    inicio = timezone.now()
    ajeno = EventoLluvia.objects.create(
        estacion=estacion,
        inicio=inicio,
        fin=inicio + timedelta(hours=1),
        precipitacion_mm=10.0,
        intensidad_mm_h=10.0,
        duracion_horas=1.0,
    )
    formulario = EscenariosEventoForm(
        data=datos_escenarios_para(parcela, ajeno, modelo, suelo),
        usuario=parcela.propietario,
    )
    assert not formulario.is_valid()


def test_el_formulario_de_escenarios_valido_permite_ejecutar(
    evento, parcela, modelo, suelo
):
    formulario = EscenariosEventoForm(
        data=datos_escenarios_para(parcela, evento, modelo, suelo),
        usuario=parcela.propietario,
    )
    assert formulario.is_valid(), formulario.errors


def test_la_pagina_de_escenarios_pide_sesion(client):
    assert client.get(reverse("simulacion:escenarios")).status_code == 302


def test_la_pagina_de_comparacion_pide_sesion(client, evento, parcela):
    respuesta = client.get(
        reverse("simulacion:comparar"),
        {"evento": evento.pk, "parcela": parcela.pk},
    )
    assert respuesta.status_code == 302


def test_ejecutar_escenarios_desde_la_interfaz(client, usuario, evento, parcela, modelo, suelo):
    client.force_login(usuario)
    respuesta = client.post(
        reverse("simulacion:escenarios"),
        datos_escenarios_para(parcela, evento, modelo, suelo),
    )
    assert respuesta.status_code == 302
    assert "comparar" in respuesta.url
    assert (
        Simulacion.objects.filter(
            parcela=parcela, escenario__in=["bajo", "medio", "alto"]
        ).count()
        == 3
    )


def test_la_comparacion_muestra_los_tres_escenarios(
    client, usuario, evento, parcela, modelo, suelo
):
    ejecutar_escenarios_de_evento(
        evento=evento,
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
    )
    client.force_login(usuario)
    respuesta = client.get(
        reverse("simulacion:comparar"),
        {"evento": evento.pk, "parcela": parcela.pk},
    )
    assert respuesta.status_code == 200
    contenido = respuesta.content.decode()
    assert "Bajo" in contenido
    assert "Medio" in contenido
    assert "Alto" in contenido
    assert "Estimado" in contenido
    assert "base" in contenido


def test_la_comparacion_rechaza_un_evento_de_otra_parcela(
    client, usuario, evento, parcela
):
    otra = Parcela.objects.create(nombre="Parcela D", propietario=usuario)
    client.force_login(usuario)
    respuesta = client.get(
        reverse("simulacion:comparar"),
        {"evento": evento.pk, "parcela": otra.pk},
    )
    assert respuesta.status_code == 404


def test_otro_usuario_no_ve_la_comparacion_de_escenarios(
    client, django_user_model, evento, parcela, modelo, suelo
):
    ejecutar_escenarios_de_evento(
        evento=evento,
        parcela=parcela,
        modelo_elevacion=modelo,
        suelo=suelo,
    )
    intruso = django_user_model.objects.create_user("intruso-comparar", rol="productor")
    client.force_login(intruso)
    respuesta = client.get(
        reverse("simulacion:comparar"),
        {"evento": evento.pk, "parcela": parcela.pk},
    )
    assert respuesta.status_code == 404


def test_un_analista_si_puede_ejecutar_escenarios(client, django_user_model):
    # El documento: el analista hidrológico "ejecuta simulaciones" (sección 3).
    analista = django_user_model.objects.create_user("analista", rol="analista")
    client.force_login(analista)
    assert client.get(reverse("simulacion:escenarios")).status_code == 200


def test_un_usuario_de_consulta_no_puede_ejecutar_escenarios(client, django_user_model):
    lector = django_user_model.objects.create_user("lector", rol="consulta")
    client.force_login(lector)
    assert client.get(reverse("simulacion:escenarios")).status_code == 403
