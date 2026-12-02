from datetime import UTC, datetime

import pytest
from django.urls import reverse

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.suelos import prellenado
from motor.fuentes.base import FuenteNoDisponible
from motor.fuentes.soilgrids import TexturaSoilGrids
from motor.fuentes.worldcover import CoberturaWorldCover
from motor.textura import Granulometria

pytestmark = pytest.mark.django_db

CUADRO = {
    "type": "Polygon",
    "coordinates": [
        [[-99.10, 19.40], [-99.09, 19.40], [-99.09, 19.41], [-99.10, 19.41], [-99.10, 19.40]]
    ],
}
FECHA = datetime(2026, 12, 1, 18, 30, tzinfo=UTC)


def textura_franca(longitud, latitud):
    assert -99.10 < longitud < -99.09 and 19.40 < latitud < 19.41  # punto dentro
    granulometria = Granulometria.normalizada(40, 40, 20)
    return TexturaSoilGrids(granulometria, "ISRIC SoilGrids 2.0", "u", FECHA)


def cobertura_cultivo(anillos):
    return CoberturaWorldCover({40: 0.8, 30: 0.2}, "ESA WorldCover 2021 v200", "u", FECHA)


def falla(*args):
    raise FuenteNoDisponible("sin red")


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user(
        "dueno", password="clave-de-prueba-123", rol="productor"
    )


@pytest.fixture
def parcela(dueno):
    return Parcela.objects.create(nombre="Norte", propietario=dueno, geometria=CUADRO)


def test_prellena_textura_y_cobertura_como_dato_externo_estimado(parcela):
    inicial, avisos = prellenado.prellenar(
        parcela, textura=textura_franca, cobertura=cobertura_cultivo
    )
    assert avisos == []
    assert inicial["textura"] == "franca"
    assert inicial["grupo_hidrologico"] == "B"
    assert inicial["cobertura"] == "cultivo"
    assert inicial["superficie_predominante"] == "vegetacion"
    assert inicial["origen"] == Origen.EXTERNA
    assert inicial["es_estimado"] is True
    assert inicial["fuente"] == "ISRIC SoilGrids 2.0; ESA WorldCover 2021 v200"
    assert "Cultivos 80 %" in inicial["observaciones"]


def test_si_una_fuente_falla_se_usa_la_otra(parcela):
    inicial, avisos = prellenado.prellenar(parcela, textura=falla, cobertura=cobertura_cultivo)
    assert "textura" not in inicial
    assert inicial["cobertura"] == "cultivo"
    assert inicial["fuente"] == "ESA WorldCover 2021 v200"
    assert len(avisos) == 1 and "textura" in avisos[0]


def test_si_ambas_fallan_no_se_marca_como_externo(parcela):
    inicial, avisos = prellenado.prellenar(parcela, textura=falla, cobertura=falla)
    assert inicial == {} and len(avisos) == 2


def test_agua_dominante_pide_elegir_a_mano(parcela):
    def agua(anillos):
        return CoberturaWorldCover({80: 1.0}, "ESA WorldCover 2021 v200", "u", FECHA)

    inicial, avisos = prellenado.prellenar(parcela, textura=textura_franca, cobertura=agua)
    assert "cobertura" not in inicial and "agua" in avisos[0]


def test_parcela_sin_poligono(dueno):
    sin_poligono = Parcela.objects.create(nombre="Sur", propietario=dueno)
    inicial, avisos = prellenado.prellenar(sin_poligono, textura=falla, cobertura=falla)
    assert inicial == {} and "polígono" in avisos[0]


def test_vista_prellena_el_formulario(client, dueno, parcela, monkeypatch):
    original = prellenado.prellenar
    monkeypatch.setattr(
        prellenado,
        "prellenar",
        lambda p: original(p, textura=textura_franca, cobertura=cobertura_cultivo),
    )
    client.force_login(dueno)
    respuesta = client.get(reverse("suelos:nuevo"), {"prellenar": parcela.pk})
    formulario = respuesta.context["form"]
    assert formulario.initial["textura"] == "franca"
    assert formulario.initial["parcela"] == parcela.pk
    assert 'value="2026-12-01T' in respuesta.content.decode()  # formato de datetime-local


def test_no_se_prellena_una_parcela_ajena(client, django_user_model, parcela):
    otro = django_user_model.objects.create_user(
        "otro", password="clave-de-prueba-123", rol="productor"
    )
    client.force_login(otro)
    assert client.get(reverse("suelos:nuevo"), {"prellenar": parcela.pk}).status_code == 404


def test_formulario_ofrece_solo_parcelas_con_poligono(client, dueno, parcela):
    Parcela.objects.create(nombre="Sin dibujo", propietario=dueno)
    client.force_login(dueno)
    opciones = client.get(reverse("suelos:nuevo")).context["parcelas_para_prellenar"]
    assert list(opciones) == [parcela]


def test_las_dos_fuentes_se_consultan_al_mismo_tiempo(parcela):
    import threading

    # La textura espera a que empiece la cobertura: en serie, nunca terminaría a tiempo.
    empezo_cobertura = threading.Event()

    def textura_que_espera(longitud, latitud):
        assert empezo_cobertura.wait(timeout=5), "las consultas no corrieron en paralelo"
        return textura_franca(longitud, latitud)

    def cobertura_que_avisa(anillos):
        empezo_cobertura.set()
        return cobertura_cultivo(anillos)

    inicial, avisos = prellenado.prellenar(
        parcela, textura=textura_que_espera, cobertura=cobertura_que_avisa
    )
    assert avisos == [] and inicial["textura"] == "franca"


def test_boton_muestra_que_esta_consultando(client, dueno, parcela):
    client.force_login(dueno)
    assert "Consultando…" in client.get(reverse("suelos:nuevo")).content.decode()


def test_si_los_archivos_fallan_se_intenta_la_api(monkeypatch, settings, tmp_path):
    from motor.fuentes import soilgrids

    settings.DATOS_CACHE_DIR = tmp_path
    usadas = []

    def archivos(*args, **kwargs):
        usadas.append("archivos")
        raise FuenteNoDisponible("sin red")

    def api(longitud, latitud, cliente):
        usadas.append("api")
        return textura_franca(-99.095, 19.405)

    monkeypatch.setattr(soilgrids, "consultar_archivos", archivos)
    monkeypatch.setattr(soilgrids, "consultar", api)
    assert prellenado.consultar_soilgrids(-99.095, 19.405).fuente == "ISRIC SoilGrids 2.0"
    assert usadas == ["archivos", "api"]
