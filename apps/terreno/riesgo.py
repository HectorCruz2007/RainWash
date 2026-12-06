"""Susceptibilidad a inundación y erosión de un DEM de la parcela (RF-08).

Casos de uso que llaman las vistas; el cálculo de los índices está en
motor/susceptibilidad.py. Aquí se aplica a un ModeloElevacion (recortado al polígono de
la parcela), y se produce lo que muestra la página: estadísticas por nivel, capas en
PNG para Leaflet, la superficie en 3D coloreada por nivel, los puntos de desborde y las
parcelas vecinas a las que llegaría el agua.
"""

import base64
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import plotly.graph_objects as go
import shapely
from PIL import Image
from pyproj import Transformer
from shapely.geometry import Point, shape

from apps.parcelas.models import Parcela
from motor import flujo, susceptibilidad, topografia
from motor.susceptibilidad import NIVELES, SIN_DATO, Umbrales

from . import mapas, visor3d
from .importacion import mascara_de_poligono

COLORES_NIVEL = ["#2ca25f", "#fec44f", "#d7301f"]  # bajo, medio, alto
COLOR_MASCARA = "#6a3d9a"
PUNTOS_DE_DESBORDE = 10
DISTANCIA_VECINAS_M = 100.0
M_POR_GRADO_LAT = 110_574.0
M_POR_GRADO_LON = 111_320.0

# Valores iniciales de la pantalla (los umbrales por percentil se calculan con el DEM)
PERCENTIL_MEDIO = 70.0
PERCENTIL_ALTO = 90.0


@dataclass(frozen=True)
class Capa:
    clave: str
    nombre: str
    niveles: bool  # True: tres niveles; False: presente o ausente
    descripcion: str


CAPAS = {
    c.clave: c
    for c in [
        Capa(
            "riesgo",
            "Riesgo potencial",
            True,
            "El mayor entre la susceptibilidad a inundación y a erosión (RF-08.6, RF-08.7).",
        ),
        Capa(
            "inundacion",
            "Inundación",
            True,
            "Por índice topográfico de humedad (TWI): dónde se junta el agua (RF-08.1, RF-08.2).",
        ),
        Capa(
            "erosion",
            "Erosión",
            True,
            "Por índice de potencia de la corriente (SPI): dónde el agua tiene fuerza (RF-08.4).",
        ),
        Capa(
            "zonas_bajas",
            "Zonas bajas",
            False,
            "Depresiones y áreas planas a donde llega agua (RF-08.1).",
        ),
        Capa(
            "pendientes",
            "Pendientes pronunciadas",
            False,
            "Laderas con pendiente igual o mayor al umbral (RF-08.3).",
        ),
    ]
}


@dataclass(frozen=True)
class Salida:
    """Una celda por donde el agua sale de la parcela (posible desborde, RF-08.5)."""

    i: int
    j: int
    longitud: float
    latitud: float
    acumulacion: float
    direccion: int  # índice de flujo.DESPLAZAMIENTOS, o SIN_DIRECCION


@dataclass(frozen=True)
class Evaluacion:
    modelo: object
    grid: object
    resultado: susceptibilidad.Susceptibilidad
    direccion: np.ndarray
    acumulacion: np.ndarray
    mascara: np.ndarray
    pendiente_pronunciada_pct: float

    @property
    def area_celda_m2(self) -> float:
        dx, dy = self.grid.paso_en_metros()
        return abs(dx * dy)


@dataclass(frozen=True)
class ParcelaAfectada:
    parcela: Parcela
    acumulacion: float  # celdas que drenan hacia ella por su mejor salida
    distancia_m: float


