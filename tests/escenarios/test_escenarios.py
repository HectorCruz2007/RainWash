"""Escenarios y periodos agrícolas (RF-09): servicios, formularios, vistas y permisos."""

from datetime import date

import pytest
from django.urls import reverse

from apps.escenarios import servicios
from apps.escenarios.forms import EscenarioForm, GenerarEscenarioForm
from apps.escenarios.models import Escenario, PeriodoAgricola
from apps.simulacion.servicios import ejecutar_simulacion

from .datos import crear_parcela

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user("dueno", password="x", rol="productor")


@pytest.fixture
def datos(dueno):
    return crear_parcela(dueno)


@pytest.fixture
def escenario(datos):
    parcela, modelo, suelo, _ = datos
    return servicios.crear_con_simulaciones(
        parcela=parcela, nombre="Temporal", modelo_elevacion=modelo, suelo=suelo,
        lluvias_mm=[20, 60, 120], duracion_horas=2,
    )


def test_lluvias_por_nivel():
    assert servicios.lluvias_por_nivel(50) == {"Bajo": 40, "Medio": 50, "Alto": 60}


def test_crear_con_simulaciones(escenario):
    simulaciones = escenario.simulaciones.order_by("precipitacion_mm")
    assert [s.precipitacion_mm for s in simulaciones] == [20, 60, 120]
    assert all(s.duracion_horas == 2 and s.es_estimado for s in simulaciones)


def test_si_falla_una_simulacion_no_queda_nada(datos):
    parcela, modelo, suelo, _ = datos
    with pytest.raises(ValueError):
        servicios.crear_con_simulaciones(
            parcela=parcela, nombre="Malo", modelo_elevacion=modelo, suelo=suelo,
            lluvias_mm=[20, -5], duracion_horas=2,
        )
    assert not Escenario.objects.exists()


def test_comparar_volumenes_y_areas_crecen_con_la_lluvia(escenario):
    comparacion = servicios.comparar(escenario)
    volumenes = [f.volumen_m3 for f in comparacion.filas]
    areas = [f.area_inundada_m2 for f in comparacion.filas]
    coeficientes = [f.coeficiente for f in comparacion.filas]
    assert volumenes == sorted(volumenes) and volumenes[0] < volumenes[-1]
    assert areas == sorted(areas) and areas[-1] > 0
    assert coeficientes == sorted(coeficientes)  # C = Q/P crece con P en SCS-CN
    assert comparacion.diferencia_volumen_m3 == pytest.approx(volumenes[-1] - volumenes[0])
    assert comparacion.capacidad_depresiones_m3 > 0
    for fila in comparacion.filas:
        assert fila.volumen_retenido_m3 + fila.volumen_que_sale_m3 == pytest.approx(
            fila.volumen_m3
        )


def test_comparar_periodos(datos, escenario):
    parcela = datos[0]
    verano = PeriodoAgricola.objects.create(
        parcela=parcela, nombre="Verano", inicio=date(2026, 6, 1), fin=date(2026, 9, 30)
    )
    invierno = PeriodoAgricola.objects.create(
        parcela=parcela, nombre="Invierno", inicio=date(2026, 11, 1), fin=date(2027, 2, 28)
    )
    escenario.periodo = verano
    escenario.save()
    resumen_verano, resumen_invierno = servicios.comparar_periodos([verano, invierno])
    assert (resumen_verano.eventos, resumen_verano.lluvia_registrada_mm) == (1, 40)
    assert resumen_verano.simulaciones == 3 and resumen_verano.volumen_total_m3 > 0
    assert (resumen_invierno.eventos, resumen_invierno.simulaciones) == (0, 0)


def test_formulario_generar_desde_evento_toma_lluvia_y_duracion(dueno, datos):
    parcela, modelo, suelo, evento = datos
    form = GenerarEscenarioForm(
        {
            "parcela": parcela.pk, "nombre": "Desde evento", "modelo_elevacion": modelo.pk,
            "suelo": suelo.pk, "modo": "niveles", "evento": evento.pk,
        },
        usuario=dueno,
    )
    assert form.is_valid(), form.errors
    assert (form.cleaned_data["lluvia_base_mm"], form.cleaned_data["duracion_horas"]) == (40, 2)


