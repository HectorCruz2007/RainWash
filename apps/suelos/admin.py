from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Suelo


@admin.register(Suelo)
class SueloAdmin(SimpleHistoryAdmin):
    list_display = ("parcela", "textura", "grupo_hidrologico", "cultivo", "fecha_registro")
    list_filter = ("grupo_hidrologico", "textura", "cobertura", "origen", "es_estimado")
    search_fields = ("parcela__nombre", "cultivo", "fuente")
    readonly_fields = ("fecha_registro",)
