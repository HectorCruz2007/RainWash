"""Visor 3D de resultados de simulación (RF-06.12).

Colorea la superficie del DEM con el escurrimiento o la acumulación de escurrimiento
de una Simulación. Reusa utilidades del visor de terreno.
"""

import numpy as np
import plotly.graph_objects as go

from apps.terreno.visor3d import (
    _coordenadas_locales,
    _submuestreo,
    escala_plotly,
    exageracion_automatica,
)

from . import mapas


def figura(simulacion, *, color="escurrimiento", exageracion=None):
    """Figura 3D del DEM coloreada por un resultado de simulación."""
    definicion = mapas.VARIABLES.get(color)
    if definicion is None:
        raise ValueError(f"Variable desconocida: {color}")

    grid = simulacion.modelo_elevacion.grid
    if exageracion is None:
        exageracion = exageracion_automatica(grid)
    paso = _submuestreo(grid)
    z = grid.z_con_nan()
    x, y = _coordenadas_locales(grid)
    valores = mapas.matriz_de(color, simulacion)

    mostrar = valores.copy()
    if definicion["logaritmica"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            mostrar = np.where(mostrar > 0, np.log10(mostrar), np.nan)

    titulo_color = f"{definicion['nombre']} ({definicion['unidad']})"
    if definicion["logaritmica"]:
        titulo_color = f"log10 {titulo_color}"

    superficie = go.Surface(
        x=x[::paso],
        y=y[::paso],
        z=z[::paso, ::paso],
        surfacecolor=mostrar[::paso, ::paso],
        colorscale=escala_plotly(definicion["paleta"]),
        colorbar={"title": {"text": titulo_color}, "len": 0.75},
        name="Simulación",
        hovertemplate="x %{x:.0f} m<br>y %{y:.0f} m<br>z %{z:.2f} m<extra></extra>",
        contours={"z": {"show": True, "usecolormap": True, "project": {"z": False}}},
    )

    figura_plotly = go.Figure([superficie])
    ancho, largo = x[-1] or 1.0, y[-1] or 1.0
    alto = (np.nanmax(z) - np.nanmin(z)) * float(exageracion)
    lado = max(ancho, largo)
    figura_plotly.update_layout(
        height=640,
        margin={"l": 0, "r": 0, "t": 30, "b": 0},
        scene={
            "xaxis_title": "x (m, al este)",
            "yaxis_title": "y (m, al norte)",
            "zaxis": {"title": {"text": "elevación (m)"}, "nticks": 5},
            "aspectmode": "manual",
            "aspectratio": {"x": ancho / lado, "y": largo / lado, "z": max(alto / lado, 0.05)},
        },
    )
    return figura_plotly


def html(figura_plotly):
    return figura_plotly.to_html(
        full_html=False, include_plotlyjs=False, config={"responsive": True, "displaylogo": False}
    )
