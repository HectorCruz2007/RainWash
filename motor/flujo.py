"""Dirección del flujo superficial: relleno de depresiones y D8.

Convenciones (las de motor.grid): x crece con la columna (este) y
y crece con la fila (norte). Las celdas sin dato (NaN o nodata) se tratan
como salidas: el agua que llega a ellas sale de la rejilla.
"""

import heapq
from dataclasses import dataclass

import numpy as np

from motor.grid import Grid

# Vecinos en orden circular desde el este: (di, dj). i sube hacia el norte.
DESPLAZAMIENTOS = [
    (0, 1),  # 0 este
    (1, 1),  # 1 noreste
    (1, 0),  # 2 norte
    (1, -1),  # 3 noroeste
    (0, -1),  # 4 oeste
    (-1, -1),  # 5 suroeste
    (-1, 0),  # 6 sur
    (-1, 1),  # 7 sureste
]
SIN_DIRECCION = -1


def rellenar_depresiones(grid: Grid, epsilon: float = 1e-5) -> Grid:
    """Rellena las depresiones con el algoritmo priority-flood (Barnes, 2014).

    Parte de las celdas del borde (y las que tocan una celda sin dato), que
    son salidas, y avanza siempre desde la celda más baja de la frontera: cada
    celda vecina sube, si hace falta, hasta el nivel por el que el agua
    escaparía.

    Con epsilon > 0, el terreno plano que resulta de rellenar conserva una
    pendiente mínima hacia la salida (epsilon en unidades de z por celda),
    así D8 siempre encuentra una dirección. Con epsilon = 0 quedan planicies.
    Devuelve una Grid nueva; la original no se modifica.
    """
    if epsilon < 0:
        raise ValueError("epsilon no puede ser negativo")

    filas, columnas = grid.shape
    ancho = columnas + 2
    relleno = np.full((filas + 2, ancho), np.nan)
    relleno[1:-1, 1:-1] = grid.z_con_nan()
    sin_dato = np.isnan(relleno)

    # Salidas: celdas con dato que tocan el borde o una celda sin dato
    toca_vacio = np.zeros_like(sin_dato)
    for di, dj in DESPLAZAMIENTOS:
        toca_vacio |= np.roll(sin_dato, (-di, -dj), axis=(0, 1))
    salidas = ~sin_dato & toca_vacio

    z = relleno.ravel().tolist()
    cerrada = bytearray((sin_dato | salidas).ravel().tolist())
    monton = [
        (z[k], k) for k in np.flatnonzero(salidas.ravel()).tolist()
    ]  # (nivel, celda)
    heapq.heapify(monton)
    desplazamientos = [di * ancho + dj for di, dj in DESPLAZAMIENTOS]

    while monton:
        nivel, k = heapq.heappop(monton)
        for d in desplazamientos:
            n = k + d
            if cerrada[n]:
                continue
            cerrada[n] = 1
            minimo = nivel + epsilon
            z[n] = max(z[n], minimo)
            heapq.heappush(monton, (z[n], n))

    resultado = np.array(z).reshape(relleno.shape)[1:-1, 1:-1]
    z_final = np.where(np.isfinite(resultado), resultado, grid.z)
    return Grid(z_final, grid.dx, grid.dy, grid.origen, grid.crs, grid.nodata)


def direccion_d8(grid: Grid) -> np.ndarray:
    """Dirección D8: el vecino de máxima pendiente descendente.

    Devuelve un arreglo int8 con el índice del vecino en DESPLAZAMIENTOS
    (0 = este, 1 = noreste, ... en sentido antihorario), o -1 si la celda
    no tiene un vecino más bajo (salida o pozo) o no tiene dato.
    La pendiente usa distancias en metros, con diagonal = hipotenusa.
    Si hay empate gana el primer vecino de la lista.
    """
    dx, dy = grid.paso_en_metros()
    filas, columnas = grid.shape
    z = np.full((filas + 2, columnas + 2), np.nan)
    z[1:-1, 1:-1] = grid.z_con_nan()
    centro = z[1:-1, 1:-1]

    pendientes = np.full((8, filas, columnas), -np.inf)
    for k, (di, dj) in enumerate(DESPLAZAMIENTOS):
        vecino = z[1 + di : 1 + di + filas, 1 + dj : 1 + dj + columnas]
        distancia = np.hypot(dj * dx, di * dy)
        with np.errstate(invalid="ignore"):
            caida = (centro - vecino) / distancia
        pendientes[k] = np.where(np.isfinite(caida), caida, -np.inf)

    mejor = np.argmax(pendientes, axis=0)
    maxima = np.take_along_axis(pendientes, mejor[None], axis=0)[0]
    return np.where(maxima > 0, mejor, SIN_DIRECCION).astype(np.int8)


