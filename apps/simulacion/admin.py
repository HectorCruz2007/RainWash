from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Simulacion


@admin.register(Simulacion)
class SimulacionAdmin(SimpleHistoryAdmin):
    list_display = (
        "parcela",
        "creado",
        "cn",
        "precipitacion_mm",
        "volumen_m3",
        "es_estimado",
    )
    list_filter = ("es_estimado", "parcela")
    search_fields = ("parcela__nombre", "fuente")
    readonly_fields = ("creado", "resultado")
