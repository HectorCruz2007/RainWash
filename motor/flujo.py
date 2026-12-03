"""Dirección del flujo superficial: relleno de depresiones y D8.

Convenciones (las de motor.grid): x crece con la columna (este) y
y crece con la fila (norte). Las celdas sin dato (NaN o nodata) se tratan
como salidas: el agua que llega a ellas sale de la rejilla.
"""

import heapq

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
