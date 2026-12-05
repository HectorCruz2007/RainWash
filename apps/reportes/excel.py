"""Exporta un Reporte a Excel (.xlsx) con openpyxl."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ENCABEZADO = PatternFill("solid", fgColor="198754")


def exportar(reporte):
    """Bytes del libro: hoja "Datos" con la tabla y hoja "Reporte" con el resto."""
    libro = Workbook()
    datos = libro.active
    datos.title = "Datos"
    datos.append(reporte.encabezados)
    for celda in datos[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = ENCABEZADO
    for fila in reporte.filas:
        datos.append(list(fila))
    datos.freeze_panes = "A2"
    for indice, encabezado in enumerate(reporte.encabezados, start=1):
        largo = max([len(str(encabezado))] + [len(str(f[indice - 1])) for f in reporte.filas])
        datos.column_dimensions[get_column_letter(indice)].width = min(largo + 2, 60)

    info = libro.create_sheet("Reporte", 0)
    info.append([reporte.titulo])
    info["A1"].font = Font(bold=True, size=14)
    for seccion in (reporte.metadatos, reporte.resumen):
        if seccion:
            info.append([])
        for etiqueta, valor in seccion:
            info.append([etiqueta, valor])
    if reporte.notas:
        info.append([])
    for nota in reporte.notas:
        info.append([nota])
    info.column_dimensions["A"].width = 32
    info.column_dimensions["B"].width = 48

    if reporte.graficas:
        _graficas(libro.create_sheet("Gráficas"), reporte.graficas)
    if reporte.imagenes:
        _imagenes(libro.create_sheet("Mapas"), reporte.imagenes)

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _graficas(hoja, graficas):
    """Cada gráfica con su tabla de datos y un gráfico de barras nativo de Excel."""
    fila = 1
    for grafica in graficas:
        hoja.cell(fila, 1, grafica.titulo).font = Font(bold=True, size=12)
        encabezado = fila + 1
        hoja.cell(encabezado, 1, "Categoría").font = Font(bold=True)
        for k, (nombre, _) in enumerate(grafica.series, start=2):
            hoja.cell(encabezado, k, nombre).font = Font(bold=True)
        for i, categoria in enumerate(grafica.categorias, start=1):
            hoja.cell(encabezado + i, 1, str(categoria))
            for k, (_, valores) in enumerate(grafica.series, start=2):
                hoja.cell(encabezado + i, k, valores[i - 1])
        ultima = encabezado + len(grafica.categorias)

        barras = BarChart()
        barras.title = grafica.titulo
        barras.y_axis.title = grafica.eje_y
        barras.height, barras.width = 8, 18
        datos = Reference(hoja, min_col=2, max_col=1 + len(grafica.series),
                          min_row=encabezado, max_row=ultima)
        barras.add_data(datos, titles_from_data=True)
        barras.set_categories(Reference(hoja, min_col=1, min_row=encabezado + 1, max_row=ultima))
        hoja.add_chart(barras, f"{get_column_letter(len(grafica.series) + 3)}{fila}")
        fila = max(ultima, fila + 16) + 2
    hoja.column_dimensions["A"].width = 30


def _imagenes(hoja, imagenes):
    fila = 1
    for imagen in imagenes:
        hoja.cell(fila, 1, imagen.titulo).font = Font(bold=True, size=12)
        figura = Image(BytesIO(imagen.png))
        escala = 720 / figura.width
        figura.width, figura.height = 720, int(figura.height * escala)
        hoja.add_image(figura, f"A{fila + 1}")
        fila += int(figura.height / 20) + 4  # filas de ~20 px
