"""Balance, ruteo y caudal pico del escurrimiento superficial (RF-06).

Funciones puras: no importan Django. La lluvia, el almacenamiento y el
escurrimiento se expresan en milímetros; el volumen en metros cúbicos y el
área en metros cuadrados. Las celdas sin dato producen NaN y no suman volumen.

Para cada celda se aplica el método de la Curva Número (SCS-CN):

    S = 25400 / CN - 254
    Ia = 0.2 S
    Q = (P - Ia)² / (P - Ia + S)   si P > Ia, y 0 en otro caso
    F = P - Q

El ruteo acumula el volumen escurrido con `motor.flujo.acumulacion` y estima el
caudal pico con el método racional y el tiempo de concentración de Kirpich.
"""

from dataclasses import dataclass

import numpy as np

from motor import flujo, hidrologia
from motor.grid import Grid

NUMERADOR_CN = 25400.0
CONSTANTE_MM = 254.0
FRACCION_RETRACCION = 0.2
PENDIENTE_MINIMA = 1e-4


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


@dataclass(frozen=True)
class ResultadoRuteo:
    """Acumulación del escurrimiento y caudal pico estimado de una rejilla."""

    acumulacion_m3: np.ndarray
    acumulacion_maxima_m3: float
    celdas_aportantes_max: int
    area_aportacion_m2: float
    area_total_m2: float
    longitud_flujo_m: float
    pendiente_flujo_m_m: float
    tiempo_concentracion_min: float
    coeficiente_escurrimiento: float
    caudal_pico_m3_s: float


@dataclass(frozen=True)
class ResultadoEscenario:
    """Resumen de una simulación de escenario para comparar resultados."""

    nombre: str
    factor: float
    lluvia_mm: float
    volumen_m3: float
    acumulacion_maxima_m3: float
    caudal_pico_m3_s: float
    tiempo_concentracion_min: float


@dataclass(frozen=True)
class FilaComparacion:
    """Una fila de la comparación de escenarios contra el escenario base."""

    nombre: str
    factor: float
    lluvia_mm: float
    volumen_m3: float
    delta_volumen_m3: float
    delta_volumen_pct: float | None
    caudal_pico_m3_s: float
    delta_caudal_pico_m3_s: float
    delta_caudal_pico_pct: float | None
    acumulacion_maxima_m3: float
    delta_acumulacion_m3: float
    tiempo_concentracion_min: float


@dataclass(frozen=True)
class ComparacionEscenarios:
    """Comparación de varios escenarios contra uno tomado como base."""

    base: str
    filas: list[FilaComparacion]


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


# --- Ruteo, caudal pico y escenarios (RF-06.1, 06.8 y 06.10) ---


def _relleno_y_direcciones(grid: Grid):
    """DEM rellenado y dirección D8, calculados una sola vez por simulación."""
    relleno = flujo.rellenar_depresiones(grid)
    return relleno, flujo.direccion_d8(relleno)


def _escurrimiento_en_rejilla(grid: Grid, escurrimiento_mm) -> np.ndarray:
    """Lleva un campo de escurrimiento escalar o matricial a la rejilla."""
    campo = np.asarray(escurrimiento_mm, dtype=float)
    try:
        campo = np.broadcast_to(campo, grid.shape).astype(float)
    except ValueError as error:
        raise ValueError(
            "el escurrimiento debe ser un número o una matriz del tamaño de la rejilla"
        ) from error
    with np.errstate(invalid="ignore"):
        negativo = np.isfinite(campo) & (campo < 0)
    if np.any(negativo):
        raise ValueError("el escurrimiento no puede ser negativo")
    return np.where(grid.validos, campo, np.nan)


def _acumulacion_volumen(relleno, direcciones, grid, campo):
    """Volumen de lluvia escurrida que pasa por cada celda, en m³."""
    dx, dy = grid.paso_en_metros()
    pesos = np.where(np.isfinite(campo), campo, 0.0) / 1000.0 * dx * dy
    return flujo.acumulacion(relleno, direcciones, pesos=pesos)


def acumulacion_de_escurrimiento(grid: Grid, escurrimiento_mm) -> np.ndarray:
    """Volumen acumulado que drena por cada celda (RF-06.8), en m³.

    Rellena las depresiones, calcula D8 y suma el volumen de todas las celdas
    aguas arriba con `flujo.acumulacion`. Las celdas sin dato quedan en NaN.
    """
    relleno, direcciones = _relleno_y_direcciones(grid)
    campo = _escurrimiento_en_rejilla(grid, escurrimiento_mm)
    return _acumulacion_volumen(relleno, direcciones, grid, campo)


def _camino_mas_largo(grid: Grid, relleno: Grid, direcciones):
    """Longitud y pendiente del camino D8 más largo, en metros y m/m.

    Para cada celda se guarda el camino más largo que la alcanza; al pasar a su
    receptora se suma la distancia al siguiente tramo. La pendiente usa el
    desnivel entre el nacimiento y el final; en terreno plano se aplica un piso
    para que Kirpich tenga una pendiente válida.
    """
    dx, dy = grid.paso_en_metros()
    _, columnas = grid.shape
    receptor = flujo.receptores(direcciones)
    z_relleno = np.where(relleno.validos, relleno.z, -np.inf).ravel()
    z_original = grid.z_con_nan().ravel()
    z_relleno_con_nan = relleno.z_con_nan().ravel()
    longitud = np.zeros(z_relleno.size, dtype=float)
    origen = np.arange(z_relleno.size)

    for celda in np.argsort(-z_relleno, kind="stable").tolist():
        destino = int(receptor[celda])
        if destino < 0:
            continue
        i, j = divmod(celda, columnas)
        ni, nj = divmod(destino, columnas)
        distancia = float(np.hypot((ni - i) * dy, (nj - j) * dx))
        candidata = longitud[celda] + distancia
        if candidata > longitud[destino]:
            longitud[destino] = candidata
            origen[destino] = origen[celda]

    fin = int(np.argmax(longitud))
    largo = float(longitud[fin])
    if largo <= 0:
        return max(dx, dy), PENDIENTE_MINIMA

    inicio = int(origen[fin])
    z_inicio = float(z_original[inicio])
    z_fin = float(z_original[fin])
    if not (np.isfinite(z_inicio) and np.isfinite(z_fin)):
        z_inicio = float(z_relleno_con_nan[inicio])
        z_fin = float(z_relleno_con_nan[fin])
    pendiente = (z_inicio - z_fin) / largo
    return largo, max(pendiente, PENDIENTE_MINIMA)


