import pytest
from django.core.exceptions import ValidationError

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
def parcela(ana):
    return Parcela.objects.create(nombre="El Encino", propietario=ana, geometria=CUADRADO)


def test_al_guardar_se_calcula_la_superficie(parcela):
    assert parcela.superficie_calculada_ha == pytest.approx(1.1, abs=0.1)


def test_sin_poligono_no_hay_superficie_calculada(parcela):
    parcela.geometria = None
    parcela.save()
    parcela.refresh_from_db()
    assert parcela.superficie_calculada_ha is None


def test_un_poligono_que_se_cruza_se_rechaza(ana):
    moño = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    with pytest.raises(ValidationError, match="se cruza"):
        Parcela(nombre="Moño", propietario=ana, geometria=moño).full_clean()


def test_el_productor_ve_solo_sus_parcelas_y_el_administrador_todas(django_user_model, parcela):
    luis = django_user_model.objects.create_user("luis", rol=Rol.PRODUCTOR)
    Parcela.objects.create(nombre="La Loma", propietario=luis)
    jefa = django_user_model.objects.create_user("jefa", rol=Rol.ADMINISTRADOR)

    assert list(Parcela.objects.visibles_para(parcela.propietario)) == [parcela]
    assert [p.nombre for p in Parcela.objects.visibles_para(luis)] == ["La Loma"]
    assert Parcela.objects.visibles_para(jefa).count() == 2


def test_punto_dentro_y_fuera_de_la_parcela(parcela):
    dentro = Punto.objects.create(parcela=parcela, latitud=19.0005, longitud=-98.9995,
                                  elevacion_msnm=2240)
    fuera = Punto.objects.create(parcela=parcela, latitud=19.01, longitud=-98.9995,
                                 elevacion_msnm=2241)
    assert dentro.dentro_de_parcela is True
    assert fuera.dentro_de_parcela is False
    assert list(parcela.puntos.all()) == [dentro, fuera]


def test_sin_poligono_no_se_sabe_si_el_punto_esta_dentro(ana):
    sin_mapa = Parcela.objects.create(nombre="Sin mapa", propietario=ana)
    punto = Punto.objects.create(parcela=sin_mapa, latitud=19, longitud=-99, elevacion_msnm=10)
    assert punto.dentro_de_parcela is None


def test_un_punto_nuevo_es_una_captura_manual_medida(parcela):
    punto = Punto.objects.create(parcela=parcela, latitud=19, longitud=-99, elevacion_msnm=10)
    assert punto.origen == "manual"
    assert punto.es_estimado is False


@pytest.mark.parametrize(
    "campos",
    [
        {"latitud": 91, "longitud": -99, "elevacion_msnm": 10},
        {"latitud": 19, "longitud": -181, "elevacion_msnm": 10},
        {"latitud": 19, "longitud": -99, "elevacion_msnm": 9000},
        {"latitud": 19, "longitud": -99, "elevacion_msnm": -500},
    ],
)
def test_ubicaciones_o_elevaciones_imposibles_se_rechazan(parcela, campos):
    with pytest.raises(ValidationError):
        Punto(parcela=parcela, **campos).full_clean()


def test_borrar_la_parcela_borra_sus_puntos(parcela):
    Punto.objects.create(parcela=parcela, latitud=19, longitud=-99, elevacion_msnm=10)
    parcela.delete()
    assert Punto.objects.count() == 0