# --- Acumulación, cauces y rutas (RF-05.4 a 05.8) y depresiones (RF-02.9) ---


def receptores(direcciones: np.ndarray) -> np.ndarray:
    """Índice plano (fila * columnas + columna) de la celda a la que drena cada una.

    -1 donde no hay dirección (salida de la rejilla, pozo o celda sin dato), o donde
    la dirección apunta fuera de la rejilla.
    """
    filas, columnas = direcciones.shape
    i, j = np.indices(direcciones.shape)
    di = np.zeros(direcciones.shape, dtype=int)
    dj = np.zeros(direcciones.shape, dtype=int)
    con_direccion = direcciones != SIN_DIRECCION
    for k, (ddi, ddj) in enumerate(DESPLAZAMIENTOS):
        es_k = direcciones == k
        di[es_k], dj[es_k] = ddi, ddj
    ni, nj = i + di, j + dj
    dentro = con_direccion & (ni >= 0) & (ni < filas) & (nj >= 0) & (nj < columnas)
    return np.where(dentro, ni * columnas + nj, -1).ravel()


def acumulacion(grid: Grid, direcciones: np.ndarray, pesos=None) -> np.ndarray:
    """Acumulación de flujo: celdas (o suma de `pesos`) que drenan a cada celda (RF-05.5).

    Cada celda se cuenta a sí misma. `grid` debe ser el DEM con el que se calcularon
    las direcciones (normalmente el rellenado): como D8 siempre baja, recorrer las
    celdas de la más alta a la más baja garantiza que cada una ya recibió todo lo de
    arriba antes de pasarlo a su receptora. Las celdas sin dato valen NaN.
    """
    validos = grid.validos
    if pesos is None:
        valores = validos.astype(float)
    else:
        valores = np.where(validos, np.asarray(pesos, dtype=float), 0.0)
        if valores.shape != grid.shape:
            raise ValueError("los pesos deben tener la forma de la rejilla")
    acumulado = np.nan_to_num(valores).ravel().copy()
    receptor = receptores(direcciones)
    z = np.where(validos, grid.z, -np.inf).ravel()
    for celda in np.argsort(-z, kind="stable").tolist():
        destino = receptor[celda]
        if destino >= 0:
            acumulado[destino] += acumulado[celda]
    acumulado = acumulado.reshape(grid.shape)
    return np.where(validos, acumulado, np.nan)


def donantes(direcciones: np.ndarray, mascara=None) -> np.ndarray:
    """Cuántas celdas vecinas drenan a cada celda (solo las de `mascara`, si se da)."""
    receptor = receptores(direcciones)
    origen = receptor >= 0
    if mascara is not None:
        origen &= np.asarray(mascara, dtype=bool).ravel()
    cuenta = np.bincount(receptor[origen], minlength=receptor.size)
    return cuenta.reshape(direcciones.shape)


def cauces(acumulado: np.ndarray, umbral_celdas: float) -> np.ndarray:
    """Celdas por las que pasa el agua de al menos `umbral_celdas` celdas (RF-05.6)."""
    if umbral_celdas < 1:
        raise ValueError("el umbral debe ser de al menos 1 celda")
    with np.errstate(invalid="ignore"):
        return np.nan_to_num(acumulado) >= umbral_celdas


def convergencias(direcciones: np.ndarray, red: np.ndarray) -> np.ndarray:
    """Celdas de la red de cauces donde se juntan dos o más cauces (RF-05.7)."""
    return red & (donantes(direcciones, red) >= 2)


@dataclass(frozen=True)
class PuntoDeConcentracion:
    i: int
    j: int
    x: float
    y: float
    acumulacion: float
    tipo: str  # "salida" (el agua sale de la rejilla) o "pozo" (se estanca)


