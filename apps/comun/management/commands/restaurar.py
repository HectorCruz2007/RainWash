"""python manage.py restaurar <archivo>: reemplaza los datos por los de un respaldo."""

from django.core.management.base import BaseCommand, CommandError

from apps.comun import respaldos


class Command(BaseCommand):
    help = "Borra los datos actuales y carga los de un respaldo hecho con `respaldar`."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del archivo rainwash-AAAAMMDD-HHMMSS.json.gz")
        parser.add_argument(
            "--si", action="store_true", help="Confirma que se borrarán los datos actuales."
        )

    def handle(self, *args, archivo, si, **opciones):
        if not si:
            raise CommandError(
                "Esto borra todos los datos actuales. Vuelve a correrlo con --si para confirmar."
            )
        try:
            respaldos.restaurar(archivo)
        except ValueError as error:
            raise CommandError(str(error)) from None
        self.stdout.write(self.style.SUCCESS(f"Datos restaurados desde {archivo}"))