def ruteo_distribuido(
    grid: Grid,
    escurrimiento_mm,
    *,
    lluvia_mm,
    intensidad_mm_h,
) -> ResultadoRuteo:
    """Acumula el escurrimiento y estima el caudal pico de la rejilla.

    El coeficiente del método racional se estima como C = Q_medio / P. La
    intensidad es la del evento y el área es la máxima área aportante, de modo
    que el caudal pico es una estimación coherente con el balance SCS-CN.
    """
    lluvia = _validar_lluvia(lluvia_mm)
    intensidad = _validar_no_negativo(intensidad_mm_h, "intensidad")
    if not grid.validos.any():
        raise ValueError("la rejilla no tiene celdas con dato")

    relleno, direcciones = _relleno_y_direcciones(grid)
    campo = _escurrimiento_en_rejilla(grid, escurrimiento_mm)
    acumulado = _acumulacion_volumen(relleno, direcciones, grid, campo)
    acumulado_celdas = flujo.acumulacion(relleno, direcciones)

    dx, dy = grid.paso_en_metros()
    area_celda = abs(dx * dy)
    celdas_max = int(np.nanmax(acumulado_celdas))
    area_aportacion = celdas_max * area_celda
    area_total = float(grid.validos.sum()) * area_celda

    escurrimiento_medio = float(np.nanmean(campo))
    if not np.isfinite(escurrimiento_medio):
        raise ValueError("el escurrimiento no tiene valores válidos")
    if lluvia > 0:
        coeficiente = float(np.clip(escurrimiento_medio / lluvia, 0.0, 1.0))
    else:
        coeficiente = 0.0

    largo, pendiente = _camino_mas_largo(grid, relleno, direcciones)
    tc = hidrologia.kirpich(largo, pendiente)
    caudal = hidrologia.metodo_racional(coeficiente, intensidad, area_aportacion / 1e6)

    return ResultadoRuteo(
        acumulacion_m3=acumulado,
        acumulacion_maxima_m3=float(np.nanmax(acumulado)),
        celdas_aportantes_max=celdas_max,
        area_aportacion_m2=float(area_aportacion),
        area_total_m2=area_total,
        longitud_flujo_m=float(largo),
        pendiente_flujo_m_m=float(pendiente),
        tiempo_concentracion_min=float(tc),
        coeficiente_escurrimiento=coeficiente,
        caudal_pico_m3_s=float(caudal),
    )


def _delta_porcentual(valor, base):
    if base == 0:
        return None
    return (valor - base) / base * 100.0


def comparar_escenarios(escenarios, base=None) -> ComparacionEscenarios:
    """Compara escenarios contra uno base (por defecto, el medio)."""
    lista = list(escenarios)
    if not lista:
        raise ValueError("se necesita al menos un escenario")

    nombres = [escenario.nombre for escenario in lista]
    if base is None:
        base = "medio" if "medio" in nombres else nombres[0]
    referencia = next((escenario for escenario in lista if escenario.nombre == base), None)
    if referencia is None:
        raise ValueError(f"no existe el escenario base {base!r}")

    filas = []
    for escenario in lista:
        delta_volumen = escenario.volumen_m3 - referencia.volumen_m3
        delta_caudal = escenario.caudal_pico_m3_s - referencia.caudal_pico_m3_s
        delta_acumulacion = (
            escenario.acumulacion_maxima_m3 - referencia.acumulacion_maxima_m3
        )
        filas.append(
            FilaComparacion(
                nombre=escenario.nombre,
                factor=escenario.factor,
                lluvia_mm=escenario.lluvia_mm,
                volumen_m3=escenario.volumen_m3,
                delta_volumen_m3=delta_volumen,
                delta_volumen_pct=_delta_porcentual(
                    escenario.volumen_m3, referencia.volumen_m3
                ),
                caudal_pico_m3_s=escenario.caudal_pico_m3_s,
                delta_caudal_pico_m3_s=delta_caudal,
                delta_caudal_pico_pct=_delta_porcentual(
                    escenario.caudal_pico_m3_s, referencia.caudal_pico_m3_s
                ),
                acumulacion_maxima_m3=escenario.acumulacion_maxima_m3,
                delta_acumulacion_m3=delta_acumulacion,
                tiempo_concentracion_min=escenario.tiempo_concentracion_min,
            )
        )
    return ComparacionEscenarios(base=base, filas=filas)


def _validar_no_negativo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número")
    if not np.isfinite(valor) or valor < 0:
        raise ValueError(f"{nombre} no puede ser negativo ni infinito")
    return float(valor)


def _validar_positivo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número")
    if not np.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nombre} debe ser mayor que cero")
    return float(valor)
