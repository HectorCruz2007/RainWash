"""Gráficas de Plotly para escenarios y periodos (RF-09.7).

Cada función devuelve el HTML de un <div>; la plantilla carga plotly.js una sola vez
desde la CDN con la versión que corresponde al paquete instalado (URL_PLOTLY_JS).
"""

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version
from plotly.subplots import make_subplots

from motor.escenarios import curva_lluvia_escurrimiento

URL_PLOTLY_JS = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"
AZUL, VERDE, CAFE, GRIS = "#0d6efd", "#198754", "#a0522d", "#6c757d"


def _html(figura):
    figura.update_layout(
        margin={"l": 50, "r": 20, "t": 50, "b": 40},
        legend={"orientation": "h", "y": -0.2},
        template="plotly_white",
        height=380,
    )
    return figura.to_html(full_html=False, include_plotlyjs=False, config={"responsive": True})


def _etiqueta(fila):
    return f"{fila.precipitacion_mm:.1f} mm"


def lluvia_contra_escurrimiento(comparacion):
    """Barras de precipitación, escurrimiento e infiltración de cada simulación."""
    x = [_etiqueta(f) for f in comparacion.filas]
    figura = go.Figure(
        [
            go.Bar(name="Precipitación P", x=x, y=[f.precipitacion_mm for f in comparacion.filas],
                   marker_color=AZUL),
            go.Bar(name="Escurrimiento Q", x=x, y=[f.escurrimiento_mm for f in comparacion.filas],
                   marker_color=VERDE),
            go.Bar(name="Infiltración F", x=x, y=[f.infiltracion_mm for f in comparacion.filas],
                   marker_color=CAFE),
        ]
    )
    figura.update_layout(
        title="Precipitación y escurrimiento por simulación",
        barmode="group",
        yaxis_title="lámina (mm)",
        xaxis_title="lluvia simulada",
    )
    return _html(figura)


def curva_scs(comparacion):
    """Curva Q(P) del SCS-CN con los puntos simulados encima."""
    figura = go.Figure()
    maximo = max([f.precipitacion_mm for f in comparacion.filas] + [1.0]) * 1.2
    for cn in sorted({f.simulacion.cn for f in comparacion.filas}):
        lluvias, escurrimientos = curva_lluvia_escurrimiento(cn, maximo)
        figura.add_scatter(x=lluvias, y=escurrimientos, mode="lines", name=f"Q(P), CN {cn:g}",
                           line={"color": GRIS})
    figura.add_scatter(
        x=[f.precipitacion_mm for f in comparacion.filas],
        y=[f.escurrimiento_mm for f in comparacion.filas],
        mode="markers",
        name="Simulaciones",
        marker={"color": VERDE, "size": 10},
    )
    figura.update_layout(
        title="Lluvia contra escurrimiento (SCS-CN)",
        xaxis_title="precipitación P (mm)",
        yaxis_title="escurrimiento Q (mm)",
    )
    return _html(figura)


def volumenes_y_areas(comparacion):
    """Volumen escurrido (barras) y área de acumulación (línea) por simulación."""
    x = [_etiqueta(f) for f in comparacion.filas]
    figura = make_subplots(specs=[[{"secondary_y": True}]])
    figura.add_bar(x=x, y=[f.volumen_m3 for f in comparacion.filas], name="Volumen escurrido (m³)",
                   marker_color=AZUL)
    figura.add_scatter(x=x, y=[f.area_inundada_m2 for f in comparacion.filas],
                       name="Área de acumulación (m²)", mode="lines+markers",
                       marker_color=CAFE, secondary_y=True)
    figura.update_layout(title="Volumen y área de acumulación por simulación")
    figura.update_yaxes(title_text="volumen (m³)", secondary_y=False)
    figura.update_yaxes(title_text="área (m²)", secondary_y=True)
    return _html(figura)


def periodos(resumenes):
    """Lluvia registrada y volumen simulado de cada periodo agrícola (RF-09.9)."""
    x = [r.periodo.nombre for r in resumenes]
    figura = make_subplots(specs=[[{"secondary_y": True}]])
    figura.add_bar(x=x, y=[r.lluvia_registrada_mm for r in resumenes],
                   name="Lluvia registrada (mm)", marker_color=AZUL, offsetgroup="lluvia")
    figura.add_bar(x=x, y=[r.volumen_total_m3 for r in resumenes],
                   name="Volumen simulado (m³)", marker_color=VERDE, offsetgroup="volumen",
                   secondary_y=True)
    figura.update_layout(title="Comparación de periodos agrícolas", barmode="group")
    figura.update_yaxes(title_text="lluvia (mm)", secondary_y=False)
    figura.update_yaxes(title_text="volumen (m³)", secondary_y=True)
    return _html(figura)
