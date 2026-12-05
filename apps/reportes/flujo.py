"""Reporte de dirección y acumulación del flujo (RF-10.4)."""

import numpy as np
from django.utils import timezone

from apps.terreno import exportar
from apps.terreno.mapas import NOMBRES_DIRECCION
from motor import flujo

from .documento import Grafica, Imagen, Reporte

PUNTOS = 10


def _fecha(valor):
    return timezone.localtime(valor).strftime("%Y-%m-%d %H:%M")


def reporte_flujo(modelo, analisis, *, generado_por="", con_mapas=True):
    grid = modelo.grid
    datos = analisis.matrices
    dx, dy = (abs(p) for p in grid.paso_en_metros())
    area_celda = dx * dy

    puntos = flujo.puntos_de_concentracion(
        grid, datos["direccion"], datos["acumulacion"], n=PUNTOS
    )
    ubicaciones = _longitudes_latitudes(grid, puntos)
    filas = [
        [
            k,
            "Salida de la parcela" if p.tipo == "salida" else "Pozo (el agua se estanca)",
            ubicacion,
            int(p.acumulacion),
            round(p.acumulacion * area_celda, 1),
        ]
        for k, (p, ubicacion) in enumerate(zip(puntos, ubicaciones, strict=True), start=1)
    ]

    direccion = datos["direccion"]
    con_direccion = direccion[direccion >= 0]
    porcentajes = [
        round(100 * float(np.mean(con_direccion == k)), 2) if con_direccion.size else 0.0
        for k in range(len(NOMBRES_DIRECCION))
    ]
    longitud_cauces = float(datos["cauces"].sum()) * (dx + dy) / 2
    imagenes = []
    if con_mapas and modelo.crs:
        for variable, titulo in (
            ("acumulacion", "Mapa de acumulación de flujo con rutas"),
            ("direccion", "Mapa de dirección del flujo (D8)"),
        ):
            png = exportar.imagen_para_reporte(modelo, analisis, variable)
            imagenes.append(Imagen(titulo, png))

    return Reporte(
        titulo=f"Reporte de dirección y acumulación del flujo · {modelo.parcela.nombre}",
        nombre_archivo=f"flujo-{modelo.pk}",
        metadatos=[
            ("Parcela", modelo.parcela.nombre),
            ("Modelo de elevación", modelo.nombre),
            ("Análisis", _fecha(analisis.creado)),
            ("Umbral de cauce", f"{analisis.umbral_celdas} celdas "
             f"({analisis.umbral_celdas * area_celda:,.0f} m² de área drenada)"),
            ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
        ],
        encabezados=["#", "Punto de concentración", "Ubicación", "Celdas que drenan",
                     "Área drenada (m²)"],
        filas=filas,
        resumen=[
            ("Acumulación máxima", f"{analisis.acumulacion_maxima:,.0f} celdas "
             f"({analisis.acumulacion_maxima * area_celda:,.0f} m²)"),
            ("Celdas de cauce", analisis.celdas_de_cauce),
            ("Longitud aproximada de cauces", f"{longitud_cauces:,.0f} m"),
            ("Puntos de convergencia", analisis.convergencias),
            ("Pendiente media / máxima",
             f"{analisis.pendiente_media_pct:.2f} % / {analisis.pendiente_maxima_pct:.2f} %"),
            ("Depresiones", f"{analisis.area_depresiones_m2:,.0f} m², "
             f"{analisis.volumen_depresiones_m3:,.1f} m³"),
        ],
        notas=[
            "Dirección del flujo por D8 (el vecino de mayor pendiente) sobre el DEM con las "
            "depresiones rellenadas (priority-flood). La acumulación cuenta las celdas que "
            "drenan hacia cada una.",
        ]
        + (["El DEM es una estimación."] if modelo.es_estimado else []),
        graficas=[
            Grafica(
                "Distribución de la dirección del flujo",
                NOMBRES_DIRECCION,
                [("Porcentaje de celdas", porcentajes)],
                eje_y="% de celdas",
            )
        ],
        imagenes=imagenes,
    )


def _longitudes_latitudes(grid, puntos):
    if not grid.crs:
        return [f"x = {p.x:.1f}, y = {p.y:.1f}" for p in puntos]
    from pyproj import Transformer

    transformador = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    resultado = []
    for p in puntos:
        longitud, latitud = transformador.transform(p.x, p.y)
        resultado.append(f"{latitud:.6f}, {longitud:.6f}")
    return resultado
