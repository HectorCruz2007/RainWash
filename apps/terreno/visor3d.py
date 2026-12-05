"""Visor 3D del terreno con Plotly (RF-02.4 a 02.8, 02.10, 05.10, 07.9).

La superficie se colorea por elevación o por otra variable del mapa (pendiente,
acumulación, depresiones), y encima se pueden poner los picos y valles, las rutas de
escurrimiento y los puntos de concentración. Plotly ya permite acercar, alejar, rotar
e inclinar con el ratón (RF-02.5).
"""

import numpy as np
import plotly.graph_objects as go

from motor import flujo, topografia

from . import mapas

# Lado máximo de la superficie: más celdas hacen lenta la página sin verse mejor.
CELDAS_MAXIMAS_POR_LADO = 160
# Relieve visible por omisión: la altura ocupa al menos esta fracción del lado mayor.
RELIEVE_MINIMO = 0.25
EXAGERACION_MAXIMA = 20.0


def escala_plotly(paleta):
    """La misma escala de colores que los mapas en PNG, en el formato de Plotly."""
    colores = mapas.PALETAS.get(paleta) or mapas.PALETAS["agua"]
    return [[k / (len(colores) - 1), color] for k, color in enumerate(colores)]


def exageracion_automatica(grid):
    """Exageración vertical para que un terreno casi plano no se vea como una hoja."""
    dx, dy = grid.paso_en_metros()
    lado = max(grid.shape[0] * abs(dy), grid.shape[1] * abs(dx))
    z = grid.z_con_nan()
    relieve = float(np.nanmax(z) - np.nanmin(z)) or 1.0
    return float(np.clip(RELIEVE_MINIMO * lado / relieve, 1.0, EXAGERACION_MAXIMA))


def _submuestreo(grid):
    return max(1, int(np.ceil(max(grid.shape) / CELDAS_MAXIMAS_POR_LADO)))


def _coordenadas_locales(grid):
    """x, y en metros desde la esquina suroeste, para que los ejes tengan sentido."""
    dx, dy = grid.paso_en_metros()
    filas, columnas = grid.shape
    return np.arange(columnas) * abs(dx), np.arange(filas) * abs(dy)


def figura(modelo, analisis=None, *, color="elevacion", exageracion=None, capas=()):
    """Figura de Plotly. `capas` puede incluir "extremos", "rutas" y "concentracion"."""
    grid = modelo.grid
    if exageracion is None:
        exageracion = exageracion_automatica(grid)
    paso = _submuestreo(grid)
    z = grid.z_con_nan()
    x, y = _coordenadas_locales(grid)
    definicion = mapas.VARIABLES[color]
    valores = mapas.matriz_de(color, modelo, analisis)
    if definicion.logaritmica:
        with np.errstate(divide="ignore", invalid="ignore"):
            valores = np.where(valores > 0, np.log10(valores), np.nan)

    titulo_color = f"{definicion.nombre} ({definicion.unidad})" if definicion.unidad else ""
    if definicion.logaritmica:
        titulo_color = f"log₁₀ {titulo_color}"
    superficie = go.Surface(
        x=x[::paso],
        y=y[::paso],
        z=z[::paso, ::paso],
        surfacecolor=valores[::paso, ::paso],
        colorscale=escala_plotly(definicion.paleta),
        colorbar={"title": {"text": titulo_color}, "len": 0.75},
        name="Terreno",
        hovertemplate="x %{x:.0f} m<br>y %{y:.0f} m<br>z %{z:.2f} m<extra></extra>",
        contours={"z": {"show": True, "usecolormap": True, "project": {"z": False}}},
    )
    trazos = [superficie]
    elevar = 0.02 * (np.nanmax(z) - np.nanmin(z) or 1.0)  # que las líneas no se hundan

    if "extremos" in capas:
        trazos += _extremos(grid, x, y, elevar)
    if analisis is not None and ("rutas" in capas or "concentracion" in capas):
        trazos += _flujo(grid, analisis, x, y, z, elevar, capas)

    figura = go.Figure(trazos)
    ancho, largo = x[-1] or 1.0, y[-1] or 1.0
    alto = (np.nanmax(z) - np.nanmin(z)) * float(exageracion)
    lado = max(ancho, largo)
    figura.update_layout(
        height=640,
        margin={"l": 0, "r": 0, "t": 30, "b": 0},
        legend={"orientation": "h", "y": 1.02},
        scene={
            "xaxis_title": "x (m, al este)",
            "yaxis_title": "y (m, al norte)",
            "zaxis": {"title": {"text": "elevación (m)"}, "nticks": 5},
            "aspectmode": "manual",
            "aspectratio": {"x": ancho / lado, "y": largo / lado, "z": max(alto / lado, 0.05)},
        },
    )
    return figura