@pytest.mark.parametrize(
    ("lluvias", "valido"),
    [("10, 25;50", True), ("", False), ("10, x", False), ("10, -2", False)],
)
def test_formulario_generar_lista(dueno, datos, lluvias, valido):
    parcela, modelo, suelo, _ = datos
    form = GenerarEscenarioForm(
        {
            "parcela": parcela.pk, "nombre": "Lista", "modelo_elevacion": modelo.pk,
            "suelo": suelo.pk, "modo": "lista", "lluvias": lluvias, "duracion_horas": "1",
        },
        usuario=dueno,
    )
    assert form.is_valid() is valido
    if valido:
        assert form.cleaned_data["lluvias_mm"] == [10, 25, 50]


def test_formulario_no_acepta_datos_de_otra_parcela(dueno, datos):
    _, _, suelo_ajeno, _ = crear_parcela(dueno, "Sur")
    parcela, modelo, _, _ = datos
    form = GenerarEscenarioForm(
        {
            "parcela": parcela.pk, "nombre": "Mezcla", "modelo_elevacion": modelo.pk,
            "suelo": suelo_ajeno.pk, "modo": "niveles", "lluvia_base_mm": "30",
            "duracion_horas": "1",
        },
        usuario=dueno,
    )
    assert not form.is_valid() and "suelo" in form.errors


def test_agrupar_solo_simulaciones_de_la_parcela(dueno, datos):
    parcela_sur, modelo_sur, suelo_sur, _ = crear_parcela(dueno, "Sur")
    ajena = ejecutar_simulacion(
        parcela=parcela_sur, modelo_elevacion=modelo_sur, suelo=suelo_sur,
        intensidad_mm_h=10, duracion_horas=1,
    )
    form = EscenarioForm(
        {"parcela": datos[0].pk, "nombre": "X", "simulaciones": [ajena.pk]}, usuario=dueno
    )
    assert not form.is_valid() and "simulaciones" in form.errors


def test_vista_generar_y_detalle_con_graficas(client, dueno, datos):
    parcela, modelo, suelo, _ = datos
    client.force_login(dueno)
    respuesta = client.post(
        reverse("escenarios:generar"),
        {
            "parcela": parcela.pk, "nombre": "Niveles", "modelo_elevacion": modelo.pk,
            "suelo": suelo.pk, "modo": "niveles", "lluvia_base_mm": "50", "duracion_horas": "1",
        },
    )
    escenario = Escenario.objects.get()
    assert respuesta["Location"] == reverse("escenarios:detalle", args=[escenario.pk])
    assert escenario.simulaciones.count() == 3
    pagina = client.get(respuesta["Location"])
    assert len(pagina.context["graficas"]) == 3
    assert "cdn.plot.ly/plotly-" in pagina.content.decode()


def test_vista_periodos(client, dueno, datos, escenario):
    periodo = PeriodoAgricola.objects.create(
        parcela=datos[0], nombre="Verano", inicio=date(2026, 6, 1), fin=date(2026, 9, 30)
    )
    escenario.periodo = periodo
    escenario.save()
    client.force_login(dueno)
    pagina = client.get(reverse("escenarios:periodos"))
    assert [r.periodo for r in pagina.context["resumenes"]] == [periodo]
    assert pagina.context["grafica"]


def test_periodo_con_fin_antes_del_inicio(client, dueno, datos):
    client.force_login(dueno)
    respuesta = client.post(
        reverse("escenarios:periodo_nuevo"),
        {"parcela": datos[0].pk, "nombre": "Mal", "inicio": "2026-09-01", "fin": "2026-06-01"},
    )
    assert "fin" in respuesta.context["form"].errors


def test_otro_productor_no_ve_ni_edita(client, django_user_model, escenario):
    otro = django_user_model.objects.create_user("otro", password="x", rol="productor")
    client.force_login(otro)
    assert client.get(reverse("escenarios:detalle", args=[escenario.pk])).status_code == 404
    assert client.get(reverse("escenarios:editar", args=[escenario.pk])).status_code == 404
    assert list(client.get(reverse("escenarios:lista")).context["escenarios"]) == []


def test_consulta_ve_pero_no_edita(client, django_user_model, escenario):
    lectora = django_user_model.objects.create_user("lectora", password="x", rol="consulta")
    client.force_login(lectora)
    pagina = client.get(reverse("escenarios:detalle", args=[escenario.pk]))
    assert pagina.status_code == 200 and not pagina.context["puede_editar"]
    assert client.get(reverse("escenarios:editar", args=[escenario.pk])).status_code == 403
    assert client.get(reverse("escenarios:generar")).status_code == 403


def test_borrar_escenario_conserva_simulaciones(client, dueno, escenario):
    client.force_login(dueno)
    client.post(reverse("escenarios:borrar", args=[escenario.pk]))
    assert not Escenario.objects.exists()
    from apps.simulacion.models import Simulacion

    assert Simulacion.objects.count() == 3
