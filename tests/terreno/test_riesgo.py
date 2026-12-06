"""Pruebas de la capa de la app para la susceptibilidad (RF-08)."""

from pathlib import Path

import numpy as np
import pytest
from django.core.exceptions import FieldDoesNotExist
from django.urls import reverse

from apps.parcelas.models import Parcela
from apps.terreno import riesgo
from apps.terreno.forms_riesgo import UmbralesForm
from apps.terreno.importacion import mascara_de_poligono
from apps.terreno.servicios import importar_geotiff
from motor.grid import Grid
from motor.susceptibilidad import SIN_DATO, Umbrales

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
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def usuario(django_user_model):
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
def modelo(parcela):
    return importar_geotiff(parcela, DEM.read_bytes(), "cima.tif")


@pytest.fixture
def evaluacion(modelo):
    return riesgo.evaluar_modelo(modelo)


# --- Máscara de la parcela ---


def test_la_mascara_de_poligono_marca_las_celdas_de_adentro():
    grid = Grid(np.zeros((5, 5)), 0.001, 0.001, (-99.0, 19.0), crs="EPSG:4326")
    cuadro = [
        [
            [-98.9995, 19.0005],
            [-98.9975, 19.0005],
            [-98.9975, 19.0025],
            [-98.9995, 19.0025],
            [-98.9995, 19.0005],
        ]
    ]
    mascara = mascara_de_poligono(grid, cuadro)
    esperada = np.zeros((5, 5), dtype=bool)
    esperada[1:3, 1:3] = True
    np.testing.assert_array_equal(mascara, esperada)


# --- Evaluación y estadísticas ---


def test_solo_se_evalua_dentro_de_la_parcela(evaluacion):
    r = evaluacion.resultado
    fuera = ~evaluacion.mascara
    assert (r.nivel_riesgo[fuera] == SIN_DATO).all()
    assert (r.nivel_riesgo[evaluacion.mascara] >= 0).all()


def test_las_estadisticas_suman_el_area_evaluada(evaluacion):
    stats = riesgo.estadisticas(evaluacion)
    for clave in ("riesgo", "inundacion", "erosion"):
        assert sum(f["m2"] for f in stats[clave].values()) == pytest.approx(
            stats["total"]["m2"]
        )
        assert sum(f["pct"] for f in stats[clave].values()) == pytest.approx(100.0)
    celdas = int(evaluacion.mascara.sum())
    assert stats["total"]["m2"] == pytest.approx(celdas * evaluacion.area_celda_m2)


def test_con_percentiles_los_tres_niveles_tienen_celdas(evaluacion):
    niveles = evaluacion.resultado.nivel_riesgo
    for k in (0, 1, 2):
        assert (niveles == k).any()


def test_los_umbrales_absolutos_mandan_sobre_los_percentiles(modelo):
    todo_alto = riesgo.evaluar_modelo(modelo, umbrales=Umbrales(-1e9, -1e9, -1e9, -1e9))
    niveles = todo_alto.resultado.nivel_riesgo
    assert (niveles[todo_alto.mascara] == 2).all()
    assert todo_alto.resultado.umbrales == Umbrales(-1e9, -1e9, -1e9, -1e9)


def test_un_dem_sin_poligono_se_evalua_completo(usuario):
    sin_poligono = Parcela.objects.create(nombre="Sin polígono", propietario=usuario)
    modelo = importar_geotiff(sin_poligono, DEM.read_bytes(), "todo.tif")
    evaluacion = riesgo.evaluar_modelo(modelo)
    assert evaluacion.mascara.sum() == modelo.celdas_validas


# --- Capas, leyenda y 3D ---


@pytest.mark.parametrize("clave", list(riesgo.CAPAS))
def test_cada_capa_es_un_png_con_limites_y_leyenda(evaluacion, clave):
    datos, limites = riesgo.png_capa(evaluacion, clave)
    assert datos.startswith(b"\x89PNG")
    (sur, oeste), (norte, este) = limites
    assert sur < norte and oeste < este
    assert riesgo.leyenda(clave).colores


