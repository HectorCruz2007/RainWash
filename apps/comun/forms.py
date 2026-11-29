"""Piezas de formulario que comparten varias apps."""

from django import forms


class BootstrapMixin:
    """Agrega a cada campo visible la clase de Bootstrap que le corresponde.

    Uso: class MiFormulario(BootstrapMixin, forms.ModelForm). Para mostrar un campo con
    su etiqueta, ayuda y errores: {% include "componentes/campo.html" with campo=form.x %}.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.visible_fields():
            widget = campo.field.widget
            if isinstance(widget, forms.CheckboxInput):
                clase = "form-check-input"
            elif isinstance(widget, forms.Select):
                clase = "form-select"
            else:
                clase = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {clase}".strip()

    def full_clean(self):
        # Después de validar, marca en rojo los campos con errores.
        super().full_clean()
        for nombre in self.errors:
            if nombre in self.fields:
                widget = self.fields[nombre].widget
                widget.attrs["class"] = f"{widget.attrs.get('class', '')} is-invalid".strip()
