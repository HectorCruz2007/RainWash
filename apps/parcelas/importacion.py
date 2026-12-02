"""Importar puntos y el polígono de una parcela desde un archivo (RF-01.3).

- CSV o Excel (.xlsx): una fila por punto, con columnas de latitud, longitud y elevación
  (y, si se quiere, descripción). Se aceptan varios nombres para cada columna.
- GeoJSON, KML o KMZ: puntos y, como mucho, un polígono (el borde de la parcela).

La importación es de todo o nada: si una sola fila tiene un error, no se guarda nada y
se explican los errores con su número de fila, para corregir el archivo y reintentar.
"""

import unicodedata
from dataclasses import dataclass
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.comun.models import Origen
from apps.comun.tablas import leer_tabla
from motor.formatos_geo import LECTORES, FormatoInvalido

from .models import Punto, validar_poligono_geojson

COLUMNAS = {
    "latitud": ("latitud", "lat", "latitude", "y"),
    "longitud": ("longitud", "lon", "lng", "long", "longitude", "x"),
    "elevacion": ("elevacion", "elevacion_msnm", "elevation", "altura", "altitud", "cota", "z"),
    "descripcion": ("descripcion", "nombre", "name", "punto", "etiqueta"),
}
FORMATOS_DE_TABLA = (".csv", ".xlsx")
FORMATOS_ADMITIDOS = FORMATOS_DE_TABLA + tuple(LECTORES)
MAXIMO_DE_ERRORES_MOSTRADOS = 10


@dataclass(frozen=True)
class ResultadoImportacion:
    puntos: int
    poligono: bool


def _normalizar(texto):
    """'Elevación (msnm)' -> 'elevacion_msnm': sin acentos, en minúsculas y con guiones bajos."""
    sin_acentos = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    limpio = "".join(c if c.isalnum() else "_" for c in sin_acentos.strip().lower())
    return "_".join(parte for parte in limpio.split("_") if parte)


def _numero(valor):
    """Acepta números y textos con punto o coma decimal ('19,43' en Excel en español)."""
    if valor is None or str(valor).strip() == "":
        return None
    if isinstance(valor, int | float):
        return float(valor)
    texto = str(valor).strip()
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")
    return float(texto)


def _nombre_de_campo(campo):
    try:
        return Punto._meta.get_field(campo).verbose_name
    except Exception:
        return "punto"


def _puntos_de_tabla(archivo):
    filas, encabezados = leer_tabla(archivo)
    columnas = {}
    for campo, nombres in COLUMNAS.items():
        for encabezado in encabezados:
            if _normalizar(encabezado) in nombres:
                columnas[campo] = encabezado
                break
    faltantes = [campo for campo in ("latitud", "longitud", "elevacion") if campo not in columnas]
    if faltantes:
        detalle = "; ".join(f"{c}: {', '.join(COLUMNAS[c][:4])}" for c in faltantes)
        raise ValidationError(f"Faltan columnas. Nombres aceptados — {detalle}.")
    return [
        (
            numero,
            fila.get(columnas["latitud"]),
            fila.get(columnas["longitud"]),
            fila.get(columnas["elevacion"]),
            fila.get(columnas.get("descripcion"), "") if "descripcion" in columnas else "",
        )
        for numero, fila in enumerate(filas, start=2)
    ]


def _leer(archivo, extension):
    """Devuelve (puntos, poligonos); cada punto es (fila, lat, lon, elevación, descripción)."""
    if extension in FORMATOS_DE_TABLA:
        return _puntos_de_tabla(archivo), []
    archivo.seek(0)
    try:
        datos = LECTORES[extension](archivo.read())
    except FormatoInvalido as error:
        raise ValidationError(str(error)) from error
    puntos = [
        (numero, p.latitud, p.longitud, p.elevacion, p.nombre)
        for numero, p in enumerate(datos.puntos, start=1)
    ]
    return puntos, datos.poligonos


def importar_a_parcela(parcela, archivo, reemplazar_poligono=False):
    """Agrega a la parcela los puntos del archivo y, si trae uno, su polígono."""
    nombre_archivo = Path(getattr(archivo, "name", "") or "").name
    extension = Path(nombre_archivo).suffix.lower()
    if extension not in FORMATOS_ADMITIDOS:
        raise ValidationError("Formato no admitido. Usa CSV, XLSX, GeoJSON, KML o KMZ.")

    puntos_leidos, poligonos = _leer(archivo, extension)
    if not puntos_leidos and not poligonos:
        raise ValidationError("El archivo no tiene puntos ni polígonos.")

    errores = []
    geometria = None
    if len(poligonos) > 1:
        errores.append(
            f"El archivo tiene {len(poligonos)} polígonos; una parcela solo tiene uno. "
            "Deja en el archivo solo el borde de esta parcela."
        )
    elif poligonos:
        geometria = {"type": "Polygon", "coordinates": poligonos[0]}
        try:
            validar_poligono_geojson(geometria)
        except ValidationError as error:
            errores.append(f"Polígono: {' '.join(error.messages)}")
        if parcela.geometria and not reemplazar_poligono:
            errores.append(
                "La parcela ya tiene un polígono. Marca «Reemplazar el polígono» para usar "
                "el del archivo."
            )

    etiqueta = "Fila" if extension in FORMATOS_DE_TABLA else "Punto"
    puntos = []
    for numero, latitud, longitud, elevacion, descripcion in puntos_leidos:
        try:
            punto = Punto(
                parcela=parcela,
                latitud=_numero(latitud),
                longitud=_numero(longitud),
                elevacion_msnm=_numero(elevacion),
                descripcion=str(descripcion or "")[:200],
                origen=Origen.ARCHIVO,
                fuente=nombre_archivo[:120],
            )
            punto.full_clean()
        except ValueError:
            errores.append(f"{etiqueta} {numero}: hay un valor que no es un número.")
            continue
        except ValidationError as error:
            mensajes = [
                f"{_nombre_de_campo(campo)}: {' '.join(lista)}"
                for campo, lista in error.message_dict.items()
            ]
            errores.append(f"{etiqueta} {numero}: {'; '.join(mensajes)}")
            continue
        puntos.append(punto)

    if errores:
        sobrantes = len(errores) - MAXIMO_DE_ERRORES_MOSTRADOS
        if sobrantes > 0:
            errores = errores[:MAXIMO_DE_ERRORES_MOSTRADOS] + [f"… y {sobrantes} error(es) más."]
        raise ValidationError(errores)

    with transaction.atomic():
        if geometria:
            parcela.geometria = geometria
            parcela.save()
        Punto.objects.bulk_create(puntos)
    return ResultadoImportacion(puntos=len(puntos), poligono=geometria is not None)