def test_la_leyenda_de_niveles_va_de_alto_a_bajo():
    etiquetas = [etiqueta for _, etiqueta in riesgo.leyenda("riesgo").colores]
    assert etiquetas == ["Nivel alto", "Nivel medio", "Nivel bajo"]


def test_las_capas_para_el_mapa_se_pueden_serializar(evaluacion):
    import json

    capas = riesgo.capas_para_mapa(evaluacion)
    assert [c["clave"] for c in capas] == list(riesgo.CAPAS)
    json.dumps(capas)
    assert capas[0]["imagen"].startswith("data:image/png;base64,")


def test_la_figura_3d_colorea_por_nivel(evaluacion):
    figura = riesgo.figura_3d(evaluacion, "riesgo")
    superficie = figura.data[0]
    assert superficie.cmin == -0.5 and superficie.cmax == 2.5
    assert set(
        np.unique(superficie.surfacecolor[np.isfinite(superficie.surfacecolor)])
    ) <= {0, 1, 2}


def test_la_figura_3d_rechaza_capas_que_no_son_de_niveles(evaluacion):
    with pytest.raises(ValueError):
        riesgo.figura_3d(evaluacion, "zonas_bajas")


# --- Puntos de desborde y parcelas vecinas ---


def test_los_puntos_de_desborde_estan_en_el_borde_y_ordenados(evaluacion):
    salidas = riesgo.puntos_de_desborde(evaluacion, acumulacion_minima=1)
    assert salidas
    acumulaciones = [s.acumulacion for s in salidas]
    assert acumulaciones == sorted(acumulaciones, reverse=True)
    for s in salidas:
        assert evaluacion.mascara[s.i, s.j]
        assert -99.1 < s.longitud < -99.09 and 19.49 < s.latitud < 19.5


def _evaluacion_de_rampa(parcela):
    """Una rampa que baja hacia el este, en un grid de 10 × 10 m en UTM ficticio."""
    n = 11
    x, _y = np.meshgrid(np.arange(n), np.arange(n))
    grid = Grid(
        (10.0 - x).astype(float), 0.0001, 0.0001, (-99.095, 19.493), crs="EPSG:4326"
    )
    modelo = type(
        "M", (), {"grid": grid, "parcela": parcela, "parcela_id": parcela.pk}
    )()
    return riesgo.evaluar_modelo(modelo)


def test_las_parcelas_vecinas_cuesta_abajo_reciben_el_agua(parcela, usuario):
    evaluacion = _evaluacion_de_rampa(parcela)
    salidas = riesgo.puntos_de_desborde(evaluacion, acumulacion_minima=1)
    assert salidas
    este = max(s.longitud for s in salidas)
    # Una parcela pegada al borde este, otra al oeste (contra la pendiente)
    abajo = Parcela.objects.create(
        nombre="Abajo",
        propietario=usuario,
        geometria={
            "type": "Polygon",
            "coordinates": [
                [
                    [este + 0.0003, 19.4925],
                    [este + 0.0008, 19.4925],
                    [este + 0.0008, 19.4945],
                    [este + 0.0003, 19.4945],
                    [este + 0.0003, 19.4925],
                ]
            ],
        },
    )
    Parcela.objects.create(
        nombre="Arriba",
        propietario=usuario,
        geometria={
            "type": "Polygon",
            "coordinates": [
                [
                    [-99.1, 19.4925],
                    [-99.0975, 19.4925],
                    [-99.0975, 19.4945],
                    [-99.1, 19.4945],
                    [-99.1, 19.4925],
                ]
            ],
        },
    )
    afectadas = riesgo.parcelas_afectadas(evaluacion, usuario, salidas, distancia_m=100)
    assert [a.parcela for a in afectadas] == [abajo]


def test_una_parcela_ajena_no_aparece(parcela, usuario, django_user_model, monkeypatch):
    evaluacion = _evaluacion_de_rampa(parcela)
    salidas = riesgo.puntos_de_desborde(evaluacion, acumulacion_minima=1)
    este = max(s.longitud for s in salidas)
    otro = django_user_model.objects.create_user("beto", password="x")
    Parcela.objects.create(
        nombre="Ajena",
        propietario=otro,
        geometria={
            "type": "Polygon",
            "coordinates": [
                [
                    [este + 0.0003, 19.4925],
                    [este + 0.0008, 19.4925],
                    [este + 0.0008, 19.4945],
                    [este + 0.0003, 19.4945],
                    [este + 0.0003, 19.4925],
                ]
            ],
        },
    )
    monkeypatch.setattr(type(usuario), "ve_todo", False)
    assert riesgo.parcelas_afectadas(evaluacion, usuario, salidas) == []


