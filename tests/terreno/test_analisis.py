"""Pruebas del análisis topográfico y del DEM generado desde puntos (RF-02.3, RF-05)."""

import pytest
from django.urls import reverse

from apps.comun.models import Origen
from apps.parcelas.models import Parcela, Punto
from apps.terreno import analisis
from apps.terreno.models import AnalisisTopografico, ModeloElevacion
from motor.interpolacion import DatosInsuficientes

pytestmark = pytest.mark.django_db

POLIGONO = [
    [[-99.100, 19.400], [-99.096, 19.400], [-99.096, 19.404], [-99.100, 19.404], [-99.100, 19.400]]
]
# Un cerro al noroeste que baja hacia el sureste.
PUNTOS = [
    (-99.0995, 19.4035, 112.0),
    (-99.0965, 19.4035, 106.0),
    (-99.0995, 19.4005, 105.0),
    (-99.0965, 19.4005, 100.0),
    (-99.0980, 19.4020, 108.0),
]


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user("dueno", password="x", rol="productor")


@pytest.fixture
def parcela(dueno):
    parcela = Parcela.objects.create(
        nombre="La loma", propietario=dueno, geometria={"type": "Polygon", "coordinates": POLIGONO}
    )
    for longitud, latitud, elevacion in PUNTOS:
        Punto.objects.create(
            parcela=parcela, longitud=longitud, latitud=latitud, elevacion_msnm=elevacion
        )
    return parcela


@pytest.fixture
def modelo(parcela):
    return analisis.generar_desde_puntos(parcela, paso_m=10)


def test_generar_desde_puntos_es_dato_calculado_y_estimado(modelo):
    assert modelo.origen == Origen.CALCULADO and modelo.es_estimado
    assert "5 puntos" in modelo.fuente
    assert 90 < modelo.elevacion_min < modelo.elevacion_max < 120  # extrapola en las esquinas
    assert modelo.grid.crs.startswith("+proj=laea")


def test_generar_con_menos_de_tres_puntos(dueno):
    sin_puntos = Parcela.objects.create(nombre="Vacía", propietario=dueno)
    with pytest.raises(DatosInsuficientes):
        analisis.generar_desde_puntos(sin_puntos)


def test_analizar_guarda_resumen_matrices_y_rutas(modelo):
    resultado = analisis.analizar(modelo, umbral_celdas=5)
    assert resultado.es_estimado and resultado.origen == Origen.CALCULADO
    assert resultado.celdas_de_cauce > 0
    assert resultado.acumulacion_maxima >= 5
    assert resultado.pendiente_maxima_pct >= resultado.pendiente_media_pct > 0
    assert set(resultado.matrices) >= {"pendiente_pct", "direccion", "acumulacion", "cauces"}
    assert resultado.matrices["direccion"].shape == (modelo.filas, modelo.columnas)
    tipos = {f["geometry"]["type"] for f in resultado.rutas["features"]}
    assert "LineString" in tipos and "Point" in tipos


def test_umbral_sugerido(modelo):
    assert analisis.umbral_sugerido(modelo) == max(10, round(0.05 * modelo.celdas_validas))


def test_vista_generar_desde_puntos(client, dueno, parcela):
    client.force_login(dueno)
    url = reverse("terreno:generar")
    formulario = client.get(url).context["form"]
    assert list(formulario.fields["parcela"].queryset) == [parcela]
    respuesta = client.post(url, {"parcela": parcela.pk, "paso_m": "10"})
    modelo = ModeloElevacion.objects.get()
    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("terreno:detalle", args=[modelo.pk])


def test_vista_analizar_y_detalle_con_mapa(client, dueno, modelo):
    client.force_login(dueno)
    respuesta = client.post(reverse("terreno:analizar", args=[modelo.pk]), {"umbral_celdas": "5"})
    assert respuesta.status_code == 302
    assert AnalisisTopografico.objects.filter(modelo_elevacion=modelo).count() == 1
    pagina = client.get(reverse("terreno:detalle", args=[modelo.pk]))
    assert pagina.context["analisis"].umbral_celdas == 5
    contenido = pagina.content.decode()
    assert 'id="datos-flujo"' in contenido and "js/terreno.js" in contenido


def test_otro_productor_no_puede_analizar(client, django_user_model, modelo):
    otro = django_user_model.objects.create_user("otro", password="x", rol="productor")
    client.force_login(otro)
    respuesta = client.post(reverse("terreno:analizar", args=[modelo.pk]))
    assert respuesta.status_code == 404
    assert not AnalisisTopografico.objects.exists()


def test_consulta_ve_pero_no_analiza(client, django_user_model, modelo):
    lectora = django_user_model.objects.create_user("lectora", password="x", rol="consulta")
    client.force_login(lectora)
    pagina = client.get(reverse("terreno:detalle", args=[modelo.pk]))
    assert pagina.status_code == 200 and not pagina.context["puede_editar"]
    assert client.post(reverse("terreno:analizar", args=[modelo.pk])).status_code == 403
