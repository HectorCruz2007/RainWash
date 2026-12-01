"""Superficies analíticas z = f(x, y) para probar el motor de cálculo.

Cada superficie conoce su fórmula, su gradiente ∇f = (f_x, f_y) y su Hessiana
(f_xx, f_xy, f_yy) exactos. Las pruebas de topografía y flujo comparan lo que calculan
con diferencias finitas sobre la rejilla contra estos valores exactos.

Todas trabajan en metros, con el origen (0, 0) en el centro de la rejilla.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from motor.grid import Grid


@dataclass(frozen=True)
class Superficie:
    nombre: str
    f: Callable[[np.ndarray, np.ndarray], np.ndarray]
    gradiente: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]
    hessiana: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray, np.ndarray]]

    def rejilla(self, celdas=101, semiancho=50.0) -> Grid:
        """Muestrea la superficie en una rejilla cuadrada de celdas × celdas.

        Los centros de celda van de −semiancho a +semiancho metros en x y en y,
        así que el centro de la rejilla cae en (0, 0) cuando `celdas` es impar.
        """
        if celdas < 3:
            raise ValueError("La rejilla necesita al menos 3 × 3 celdas.")
        paso = 2 * semiancho / (celdas - 1)
        grid = Grid(
            z=np.zeros((celdas, celdas)), dx=paso, dy=paso, origen=(-semiancho, -semiancho)
        )
        x, y = grid.coordenadas()
        grid.z = np.asarray(self.f(x, y), dtype=float)
        return grid


def _constante(valor):
    return lambda x, y: np.full(np.shape(x), float(valor))


def _hessiana_constante(f_xx, f_xy, f_yy):
    return lambda x, y: (_constante(f_xx)(x, y), _constante(f_xy)(x, y), _constante(f_yy)(x, y))


def plano(a=0.1, b=-0.05, c=100.0) -> Superficie:
    """z = a·x + b·y + c. Pendiente uniforme y Hessiana nula: el agua corre en línea recta."""
    return Superficie(
        nombre="plano",
        f=lambda x, y: a * x + b * y + c,
        gradiente=lambda x, y: (_constante(a)(x, y), _constante(b)(x, y)),
        hessiana=_hessiana_constante(0, 0, 0),
    )


def paraboloide(a=0.01, c=100.0) -> Superficie:
    """z = a·(x² + y²) + c. Con a > 0 tiene un mínimo en (0, 0): ahí se encharca el agua."""
    return Superficie(
        nombre="paraboloide",
        f=lambda x, y: a * (x**2 + y**2) + c,
        gradiente=lambda x, y: (2 * a * x, 2 * a * y),
        hessiana=_hessiana_constante(2 * a, 0, 2 * a),
    )


def silla(a=0.01, c=100.0) -> Superficie:
    """z = a·(x² − y²) + c. Punto silla en (0, 0): sube en x y baja en y."""
    return Superficie(
        nombre="silla",
        f=lambda x, y: a * (x**2 - y**2) + c,
        gradiente=lambda x, y: (2 * a * x, -2 * a * y),
        hessiana=_hessiana_constante(2 * a, 0, -2 * a),
    )


def colina(altura=20.0, sigma=15.0, c=100.0) -> Superficie:
    """z = h·exp(−(x² + y²) / (2σ²)) + c. Máximo en (0, 0): el agua se aleja de la cima."""

    def campana(x, y):
        return np.exp(-(x**2 + y**2) / (2 * sigma**2))

    def gradiente(x, y):
        factor = -altura * campana(x, y) / sigma**2
        return factor * x, factor * y

    def hessiana(x, y):
        factor = altura * campana(x, y) / sigma**4
        f_xx = factor * (x**2 - sigma**2)
        f_xy = factor * x * y
        f_yy = factor * (y**2 - sigma**2)
        return f_xx, f_xy, f_yy

    return Superficie(
        nombre="colina",
        f=lambda x, y: altura * campana(x, y) + c,
        gradiente=gradiente,
        hessiana=hessiana,
    )