# --- Formulario de umbrales ---


def test_el_formulario_vacio_usa_los_percentiles_por_omision():
    formulario = UmbralesForm({})
    assert formulario.is_valid()
    assert formulario.cleaned_data["umbrales"] is None
    assert formulario.cleaned_data["percentil_medio"] == riesgo.PERCENTIL_MEDIO


def test_los_cuatro_umbrales_absolutos_forman_un_objeto():
    formulario = UmbralesForm(
        {"twi_medio": 5, "twi_alto": 8, "spi_medio": 1, "spi_alto": 4}
    )
    assert formulario.is_valid()
    assert formulario.cleaned_data["umbrales"] == Umbrales(5, 8, 1, 4)


@pytest.mark.parametrize(
    "datos",
    [
        {"twi_medio": 5},  # incompletos
        {"twi_medio": 9, "twi_alto": 8, "spi_medio": 1, "spi_alto": 4},  # medio > alto
        {"percentil_medio": 90, "percentil_alto": 70},
        {"percentil_alto": 150},
    ],
)
def test_umbrales_invalidos_se_rechazan(datos):
    assert not UmbralesForm(datos).is_valid()


# --- Vista ---


@pytest.fixture
def cliente(client, usuario):
    client.force_login(usuario)
    return client


def test_la_pagina_exige_sesion(client, modelo):
    respuesta = client.get(reverse("terreno:susceptibilidad", args=[modelo.pk]))
    assert respuesta.status_code == 302
    assert reverse("login") in respuesta["Location"]


def test_la_pagina_muestra_mapa_estadisticas_y_3d(cliente, modelo):
    respuesta = cliente.get(reverse("terreno:susceptibilidad", args=[modelo.pk]))
    assert respuesta.status_code == 200
    contenido = respuesta.content.decode()
    assert "Mapa de riesgo potencial" in contenido
    assert "Superficie por nivel" in contenido
    assert "datos-capas" in contenido
    assert "plotly" in contenido.lower()
    assert len(respuesta.context["capas"]) == len(riesgo.CAPAS)


def test_la_pagina_acepta_umbrales_por_la_url(cliente, modelo):
    url = reverse("terreno:susceptibilidad", args=[modelo.pk])
    respuesta = cliente.get(
        url, {"percentil_medio": 50, "percentil_alto": 80, "capa3d": "erosion"}
    )
    assert respuesta.status_code == 200
    assert respuesta.context["capa_3d"] == "erosion"


def test_umbrales_invalidos_muestran_el_error_sin_romper(cliente, modelo):
    url = reverse("terreno:susceptibilidad", args=[modelo.pk])
    respuesta = cliente.get(url, {"twi_medio": 5})
    assert respuesta.status_code == 200
    assert "cuatro umbrales" in respuesta.content.decode()


def test_una_capa_3d_desconocida_vuelve_a_riesgo(cliente, modelo):
    url = reverse("terreno:susceptibilidad", args=[modelo.pk])
    assert cliente.get(url, {"capa3d": "zonas_bajas"}).context["capa_3d"] == "riesgo"


def test_no_se_ve_el_modelo_de_otro_usuario(
    cliente, usuario, modelo, django_user_model, monkeypatch
):
    monkeypatch.setattr(type(usuario), "ve_todo", False)
    ajeno = django_user_model.objects.create_user("beto", password="x")
    otra = Parcela.objects.create(nombre="Ajena", propietario=ajeno)
    ajeno_modelo = importar_geotiff(otra, DEM.read_bytes(), "ajeno.tif")
    respuesta = cliente.get(reverse("terreno:susceptibilidad", args=[ajeno_modelo.pk]))
    assert respuesta.status_code == 404
