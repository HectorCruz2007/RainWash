from django.contrib import admin

from apps.terreno.models import ModeloElevacion


@admin.register(ModeloElevacion)
class ModeloElevacionAdmin(admin.ModelAdmin):
    list_display = (
        "nombre",
        "parcela",
        "origen",
        "fuente",
        "filas",
        "columnas",
        "fecha_consulta",
    )
    list_filter = ("origen", "es_estimado")
    search_fields = ("nombre", "parcela__nombre", "fuente")
    readonly_fields = (
        "filas",
        "columnas",
        "dx",
        "dy",
        "crs",
        "celdas_validas",
        "elevacion_min",
        "elevacion_max",
        "creado",
    )
    exclude = ("datos",)

    def has_add_permission(self, request):
        # Un modelo de elevación se crea importando o descargando, no con el formulario
        return False