def evaluar_modelo(
    modelo,
    *,
    umbrales: Umbrales | None = None,
    p_medio: float = PERCENTIL_MEDIO,
    p_alto: float = PERCENTIL_ALTO,
    pendiente_pronunciada_pct: float = susceptibilidad.PENDIENTE_PRONUNCIADA_PCT,
) -> Evaluacion:
    """Evalúa la susceptibilidad del DEM, solo dentro del polígono de la parcela.

    Sin `umbrales` se usan los percentiles `p_medio` y `p_alto` de los índices del
    propio terreno (así siempre hay celdas en los tres niveles).
    """
    grid = modelo.grid
    geometria = modelo.parcela.geometria
    mascara = grid.validos.copy()
    if geometria:
        en_parcela = mascara_de_poligono(grid, geometria["coordinates"])
        if (en_parcela & mascara).any():
            mascara &= en_parcela

    relleno = flujo.rellenar_depresiones(grid)
    direccion = flujo.direccion_d8(relleno)
    acumulado = flujo.acumulacion(relleno, direccion)
    _, pendiente_pct = topografia.pendiente(grid)
    profundidad = flujo.profundidad_de_depresiones(grid)
    dx, dy = grid.paso_en_metros()
    twi, spi = susceptibilidad.indices(acumulado, pendiente_pct, dx, dy)
    if umbrales is None:
        con_dato = np.where(mascara, twi, np.nan)
        umbrales = susceptibilidad.umbrales_por_percentil(
            con_dato, np.where(mascara, spi, np.nan), mascara, p_medio, p_alto
        )
    resultado = susceptibilidad.evaluar(
        twi,
        spi,
        profundidad,
        pendiente_pct,
        umbrales,
        mascara,
        acumulacion=acumulado,
        pendiente_pronunciada_pct=pendiente_pronunciada_pct,
    )
    return Evaluacion(
        modelo,
        grid,
        resultado,
        direccion,
        acumulado,
        mascara,
        pendiente_pronunciada_pct,
    )


# --- Estadísticas (RF-08.8) ---


def estadisticas(evaluacion: Evaluacion) -> dict:
    """Superficie por nivel de riesgo, inundación y erosión, y de las zonas marcadas."""
    r = evaluacion.resultado
    celda = evaluacion.area_celda_m2
    total = float(np.count_nonzero(r.nivel_riesgo != SIN_DATO)) * celda

    def fila(m2):
        return {"m2": m2, "ha": m2 / 10_000, "pct": 100 * m2 / total if total else 0.0}

    def por_nivel(niveles):
        return {
            nombre: fila(m2)
            for nombre, m2 in susceptibilidad.superficie_por_nivel(
                niveles, celda
            ).items()
        }

    return {
        "total": fila(total),
        "riesgo": por_nivel(r.nivel_riesgo),
        "inundacion": por_nivel(r.nivel_inundacion),
        "erosion": por_nivel(r.nivel_erosion),
        "zonas_bajas": fila(float(r.zonas_bajas.sum()) * celda),
        "pendientes": fila(float(r.pendientes_pronunciadas.sum()) * celda),
    }


# --- Capas para el mapa (RF-08.7) ---


def _matriz_de_capa(clave, resultado):
    if CAPAS[clave].niveles:
        niveles = getattr(resultado, f"nivel_{clave}")
        return np.where(niveles == SIN_DATO, np.nan, niveles.astype(float))
    marcada = (
        resultado.zonas_bajas
        if clave == "zonas_bajas"
        else resultado.pendientes_pronunciadas
    )
    return np.where(marcada, 0.0, np.nan)


def leyenda(clave) -> mapas.Leyenda:
    capa = CAPAS[clave]
    if capa.niveles:
        # De arriba abajo: del más alto al más bajo
        colores = [(COLORES_NIVEL[k], f"Nivel {NIVELES[k]}") for k in (2, 1, 0)]
    else:
        colores = [(COLOR_MASCARA, capa.nombre)]
    return mapas.Leyenda(capa.nombre, "", colores)


def png_capa(evaluacion: Evaluacion, clave, lado_maximo_px=700):
    """(PNG en bytes, límites [[sur, oeste], [norte, este]]) de una capa, para Leaflet."""
    matriz = _matriz_de_capa(clave, evaluacion.resultado)
    imagen, limites = mapas.a_longitud_latitud(matriz, evaluacion.grid, lado_maximo_px)
    colores = COLORES_NIVEL if CAPAS[clave].niveles else [COLOR_MASCARA]
    salida = BytesIO()
    Image.fromarray(mapas.colorear_categorias(imagen, colores)).save(
        salida, format="PNG", optimize=True
    )
    return salida.getvalue(), limites


