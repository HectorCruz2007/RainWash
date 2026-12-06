"""Respaldos de la base de datos (RF-11.7).

Cada respaldo es un volcado JSON comprimido de todos los datos (`dumpdata`), sin las
tablas que Django regenera solo (tipos de contenido, permisos, sesiones). Al ser JSON
sirve para cualquier motor: se puede respaldar en SQLite y restaurar en PostgreSQL.
Los respaldos más viejos se borran para conservar solo los últimos N.
"""

import gzip
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

PREFIJO = "rainwash"
PATRON = re.compile(rf"^{PREFIJO}-(\d{{8}}-\d{{6}})\.json\.gz$")
EXCLUIR = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]


@dataclass(frozen=True)
class Respaldo:
    ruta: Path
    fecha: datetime
    bytes: int

    @property
    def nombre(self):
        return self.ruta.name


def carpeta_de_respaldos(carpeta=None):
    return Path(carpeta or settings.RESPALDOS_DIR)


def listar(carpeta=None):
    """Respaldos de la carpeta, del más nuevo al más viejo."""
    carpeta = carpeta_de_respaldos(carpeta)
    if not carpeta.exists():
        return []
    respaldos = []
    for ruta in carpeta.iterdir():
        coincide = PATRON.match(ruta.name)
        if coincide:
            fecha = datetime.strptime(coincide.group(1), "%Y%m%d-%H%M%S")
            respaldos.append(Respaldo(ruta, fecha, ruta.stat().st_size))
    return sorted(respaldos, key=lambda r: r.fecha, reverse=True)


def crear(carpeta=None, conservar=None, ahora=None):
    """Escribe un respaldo nuevo y borra los que sobran. Devuelve el Respaldo creado."""
    carpeta = carpeta_de_respaldos(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    momento = timezone.localtime(ahora or timezone.now())
    ruta = carpeta / f"{PREFIJO}-{momento:%Y%m%d-%H%M%S}.json.gz"
    temporal = ruta.with_suffix(".tmp")
    with gzip.open(temporal, "wt", encoding="utf-8") as archivo:
        call_command(
            "dumpdata",
            natural_foreign=True,
            natural_primary=True,
            exclude=EXCLUIR,
            indent=None,
            stdout=archivo,
        )
    temporal.replace(ruta)  # solo aparece completo: nunca queda un respaldo a medias
    borrar_sobrantes(carpeta, conservar)
    return next(r for r in listar(carpeta) if r.ruta == ruta)


def borrar_sobrantes(carpeta=None, conservar=None):
    conservar = settings.RESPALDOS_A_CONSERVAR if conservar is None else conservar
    if conservar < 1:
        raise ValueError("Hay que conservar al menos un respaldo.")
    borrados = []
    for respaldo in listar(carpeta)[conservar:]:
        respaldo.ruta.unlink()
        borrados.append(respaldo)
    return borrados


@transaction.atomic
def restaurar(ruta):
    """Reemplaza todos los datos por los del respaldo. Si algo falla, no cambia nada."""
    ruta = Path(ruta)
    if not PATRON.match(ruta.name) or not ruta.exists():
        raise ValueError(f"No es un respaldo válido: {ruta}")
    call_command("flush", interactive=False, verbosity=0)
    call_command("loaddata", str(ruta), verbosity=0)
