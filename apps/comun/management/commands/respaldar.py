"""python manage.py respaldar: guarda un respaldo de la base de datos (RF-11.7).

Pensado para correr cada día con el Programador de tareas de Windows
(scripts/programar_respaldo.ps1) o con cron en Linux.
"""

from django.core.management.base import BaseCommand

from apps.comun import respaldos


class Command(BaseCommand):
    help = "Guarda un respaldo comprimido de la base de datos y borra los más viejos."

    def add_arguments(self, parser):
        parser.add_argument("--carpeta", help="Carpeta de destino (por omisión RESPALDOS_DIR).")
        parser.add_argument(
            "--conservar", type=int, help="Cuántos respaldos conservar (RESPALDOS_A_CONSERVAR)."
        )

    def handle(self, *args, carpeta=None, conservar=None, **opciones):
        respaldo = respaldos.crear(carpeta, conservar)
        self.stdout.write(
            self.style.SUCCESS(f"Respaldo guardado: {respaldo.ruta} ({respaldo.bytes:,} bytes)")
        )
