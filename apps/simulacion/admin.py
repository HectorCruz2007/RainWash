from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Simulacion


@admin.register(Simulacion)
class SimulacionAdmin(SimpleHistoryAdmin):
    list_display = (
        "parcela",
        "creado",
        "escenario",
        "cn",
        "precipitacion_mm",
        "volumen_m3",
        "caudal_pico_m3_s",
        "es_estimado",
    )
    list_filter = ("es_estimado", "escenario", "parcela")
    search_fields = ("parcela__nombre", "fuente")
    readonly_fields = ("creado", "resultado", "resultado_acumulacion")
