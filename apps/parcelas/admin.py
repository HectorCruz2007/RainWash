from django.contrib import admin

from .models import Parcela, Punto


class PuntoEnLinea(admin.TabularInline):
    model = Punto
    fields = ("latitud", "longitud", "elevacion_msnm", "descripcion", "origen", "fuente")
    extra = 0


@admin.register(Parcela)
class ParcelaAdmin(admin.ModelAdmin):
    list_display = (
        "nombre", "propietario", "superficie_declarada_ha", "superficie_calculada_ha", "actualizada"
    )
    list_filter = ("propietario",)
    search_fields = ("nombre", "descripcion")
    readonly_fields = ("superficie_calculada_ha", "creada", "actualizada")
    inlines = [PuntoEnLinea]
