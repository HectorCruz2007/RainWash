"""Rutas principales. Cada app nueva agrega aquí una línea con su include()."""

from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("apps.cuentas.urls")),
    path("datos/", include("apps.comun.urls")),
    path("lluvia/", include("apps.lluvia.urls")),
    path("parcelas/", include("apps.parcelas.urls")),
    path("escenarios/", include("apps.escenarios.urls")),
    path("reportes/", include("apps.reportes.urls")),
    path("simulacion/", include("apps.simulacion.urls")),
    path("suelos/", include("apps.suelos.urls")),
    path("terreno/", include("apps.terreno.urls")),
    path("", login_required(TemplateView.as_view(template_name="inicio.html")), name="inicio"),
]
