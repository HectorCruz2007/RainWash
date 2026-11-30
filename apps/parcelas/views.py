"""Pantallas para registrar parcelas y sus puntos sobre un mapa (RF-01)."""

from functools import cached_property

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import ParcelaForm, PuntoForm
from .models import Parcela, Punto

PLANTILLA_BORRADO = "componentes/confirmar_borrado.html"


def datos_mapa_parcelas(parcelas):
    """Colección GeoJSON con las parcelas que ya tienen polígono, para el mapa de la lista."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": parcela.geometria,
                "properties": {
                    "nombre": parcela.nombre,
                    "url": parcela.get_absolute_url(),
                    "superficie_ha": parcela.superficie_calculada_ha,
                },
            }
            for parcela in parcelas
            if parcela.geometria
        ],
    }


def datos_mapa_puntos(parcela):
    """Polígono de la parcela y sus puntos, para el mapa del detalle (RF-01.4)."""
    return {
        "parcela": parcela.geometria,
        "puntos": [
            {
                "latitud": punto.latitud,
                "longitud": punto.longitud,
                "elevacion": punto.elevacion_msnm,
                "descripcion": punto.descripcion,
                "dentro": punto.dentro_de_parcela,
                "url_editar": reverse("parcelas:editar_punto", args=[parcela.pk, punto.pk]),
            }
            for punto in parcela.puntos.all()
        ],
    }


class ParcelasVisiblesMixin(LoginRequiredMixin):
    """Limita las vistas a las parcelas que el usuario puede ver."""

    def parcelas_visibles(self):
        return Parcela.objects.visibles_para(self.request.user)


# --- Parcelas ---


class ListaParcelas(ParcelasVisiblesMixin, ListView):
    template_name = "parcelas/parcela_list.html"
    context_object_name = "parcelas"

    def get_queryset(self):
        return (
            self.parcelas_visibles()
            .select_related("propietario")
            .annotate(numero_puntos=Count("puntos"))
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parcelas = contexto["parcelas"]
        contexto["mapa"] = datos_mapa_parcelas(parcelas)
        contexto["muestra_propietario"] = any(
            parcela.propietario_id != self.request.user.pk for parcela in parcelas
        )
        return contexto


class DetalleParcela(ParcelasVisiblesMixin, DetailView):
    template_name = "parcelas/parcela_detail.html"

    def get_queryset(self):
        return self.parcelas_visibles()

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["form_punto"] = PuntoForm()
        contexto["mapa"] = datos_mapa_puntos(self.object)
        return contexto


class FormularioParcelaMixin:
    form_class = ParcelaForm
    template_name = "parcelas/parcela_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # Al editar se conserva el dueño original, aunque edite el administrador.
        kwargs["propietario"] = self.object.propietario if self.object else self.request.user
        return kwargs

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, f"Se guardó la parcela «{self.object}».")
        return respuesta


class CrearParcela(FormularioParcelaMixin, LoginRequiredMixin, CreateView):
    def form_valid(self, form):
        form.instance.propietario = self.request.user
        return super().form_valid(form)


class EditarParcela(FormularioParcelaMixin, ParcelasVisiblesMixin, UpdateView):
    def get_queryset(self):
        return self.parcelas_visibles()


class BorrarParcela(ParcelasVisiblesMixin, DeleteView):
    template_name = PLANTILLA_BORRADO
    success_url = reverse_lazy("parcelas:lista")

    def get_queryset(self):
        return self.parcelas_visibles()

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["aviso"] = "También se borrarán todos los puntos de esta parcela."
        contexto["url_cancelar"] = self.object.get_absolute_url()
        return contexto

    def form_valid(self, form):
        messages.success(self.request, f"Se borró la parcela «{self.object}».")
        return super().form_valid(form)


# --- Puntos de una parcela ---


class PuntosDeParcelaMixin(ParcelasVisiblesMixin):
    """Vistas de puntos: la parcela de la URL debe ser visible para el usuario."""

    model = Punto

    @cached_property
    def parcela(self):
        return get_object_or_404(self.parcelas_visibles(), pk=self.kwargs["parcela_pk"])

    def get_queryset(self):
        return self.parcela.puntos.all()

    def get_success_url(self):
        return self.parcela.get_absolute_url()

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["parcela"] = self.parcela
        contexto["mapa"] = datos_mapa_puntos(self.parcela)
        contexto["url_cancelar"] = self.parcela.get_absolute_url()
        return contexto


class GuardarPuntoMixin(PuntosDeParcelaMixin):
    form_class = PuntoForm
    template_name = "parcelas/punto_form.html"

    def form_valid(self, form):
        form.instance.parcela = self.parcela
        respuesta = super().form_valid(form)
        messages.success(self.request, f"Se guardó el punto {self.object}.")
        if self.object.dentro_de_parcela is False:
            messages.warning(
                self.request,
                "El punto quedó fuera del polígono de la parcela. Se guardó de todos modos, "
                "porque los puntos cercanos al borde también sirven para modelar el terreno.",
            )
        return respuesta


class CrearPunto(GuardarPuntoMixin, CreateView):
    pass


class EditarPunto(GuardarPuntoMixin, UpdateView):
    pass


class BorrarPunto(PuntosDeParcelaMixin, DeleteView):
    template_name = PLANTILLA_BORRADO

    def form_valid(self, form):
        messages.success(self.request, f"Se borró el punto {self.object}.")
        return super().form_valid(form)
