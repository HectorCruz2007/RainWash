"""Mapas en PNG de las variables del terreno para ponerlos sobre Leaflet (RF-05.1, RF-07).

Cada variable se colorea con una escala (RF-07.5), se reproyecta a longitud y latitud
para que coincida con los mosaicos del mapa y se devuelve como PNG con transparencia
donde no hay dato. La leyenda sale de la misma definición, así el mapa y su leyenda no
se contradicen. Lo usan la página del DEM y, más adelante, los resultados de
simulación y la exportación de mapas.
"""

from dataclasses import dataclass, field
from io import BytesIO

import numpy as np
from PIL import Image
from pyproj import Transformer

from motor import topografia

LADO_MAXIMO_PX = 900

# Escalas de color: listas de colores que se interpolan de forma lineal.
PALETAS = {
    "terreno": ["#1a9850", "#91cf60", "#d9ef8b", "#fee08b", "#fc8d59", "#a6611a", "#f5f5f5"],
    "pendiente": ["#ffffcc", "#fed976", "#fd8d3c", "#e31a1c", "#800026"],
    "agua": ["#f7fbff", "#c6dbef", "#6baed6", "#2171b5", "#08306b"],
    "depresion": ["#fff5eb", "#fdae6b", "#e6550d", "#7f2704"],
}
# Dirección D8: un color por vecino, en el orden de motor.flujo.DESPLAZAMIENTOS.
NOMBRES_DIRECCION = ["Este", "Noreste", "Norte", "Noroeste", "Oeste", "Suroeste", "Sur", "Sureste"]
COLORES_DIRECCION = [
    "#e41a1c", "#ff7f00", "#ffff33", "#4daf4a", "#00ced1", "#377eb8", "#984ea3", "#f781bf",
]


@dataclass(frozen=True)
class Variable:
    clave: str
    nombre: str
    unidad: str
    paleta: str = ""
    logaritmica: bool = False
    categorica: bool = False
    requiere_analisis: bool = True
    descripcion: str = ""


VARIABLES = {
    v.clave: v
    for v in [
        Variable("elevacion", "Elevación", "m", "terreno", requiere_analisis=False,
                 descripcion="Altura del terreno sobre el nivel del mar (RF-02.6)."),
        Variable("pendiente", "Pendiente", "%", "pendiente", requiere_analisis=False,
                 descripcion="Inclinación del terreno, 100·|∇z| (RF-05.1, RF-07.3)."),
        Variable("direccion", "Dirección del flujo", "", categorica=True,
                 descripcion="Hacia qué vecino baja el agua en cada celda, D8 (RF-07.1)."),
        Variable("acumulacion", "Acumulación de flujo", "celdas", "agua", logaritmica=True,
                 descripcion="Cuántas celdas drenan hacia cada celda (RF-07.2)."),
        Variable("concentracion", "Zonas de concentración", "celdas", "agua",
                 logaritmica=True,
                 descripcion="Acumulación solo en los cauces: donde se junta el agua (RF-07.4)."),
        Variable("depresiones", "Depresiones", "m", "depresion",
                 descripcion="Profundidad de los hoyos donde se estanca el agua (RF-02.9)."),
    ]
}


@dataclass
class Leyenda:
    titulo: str
    unidad: str
    colores: list = field(default_factory=list)  # [(color, etiqueta)] de arriba abajo
    logaritmica: bool = False


def matriz_de(variable, modelo, analisis=None):
    """La matriz de la variable para ese DEM (y su análisis, si la variable lo necesita)."""
    grid = modelo.grid
    if variable == "elevacion":
        return grid.z_con_nan()
    if variable == "pendiente":
        return topografia.pendiente(grid)[1]
    if analisis is None:
        raise ValueError("Analiza el DEM para ver esta variable.")
    datos = analisis.matrices
    if variable == "direccion":
        direccion = datos["direccion"].astype(float)
        return np.where(direccion < 0, np.nan, direccion)
    if variable == "acumulacion":
        return datos["acumulacion"]
    if variable == "concentracion":
        return np.where(datos["cauces"], datos["acumulacion"], np.nan)
    if variable == "depresiones":
        profundidad = datos["profundidad_depresiones"]
        return np.where(np.nan_to_num(profundidad) > 0, profundidad, np.nan)
    raise ValueError(f"Variable desconocida: {variable}")


def _rgb(color):
    color = color.lstrip("#")
    return [int(color[k : k + 2], 16) for k in (0, 2, 4)]


def colorear(valores, paleta, minimo, maximo):
    """RGBA (filas, columnas, 4) con la paleta entre mínimo y máximo; NaN transparente."""
    colores = np.array([_rgb(c) for c in PALETAS[paleta]], dtype=float)
    rango = maximo - minimo if maximo > minimo else 1.0
    t = np.clip((valores - minimo) / rango, 0, 1)
    posicion = np.nan_to_num(t) * (len(colores) - 1)
    inferior = np.floor(posicion).astype(int).clip(0, len(colores) - 2)
    fraccion = (posicion - inferior)[..., None]
    rgb = colores[inferior] * (1 - fraccion) + colores[inferior + 1] * fraccion
    alfa = np.where(np.isfinite(valores), 255, 0)[..., None]
    return np.concatenate([rgb, alfa], axis=-1).astype(np.uint8)


def colorear_categorias(valores, colores):
    rgba = np.zeros(valores.shape + (4,), dtype=np.uint8)
    for k, color in enumerate(colores):
        rgba[valores == k] = _rgb(color) + [255]
    return rgba


