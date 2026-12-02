"""Importar puntos y polígono desde CSV, Excel, GeoJSON y KML (RF-01.3)."""

import io
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook

from apps.cuentas.models import Rol
from apps.parcelas.models import Parcela, Punto

pytestmark = pytest.mark.django_db

ANILLO = [[-99.0, 19.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.001], [-99.0, 19.0]]


@pytest.fixture
def ana(django_user_model):
    return django_user_model.objects.create_user("ana", rol=Rol.PRODUCTOR)


@pytest.fixture
def parcela(ana):
    return Parcela.objects.create(nombre="El Encino", propietario=ana)


@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def subir(cliente, parcela, nombre, contenido, **extra):
    archivo = SimpleUploadedFile(nombre, contenido)
    return cliente.post(reverse("parcelas:importar", args=[parcela.pk]),
                        {"archivo": archivo, **extra}, follow=True)


def errores(respuesta):
    return respuesta.context["form"].errors["archivo"]


def test_csv_con_coma(cliente, parcela):
    csv = (
        b"latitud,longitud,elevacion,descripcion\n"
        b"19.0005,-98.9995,2240.5,Norte\n"
        b"19.0002,-98.9998,2238,\n"
    )
    respuesta = subir(cliente, parcela, "puntos.csv", csv)
    assert respuesta.redirect_chain[-1][0] == parcela.get_absolute_url()
    assert "Se importaron 2 punto(s)" in respuesta.content.decode()
    norte = parcela.puntos.get(descripcion="Norte")
    assert (norte.latitud, norte.longitud, norte.elevacion_msnm) == (19.0005, -98.9995, 2240.5)
    assert (norte.origen, norte.fuente) == ("archivo", "puntos.csv")


def test_csv_de_excel_en_espanol(cliente, parcela):
    # Punto y coma como separador, coma decimal y encabezados con acento y mayúsculas.
    csv = "Lat;Lon;Elevación (msnm)\n19,0005;-98,9995;2240,5\n".encode()
    subir(cliente, parcela, "puntos.csv", csv)
    assert parcela.puntos.get().elevacion_msnm == 2240.5


def test_excel(cliente, parcela):
    libro = Workbook()
    hoja = libro.active
    hoja.append(["latitud", "longitud", "altura", "nombre"])
    hoja.append([19.0005, -98.9995, 2240.5, "Pozo"])
    hoja.append([None, None, None, None])  # fila vacía: se ignora
    memoria = io.BytesIO()
    libro.save(memoria)
    subir(cliente, parcela, "puntos.xlsx", memoria.getvalue())
    assert parcela.puntos.get().descripcion == "Pozo"


def test_un_error_en_una_fila_no_guarda_nada(cliente, parcela):
    csv = (
        b"latitud,longitud,elevacion\n"
        b"19.0005,-98.9995,2240\n"
        b"95,-99,10\n"
        b"19.0,-99.0,abc\n"
        b"19.0,-99.0,\n"
    )
    respuesta = subir(cliente, parcela, "puntos.csv", csv)
    mensajes = errores(respuesta)
    assert any(m.startswith("Fila 3: latitud") for m in mensajes)
    assert "Fila 4: hay un valor que no es un número." in mensajes
    assert any(m.startswith("Fila 5: elevación") for m in mensajes)
    assert not Punto.objects.exists()


def test_faltan_columnas(cliente, parcela):
    respuesta = subir(cliente, parcela, "puntos.csv", b"lat,lon\n19,-99\n")
    assert "Faltan columnas" in errores(respuesta)[0]


def test_geojson_con_poligono_y_puntos(cliente, parcela):
    datos = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {},
         "geometry": {"type": "Polygon", "coordinates": [ANILLO]}},
        {"type": "Feature", "properties": {"name": "Centro"},
         "geometry": {"type": "Point", "coordinates": [-98.9995, 19.0005, 2240.5]}},
    ]}
    respuesta = subir(cliente, parcela, "parcela.geojson", json.dumps(datos).encode())
    assert "1 punto(s) y el polígono de la parcela" in respuesta.content.decode()
    parcela.refresh_from_db()
    assert parcela.geometria["coordinates"] == [ANILLO]
    assert parcela.superficie_calculada_ha == pytest.approx(1.2, abs=0.1)
    assert parcela.puntos.get().dentro_de_parcela


def test_no_reemplaza_el_poligono_sin_permiso_explicito(cliente, parcela):
    parcela.geometria = {"type": "Polygon", "coordinates": [ANILLO]}
    parcela.save()
    otro = [[[-99.0, 19.0], [-98.998, 19.0], [-98.998, 19.002], [-99.0, 19.0]]]
    archivo = json.dumps({"type": "Polygon", "coordinates": otro}).encode()
    respuesta = subir(cliente, parcela, "nuevo.geojson", archivo)
    assert "Reemplazar el polígono" in errores(respuesta)[0]
    subir(cliente, parcela, "nuevo.geojson", archivo, reemplazar_poligono="on")
    parcela.refresh_from_db()
    assert parcela.geometria["coordinates"] == otro


def test_varios_poligonos_se_rechazan(cliente, parcela):
    multi = {"type": "MultiPolygon", "coordinates": [[ANILLO], [ANILLO]]}
    respuesta = subir(cliente, parcela, "varios.geojson", json.dumps(multi).encode())
    assert "2 polígonos" in errores(respuesta)[0]


def test_kml_sin_elevacion_explica_el_problema(cliente, parcela):
    kml = b"""<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><name>Pozo</name>
      <Point><coordinates>-98.9995,19.0005,0</coordinates></Point></Placemark></kml>"""
    respuesta = subir(cliente, parcela, "google.kml", kml)
    assert errores(respuesta)[0].startswith("Punto 1: elevación")


@pytest.mark.parametrize("nombre, contenido, mensaje", [
    ("puntos.txt", b"hola", "Formato no admitido"),
    ("roto.geojson", b"{no es json", "no es un GeoJSON"),
    ("vacio.geojson", b'{"type": "FeatureCollection", "features": []}', "ni polígonos"),
])
def test_archivos_que_no_se_pueden_importar(cliente, parcela, nombre, contenido, mensaje):
    assert mensaje in " ".join(errores(subir(cliente, parcela, nombre, contenido)))


def test_un_rol_de_consulta_no_puede_importar(client, django_user_model, parcela):
    client.force_login(django_user_model.objects.create_user("vera", rol=Rol.CONSULTA))
    assert client.get(reverse("parcelas:importar", args=[parcela.pk])).status_code == 403
