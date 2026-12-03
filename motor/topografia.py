"""Análisis topográfico de una rejilla de elevaciones.

Todo se calcula en metros: si el CRS es geográfico, Grid.paso_en_metros()
convierte los grados antes de derivar. Las celdas sin dato (NaN o nodata)
producen NaN, y ese NaN se propaga a las celdas vecinas que lo usan.

Convenciones (las de motor.grid): x crece con la columna (este) y
y crece con la fila (norte).
"""

from dataclasses import dataclass

import numpy as np

from motor.grid import Grid

# Vecinos en orden circular, empezando por el este: (di, dj)
_ANILLO = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]


@dataclass(frozen=True)
class PuntoCritico:
    i: int
    j: int
    x: float
    y: float
    z: float
    tipo: str  # "maximo", "minimo", "silla", "alto" o "bajo"


def _validar(grid: Grid) -> None:
    if min(grid.shape) < 3:
        raise ValueError("la rejilla necesita al menos 3 filas y 3 columnas")


def gradiente(grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """Gradiente (fx, fy) = (∂z/∂x, ∂z/∂y) en m/m.

    Diferencias centrales en el interior, (z[j+1] - z[j-1]) / (2 dx), y de
    segundo orden en los bordes.
    """
    _validar(grid)
    dx, dy = grid.paso_en_metros()
    fy, fx = np.gradient(grid.z_con_nan(), dy, dx, edge_order=2)
    return fx, fy


def pendiente(grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """Pendiente como (grados, porcentaje): β = arctan|∇f| y 100·|∇f|."""
    fx, fy = gradiente(grid)
    modulo = np.hypot(fx, fy)
    return np.degrees(np.arctan(modulo)), 100.0 * modulo


def aspecto(grid: Grid) -> np.ndarray:
    """Dirección hacia donde baja el terreno (-∇f), en grados.

    Se mide como azimut: 0° = norte, 90° = este, 180° = sur, 270° = oeste.
    En terreno plano (gradiente cero) vale NaN.
    """
    fx, fy = gradiente(grid)
    azimut = np.degrees(np.arctan2(-fx, -fy)) % 360.0
    return np.where((fx == 0) & (fy == 0), np.nan, azimut)


def hessiana(grid: Grid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Segundas derivadas (fxx, fxy, fyy) en 1/m, derivando el gradiente."""
    fx, fy = gradiente(grid)
    dx, dy = grid.paso_en_metros()
    fxy_, fxx = np.gradient(fx, dy, dx, edge_order=2)
    fyy, fyx = np.gradient(fy, dy, dx, edge_order=2)
    return fxx, (fxy_ + fyx) / 2.0, fyy


def _clasificar(ventana: np.ndarray) -> str | None:
    """Clasifica el centro de una ventana 3x3, o None si no es crítico."""
    centro = ventana[1, 1]
    if np.isnan(ventana).any():
        return None
    signos = np.array([np.sign(ventana[1 + di, 1 + dj] - centro) for di, dj in _ANILLO])
    if np.all(signos > 0):
        return "minimo"
    if np.all(signos < 0):
        return "maximo"
    # Silla: los signos (sin contar los empates) alternan 4 veces en el anillo
    distintos = signos[signos != 0]
    if len(distintos) >= 4:
        cambios = np.sum(distintos != np.roll(distintos, 1))
        if cambios == 4:
            return "silla"
    return None


def puntos_criticos(grid: Grid) -> list[PuntoCritico]:
    """Máximos, mínimos y sillas, comparando cada celda con sus 8 vecinas.

    Un máximo (mínimo) es más alto (bajo) que las 8; una silla tiene dos
    bloques de vecinas más altas y dos de más bajas. Las mesetas y las
    celdas del borde no se clasifican.
    """
    _validar(grid)
    z = grid.z_con_nan()
    x, y = grid.coordenadas()
    puntos = []
    for i in range(1, grid.shape[0] - 1):
        for j in range(1, grid.shape[1] - 1):
            tipo = _clasificar(z[i - 1 : i + 2, j - 1 : j + 2])
            if tipo:
                puntos.append(PuntoCritico(i, j, x[i, j], y[i, j], z[i, j], tipo))
    return puntos


def extremos(grid: Grid, n: int = 1) -> dict[str, list[PuntoCritico]]:
    """Las n celdas más altas ("altos") y las n más bajas ("bajos")."""
    if n < 1:
        raise ValueError("n debe ser al menos 1")
    z = grid.z_con_nan()
    x, y = grid.coordenadas()
    indices = np.argwhere(np.isfinite(z))
    if len(indices) == 0:
        raise ValueError("la rejilla no tiene datos")
    valores = z[indices[:, 0], indices[:, 1]]
    orden = np.argsort(valores, kind="stable")

    def armar(posiciones, tipo):
        return [
            PuntoCritico(
                int(indices[p, 0]),
                int(indices[p, 1]),
                float(x[tuple(indices[p])]),
                float(y[tuple(indices[p])]),
                float(valores[p]),
                tipo,
            )
            for p in posiciones
        ]

    return {"altos": armar(orden[::-1][:n], "alto"), "bajos": armar(orden[:n], "bajo")}
