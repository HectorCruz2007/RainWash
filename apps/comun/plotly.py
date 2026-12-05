"""Dirección de plotly.js en la CDN, con la versión del paquete plotly instalado.

Las páginas con gráficas cargan este script una vez y luego insertan las figuras con
figura.to_html(include_plotlyjs=False).
"""

from plotly.offline import get_plotlyjs_version

URL_PLOTLY_JS = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"
