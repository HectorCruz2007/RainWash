"""Exporta un Reporte a PDF con ReportLab."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

VERDE = colors.HexColor("#198754")
COLORES_SERIES = ["#0d6efd", "#198754", "#a0522d", "#6c757d", "#dc3545"]
ANCHO_UTIL = 24 * cm  # carta horizontal menos márgenes


# Las fuentes estándar de PDF solo tienen los caracteres de Windows-1252; los demás
# saldrían como cuadros negros. Se cambian por texto equivalente.
EQUIVALENTES = {"∬": "integral doble de ", "∇": "grad ", "β": "beta", "−": "-", "≈": "aprox. "}


def _seguro(valor):
    """Texto que la fuente estándar puede dibujar."""
    if valor is None:
        return ""
    texto = str(valor)
    for simbolo, equivalente in EQUIVALENTES.items():
        texto = texto.replace(simbolo, equivalente)
    return texto.encode("cp1252", errors="replace").decode("cp1252")


def _texto(valor):
    """Texto seguro y escapado para los Paragraph de ReportLab (que leen marcas XML)."""
    return escape(_seguro(valor))


def _tabla_de_pares(pares, estilo):
    filas = [[Paragraph(f"<b>{_texto(k)}</b>", estilo), Paragraph(_texto(v), estilo)]
             for k, v in pares]
    tabla = Table(filas, hAlign="LEFT", colWidths=[5 * cm, None])
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return tabla


def exportar(reporte):
    """Bytes del PDF: título, metadatos, tabla de datos, resumen y notas."""
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida,
        pagesize=landscape(letter),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=reporte.titulo,
    )
    estilos = getSampleStyleSheet()
    normal, celda = estilos["BodyText"], estilos["BodyText"].clone("celda", fontSize=8, leading=10)
    partes = [Paragraph(_texto(reporte.titulo), estilos["Title"])]
    if reporte.metadatos:
        partes += [_tabla_de_pares(reporte.metadatos, normal), Spacer(1, 0.4 * cm)]

    if reporte.filas:
        datos = [[Paragraph(f"<b>{_texto(e)}</b>", celda) for e in reporte.encabezados]]
        datos += [[Paragraph(_texto(v), celda) for v in fila] for fila in reporte.filas]
        tabla = Table(datos, repeatRows=1, hAlign="LEFT")
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), VERDE),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        partes.append(tabla)
    else:
        partes.append(Paragraph("Sin datos para los filtros elegidos.", normal))

    if reporte.resumen:
        partes += [Spacer(1, 0.4 * cm), Paragraph("Resumen", estilos["Heading2"])]
        partes.append(_tabla_de_pares(reporte.resumen, normal))
    for nota in reporte.notas:
        partes.append(Paragraph(_texto(nota), estilos["Italic"]))

    for grafica in reporte.graficas:
        partes += [Spacer(1, 0.5 * cm), KeepTogether(_grafica(grafica))]
    for imagen in reporte.imagenes:
        partes += [Spacer(1, 0.5 * cm), KeepTogether(_imagen(imagen, estilos))]

    documento.build(partes)
    return salida.getvalue()


def _grafica(grafica):
    """Barras agrupadas con ReportLab (sin depender de un navegador)."""
    alto = 8 * cm
    dibujo = Drawing(ANCHO_UTIL, alto)
    dibujo.add(String(0, alto - 14, _seguro(grafica.titulo),
                      fontName="Helvetica-Bold", fontSize=11))
    barras = VerticalBarChart()
    barras.x, barras.y = 50, 40
    barras.width, barras.height = ANCHO_UTIL - 230, alto - 75
    barras.data = [[float(v or 0) for v in valores] for _, valores in grafica.series]
    barras.categoryAxis.categoryNames = [str(c) for c in grafica.categorias]
    barras.categoryAxis.labels.fontSize = 7
    barras.categoryAxis.labels.angle = 30 if len(grafica.categorias) > 6 else 0
    barras.categoryAxis.labels.boxAnchor = "ne" if len(grafica.categorias) > 6 else "n"
    barras.valueAxis.valueMin = 0
    barras.valueAxis.labels.fontSize = 7
    for k in range(len(grafica.series)):
        barras.bars[k].fillColor = colors.HexColor(COLORES_SERIES[k % len(COLORES_SERIES)])
    dibujo.add(barras)
    if grafica.eje_y:
        dibujo.add(String(0, alto - 30, _seguro(grafica.eje_y), fontSize=8))
    leyenda = Legend()
    leyenda.x, leyenda.y = ANCHO_UTIL - 165, alto - 40
    leyenda.fontSize = 8
    leyenda.colorNamePairs = [
        (colors.HexColor(COLORES_SERIES[k % len(COLORES_SERIES)]), _seguro(nombre))
        for k, (nombre, _) in enumerate(grafica.series)
    ]
    dibujo.add(leyenda)
    return [dibujo]


def _imagen(imagen, estilos):
    figura = Image(BytesIO(imagen.png))
    escala = min(ANCHO_UTIL / figura.imageWidth, 15 * cm / figura.imageHeight)
    figura.drawWidth = figura.imageWidth * escala
    figura.drawHeight = figura.imageHeight * escala
    return [Paragraph(_texto(imagen.titulo), estilos["Heading3"]), figura]
