"""Balance de escurrimiento superficial sobre una rejilla (RF-06.2 a 06.7).

Funciones puras: no importan Django. La lluvia, el almacenamiento y el
escurrimiento se expresan en milímetros; el volumen en metros cúbicos y el
área en metros cuadrados. Las celdas sin dato producen NaN y no suman volumen.

Para cada celda se aplica el método de la Curva Número (SCS-CN):

    S = 25400 / CN - 254
    Ia = 0.2 S
    Q = (P - Ia)² / (P - Ia + S)   si P > Ia, y 0 en otro caso
    F = P - Q
"""

from dataclasses import dataclass

import numpy as np

from motor.grid import Grid

NUMERADOR_CN = 25400.0
CONSTANTE_MM = 254.0
FRACCION_RETRACCION = 0.2


@dataclass(frozen=True)
class ResultadoBalance:
    """Láminas y totales del balance de escurrimiento de una rejilla."""

    cn: np.ndarray
    lluvia_mm: float
    almacenamiento_mm: np.ndarray
    retraccion_mm: np.ndarray
    escurrimiento_mm: np.ndarray
    infiltracion_mm: np.ndarray
    area_m2: float
    volumen_m3: float


def _validar_lluvia(lluvia_mm):
    if not isinstance(lluvia_mm, (int, float)) or isinstance(lluvia_mm, bool):
        raise TypeError("la lluvia debe ser un número")
    if not np.isfinite(lluvia_mm) or lluvia_mm < 0:
        raise ValueError("la lluvia no puede ser negativa ni infinita")
    return float(lluvia_mm)


def _validar_cn(cn):
    valores = np.asarray(cn, dtype=float)
    with np.errstate(invalid="ignore"):
        fuera_de_rango = np.isfinite(valores) & ((valores <= 0) | (valores > 100))
    if np.any(fuera_de_rango):
        raise ValueError("la curva número debe estar en el intervalo (0, 100]")
    return valores


def _almacenamiento_y_retraccion(cn):
    with np.errstate(divide="ignore", invalid="ignore"):
        almacenamiento = NUMERADOR_CN / cn - CONSTANTE_MM
    return almacenamiento, FRACCION_RETRACCION * almacenamiento


def cn_por_celda(grid: Grid, cn) -> np.ndarray:
    """Curva Número de cada celda.

    Acepta un solo valor o una matriz del tamaño de la rejilla. En las celdas
    sin dato devuelve NaN.
    """
    valores = _validar_cn(cn)
    try:
        valores = np.broadcast_to(valores, grid.shape).astype(float)
    except ValueError as error:
        raise ValueError(
            "la curva número debe ser un número o una matriz del tamaño de la rejilla"
        ) from error
    return np.where(grid.validos, valores, np.nan)


def escurrimiento_por_celda(lluvia_mm, cn):
    """Lámina escurrida Q(x, y) en milímetros, con SCS-CN vectorizado.

    `cn` puede ser un número o un arreglo. Donde no hay CN (NaN) devuelve NaN.
    """
    lluvia = _validar_lluvia(lluvia_mm)
    cn_valores = _validar_cn(cn)
    almacenamiento, retraccion = _almacenamiento_y_retraccion(cn_valores)
    with np.errstate(divide="ignore", invalid="ignore"):
        excedente = lluvia - retraccion
        escurrimiento = np.where(
            lluvia > retraccion,
            excedente**2 / (excedente + almacenamiento),
            0.0,
        )
    return np.where(np.isfinite(cn_valores), escurrimiento, np.nan)


def infiltracion_por_celda(lluvia_mm, escurrimiento_mm):
    """Lámina infiltrada F = P - Q en milímetros."""
    lluvia = _validar_lluvia(lluvia_mm)
    return lluvia - np.asarray(escurrimiento_mm, dtype=float)


def volumen_de_campo(campo_mm, dx_m, dy_m, mascara=None) -> float:
    """Volumen de un campo de láminas en mm sobre celdas de dx × dy metros.

    Es la suma de Riemann V = Σ (Q / 1000) · dx · dy. Si se pasa `mascara`, solo
    cuentan las celdas marcadas como True y con valor finito.
    """
    campo = np.asarray(campo_mm, dtype=float)
    dx = _validar_positivo(dx_m, "dx")
    dy = _validar_positivo(dy_m, "dy")
    valido = np.isfinite(campo)
    if mascara is not None:
        valido &= np.asarray(mascara, dtype=bool)
    return float(np.sum(campo[valido]) / 1000.0 * dx * dy)


def balance_distribuido(grid: Grid, lluvia_mm, cn) -> ResultadoBalance:
    """Balance SCS-CN de toda la rejilla y su volumen total.

    `cn` puede ser un número (suelo uniforme) o una matriz con el CN de cada
    celda. El área y el volumen solo cuentan las celdas con dato.
    """
    lluvia = _validar_lluvia(lluvia_mm)
    cn_celda = cn_por_celda(grid, cn)
    almacenamiento, retraccion = _almacenamiento_y_retraccion(cn_celda)
    escurrimiento = escurrimiento_por_celda(lluvia, cn_celda)
    infiltracion = infiltracion_por_celda(lluvia, escurrimiento)

    dx, dy = grid.paso_en_metros()
    area = float(grid.validos.sum()) * dx * dy
    volumen = volumen_de_campo(escurrimiento, dx, dy, grid.validos)

    return ResultadoBalance(
        cn=cn_celda,
        lluvia_mm=lluvia,
        almacenamiento_mm=almacenamiento,
        retraccion_mm=retraccion,
        escurrimiento_mm=escurrimiento,
        infiltracion_mm=infiltracion,
        area_m2=area,
        volumen_m3=volumen,
    )


def _validar_positivo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número")
    if not np.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nombre} debe ser mayor que cero")
    return float(valor)
