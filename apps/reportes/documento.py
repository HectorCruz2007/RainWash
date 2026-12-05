"""Contenido de un reporte, independiente del formato en que se exporte (RF-10).

Cada reporte arma un Reporte; pdf.py y excel.py lo convierten en archivo. Así, un
reporte nuevo no toca los exportadores y un formato nuevo no toca los reportes.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Grafica:
    """Gráfica de barras que cada formato dibuja con sus propias herramientas (RF-10.7)."""

    titulo: str
    categorias: list  # etiquetas del eje x
    series: list  # [(nombre, [valores])], uno por categoría
    eje_y: str = ""


@dataclass(frozen=True)
class Imagen:
    """Un mapa u otra figura ya dibujada, en PNG (RF-10.7)."""

    titulo: str
    png: bytes


@dataclass(frozen=True)
class Reporte:
    titulo: str
    nombre_archivo: str  # sin extensión
    metadatos: list = field(default_factory=list)  # [(etiqueta, valor)]
    encabezados: list = field(default_factory=list)
    filas: list = field(default_factory=list)  # listas del mismo largo que encabezados
    resumen: list = field(default_factory=list)  # [(etiqueta, valor)]
    notas: list = field(default_factory=list)  # textos al pie: procedencia, advertencias
    graficas: list = field(default_factory=list)  # [Grafica]
    imagenes: list = field(default_factory=list)  # [Imagen]
