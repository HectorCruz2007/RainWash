"""Mapas PNG de resultados de simulación (RF-06.11).

Reusa la renderización de terreno (paletas, reproyección a lon/lat y leyenda)
pero usa las rejillas guardadas en la Simulación (Q y acumulación de escurrimiento).
"""

import numpy as np

from apps.terreno.mapas import (
    Leyenda,
    _escala,
    _formato,
    _hex,
    a_longitud_latitud,
    colorear,
)

VARIABLES = {
    "escurrimiento": {
        "nombre": "Escurrimiento (Q)",
        "unidad": "mm",
        "paleta": "agua",
        "logaritmica": False,
        "descripcion": "Lámina escurrida Q(x, y) calculada con SCS-CN (estimada).",
    },
    "acumulacion_escurrimiento": {
        "nombre": "Acumulación de escurrimiento",
        "unidad": "m³",
        "paleta": "agua",
        "logaritmica": True,
        "descripcion": "Volumen de escurrimiento acumulado aguas abajo, en m³ (estimado).",
    },
}


def disponibles(simulacion):
    variables = ["escurrimiento"]
    if simulacion.resultado_acumulacion:
        variables.append("acumulacion_escurrimiento")
    return [clave for clave in VARIABLES if clave in variables]


def matriz_de(variable, simulacion):
    if variable == "escurrimiento":
        return simulacion.grid_escurrimiento.z_con_nan()
    if variable == "acumulacion_escurrimiento":
        grid = simulacion.grid_acumulacion
        if grid is None:
            raise ValueError("La simulación no tiene acumulación de escurrimiento.")
        return grid.z_con_nan()
    raise ValueError(f"Variable desconocida: {variable}")


def leyenda(variable, valores):
    definicion = VARIABLES[variable]
    minimo, maximo = _escala(valores, definicion["logaritmica"])
    pasos = np.linspace(maximo, minimo, 5)
    paleta = [
        _hex(c)
        for c in colorear(pasos[:, None], definicion["paleta"], minimo, maximo)[:, 0]
    ]
    etiquetas = [_formato(10**v if definicion["logaritmica"] else v) for v in pasos]
    return Leyenda(
        definicion["nombre"],
        definicion["unidad"],
        list(zip(paleta, etiquetas, strict=True)),
        definicion["logaritmica"],
    )


def rgba(variable, simulacion, lado_maximo_px=900):
    definicion = VARIABLES.get(variable)
    if definicion is None:
        raise ValueError(f"Variable desconocida: {variable}")
    grid = simulacion.grid_escurrimiento
    valores = matriz_de(variable, simulacion)
    imagen, limites_geo = a_longitud_latitud(valores, grid, lado_maximo_px)
    minimo, maximo = _escala(valores, definicion["logaritmica"])
    if definicion["logaritmica"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            imagen = np.where(imagen > 0, np.log10(imagen), np.nan)
    colores = colorear(imagen, definicion["paleta"], minimo, maximo)
    return colores, limites_geo, leyenda(variable, valores)


def png(variable, simulacion):
    from io import BytesIO

    from PIL import Image

    colores, limites_geo, leyenda_variable = rgba(variable, simulacion)
    salida = BytesIO()
    Image.fromarray(colores).save(salida, format="PNG", optimize=True)
    return salida.getvalue(), limites_geo, leyenda_variable
