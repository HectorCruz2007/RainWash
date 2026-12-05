"""Mapas en PNG (RF-07) y visor 3D (RF-02.4 a 02.10, 05.10) del terreno."""

from io import BytesIO

import numpy as np
import pytest
from django.urls import reverse
from PIL import Image

from apps.comun.models import Origen
from apps.parcelas.models import Parcela
from apps.terreno import analisis, mapas, visor3d
from apps.terreno.models import ModeloElevacion
from motor.geodesia import crs_local
from motor.grid import Grid

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def dueno(django_user_model):
    return django_user_model.objects.create_user("dueno", password="x", rol="productor")


def guardar_dem(parcela, crs=None):
    """Valle en V de 30 × 20 celdas de 10 m con un hoyo, centrado en (-99.1, 19.4)."""
    x, y = np.meshgrid(np.arange(30.0), np.arange(20.0))
    z = 100 + np.abs(x - 15) * 0.4 + 0.2 * y
    z[12, 20] -= 2
    grid = Grid(z, 10, 10, origen=(-150, -100), crs=crs_local(-99.1, 19.4) if crs is None else crs)
    modelo = ModeloElevacion.desde_grid(grid, parcela, "Valle", origen=Origen.CALCULADO)
    modelo.save()
    return modelo


@pytest.fixture
def modelo(dueno):
    return guardar_dem(Parcela.objects.create(nombre="Valle", propietario=dueno))


@pytest.fixture
def analizado(modelo):
    analisis.analizar(modelo, umbral_celdas=10)
    return modelo


def test_colorear_pone_nan_transparente():
    rgba = mapas.colorear(np.array([[0.0, 1.0, np.nan]]), "agua", 0, 1)
    assert rgba.shape == (1, 3, 4)
    assert list(rgba[0, 0, :3]) == mapas._rgb(mapas.PALETAS["agua"][0])
    assert list(rgba[0, 1, :3]) == mapas._rgb(mapas.PALETAS["agua"][-1])
    assert (rgba[0, 0, 3], rgba[0, 2, 3]) == (255, 0)


def test_limites_rodean_el_centro(modelo):
    (sur, oeste), (norte, este) = mapas.limites(modelo.grid)
    assert sur < 19.4 < norte and oeste < -99.1 < este


def test_reproyeccion_conserva_los_valores(modelo):
    imagen, _ = mapas.a_longitud_latitud(modelo.grid.z, modelo.grid)
    finitos = imagen[np.isfinite(imagen)]
    assert finitos.min() >= modelo.elevacion_min and finitos.max() <= modelo.elevacion_max
    assert np.isfinite(imagen).mean() > 0.9  # la proyección local casi no gira la rejilla


def test_sin_sistema_de_coordenadas(dueno):
    sin_crs = guardar_dem(Parcela.objects.create(nombre="X", propietario=dueno), crs="")
    with pytest.raises(ValueError):
        mapas.limites(sin_crs.grid)


def test_variables_que_requieren_analisis(modelo):
    assert [v.clave for v in mapas.disponibles(None)] == ["elevacion", "pendiente"]
    with pytest.raises(ValueError):
        mapas.matriz_de("acumulacion", modelo, None)


@pytest.mark.parametrize("variable", list(mapas.VARIABLES))
def test_png_de_cada_variable(analizado, variable):
    contenido, limites, leyenda = mapas.png(variable, analizado, analizado.analisis.first())
    imagen = Image.open(BytesIO(contenido))
    assert imagen.mode == "RGBA" and min(imagen.size) >= 2
    assert len(limites) == 2 and leyenda.colores


def test_leyenda_de_direccion_tiene_los_ocho_vecinos(analizado):
    valores = mapas.matriz_de("direccion", analizado, analizado.analisis.first())
    leyenda = mapas.leyenda("direccion", valores)
    assert [etiqueta for _, etiqueta in leyenda.colores] == mapas.NOMBRES_DIRECCION


def test_figura_3d_con_capas(analizado):
    figura = visor3d.figura(
        analizado, analizado.analisis.first(), color="acumulacion",
        capas=["extremos", "rutas", "concentracion"],
    )
    nombres = [trazo.name for trazo in figura.data]
    assert nombres[0] == "Terreno"
    assert {"Rutas de escurrimiento", "Puntos de concentración"} <= set(nombres)
    assert "Picos" in nombres or "Valles" in nombres


def test_exageracion_automatica_de_terreno_plano(modelo):
    assert 1.0 <= visor3d.exageracion_automatica(modelo.grid) <= visor3d.EXAGERACION_MAXIMA


def test_vista_png(client, dueno, analizado):
    client.force_login(dueno)
    respuesta = client.get(reverse("terreno:mapa", args=[analizado.pk, "pendiente"]))
    assert respuesta["Content-Type"] == "image/png"
    assert client.get(reverse("terreno:mapa", args=[analizado.pk, "nada"])).status_code == 404


def test_vista_png_sin_analisis_da_404(client, dueno, modelo):
    client.force_login(dueno)
    assert client.get(reverse("terreno:mapa", args=[modelo.pk, "acumulacion"])).status_code == 404


def test_detalle_trae_las_variables_del_mapa(client, dueno, analizado):
    client.force_login(dueno)
    datos = client.get(reverse("terreno:detalle", args=[analizado.pk])).context["datos_mapa"]
    claves = [v["clave"] for v in datos["variables"]]
    assert claves[:2] == ["elevacion", "pendiente"] and "acumulacion" in claves
    assert datos["rutas"]["type"] == "FeatureCollection"


def test_vista_3d(client, dueno, analizado):
    client.force_login(dueno)
    url = reverse("terreno:visor3d", args=[analizado.pk])
    pagina = client.get(url)
    assert pagina.context["capas"] == ["extremos", "rutas"]
    assert "cdn.plot.ly" in pagina.content.decode()
    pagina = client.get(url, {"color": "direccion", "exageracion": "abc", "capas": ["rutas"]})
    assert pagina.context["color"] == "elevacion"  # la dirección no se ofrece en 3D
    assert pagina.context["capas"] == ["rutas"]


def test_otro_productor_no_ve_mapas_ni_3d(client, django_user_model, analizado):
    otro = django_user_model.objects.create_user("otro", password="x", rol="productor")
    client.force_login(otro)
    assert client.get(reverse("terreno:visor3d", args=[analizado.pk])).status_code == 404
    url_png = reverse("terreno:mapa", args=[analizado.pk, "elevacion"])
    assert client.get(url_png).status_code == 404
