"""Pruebas del modelo ModeloElevacion y de los servicios del terreno (sin internet)."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.terreno import servicios
from apps.terreno.importacion import ImportacionInvalida, leer_geotiff
from apps.terreno.models import ModeloElevacion
from apps.terreno.servicios import (
    FaltaLlave,
    FuenteNoDisponible,
    ParcelaSinPoligono,
    descargar_dem_opentopography,
    importar_geotiff,
)
from motor.fuentes.opentopography import crear_cliente, recuadro_de_poligono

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
AHORA = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)

pytestmark = pytest.mark.django_db


class RespuestaFalsa:
    def __init__(self, estado=200, contenido=b""):
        self.status_code = estado
        self.content = contenido
        self.headers = {}


class SesionFalsa:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.consultas = []

    def get(self, url, params=None, timeout=None):
        self.consultas.append(dict(params))
        return self.respuestas.pop(0)


@pytest.fixture
def parcela(django_user_model):
    # Si tu modelo de usuario exige otros campos (como el rol), agrégalos aquí.
    dueno = django_user_model.objects.create_user("ana", password="x")
    return Parcela.objects.create(
        nombre="La loma",
        propietario=dueno,
        geometria={"type": "Polygon", "coordinates": POLIGONO},
    )


@pytest.fixture
def parcela_sin_poligono(django_user_model):
    dueno = django_user_model.objects.create_user("beto", password="x")
    return Parcela.objects.create(nombre="Sin dibujar", propietario=dueno)


def cliente_de(tmp_path, sesion):
    return crear_cliente(
        tmp_path, sesion=sesion, dormir=lambda s: None, ahora=lambda: AHORA
    )


# --- ModeloElevacion ---


def test_el_modelo_guarda_la_rejilla_y_la_recupera_igual(parcela):
    grid = leer_geotiff(DEM, POLIGONO)
    modelo = ModeloElevacion.desde_grid(grid, parcela, "DEM", origen=Origen.ARCHIVO)
    modelo.save()

    recuperado = ModeloElevacion.objects.get(pk=modelo.pk)
    np.testing.assert_array_equal(recuperado.grid.z, grid.z)
    assert (recuperado.grid.dx, recuperado.grid.dy) == (grid.dx, grid.dy)
    assert recuperado.grid.origen == grid.origen
    assert recuperado.grid.crs == "EPSG:4326"


def test_el_resumen_coincide_con_la_rejilla(parcela):
    grid = leer_geotiff(DEM, POLIGONO)
    modelo = ModeloElevacion.desde_grid(grid, parcela, "DEM", origen=Origen.ARCHIVO)
    assert (modelo.filas, modelo.columnas) == grid.shape
    assert modelo.celdas_validas == int(grid.validos.sum())
    assert modelo.elevacion_min == pytest.approx(np.nanmin(grid.z))
    assert modelo.elevacion_max == pytest.approx(np.nanmax(grid.z))
    assert modelo.crs == "EPSG:4326"


def test_un_dem_importado_es_un_dato_medido(parcela):
    modelo = importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    assert modelo.es_estimado is False


def test_los_modelos_se_listan_del_mas_reciente_al_mas_antiguo(parcela):
    primero = importar_geotiff(parcela, DEM.read_bytes(), "uno.tif")
    segundo = importar_geotiff(parcela, DEM.read_bytes(), "dos.tif")
    assert list(parcela.modelos_elevacion.all()) == [segundo, primero]


def test_al_borrar_la_parcela_se_borran_sus_modelos(parcela):
    importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    parcela.delete()
    assert ModeloElevacion.objects.count() == 0


# --- importar_geotiff ---


def test_importa_un_geotiff_recortado_a_la_parcela(parcela):
    modelo = importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")
    assert modelo.origen == Origen.ARCHIVO
    assert modelo.fuente == "cima.tif"
    assert modelo.nombre == "Importado: cima.tif"
    assert modelo.fecha_consulta is not None
    assert modelo.parcela == parcela
    assert modelo.filas < 40  # se recortó: el archivo completo tiene 40 filas


def test_importa_desde_un_archivo_abierto_y_acepta_un_nombre(parcela):
    with DEM.open("rb") as archivo:
        modelo = importar_geotiff(parcela, archivo, "cima.tif", nombre="Mi DEM")
    assert modelo.nombre == "Mi DEM"


def test_sin_poligono_se_conserva_todo_el_archivo(parcela_sin_poligono):
    modelo = importar_geotiff(parcela_sin_poligono, DEM.read_bytes(), "cima.tif")
    assert (modelo.filas, modelo.columnas) == (40, 40)


def test_un_archivo_invalido_no_deja_nada_guardado(parcela):
    with pytest.raises(ImportacionInvalida):
        importar_geotiff(parcela, b"esto no es un tif", "malo.tif")
    assert ModeloElevacion.objects.count() == 0


def test_un_geotiff_que_no_cubre_la_parcela_no_se_guarda(django_user_model):
    dueno = django_user_model.objects.create_user("carla", password="x")
    lejana = Parcela.objects.create(
        nombre="Lejos",
        propietario=dueno,
        geometria={
            "type": "Polygon",
            "coordinates": [
                [
                    [-98.0, 19.0],
                    [-97.9, 19.0],
                    [-97.9, 19.1],
                    [-98.0, 19.1],
                    [-98.0, 19.0],
                ]
            ],
        },
    )
    with pytest.raises(ImportacionInvalida, match="no cubre"):
        importar_geotiff(lejana, DEM.read_bytes(), "cima.tif")
    assert ModeloElevacion.objects.count() == 0


# --- descargar_dem_opentopography ---


def test_descarga_y_guarda_el_dem_como_dato_externo(parcela, tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, DEM.read_bytes()))
    modelo = descargar_dem_opentopography(
        parcela, api_key="mi-llave", cliente=cliente_de(tmp_path, sesion)
    )

    assert modelo.origen == Origen.EXTERNA
    assert modelo.fuente == "OpenTopography · Copernicus GLO-30"
    assert modelo.fecha_consulta == AHORA
    assert modelo.es_estimado is False
    assert modelo.filas < 40

    # Se pidió exactamente el recuadro de la parcela con su margen
    recuadro = recuadro_de_poligono(POLIGONO)
    (consulta,) = sesion.consultas
    assert float(consulta["west"]) == recuadro["west"]
    assert float(consulta["north"]) == recuadro["north"]
    assert consulta["API_Key"] == "mi-llave"


def test_la_llave_sale_de_la_variable_de_entorno(parcela, tmp_path, monkeypatch):
    monkeypatch.setenv(servicios.VARIABLE_LLAVE, "llave-del-env")
    sesion = SesionFalsa(RespuestaFalsa(200, DEM.read_bytes()))
    descargar_dem_opentopography(parcela, cliente=cliente_de(tmp_path, sesion))
    assert sesion.consultas[0]["API_Key"] == "llave-del-env"


def test_sin_llave_falla_con_un_mensaje_claro(parcela, tmp_path, monkeypatch):
    monkeypatch.delenv(servicios.VARIABLE_LLAVE, raising=False)
    sesion = SesionFalsa()
    with pytest.raises(FaltaLlave):
        descargar_dem_opentopography(parcela, cliente=cliente_de(tmp_path, sesion))
    assert sesion.consultas == []


def test_la_parcela_debe_tener_poligono(parcela_sin_poligono, tmp_path):
    sesion = SesionFalsa()
    with pytest.raises(ParcelaSinPoligono):
        descargar_dem_opentopography(
            parcela_sin_poligono, api_key="x", cliente=cliente_de(tmp_path, sesion)
        )
    assert sesion.consultas == []


def test_si_el_servicio_falla_no_se_guarda_nada(parcela, tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(401, b"Unauthorized"))
    with pytest.raises(FuenteNoDisponible):
        descargar_dem_opentopography(
            parcela, api_key="mala", cliente=cliente_de(tmp_path, sesion)
        )
    assert ModeloElevacion.objects.count() == 0


def test_descargar_dos_veces_no_repite_la_consulta(parcela, tmp_path):
    sesion = SesionFalsa(RespuestaFalsa(200, DEM.read_bytes()))
    cliente = cliente_de(tmp_path, sesion)
    descargar_dem_opentopography(parcela, api_key="mi-llave", cliente=cliente)
    segundo = descargar_dem_opentopography(parcela, api_key="mi-llave", cliente=cliente)
    assert len(sesion.consultas) == 1
    assert ModeloElevacion.objects.count() == 2
    assert segundo.fecha_consulta == AHORA  # la fecha de la descarga, no la de hoy


def test_usa_la_carpeta_de_cache_de_la_configuracion(
    parcela, tmp_path, settings, monkeypatch
):
    settings.DATOS_CACHE_DIR = tmp_path
    usada = []
    original = servicios.opentopography.descargar_dem

    def espia(recuadro, llave, carpeta, **kwargs):
        usada.append(carpeta)
        return original(recuadro, llave, carpeta, **kwargs)

    monkeypatch.setattr(servicios.opentopography, "descargar_dem", espia)
    sesion = SesionFalsa(RespuestaFalsa(200, DEM.read_bytes()))
    descargar_dem_opentopography(
        parcela, api_key="x", cliente=cliente_de(tmp_path, sesion)
    )
    assert usada == [tmp_path / "opentopography"]
