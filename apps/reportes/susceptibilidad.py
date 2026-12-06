"""Reporte de zonas susceptibles a inundación y erosión (RF-10.6, RF-08.10).

Usa la evaluación de apps/terreno/riesgo.py (índices TWI y SPI) y agrega lo que el
productor necesita para decidir: cuánta superficie hay en cada nivel, por dónde sale
el agua de la parcela, qué parcelas vecinas la reciben y qué hacer en cada caso.
"""

import numpy as np
from django.utils import timezone

from apps.terreno import exportar, mapas, riesgo

from .documento import Grafica, Imagen, Reporte

NIVELES = ["bajo", "medio", "alto"]
TEMAS = [("riesgo", "Riesgo potencial"), ("inundacion", "Inundación"), ("erosion", "Erosión")]

# Qué hacer en cada tipo de zona (RF-08.10). Son recomendaciones generales de manejo
# del agua en parcelas agrícolas; cada caso se valida en campo.
RECOMENDACIONES = {
    "inundacion": "Zonas de inundación alta: drenaje superficial (zanjas o canales) hacia la "
    "salida natural y evitar cultivos sensibles al encharcamiento.",
    "erosion": "Zonas de erosión alta: surcos en curvas de nivel, barreras vivas o terrazas, "
    "y mantener cobertura vegetal en la temporada de lluvias.",
    "zonas_bajas": "Zonas bajas: revisar que el agua tenga salida o aprovecharlas para "
    "captación (bordos o jagüeyes).",
    "pendientes": "Pendientes pronunciadas: no labrar a favor de la pendiente y reforzar la "
    "cobertura del suelo.",
    "salidas": "Salidas de agua: proteger el cauce con piedra o vegetación y avisar a las "
    "parcelas vecinas que reciben el escurrimiento.",
}


def _fecha(valor):
    return timezone.localtime(valor).strftime("%Y-%m-%d %H:%M")


def reporte_susceptibilidad(modelo, usuario, *, generado_por="", con_mapas=True):
    evaluacion = riesgo.evaluar_modelo(modelo)
    tabla = riesgo.estadisticas(evaluacion)
    salidas = riesgo.puntos_de_desborde(evaluacion)
    afectadas = riesgo.parcelas_afectadas(evaluacion, usuario, salidas)
    umbrales = evaluacion.resultado.umbrales

    filas = []
    for clave, nombre in TEMAS:
        for nivel in NIVELES:
            fila = tabla[clave][nivel]
            filas.append([nombre, f"Nivel {nivel}", "—", round(fila["m2"], 1),
                          round(fila["pct"], 2)])
    for clave, nombre in (("zonas_bajas", "Zonas bajas"),
                          ("pendientes", "Pendientes pronunciadas")):
        filas.append([nombre, "Presente", "—", round(tabla[clave]["m2"], 1),
                      round(tabla[clave]["pct"], 2)])
    for k, salida in enumerate(salidas, start=1):
        filas.append(["Salida de agua", f"Salida {k}",
                      f"{salida.latitud:.6f}, {salida.longitud:.6f}",
                      round(salida.acumulacion * evaluacion.area_celda_m2, 1), "—"])
    for afectada in afectadas:
        filas.append(["Parcela vecina afectada", afectada.parcela.nombre,
                      f"a {afectada.distancia_m:.0f} m",
                      round(afectada.acumulacion * evaluacion.area_celda_m2, 1), "—"])

    atencion = [
        RECOMENDACIONES[clave]
        for clave, presente in (
            ("inundacion", tabla["inundacion"]["alto"]["m2"] > 0),
            ("erosion", tabla["erosion"]["alto"]["m2"] > 0),
            ("zonas_bajas", tabla["zonas_bajas"]["m2"] > 0),
            ("pendientes", tabla["pendientes"]["m2"] > 0),
            ("salidas", bool(salidas)),
        )
        if presente
    ]
    return Reporte(
        titulo=f"Reporte de zonas susceptibles · {modelo.parcela.nombre}",
        nombre_archivo=f"susceptibilidad-{modelo.pk}",
        metadatos=[
            ("Parcela", modelo.parcela.nombre),
            ("Modelo de elevación", modelo.nombre),
            ("Superficie evaluada", f"{tabla['total']['m2']:,.0f} m² "
             f"({tabla['total']['ha']:,.2f} ha)"),
            ("Umbrales TWI (medio / alto)", f"{umbrales.twi_medio:.2f} / {umbrales.twi_alto:.2f}"),
            ("Umbrales SPI (medio / alto)", f"{umbrales.spi_medio:.2f} / {umbrales.spi_alto:.2f}"),
            ("Pendiente pronunciada desde", f"{evaluacion.pendiente_pronunciada_pct:g} %"),
            ("Generado", f"{_fecha(timezone.now())} por {generado_por}".strip()),
        ],
        encabezados=["Tema", "Clase o elemento", "Ubicación", "Superficie o área drenada (m²)",
                     "% de la parcela"],
        filas=filas,
        resumen=[
            ("Superficie con riesgo alto",
             f"{tabla['riesgo']['alto']['m2']:,.0f} m² ({tabla['riesgo']['alto']['pct']:.1f} %)"),
            ("Superficie con riesgo medio",
             f"{tabla['riesgo']['medio']['m2']:,.0f} m² "
             f"({tabla['riesgo']['medio']['pct']:.1f} %)"),
            ("Salidas de agua", len(salidas)),
            ("Parcelas vecinas que reciben agua", len(afectadas)),
        ],
        notas=["Zonas que requieren atención para el manejo del agua (RF-08.10):"]
        + atencion
        + [
            "Inundación por el índice topográfico de humedad TWI = ln(a / tan β); erosión por "
            "el índice de potencia de la corriente SPI = a · tan β. Los niveles se fijan con "
            "los percentiles 70 y 90 de cada índice en la parcela. Todo es una estimación a "
            "partir del DEM."
        ],
        graficas=[
            Grafica(
                "Superficie por nivel de susceptibilidad",
                ["Bajo", "Medio", "Alto"],
                [(nombre, [round(tabla[clave][n]["pct"], 2) for n in NIVELES])
                 for clave, nombre in TEMAS],
                "% de la parcela",
            )
        ],
        imagenes=_mapas(evaluacion, salidas) if con_mapas and modelo.crs else [],
    )


def _mapas(evaluacion, salidas):
    """Láminas del riesgo potencial y de cada tipo de susceptibilidad, con las salidas."""
    puntos = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [s.longitud, s.latitud]},
                "properties": {"tipo": "salida", "acumulacion": s.acumulacion},
            }
            for s in salidas
        ],
    }
    imagenes = []
    for clave, titulo in TEMAS:
        matriz = riesgo._matriz_de_capa(clave, evaluacion.resultado)
        imagen, limites = mapas.a_longitud_latitud(
            matriz, evaluacion.grid, exportar.ANCHO_MAPA
        )
        colores = mapas.colorear_categorias(np.nan_to_num(imagen, nan=-1), riesgo.COLORES_NIVEL)
        lamina = exportar.componer(
            evaluacion.modelo, colores, limites, riesgo.leyenda(clave), geojson=puntos,
            etiqueta_puntos="Salidas de agua",
        )
        ancho = 900
        lamina = lamina.resize((ancho, int(lamina.height * ancho / lamina.width)))
        imagenes.append(Imagen(f"Mapa de {titulo.lower()}", exportar.png_bytes(lamina)))
    return imagenes
