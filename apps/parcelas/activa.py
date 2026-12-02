"""Parcela activa (RF-01.9): la parcela con la que el usuario está trabajando.

Se guarda en la sesión, así que cada usuario (y cada navegador) analiza su propia
parcela sin afectar a los demás. Las pantallas que crean datos la usan como valor
inicial; las de análisis (terreno, simulación) la usarán para saber qué calcular.
"""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .models import Parcela

CLAVE_SESION = "parcela_activa"


def parcela_activa(request):
    """La parcela activa del usuario, o None si no eligió una o ya no puede verla."""
    if not request.user.is_authenticated:
        return None
    pk = request.session.get(CLAVE_SESION)
    if pk is None:
        return None
    parcela = Parcela.objects.visibles_para(request.user).filter(pk=pk).first()
    if parcela is None:
        request.session.pop(CLAVE_SESION, None)
    return parcela


def contexto(request):
    """Procesador de contexto: el selector de la barra de navegación en todas las páginas."""
    if not request.user.is_authenticated:
        return {}
    return {
        "parcela_activa": parcela_activa(request),
        "parcelas_para_elegir": Parcela.objects.visibles_para(request.user).only("pk", "nombre"),
    }


class ElegirParcelaActiva(LoginRequiredMixin, View):
    """Recibe el selector de la barra (POST) y vuelve a la página donde estaba el usuario."""

    def post(self, request):
        pk = request.POST.get("parcela")
        if pk:
            parcela = get_object_or_404(Parcela.objects.visibles_para(request.user), pk=pk)
            request.session[CLAVE_SESION] = parcela.pk
            messages.info(request, f"Parcela activa: «{parcela}».")
        else:
            request.session.pop(CLAVE_SESION, None)
            messages.info(request, "Ya no hay parcela activa.")

        destino = request.POST.get("siguiente", "")
        if not url_has_allowed_host_and_scheme(
            destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            destino = "parcelas:lista"
        return redirect(destino)