def capas_para_mapa(evaluacion: Evaluacion) -> list[dict]:
    """Todas las capas listas para la plantilla: PNG en base64, leyenda y límites."""
    capas = []
    for clave, capa in CAPAS.items():
        datos, limites = png_capa(evaluacion, clave)
        capas.append(
            {
                "clave": clave,
                "nombre": capa.nombre,
                "descripcion": capa.descripcion,
                "imagen": "data:image/png;base64," + base64.b64encode(datos).decode(),
                "limites": limites,
                "leyenda": {
                    "titulo": capa.nombre,
                    "colores": [list(par) for par in leyenda(clave).colores],
                },
            }
        )
    return capas


# --- Superficie en 3D (RF-07.9) ---


def figura_3d(evaluacion: Evaluacion, clave="riesgo", exageracion=None):
    """Superficie del terreno coloreada por nivel de susceptibilidad."""
    if clave not in CAPAS or not CAPAS[clave].niveles:
        raise ValueError("Solo se pueden dibujar en 3D las capas de niveles.")
    grid = evaluacion.grid
    z = grid.z_con_nan()
    if exageracion is None:
        exageracion = visor3d.exageracion_automatica(grid)
    paso = visor3d._submuestreo(grid)
    x, y = visor3d._coordenadas_locales(grid)
    niveles = _matriz_de_capa(clave, evaluacion.resultado)

    # Escala por tramos: cada nivel k ocupa el tercio k de [-0.5, 2.5]
    escala = []
    for k, color in enumerate(COLORES_NIVEL):
        escala += [[k / 3, color], [(k + 1) / 3, color]]
    superficie = go.Surface(
        x=x[::paso],
        y=y[::paso],
        z=z[::paso, ::paso],
        surfacecolor=niveles[::paso, ::paso],
        cmin=-0.5,
        cmax=2.5,
        colorscale=escala,
        colorbar={
            "title": {"text": CAPAS[clave].nombre},
            "tickvals": [0, 1, 2],
            "ticktext": list(NIVELES),
            "len": 0.5,
        },
        hovertemplate="x %{x:.0f} m<br>y %{y:.0f} m<br>z %{z:.2f} m<extra></extra>",
    )
    figura = go.Figure([superficie])
    ancho, largo = x[-1] or 1.0, y[-1] or 1.0
    alto = (np.nanmax(z) - np.nanmin(z)) * float(exageracion)
    lado = max(ancho, largo)
    figura.update_layout(
        height=560,
        margin={"l": 0, "r": 0, "t": 20, "b": 0},
        scene={
            "xaxis_title": "x (m, al este)",
            "yaxis_title": "y (m, al norte)",
            "zaxis": {"title": {"text": "elevación (m)"}, "nticks": 5},
            "aspectmode": "manual",
            "aspectratio": {
                "x": ancho / lado,
                "y": largo / lado,
                "z": max(alto / lado, 0.05),
            },
        },
    )
    return figura


# --- Puntos de desborde y parcelas vecinas (RF-08.5, RF-08.9) ---


def _a_geograficas(grid):
    """Función (x, y) del grid → (longitud, latitud)."""
    if grid.crs == "EPSG:4326":
        return lambda x, y: (x, y)
    transformador = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    return transformador.transform


