"""Exporta un Reporte a PDF con ReportLab."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VERDE = colors.HexColor("#198754")


# Las fuentes estándar de PDF solo tienen los caracteres de Windows-1252; los demás
# saldrían como cuadros negros. Se cambian por texto equivalente.
EQUIVALENTES = {"∬": "integral doble de ", "∇": "grad ", "β": "beta", "−": "-", "≈": "aprox. "}


def _texto(valor):
    if valor is None:
        return ""
    texto = str(valor)
    for simbolo, equivalente in EQUIVALENTES.items():
        texto = texto.replace(simbolo, equivalente)
    texto = texto.encode("cp1252", errors="replace").decode("cp1252")
    return escape(texto)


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

    documento.build(partes)
    return salida.getvalue()
