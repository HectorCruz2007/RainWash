from django.contrib import admin

from .models import Estacion, EventoLluvia


@admin.register(Estacion)
class EstacionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "propietario", "parcela", "latitud", "longitud", "origen")
    list_filter = ("origen", "es_estimado")
    search_fields = ("nombre", "descripcion", "fuente")


@admin.register(EventoLluvia)
class EventoLluviaAdmin(admin.ModelAdmin):
    list_display = ("estacion", "inicio", "fin", "precipitacion_mm", "intensidad_mm_h")
    list_filter = ("origen", "es_estimado", "estacion")
    search_fields = ("estacion__nombre", "fuente")