def puntos_de_concentracion(grid: Grid, direcciones, acumulado, n=5):
    """Las n celdas donde termina más agua (RF-05.8).

    Son las celdas sin receptora: salidas al borde (o a una celda sin dato) y pozos
    que no tienen ningún vecino más bajo.
    """
    receptor = receptores(direcciones).reshape(grid.shape)
    terminales = (receptor < 0) & grid.validos
    indices = np.argwhere(terminales)
    if len(indices) == 0:
        return []
    valores = acumulado[terminales]
    orden = np.argsort(-valores, kind="stable")[:n]
    x, y = grid.coordenadas()
    filas, columnas = grid.shape
    puntos = []
    for k in orden:
        i, j = (int(v) for v in indices[k])
        borde = i in (0, filas - 1) or j in (0, columnas - 1) or _toca_sin_dato(grid, i, j)
        puntos.append(
            PuntoDeConcentracion(
                i, j, float(x[i, j]), float(y[i, j]), float(valores[k]),
                "salida" if borde else "pozo",
            )
        )
    return puntos


def _toca_sin_dato(grid, i, j):
    filas, columnas = grid.shape
    for di, dj in DESPLAZAMIENTOS:
        ni, nj = i + di, j + dj
        if 0 <= ni < filas and 0 <= nj < columnas and not grid.validos[ni, nj]:
            return True
    return False


@dataclass(frozen=True)
class Tramo:
    """Un tramo de cauce: de su nacimiento o de una confluencia a la siguiente."""

    coordenadas: list  # [(x, y), ...] en el sistema de la rejilla
    acumulacion_maxima: float


def rutas(grid: Grid, direcciones, acumulado, red) -> list[Tramo]:
    """Rutas de escurrimiento de la red de cauces como polilíneas (RF-05.4, 05.9).

    Cada tramo empieza en el nacimiento de un cauce o en una confluencia y sigue la
    dirección D8 hasta la siguiente confluencia o hasta que el agua sale de la red.
    """
    receptor = receptores(direcciones)
    en_red = np.asarray(red, dtype=bool).ravel()
    llegan = donantes(direcciones, red).ravel()
    x, y = (c.ravel() for c in grid.coordenadas())
    acumulado_plano = np.nan_to_num(acumulado).ravel()

    tramos = []
    for inicio in np.flatnonzero(en_red & (llegan != 1)).tolist():
        celdas = [inicio]
        actual = inicio
        while True:
            siguiente = receptor[actual]
            if siguiente < 0:
                break
            celdas.append(siguiente)  # se incluye para que el tramo toque al siguiente
            if not en_red[siguiente] or llegan[siguiente] != 1:
                break
            actual = siguiente
        if len(celdas) >= 2:
            tramos.append(
                Tramo(
                    [(float(x[c]), float(y[c])) for c in celdas],
                    float(acumulado_plano[celdas].max()),
                )
            )
    return tramos


def profundidad_de_depresiones(grid: Grid) -> np.ndarray:
    """Cuánto hay que subir cada celda para que el agua salga (RF-02.9), en m.

    Es la diferencia entre el DEM rellenado sin pendiente mínima y el original; vale
    0 fuera de las depresiones y NaN donde no hay dato.
    """
    relleno = rellenar_depresiones(grid, epsilon=0.0)
    profundidad = np.clip(relleno.z_con_nan() - grid.z_con_nan(), 0.0, None)
    return np.where(grid.validos, profundidad, np.nan)


def _a_longitud_latitud(grid: Grid):
    """Función (xs, ys) -> (longitudes, latitudes) para el sistema de la rejilla."""
    from pyproj import Transformer

    if not grid.crs:
        raise ValueError("la rejilla no tiene sistema de coordenadas")
    if grid.crs.upper() == "EPSG:4326":
        return lambda xs, ys: (list(xs), list(ys))
    transformador = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    return lambda xs, ys: transformador.transform(xs, ys)


def a_geojson(grid: Grid, tramos, puntos=()) -> dict:
    """FeatureCollection en longitud y latitud con los tramos y los puntos (RF-05.9).

    Cada tramo lleva su acumulación máxima, para dibujar más grueso el cauce principal.
    """
    convertir = _a_longitud_latitud(grid)
    caracteristicas = []
    for tramo in tramos:
        xs, ys = zip(*tramo.coordenadas, strict=True)
        lon, lat = convertir(xs, ys)
        caracteristicas.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [round(a, 7), round(b, 7)] for a, b in zip(lon, lat, strict=True)
                    ],
                },
                "properties": {"tipo": "ruta", "acumulacion": tramo.acumulacion_maxima},
            }
        )
    for punto in puntos:
        lon, lat = convertir([punto.x], [punto.y])
        caracteristicas.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [round(lon[0], 7), round(lat[0], 7)]},
                "properties": {"tipo": punto.tipo, "acumulacion": punto.acumulacion},
            }
        )
    return {"type": "FeatureCollection", "features": caracteristicas}