def puntos_de_desborde(
    evaluacion: Evaluacion, n=PUNTOS_DE_DESBORDE, acumulacion_minima=None
):
    """Las celdas por las que más agua sale de la parcela, de mayor a menor acumulación.

    Una celda es salida si su receptora cae fuera de la zona evaluada (otro terreno,
    sin dato o fuera de la rejilla), o si no tiene receptora. `acumulacion_minima` por
    omisión es el 1 % de las celdas evaluadas, y al menos 5.
    """
    grid, mascara = evaluacion.grid, evaluacion.mascara
    direccion, acumulado = evaluacion.direccion, evaluacion.acumulacion
    filas, columnas = grid.shape
    if acumulacion_minima is None:
        acumulacion_minima = max(5, 0.01 * int(mascara.sum()))

    es_salida = np.zeros(grid.shape, dtype=bool)
    for k, (di, dj) in enumerate(flujo.DESPLAZAMIENTOS):
        i, j = np.nonzero(mascara & (direccion == k))
        ni, nj = i + di, j + dj
        fuera = (ni < 0) | (ni >= filas) | (nj < 0) | (nj >= columnas)
        destino_dentro = np.zeros(i.shape, dtype=bool)
        buenos = ~fuera
        destino_dentro[buenos] = mascara[ni[buenos], nj[buenos]]
        es_salida[i[~destino_dentro], j[~destino_dentro]] = True
    es_salida |= mascara & (direccion == flujo.SIN_DIRECCION)
    es_salida &= np.nan_to_num(acumulado) >= acumulacion_minima

    i, j = np.nonzero(es_salida)
    orden = np.argsort(-acumulado[i, j], kind="stable")[:n]
    a_geo = _a_geograficas(grid)
    salidas = []
    for i0, j0 in zip(i[orden], j[orden], strict=True):
        x = grid.origen[0] + j0 * grid.dx
        y = grid.origen[1] + i0 * grid.dy
        longitud, latitud = a_geo(x, y)
        salidas.append(
            Salida(
                int(i0),
                int(j0),
                float(longitud),
                float(latitud),
                float(acumulado[i0, j0]),
                int(direccion[i0, j0]),
            )
        )
    return salidas


def parcelas_afectadas(
    evaluacion: Evaluacion, usuario, salidas=None, distancia_m=DISTANCIA_VECINAS_M
) -> list[ParcelaAfectada]:
    """Parcelas visibles para el usuario a las que llegaría el agua que sale de esta.

    Desde cada salida se avanza `distancia_m` en la dirección del flujo (si la salida
    no tiene dirección, se mira alrededor) y se busca qué parcela queda a esa distancia
    o menos. Si varias salidas llegan a la misma parcela, se queda la de mayor acumulación.
    """
    if salidas is None:
        salidas = puntos_de_desborde(evaluacion)
    vecinas = []
    for parcela in (
        Parcela.objects.visibles_para(usuario)
        .exclude(pk=evaluacion.modelo.parcela_id)
        .exclude(geometria__isnull=True)
    ):
        try:
            poligono = shape(parcela.geometria)
        except (TypeError, ValueError, KeyError, shapely.errors.ShapelyError):
            continue
        if not poligono.is_empty:
            vecinas.append((parcela, poligono))

    mejores: dict[int, ParcelaAfectada] = {}
    for salida in salidas:
        if salida.direccion == flujo.SIN_DIRECCION:
            di = dj = 0.0
        else:
            di, dj = flujo.DESPLAZAMIENTOS[salida.direccion]
            largo = float(np.hypot(di, dj))
            di, dj = di / largo, dj / largo
        coseno = np.cos(np.radians(salida.latitud))
        destino = Point(
            salida.longitud + dj * distancia_m / (M_POR_GRADO_LON * coseno),
            salida.latitud + di * distancia_m / M_POR_GRADO_LAT,
        )
        for parcela, poligono in vecinas:
            # Distancia en grados convertida a metros con la escala de la latitud
            grados = poligono.distance(destino)
            metros = grados * M_POR_GRADO_LAT
            if metros > distancia_m / 2:
                continue
            actual = mejores.get(parcela.pk)
            if actual is None or salida.acumulacion > actual.acumulacion:
                mejores[parcela.pk] = ParcelaAfectada(
                    parcela, salida.acumulacion, metros
                )
    return sorted(mejores.values(), key=lambda a: -a.acumulacion)
