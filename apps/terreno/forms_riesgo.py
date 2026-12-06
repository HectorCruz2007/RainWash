"""Formulario de los umbrales de susceptibilidad (RF-08.6)."""

from django import forms

from motor import susceptibilidad
from motor.susceptibilidad import Umbrales

from . import riesgo


class UmbralesForm(forms.Form):
    """Niveles configurables: por percentil (por omisión) o con valores absolutos.

    Si se escriben los cuatro umbrales absolutos, mandan sobre los percentiles.
    """

    percentil_medio = forms.FloatField(
        label="Percentil del nivel medio",
        initial=riesgo.PERCENTIL_MEDIO,
        min_value=0,
        max_value=100,
        required=False,
        help_text="Las celdas con índice por encima de este percentil son nivel medio.",
    )
    percentil_alto = forms.FloatField(
        label="Percentil del nivel alto",
        initial=riesgo.PERCENTIL_ALTO,
        min_value=0,
        max_value=100,
        required=False,
    )
    twi_medio = forms.FloatField(label="TWI medio", required=False)
    twi_alto = forms.FloatField(label="TWI alto", required=False)
    spi_medio = forms.FloatField(label="SPI medio", required=False)
    spi_alto = forms.FloatField(label="SPI alto", required=False)
    pendiente_pronunciada = forms.FloatField(
        label="Pendiente pronunciada desde (%)",
        initial=susceptibilidad.PENDIENTE_PRONUNCIADA_PCT,
        min_value=0,
        required=False,
    )

    CAMPOS_ABSOLUTOS = ("twi_medio", "twi_alto", "spi_medio", "spi_alto")

    def clean(self):
        datos = super().clean()
        if datos.get("percentil_medio") is None:
            datos["percentil_medio"] = riesgo.PERCENTIL_MEDIO
        if datos.get("percentil_alto") is None:
            datos["percentil_alto"] = riesgo.PERCENTIL_ALTO
        if datos["percentil_medio"] > datos["percentil_alto"]:
            self.add_error("percentil_alto", "Debe ser mayor o igual al percentil medio.")
        if datos.get("pendiente_pronunciada") is None:
            datos["pendiente_pronunciada"] = susceptibilidad.PENDIENTE_PRONUNCIADA_PCT

        dados = [datos.get(c) is not None for c in self.CAMPOS_ABSOLUTOS]
        datos["umbrales"] = None
        if any(dados):
            if not all(dados):
                raise forms.ValidationError(
                    "Para usar valores absolutos escribe los cuatro umbrales "
                    "(TWI y SPI, medio y alto)."
                )
            try:
                datos["umbrales"] = Umbrales(*(datos[c] for c in self.CAMPOS_ABSOLUTOS))
            except ValueError as error:
                raise forms.ValidationError(str(error)) from error
        return datos
