"""Superficies analíticas z = f(x, y) para probar el motor de cálculo.

Cada superficie ofrece tres métodos, que aceptan números o matrices:
- z(x, y): elevación.
- gradiente(x, y): (fx, fy).
- hessiana(x, y): (fxx, fxy, fyy).

muestrear(superficie) convierte cualquiera de ellas en un Grid para probar el motor.
"""

from dataclasses import dataclass

import numpy as np

from motor.grid import Grid


def _como_arreglos(x, y) -> tuple[np.ndarray, np.ndarray]:
    """Convierte x, y a arreglos float de la misma forma."""
    return np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))


@dataclass(frozen=True)
class Plano:
    """z = a*x + b*y + c. No tiene puntos críticos si a o b no son cero."""

    a: float = 1.0
    b: float = 1.0
    c: float = 0.0

    def z(self, x, y):
        x, y = _como_arreglos(x, y)
        return self.a * x + self.b * y + self.c

    def gradiente(self, x, y):
        x, _ = _como_arreglos(x, y)
        return np.full(x.shape, self.a), np.full(x.shape, self.b)

    def hessiana(self, x, y):
        x, _ = _como_arreglos(x, y)
        cero = np.zeros(x.shape)
        return cero, cero.copy(), cero.copy()


@dataclass(frozen=True)
class Paraboloide:
    """z = a*(x - x0)² + b*(y - y0)² + c.

    Punto crítico en (x0, y0): mínimo si a, b > 0 y máximo si a, b < 0.
    """

    a: float = 1.0
    b: float = 1.0
    c: float = 0.0
    x0: float = 0.0
    y0: float = 0.0

    def __post_init__(self):
        if self.a * self.b <= 0:
            raise ValueError("a y b deben ser distintos de cero y del mismo signo")

    def z(self, x, y):
        x, y = _como_arreglos(x, y)
        return self.a * (x - self.x0) ** 2 + self.b * (y - self.y0) ** 2 + self.c

    def gradiente(self, x, y):
        x, y = _como_arreglos(x, y)
        return 2 * self.a * (x - self.x0), 2 * self.b * (y - self.y0)

    def hessiana(self, x, y):
        x, _ = _como_arreglos(x, y)
        return (
            np.full(x.shape, 2 * self.a),
            np.zeros(x.shape),
            np.full(x.shape, 2 * self.b),
        )


@dataclass(frozen=True)
class Silla:
    """z = a*(x - x0)² - b*(y - y0)² + c, con a, b > 0.

    Punto silla en (x0, y0): sube en x y baja en y.
    """

    a: float = 1.0
    b: float = 1.0
    c: float = 0.0
    x0: float = 0.0
    y0: float = 0.0

    def __post_init__(self):
        if self.a <= 0 or self.b <= 0:
            raise ValueError("a y b deben ser positivos")

    def z(self, x, y):
        x, y = _como_arreglos(x, y)
        return self.a * (x - self.x0) ** 2 - self.b * (y - self.y0) ** 2 + self.c

    def gradiente(self, x, y):
        x, y = _como_arreglos(x, y)
        return 2 * self.a * (x - self.x0), -2 * self.b * (y - self.y0)

    def hessiana(self, x, y):
        x, _ = _como_arreglos(x, y)
        return (
            np.full(x.shape, 2 * self.a),
            np.zeros(x.shape),
            np.full(x.shape, -2 * self.b),
        )


@dataclass(frozen=True)
class ColinaGaussiana:
    """z = base + h * exp(-((x - x0)²/(2*sx²) + (y - y0)²/(2*sy²))).

    Máximo en (x0, y0) si altura > 0; es una hondonada si altura < 0.
    """

    altura: float = 10.0
    sx: float = 1.0
    sy: float = 1.0
    x0: float = 0.0
    y0: float = 0.0
    base: float = 0.0

    def __post_init__(self):
        if self.sx <= 0 or self.sy <= 0:
            raise ValueError("sx y sy deben ser positivos")

    def _terminos(self, x, y):
        """Distancias al centro y la campana h * exp(...), sin la base."""
        x, y = _como_arreglos(x, y)
        u, v = x - self.x0, y - self.y0
        exponente = u**2 / (2 * self.sx**2) + v**2 / (2 * self.sy**2)
        return u, v, self.altura * np.exp(-exponente)

    def z(self, x, y):
        _, _, g = self._terminos(x, y)
        return self.base + g

    def gradiente(self, x, y):
        u, v, g = self._terminos(x, y)
        return -u / self.sx**2 * g, -v / self.sy**2 * g

    def hessiana(self, x, y):
        u, v, g = self._terminos(x, y)
        sx2, sy2 = self.sx**2, self.sy**2
        fxx = (u**2 / sx2**2 - 1 / sx2) * g
        fxy = u * v / (sx2 * sy2) * g
        fyy = (v**2 / sy2**2 - 1 / sy2) * g
        return fxx, fxy, fyy


def muestrear(superficie, celdas=101, semiancho=50.0) -> Grid:
    """Evalúa la superficie en una rejilla cuadrada de celdas × celdas y la devuelve como Grid.

    Los centros de celda van de −semiancho a +semiancho en x y en y, así que el centro de
    la rejilla cae en (0, 0) cuando `celdas` es impar. Sirve para probar los cálculos por
    diferencias finitas de topografía y flujo contra los valores exactos.
    """
    if celdas < 3:
        raise ValueError("La rejilla necesita al menos 3 × 3 celdas.")
    paso = 2 * semiancho / (celdas - 1)
    grid = Grid(z=np.zeros((celdas, celdas)), dx=paso, dy=paso, origen=(-semiancho, -semiancho))
    x, y = grid.coordenadas()
    grid.z = superficie.z(x, y)
    return grid
