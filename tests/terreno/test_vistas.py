"""Pruebas de las pantallas de terreno: permisos, formularios y mensajes de error."""

from pathlib import Path

import pytest
from django.core.exceptions import FieldDoesNotExist
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.parcelas.models import Parcela
from apps.terreno import servicios
from apps.terreno.models import ModeloElevacion
from apps.terreno.servicios import importar_geotiff

DEM = Path(__file__).parents[1] / "fixtures" / "opentopography" / "cop30_demo.tif"
POLIGONO = [
    [
        [-99.097, 19.492],
        [-99.092, 19.492],
        [-99.092, 19.496],
        [-99.097, 19.496],
        [-99.097, 19.492],
    ]
]

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    # Crear usuarios con el algoritmo real de contraseñas hace lentas las pruebas
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def usuario(django_user_model):
    """Un usuario que puede registrar datos, sea cual sea el nombre de ese rol.

    El rol por defecto no puede registrar (las pantallas de crear responderían 403),
    así que se prueba cada rol hasta encontrar uno que sí.
    """
    try:
        roles = [rol for rol, _ in django_user_model._meta.get_field("rol").choices]
    except FieldDoesNotExist:
        return django_user_model.objects.create_user("ana", password="x")
    for rol in roles:
        candidato = django_user_model.objects.create_user("ana", password="x", rol=rol)
        if candidato.puede_registrar:
            return candidato
        candidato.delete()
    raise AssertionError("Ningún rol de Usuario puede registrar datos")


@pytest.fixture
def parcela(usuario):
    return Parcela.objects.create(
        nombre="La loma",
        propietario=usuario,
        geometria={"type": "Polygon", "coordinates": POLIGONO},
    )


@pytest.fixture
def cliente(client, usuario):
    client.force_login(usuario)
    return client


def tif(nombre="cima.tif", contenido=None):
    return SimpleUploadedFile(
        nombre, DEM.read_bytes() if contenido is None else contenido
    )


# --- Acceso y permisos ---


@pytest.mark.parametrize(
    "nombre", ["terreno:lista", "terreno:importar", "terreno:descargar"]
)
def test_hay_que_iniciar_sesion(client, nombre):
    respuesta = client.get(reverse(nombre))
    assert respuesta.status_code == 302
    assert reverse("login") in respuesta["Location"]


@pytest.mark.parametrize("nombre", ["terreno:importar", "terreno:descargar"])
def test_quien_no_puede_analizar_no_entra_a_crear(
    cliente, usuario, monkeypatch, nombre
):
    monkeypatch.setattr(type(usuario), "puede_analizar", False)
    assert cliente.get(reverse(nombre)).status_code == 403


def test_cada_usuario_ve_solo_los_modelos_de_sus_parcelas(
    cliente, usuario, parcela, django_user_model, monkeypatch
):
    mio = importar_geotiff(parcela, DEM.read_bytes(), "mio.tif")
    ajeno = django_user_model.objects.create_user("beto", password="x")
    otra = Parcela.objects.create(nombre="Ajena", propietario=ajeno)
    ajeno_modelo = importar_geotiff(otra, DEM.read_bytes(), "ajeno.tif")

    monkeypatch.setattr(type(usuario), "ve_todo", False)
    contenido = cliente.get(reverse("terreno:lista")).content.decode()
    assert mio.nombre in contenido
    assert ajeno_modelo.nombre not in contenido
    assert (
        cliente.get(reverse("terreno:detalle", args=[ajeno_modelo.pk])).status_code
        == 404
    )


def test_el_formulario_solo_ofrece_las_parcelas_editables(
    cliente, usuario, parcela, django_user_model, monkeypatch
):
    ajeno = django_user_model.objects.create_user("beto", password="x")
    Parcela.objects.create(nombre="Ajena", propietario=ajeno)
    monkeypatch.setattr(type(usuario), "edita_todo", False)
    monkeypatch.setattr(type(usuario), "analiza_todo", False)
    for nombre in ("terreno:importar", "terreno:descargar"):
        parcelas = list(
            cliente.get(reverse(nombre)).context["form"].fields["parcela"].queryset
        )
        assert parcelas == [parcela]


# --- Lista y detalle ---


def test_la_lista_vacia_explica_que_hacer(cliente):
    contenido = cliente.get(reverse("terreno:lista")).content.decode()
    assert "Todavía no hay modelos de elevación" in contenido


def test_la_lista_muestra_el_dato_como_medido(cliente, parcela):
    importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    contenido = cliente.get(reverse("terreno:lista")).content.decode()
    assert "Importado: cima.tif" in contenido
    assert "Medido" in contenido
    assert "Estimado" not in contenido


def test_un_modelo_estimado_se_etiqueta(cliente, parcela):
    modelo = importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    ModeloElevacion.objects.filter(pk=modelo.pk).update(es_estimado=True)
    assert "Estimado" in cliente.get(reverse("terreno:lista")).content.decode()


