"""Estadísticas de un DEM para los reportes de topografía y pendientes (RF-10.1, 10.2).

Python puro con numpy, sin Django. Trabaja sobre un motor.grid.Grid y sobre las
matrices que devuelve motor.topografia.
"""

from dataclasses import dataclass

import numpy as np

# Clases de pendiente en porcentaje (FAO, Guidelines for soil description, 2006).
CLASES_DE_PENDIENTE = [
    (0, 2, "Plano o casi plano"),
    (2, 5, "Ligeramente inclinado"),
    (5, 10, "Inclinado"),
    (10, 15, "Fuertemente inclinado"),
    (15, 30, "Moderadamente escarpado"),
    (30, 60, "Escarpado"),
    (60, np.inf, "Muy escarpado"),
]


@dataclass(frozen=True)
class Estadisticas:
    minimo: float
    maximo: float
    media: float
    desviacion: float
    p10: float
    mediana: float
    p90: float


@dataclass(frozen=True)
class Clase:
    etiqueta: str
    area_m2: float
    porcentaje: float


def estadisticas(valores):
    """Resumen de los valores finitos de una matriz; error si no hay ninguno."""
    datos = np.asarray(valores, dtype=float)
    datos = datos[np.isfinite(datos)]
    if datos.size == 0:
        raise ValueError("no hay valores con dato")
    p10, mediana, p90 = np.percentile(datos, [10, 50, 90])
    return Estadisticas(
        minimo=float(datos.min()),
        maximo=float(datos.max()),
        media=float(datos.mean()),
        desviacion=float(datos.std()),
        p10=float(p10),
        mediana=float(mediana),
        p90=float(p90),
    )


def area_de_celda(grid):
    dx, dy = grid.paso_en_metros()
    return abs(dx * dy)


def distribucion_por_clases(valores, clases, area_celda_m2):
    """Área y porcentaje de las celdas en cada clase [desde, hasta)."""
    datos = np.asarray(valores, dtype=float)
    datos = datos[np.isfinite(datos)]
    total = datos.size
    resultado = []
    for desde, hasta, etiqueta in clases:
        n = int(np.count_nonzero((datos >= desde) & (datos < hasta)))
        resultado.append(
            Clase(etiqueta, n * area_celda_m2, 100.0 * n / total if total else 0.0)
        )
    return resultado


def clases_de_pendiente(pendiente_pct, area_celda_m2):
    """Distribución de la pendiente (en %) en las clases de CLASES_DE_PENDIENTE."""
    clases = [
        (desde, hasta, f"{etiqueta} ({_rango(desde, hasta)})")
        for desde, hasta, etiqueta in CLASES_DE_PENDIENTE
    ]
    return distribucion_por_clases(pendiente_pct, clases, area_celda_m2)


def bandas_de_elevacion(grid, n=5):
    """Divide el rango de elevación en n bandas de igual altura."""
    z = grid.z_con_nan()
    finitos = z[np.isfinite(z)]
    if finitos.size == 0:
        raise ValueError("no hay valores con dato")
    bajo, alto = float(finitos.min()), float(finitos.max())
    if alto == bajo:
        return [Clase(f"{bajo:.1f} m", finitos.size * area_de_celda(grid), 100.0)]
    limites = np.linspace(bajo, alto, n + 1)
    limites[-1] = np.nextafter(alto, np.inf)  # que la celda más alta entre en la última banda
    clases = [
        (limites[k], limites[k + 1], f"{limites[k]:.1f}–{min(limites[k + 1], alto):.1f} m")
        for k in range(n)
    ]
    return distribucion_por_clases(z, clases, area_de_celda(grid))


def _rango(desde, hasta):
    return f"> {desde:g} %" if np.isinf(hasta) else f"{desde:g}–{hasta:g} %"
