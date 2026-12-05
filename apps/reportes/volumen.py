"""Reporte del volumen estimado de escurrimiento (RF-10.5)."""

from django.utils import timezone
from django.utils.text import slugify

from apps.escenarios.servicios import comparar
from motor.escenarios import coeficiente_de_escurrimiento

from .documento import Grafica, Reporte

ENCABEZADOS = [
    "Fecha",
    "Parcela",
    "P (mm)",
    "Intensidad (mm/h)",
    "Duración (h)",
    "CN",
    "Q (mm)",
    "F (mm)",
    "C = Q/P",
    "Área (m²)",
    "Volumen (m³)",
]


def _fecha(valor):
    return timezone.localtime(valor).strftime("%Y-%m-%d %H:%M")


def _fila(simulacion):
    return [
        _fecha(simulacion.creado),
        simulacion.parcela.nombre,
        round(simulacion.precipitacion_mm, 2),
        round(simulacion.intensidad_mm_h, 2),
        round(simulacion.duracion_horas, 2),
        round(simulacion.cn, 1),
        round(simulacion.escurrimiento_medio_mm, 3),
        round(simulacion.infiltracion_media_mm, 3),
        round(
            coeficiente_de_escurrimiento(
                simulacion.escurrimiento_medio_mm, simulacion.precipitacion_mm
            ),
            4,
        ),
        round(simulacion.area_m2, 1),
        round(simulacion.volumen_m3, 2),
    ]


def _resumen(simulaciones):
    if not simulaciones:
        return []
    volumenes = [s.volumen_m3 for s in simulaciones]
    mayor = max(simulaciones, key=lambda s: s.volumen_m3)
    return [
        ("Simulaciones", len(simulaciones)),
        ("Volumen total (m³)", round(sum(volumenes), 2)),
        ("Volumen medio (m³)", round(sum(volumenes) / len(volumenes), 2)),
        ("Volumen máximo (m³)", f"{mayor.volumen_m3:.2f} con P = {mayor.precipitacion_mm:.1f} mm"),
    ]


def _graficas(simulaciones):
    if not simulaciones:
        return []
    etiquetas = [f"{s.precipitacion_mm:.1f} mm" for s in simulaciones]
    return [
        Grafica(
            "Precipitación, escurrimiento e infiltración",
            etiquetas,
            [
                ("P (mm)", [round(s.precipitacion_mm, 2) for s in simulaciones]),
                ("Q (mm)", [round(s.escurrimiento_medio_mm, 2) for s in simulaciones]),
                ("F (mm)", [round(s.infiltracion_media_mm, 2) for s in simulaciones]),
            ],
            "lámina (mm)",
        ),
        Grafica(
            "Volumen escurrido",
            etiquetas,
            [("Volumen (m³)", [round(s.volumen_m3, 2) for s in simulaciones])],
            "m³",
        ),
    ]


NOTA_ESTIMADO = (
    "Volumen V = ∬ Q(x, y) dA con Q del método SCS-CN por celda. Todos los valores son "
    "estimaciones."
)


def reporte_de_escenario(escenario, *, generado_por=""):
    comparacion = comparar(escenario)
    simulaciones = [f.simulacion for f in comparacion.filas]
    encabezados = ENCABEZADOS + ["Área de acumulación (m²)", "Volumen que sale (m³)"]
    filas = [
        _fila(f.simulacion) + [round(f.area_inundada_m2, 1), round(f.volumen_que_sale_m3, 2)]
        for f in comparacion.filas
    ]
    resumen = _resumen(simulaciones)
    if simulaciones:
        resumen += [
            ("Diferencia de volumen mayor − menor (m³)",
             round(comparacion.diferencia_volumen_m3, 2)),
            ("Capacidad de las depresiones (m³)", round(comparacion.capacidad_depresiones_m3, 2)),
        ]
    return Reporte(
        titulo=f"Reporte de volumen escurrido · {escenario.nombre}",
        nombre_archivo=f"volumen-{slugify(escenario.nombre) or escenario.pk}",
        metadatos=[
            ("Escenario", escenario.nombre),
            ("Parcela", escenario.parcela.nombre),
            ("Periodo agrícola", str(escenario.periodo) if escenario.periodo else "—"),
            ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
        ],
        encabezados=encabezados,
        filas=filas,
        resumen=resumen,
        notas=[
            NOTA_ESTIMADO,
            "Área de acumulación: depresiones del DEM que llena el volumen escurrido, "
            "de la más profunda a la menos profunda.",
        ],
        graficas=_graficas(simulaciones),
    )


def reporte_de_parcela(parcela, simulaciones, desde=None, hasta=None, *, generado_por=""):
    lista = list(simulaciones)
    periodo = f"Del {desde or 'primer registro'} al {hasta or 'último registro'}"
    return Reporte(
        titulo=f"Reporte de volumen escurrido · {parcela.nombre}",
        nombre_archivo=f"volumen-{slugify(parcela.nombre) or parcela.pk}",
        metadatos=[
            ("Parcela", parcela.nombre),
            ("Periodo", periodo),
            ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
        ],
        encabezados=ENCABEZADOS,
        filas=[_fila(s) for s in lista],
        resumen=_resumen(lista),
        notas=[NOTA_ESTIMADO],
        graficas=_graficas(lista),
    )