def test_el_detalle_muestra_el_tamano_de_celda_en_metros(cliente, parcela):
    modelo = importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    respuesta = cliente.get(reverse("terreno:detalle", args=[modelo.pk]))
    assert respuesta.status_code == 200
    # 1 segundo de arco a 19.5° de latitud ≈ 29.1 × 30.9 m
    assert respuesta.context["paso_m"] == pytest.approx((29.1, 30.9), abs=0.2)
    assert "EPSG:4326" in respuesta.content.decode()


# --- Importar GeoTIFF ---


def test_importar_guarda_el_modelo_y_lleva_a_su_detalle(cliente, parcela):
    respuesta = cliente.post(
        reverse("terreno:importar"),
        {"parcela": parcela.pk, "archivo": tif(), "nombre": "Mi DEM"},
    )
    modelo = ModeloElevacion.objects.get()
    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("terreno:detalle", args=[modelo.pk])
    assert (modelo.nombre, modelo.parcela, modelo.fuente) == (
        "Mi DEM",
        parcela,
        "cima.tif",
    )


def test_la_parcela_activa_es_el_valor_inicial(cliente, parcela):
    sesion = cliente.session
    sesion["parcela_activa"] = parcela.pk
    sesion.save()
    formulario = cliente.get(reverse("terreno:importar")).context["form"]
    assert formulario.initial["parcela"] == parcela.pk


@pytest.mark.parametrize(
    ("archivo", "mensaje"),
    [
        (lambda: tif("cima.txt"), "debe ser un GeoTIFF"),
        (lambda: tif("roto.tif", b"esto no es un tif"), "No se pudo leer"),
    ],
)
def test_importar_rechaza_archivos_invalidos_y_no_guarda(
    cliente, parcela, archivo, mensaje
):
    respuesta = cliente.post(
        reverse("terreno:importar"), {"parcela": parcela.pk, "archivo": archivo()}
    )
    assert respuesta.status_code == 200
    assert mensaje in respuesta.content.decode()
    assert ModeloElevacion.objects.count() == 0


def test_importar_rechaza_un_archivo_demasiado_grande(cliente, parcela, monkeypatch):
    monkeypatch.setattr("apps.terreno.forms.TAMANO_MAXIMO_MB", 0)
    respuesta = cliente.post(
        reverse("terreno:importar"), {"parcela": parcela.pk, "archivo": tif()}
    )
    assert "pesa más de" in respuesta.content.decode()
    assert ModeloElevacion.objects.count() == 0


def test_importar_sin_archivo_pide_el_archivo(cliente, parcela):
    respuesta = cliente.post(reverse("terreno:importar"), {"parcela": parcela.pk})
    assert respuesta.status_code == 200
    assert ModeloElevacion.objects.count() == 0


# --- Descargar DEM ---


def test_descargar_guarda_el_modelo(cliente, parcela, monkeypatch):
    llamadas = []

    def falsa(parcela_, **kwargs):
        llamadas.append(kwargs)
        return importar_geotiff(parcela_, DEM.read_bytes(), "falso.tif")

    monkeypatch.setattr(servicios, "descargar_dem_opentopography", falsa)
    respuesta = cliente.post(
        reverse("terreno:descargar"),
        {"parcela": parcela.pk, "nombre": "Mi DEM", "refrescar": "on"},
    )
    assert respuesta.status_code == 302
    assert llamadas == [{"nombre": "Mi DEM", "refrescar": True}]


@pytest.mark.parametrize(
    ("error", "mensaje"),
    [
        (servicios.FaltaLlave("x"), "no tiene configurada la llave"),
        (
            servicios.FuenteNoDisponible("HTTP 401: https://ejemplo"),
            "no entregó el DEM",
        ),
        (
            servicios.ImportacionInvalida("El GeoTIFF no cubre la parcela."),
            "no cubre la parcela",
        ),
        (ValueError("el recuadro mide más de 1°"), "el recuadro mide"),
    ],
)
def test_descargar_traduce_los_errores_a_mensajes(
    cliente, parcela, monkeypatch, error, mensaje
):
    def falla(*args, **kwargs):
        raise error

    monkeypatch.setattr(servicios, "descargar_dem_opentopography", falla)
    respuesta = cliente.post(reverse("terreno:descargar"), {"parcela": parcela.pk})
    assert respuesta.status_code == 200
    assert mensaje in respuesta.content.decode()
    assert ModeloElevacion.objects.count() == 0


def test_el_error_de_la_fuente_no_muestra_la_url_al_usuario(
    cliente, parcela, monkeypatch
):
    def falla(*args, **kwargs):
        raise servicios.FuenteNoDisponible(
            "HTTP 401: https://portal.opentopography.org/API/globaldem?x=1"
        )

    monkeypatch.setattr(servicios, "descargar_dem_opentopography", falla)
    respuesta = cliente.post(reverse("terreno:descargar"), {"parcela": parcela.pk})
    assert "globaldem" not in respuesta.content.decode()


def test_descargar_solo_ofrece_parcelas_con_poligono(cliente, usuario, parcela):
    Parcela.objects.create(nombre="Sin dibujar", propietario=usuario)
    formulario = cliente.get(reverse("terreno:descargar")).context["form"]
    assert list(formulario.fields["parcela"].queryset) == [parcela]
