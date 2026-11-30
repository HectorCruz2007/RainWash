"""Importación de eventos de lluvia desde CSV o Excel (RF-04)."""

import csv
from datetime import datetime
from io import StringIO

from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_datetime

from apps.comun.models import Origen

from .models import EventoLluvia

COLUMNAS_REQUERIDAS = {
    "inicio",
    "fin",
    "precipitacion_mm",
    "intensidad_mm_h",
    "duracion_horas",
}


def importar_eventos(estacion, archivo):
    """Importa eventos desde un CSV o XLSX y los asocia a una estación."""
    nombre = (getattr(archivo, "name", "") or "").lower()
    if nombre.endswith(".csv"):
        filas = _leer_csv(archivo)
    elif nombre.endswith(".xlsx"):
        filas = _leer_xlsx(archivo)
    else:
        raise ValidationError("El archivo debe ser CSV o XLSX.")
    return _guardar_filas(estacion, filas, nombre)


def _leer_csv(archivo):
    archivo.seek(0)
    contenido = archivo.read()
    if isinstance(contenido, bytes):
        contenido = contenido.decode("utf-8-sig")
    lector = csv.DictReader(StringIO(contenido))
    return list(lector), lector.fieldnames or []


def _leer_xlsx(archivo):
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


def _guardar_filas(estacion, datos, nombre_archivo):
    filas, encabezados = datos
    faltantes = COLUMNAS_REQUERIDAS - {columna.strip() for columna in encabezados}
    if faltantes:
        columnas = ", ".join(sorted(faltantes))
        raise ValidationError(f"Faltan columnas requeridas: {columnas}.")
    eventos = []
    for numero, fila in enumerate(filas, start=2):
        try:
            eventos.append(_evento_desde_fila(estacion, fila, nombre_archivo))
        except (TypeError, ValueError) as error:
            raise ValidationError(f"Fila {numero}: {error}") from error
    return EventoLluvia.objects.bulk_create(eventos)


def _evento_desde_fila(estacion, fila, nombre_archivo):
    inicio = _fecha(fila.get("inicio"), "inicio")
    fin = _fecha(fila.get("fin"), "fin")
    if fin < inicio:
        raise ValueError("el fin no puede ser anterior al inicio")
    return EventoLluvia(
        estacion=estacion,
        inicio=inicio,
        fin=fin,
        precipitacion_mm=_numero(fila.get("precipitacion_mm"), "precipitacion_mm"),
        intensidad_mm_h=_numero(fila.get("intensidad_mm_h"), "intensidad_mm_h"),
        duracion_horas=_numero(fila.get("duracion_horas"), "duracion_horas"),
        origen=Origen.ARCHIVO,
        fuente=nombre_archivo,
        es_estimado=False,
    )


def _fecha(valor, nombre):
    if isinstance(valor, datetime):
        return valor
    if valor is None or str(valor).strip() == "":
        raise ValueError(f"{nombre} es obligatorio")
    fecha = parse_datetime(str(valor).strip())
    if fecha is None:
        raise ValueError(f"{nombre} no tiene un formato de fecha válido")
    return fecha


def _numero(valor, nombre):
    if valor is None or str(valor).strip() == "":
        raise ValueError(f"{nombre} es obligatorio")
    numero = float(valor)
    if numero < 0:
        raise ValueError(f"{nombre} no puede ser negativo")
    return numero
