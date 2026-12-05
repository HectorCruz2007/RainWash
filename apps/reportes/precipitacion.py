"""Reporte de precipitación por estación y periodo (RF-10.3)."""

from django.utils import timezone
from django.utils.text import slugify

from apps.lluvia.models import EventoLluvia

from .documento import Grafica, Reporte

ENCABEZADOS = [
    "Inicio",
    "Fin",
    "Precipitación (mm)",
    "Intensidad (mm/h)",
    "Duración (h)",
    "Origen",
    "Fuente",
    "Estimado",
]
FORMATO_FECHA = "%Y-%m-%d %H:%M"


def eventos(estacion, desde=None, hasta=None):
    """Eventos de la estación que empiezan dentro del periodo (fechas incluidas)."""
    consulta = EventoLluvia.objects.filter(estacion=estacion).order_by("inicio")
    if desde:
        consulta = consulta.filter(inicio__date__gte=desde)
    if hasta:
        consulta = consulta.filter(inicio__date__lte=hasta)
    return consulta


def _fecha(valor):
    return timezone.localtime(valor).strftime(FORMATO_FECHA)


def reporte_precipitacion(estacion, desde=None, hasta=None, *, generado_por=""):
    lista = list(eventos(estacion, desde, hasta))
    filas = [
        [
            _fecha(e.inicio),
            _fecha(e.fin),
            round(e.precipitacion_mm, 2),
            round(e.intensidad_mm_h, 2),
            round(e.duracion_horas, 2),
            e.get_origen_display(),
            e.fuente or "—",
            "Sí" if e.es_estimado else "No",
        ]
        for e in lista
    ]
    periodo = f"Del {desde or 'primer registro'} al {hasta or 'último registro'}"
    resumen = []
    if lista:
        total = sum(e.precipitacion_mm for e in lista)
        mayor = max(lista, key=lambda e: e.intensidad_mm_h)
        resumen = [
            ("Eventos", len(lista)),
            ("Precipitación total (mm)", round(total, 2)),
            ("Precipitación media por evento (mm)", round(total / len(lista), 2)),
            ("Intensidad máxima (mm/h)", f"{mayor.intensidad_mm_h:.2f} ({_fecha(mayor.inicio)})"),
            ("Eventos estimados", sum(e.es_estimado for e in lista)),
        ]
    notas = []
    if any(e.es_estimado for e in lista):
        notas.append(
            "Los eventos marcados como estimados provienen de modelos o reanálisis "
            "(por ejemplo, Open-Meteo/ERA5), no de un pluviómetro."
        )
    graficas = []
    if lista:
        graficas.append(
            Grafica(
                "Precipitación por evento",
                [timezone.localtime(e.inicio).strftime("%Y-%m-%d") for e in lista],
                [
                    ("Precipitación (mm)", [round(e.precipitacion_mm, 2) for e in lista]),
                    ("Intensidad (mm/h)", [round(e.intensidad_mm_h, 2) for e in lista]),
                ],
                "mm y mm/h",
            )
        )
    return Reporte(
        titulo=f"Reporte de precipitación · {estacion.nombre}",
        nombre_archivo=f"precipitacion-{slugify(estacion.nombre) or estacion.pk}",
        metadatos=[
            ("Estación", estacion.nombre),
            ("Ubicación (lat, lon)", f"{estacion.latitud:.5f}, {estacion.longitud:.5f}"),
            ("Parcela", estacion.parcela.nombre if estacion.parcela else "—"),
            ("Periodo", periodo),
            ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
        ],
        encabezados=ENCABEZADOS,
        filas=filas,
        resumen=resumen,
        notas=notas,
        graficas=graficas,
    )