def limites(grid):
    """[[sur, oeste], [norte, este]] de la rejilla completa, en grados."""
    if not grid.crs:
        raise ValueError("El DEM no tiene sistema de coordenadas: no se puede ubicar en el mapa.")
    a_geo = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    filas, columnas = grid.shape
    # Bordes de la rejilla (las coordenadas de grid son centros de celda).
    xs = grid.origen[0] + np.array([-0.5, columnas - 0.5]) * grid.dx
    ys = grid.origen[1] + np.array([-0.5, filas - 0.5]) * grid.dy
    esquinas_x, esquinas_y = np.meshgrid(xs, ys)
    lon, lat = a_geo.transform(esquinas_x.ravel(), esquinas_y.ravel())
    return [[float(min(lat)), float(min(lon))], [float(max(lat)), float(max(lon))]]


def a_longitud_latitud(matriz, grid, lado_maximo_px=LADO_MAXIMO_PX):
    """Remuestrea la matriz en una rejilla regular de longitud y latitud.

    Devuelve (imagen, [[sur, oeste], [norte, este]]) con la fila 0 al norte, lista para
    L.imageOverlay. Cada píxel toma la celda más cercana (vecino más próximo), así no
    se mezclan categorías como la dirección del flujo.
    """
    (sur, oeste), (norte, este) = limites(grid)
    desde_geo = Transformer.from_crs("EPSG:4326", grid.crs, always_xy=True)
    filas, columnas = grid.shape
    x0, y0 = grid.origen

    # Tamaño de la imagen proporcional a la extensión real (en metros) de la caja.
    alto_m = (norte - sur) * 110_574
    ancho_m = (este - oeste) * 111_320 * np.cos(np.radians((norte + sur) / 2))
    escala = lado_maximo_px / max(alto_m, ancho_m)
    ancho_px = max(int(round(ancho_m * escala)), 2)
    alto_px = max(int(round(alto_m * escala)), 2)
    # No vale la pena más resolución que la de la rejilla.
    factor = min(1.0, 2 * max(filas, columnas) / max(ancho_px, alto_px))
    ancho_px, alto_px = max(int(ancho_px * factor), 2), max(int(alto_px * factor), 2)

    lons = oeste + (np.arange(ancho_px) + 0.5) * (este - oeste) / ancho_px
    lats = norte - (np.arange(alto_px) + 0.5) * (norte - sur) / alto_px
    malla_lon, malla_lat = np.meshgrid(lons, lats)
    x, y = desde_geo.transform(malla_lon, malla_lat)
    j = np.rint((np.asarray(x) - x0) / grid.dx).astype(int)
    i = np.rint((np.asarray(y) - y0) / grid.dy).astype(int)
    dentro = (i >= 0) & (i < filas) & (j >= 0) & (j < columnas)
    imagen = np.full((alto_px, ancho_px), np.nan)
    imagen[dentro] = np.asarray(matriz, dtype=float)[i[dentro], j[dentro]]
    return imagen, [[sur, oeste], [norte, este]]


def disponibles(analisis):
    """Variables que se pueden mostrar: las del DEM siempre, las demás con análisis."""
    return [v for v in VARIABLES.values() if analisis is not None or not v.requiere_analisis]


def _escala(valores, logaritmica):
    finitos = valores[np.isfinite(valores)]
    if finitos.size == 0:
        raise ValueError("La variable no tiene datos en este DEM.")
    if logaritmica:
        finitos = finitos[finitos > 0]
        return float(np.log10(finitos.min())), float(np.log10(finitos.max()))
    return float(finitos.min()), float(finitos.max())


def leyenda(variable, valores):
    definicion = VARIABLES[variable]
    if definicion.categorica:
        colores = list(zip(COLORES_DIRECCION, NOMBRES_DIRECCION, strict=True))
        return Leyenda(definicion.nombre, definicion.unidad, colores)
    minimo, maximo = _escala(valores, definicion.logaritmica)
    pasos = np.linspace(maximo, minimo, 5)
    paleta = [_hex(c) for c in colorear(pasos[:, None], definicion.paleta, minimo, maximo)[:, 0]]
    etiquetas = [_formato(10**v if definicion.logaritmica else v) for v in pasos]
    return Leyenda(
        definicion.nombre, definicion.unidad, list(zip(paleta, etiquetas, strict=True)),
        definicion.logaritmica,
    )


def rgba(variable, modelo, analisis=None, lado_maximo_px=LADO_MAXIMO_PX):
    """(matriz RGBA en longitud y latitud, límites para Leaflet, leyenda) de la variable."""
    definicion = VARIABLES[variable]
    valores = matriz_de(variable, modelo, analisis)
    imagen, limites_geo = a_longitud_latitud(valores, modelo.grid, lado_maximo_px)
    if definicion.categorica:
        colores = colorear_categorias(imagen, COLORES_DIRECCION)
    else:
        minimo, maximo = _escala(valores, definicion.logaritmica)
        if definicion.logaritmica:
            with np.errstate(divide="ignore", invalid="ignore"):
                imagen = np.where(imagen > 0, np.log10(imagen), np.nan)
        colores = colorear(imagen, definicion.paleta, minimo, maximo)
    return colores, limites_geo, leyenda(variable, valores)


def png(variable, modelo, analisis=None):
    """(bytes del PNG, límites para Leaflet, leyenda) de la variable."""
    colores, limites_geo, leyenda_variable = rgba(variable, modelo, analisis)
    salida = BytesIO()
    Image.fromarray(colores).save(salida, format="PNG", optimize=True)
    return salida.getvalue(), limites_geo, leyenda_variable


def _hex(rgba):
    return "#{:02x}{:02x}{:02x}".format(*[int(c) for c in rgba[:3]])


def _formato(valor):
    if abs(valor) >= 100:
        return f"{valor:,.0f}"
    if abs(valor) >= 1:
        return f"{valor:.1f}"
    return f"{valor:.2f}"