def _extremos(grid, x, y, elevar):
    """Picos y valles: máximos y mínimos locales y los puntos más alto y más bajo (RF-02.7)."""
    criticos = topografia.puntos_criticos(grid)
    extremos = topografia.extremos(grid, n=1)
    picos = [p for p in criticos if p.tipo == "maximo"] + extremos["altos"]
    valles = [p for p in criticos if p.tipo == "minimo"] + extremos["bajos"]
    trazos = []
    for nombre, puntos, color, simbolo in (
        ("Picos", picos, "#b30000", "diamond"),
        ("Valles", valles, "#08519c", "circle"),
    ):
        if puntos:
            trazos.append(
                go.Scatter3d(
                    x=[x[p.j] for p in puntos],
                    y=[y[p.i] for p in puntos],
                    z=[p.z + elevar for p in puntos],
                    mode="markers",
                    marker={"size": 5, "color": color, "symbol": simbolo},
                    name=nombre,
                    hovertemplate=f"{nombre[:-1]}<br>z %{{z:.2f}} m<extra></extra>",
                )
            )
    return trazos


def _flujo(grid, analisis, x, y, z, elevar, capas):
    """Rutas de escurrimiento y puntos de concentración sobre la superficie (RF-05.10)."""
    datos = analisis.matrices
    trazos = []
    if "rutas" in capas:
        tramos = flujo.rutas(grid, datos["direccion"], datos["acumulacion"], datos["cauces"])
        xs, ys, zs = [], [], []
        x0, y0 = grid.origen
        for tramo in tramos:
            for cx, cy in tramo.coordenadas:
                j = int(round((cx - x0) / grid.dx))
                i = int(round((cy - y0) / grid.dy))
                xs.append(x[j])
                ys.append(y[i])
                zs.append(z[i, j] + elevar)
            xs.append(None)
            ys.append(None)
            zs.append(None)  # None separa un tramo del siguiente
        if xs:
            trazos.append(
                go.Scatter3d(
                    x=xs, y=ys, z=zs, mode="lines", name="Rutas de escurrimiento",
                    line={"color": "#0d6efd", "width": 5}, hoverinfo="skip",
                )
            )
    if "concentracion" in capas:
        puntos = flujo.puntos_de_concentracion(
            grid, datos["direccion"], datos["acumulacion"], n=5
        )
        if puntos:
            trazos.append(
                go.Scatter3d(
                    x=[x[p.j] for p in puntos],
                    y=[y[p.i] for p in puntos],
                    z=[z[p.i, p.j] + elevar for p in puntos],
                    mode="markers",
                    marker={"size": 7, "color": "#dc3545"},
                    name="Puntos de concentración",
                    text=[f"{p.tipo}: {p.acumulacion:.0f} celdas" for p in puntos],
                    hovertemplate="%{text}<extra></extra>",
                )
            )
    return trazos


def html(figura_plotly):
    return figura_plotly.to_html(full_html=False, include_plotlyjs=False,
                                 config={"responsive": True, "displaylogo": False})
