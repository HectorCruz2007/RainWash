"""Página de respaldos para el administrador (RF-11.7)."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.views import View

from apps.cuentas.permisos import SoloAdministradorMixin

from . import respaldos


class Respaldos(LoginRequiredMixin, SoloAdministradorMixin, View):
    def get(self, request):
        contexto = {
            "respaldos": respaldos.listar(),
            "carpeta": respaldos.carpeta_de_respaldos(),
        }
        return render(request, "comun/respaldos.html", contexto)

    def post(self, request):
        respaldo = respaldos.crear()
        messages.success(request, f"Respaldo guardado: {respaldo.nombre}.")
        return redirect("respaldos")


class DescargarRespaldo(LoginRequiredMixin, SoloAdministradorMixin, View):
    def get(self, request, nombre):
        respaldo = next((r for r in respaldos.listar() if r.nombre == nombre), None)
        if respaldo is None:
            raise Http404("No existe ese respaldo.")
        return FileResponse(respaldo.ruta.open("rb"), as_attachment=True, filename=nombre)
