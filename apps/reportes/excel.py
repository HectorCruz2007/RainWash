"""Exporta un Reporte a Excel (.xlsx) con openpyxl."""

from io import BytesIO

from openpyxl import Workbook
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

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
