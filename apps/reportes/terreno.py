"""Reportes del terreno: topografía (RF-10.1) y pendientes y elevaciones (RF-10.2)."""

from collections import Counter

from django.utils import timezone

from apps.terreno import exportar
from motor import resumen_terreno, topografia
from motor.escenarios import depresiones

from .documento import Grafica, Imagen, Reporte

NOMBRES_CRITICOS = {
    "maximo": "Máximos locales",
    "minimo": "Mínimos locales",
    "silla": "Puntos silla",
}


def _fecha(valor):
    return timezone.localtime(valor).strftime("%Y-%m-%d %H:%M")


def _metadatos(modelo, generado_por):
    grid = modelo.grid
    dx, dy = (abs(paso) for paso in grid.paso_en_metros())
    area = grid.validos.sum() * dx * dy
    return [
        ("Parcela", modelo.parcela.nombre),
        ("Modelo de elevación", modelo.nombre),
        ("Procedencia", f"{modelo.get_origen_display()} · {modelo.fuente or '—'}"),
        ("Rejilla", f"{modelo.filas} × {modelo.columnas} celdas de {dx:.1f} × {dy:.1f} m"),
        ("Área con dato", f"{area:,.0f} m² ({area / 10_000:,.2f} ha)"),
        ("Sistema de coordenadas", modelo.crs or "—"),
        ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
    ]


def _notas(modelo):
    notas = [
        "Derivadas calculadas con diferencias finitas centrales sobre la rejilla "
        "(gradiente ∇z, pendiente β = arctan|∇z|)."
    ]
    if modelo.es_estimado:
        notas.append("El DEM es una estimación (interpolado o modelado), no una medición.")
    return notas


def _mapa(modelo, variable, titulo, con_mapas):
    if not (con_mapas and modelo.crs):
        return []
    analisis = modelo.analisis.first() if variable != "elevacion" else None
    return [Imagen(titulo, exportar.imagen_para_reporte(modelo, analisis, variable))]


def reporte_topografia(modelo, *, generado_por="", con_mapas=True):
    """Elevaciones, puntos críticos, extremos y depresiones del DEM (RF-10.1)."""
    grid = modelo.grid
    elevacion = resumen_terreno.estadisticas(grid.z_con_nan())
    _, pendiente_pct = topografia.pendiente(grid)
    pendiente = resumen_terreno.estadisticas(pendiente_pct)
    criticos = Counter(p.tipo for p in topografia.puntos_criticos(grid))
    extremos = topografia.extremos(grid, n=3)
    hoyos = depresiones(grid)

    filas = [
        ["Elevación", "Mínima", round(elevacion.minimo, 2), "m"],
        ["Elevación", "Máxima", round(elevacion.maximo, 2), "m"],
        ["Elevación", "Media", round(elevacion.media, 2), "m"],
        ["Elevación", "Desviación estándar", round(elevacion.desviacion, 2), "m"],
        ["Elevación", "Desnivel (máx − mín)", round(elevacion.maximo - elevacion.minimo, 2), "m"],
        ["Pendiente", "Media", round(pendiente.media, 2), "%"],
        ["Pendiente", "Máxima", round(pendiente.maximo, 2), "%"],
    ]
    for tipo, nombre in NOMBRES_CRITICOS.items():
        filas.append(["Puntos críticos", nombre, criticos.get(tipo, 0), "puntos"])
    for clave, nombre in (("altos", "Punto más alto"), ("bajos", "Punto más bajo")):
        for orden, punto in enumerate(extremos[clave], start=1):
            filas.append(
                [
                    "Extremos",
                    f"{nombre} {orden} (x = {punto.x:.6g}, y = {punto.y:.6g})",
                    round(punto.z, 2),
                    "m",
                ]
            )
    filas += [
        ["Depresiones", "Área donde se acumula agua", round(hoyos.area_m2, 1), "m²"],
        ["Depresiones", "Capacidad de almacenamiento", round(hoyos.capacidad_m3, 1), "m³"],
    ]
    return Reporte(
        titulo=f"Reporte topográfico · {modelo.parcela.nombre}",
        nombre_archivo=f"topografia-{modelo.pk}",
        metadatos=_metadatos(modelo, generado_por),
        encabezados=["Tema", "Característica", "Valor", "Unidad"],
        filas=filas,
        notas=_notas(modelo)
        + ["Puntos críticos: cada celda comparada con sus 8 vecinas (máximo, mínimo o silla)."],
        imagenes=_mapa(modelo, "elevacion", "Mapa de elevación", con_mapas),
    )


def reporte_pendientes(modelo, *, generado_por="", con_mapas=True):
    """Distribución de pendientes por clase y de elevaciones por banda (RF-10.2)."""
    grid = modelo.grid
    grados, porcentaje = topografia.pendiente(grid)
    area_celda = resumen_terreno.area_de_celda(grid)
    filas = []
    for grupo, clases in (
        ("Pendiente", resumen_terreno.clases_de_pendiente(porcentaje, area_celda)),
        ("Elevación", resumen_terreno.bandas_de_elevacion(grid, n=5)),
    ):
        for clase in clases:
            filas.append(
                [
                    grupo,
                    clase.etiqueta,
                    round(clase.area_m2, 1),
                    round(clase.area_m2 / 10_000, 4),
                    round(clase.porcentaje, 2),
                ]
            )
    clases_pendiente = [f for f in filas if f[0] == "Pendiente"]
    bandas = [f for f in filas if f[0] == "Elevación"]
    en_grados = resumen_terreno.estadisticas(grados)
    en_porcentaje = resumen_terreno.estadisticas(porcentaje)
    elevacion = resumen_terreno.estadisticas(grid.z_con_nan())
    return Reporte(
        titulo=f"Reporte de pendientes y elevaciones · {modelo.parcela.nombre}",
        nombre_archivo=f"pendientes-{modelo.pk}",
        metadatos=_metadatos(modelo, generado_por),
        encabezados=["Grupo", "Clase", "Área (m²)", "Área (ha)", "Porcentaje (%)"],
        filas=filas,
        resumen=[
            ("Pendiente media", f"{en_grados.media:.2f}° ({en_porcentaje.media:.2f} %)"),
            ("Pendiente mediana", f"{en_grados.mediana:.2f}° ({en_porcentaje.mediana:.2f} %)"),
            ("Pendiente máxima", f"{en_grados.maximo:.2f}° ({en_porcentaje.maximo:.2f} %)"),
            ("Percentil 90 de pendiente", f"{en_porcentaje.p90:.2f} %"),
            ("Elevación mínima / media / máxima",
             f"{elevacion.minimo:.2f} / {elevacion.media:.2f} / {elevacion.maximo:.2f} m"),
        ],
        notas=_notas(modelo)
        + ["Clases de pendiente según FAO, Guidelines for soil description (2006)."],
        graficas=[
            Grafica(
                "Superficie por clase de pendiente",
                [f[1].split(" (")[0] for f in clases_pendiente],
                [("% de la superficie", [f[4] for f in clases_pendiente])],
                "% del área",
            ),
            Grafica("Superficie por banda de elevación", [f[1] for f in bandas],
                    [("% de la superficie", [f[4] for f in bandas])], "% del área"),
        ],
        imagenes=_mapa(modelo, "pendiente", "Mapa de pendientes", con_mapas),
    )
