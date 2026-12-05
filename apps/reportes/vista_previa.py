"""Gráficas e imágenes de un Reporte para la vista previa en la página (RF-10.7)."""

import base64

import plotly.graph_objects as go

COLORES = ["#0d6efd", "#198754", "#a0522d", "#6c757d", "#dc3545"]


def graficas_html(graficas):
    resultado = []
    for grafica in graficas:
        figura = go.Figure(
            [
                go.Bar(name=nombre, x=[str(c) for c in grafica.categorias], y=valores,
                       marker_color=COLORES[k % len(COLORES)])
                for k, (nombre, valores) in enumerate(grafica.series)
            ]
        )
        figura.update_layout(
            title=grafica.titulo, yaxis_title=grafica.eje_y, barmode="group", height=360,
            template="plotly_white", margin={"l": 50, "r": 20, "t": 50, "b": 40},
            legend={"orientation": "h", "y": -0.25},
        )
        resultado.append(figura.to_html(full_html=False, include_plotlyjs=False,
                                        config={"responsive": True}))
    return resultado


def imagenes_html(imagenes):
    return [
        {"titulo": imagen.titulo, "base64": base64.b64encode(imagen.png).decode("ascii")}
        for imagen in imagenes
    ]
