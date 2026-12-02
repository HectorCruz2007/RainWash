"""Lectura de tablas desde archivos CSV o Excel (.xlsx) subidos por el usuario.

Devuelve las filas como diccionarios {encabezado: valor}, sin las filas vacías.
La usan las importaciones de lluvia (RF-04) y de puntos de parcela (RF-01.3).
"""

import csv
from io import StringIO

from django.core.exceptions import ValidationError


def leer_tabla(archivo):
    """Lee un CSV o XLSX según su extensión. Devuelve (filas, encabezados)."""
    nombre = (getattr(archivo, "name", "") or "").lower()
    if nombre.endswith(".csv"):
        return leer_csv(archivo)
    if nombre.endswith(".xlsx"):
        return leer_xlsx(archivo)
    raise ValidationError("El archivo debe ser CSV o XLSX.")


def leer_csv(archivo):
    archivo.seek(0)
    contenido = archivo.read()
    if isinstance(contenido, bytes):
        contenido = contenido.decode("utf-8-sig")
    # Excel en español suele guardar los CSV con punto y coma.
    try:
        dialecto = csv.Sniffer().sniff(contenido.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    lector = csv.DictReader(StringIO(contenido), dialect=dialecto)
    filas = [fila for fila in lector if any(str(v or "").strip() for v in fila.values())]
    return filas, lector.fieldnames or []


def leer_xlsx(archivo):
    from openpyxl import load_workbook

    archivo.seek(0)
    libro = load_workbook(archivo, read_only=True, data_only=True)
    hoja = libro.active
    filas = list(hoja.iter_rows(values_only=True))
    libro.close()
    if not filas:
        return [], []
    encabezados = [str(celda).strip() if celda is not None else "" for celda in filas[0]]
    registros = []
    for fila in filas[1:]:
        if all(celda is None or str(celda).strip() == "" for celda in fila):
            continue
        registro = {}
        for indice, encabezado in enumerate(encabezados):
            if not encabezado:
                continue
            registro[encabezado] = fila[indice] if indice < len(fila) else None
        registros.append(registro)
    return registros, encabezados
