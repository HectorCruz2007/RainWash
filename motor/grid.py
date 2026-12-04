"""Rejilla regular de elevaciones: la estructura base del motor de cálculo.

Convenciones:
- z[i, j]: la fila i recorre el eje y, la columna j recorre el eje x.
- x crece con j (hacia el este) y y crece con i (hacia el norte).
- origen = (x, y) del centro de la celda z[0, 0] (esquina suroeste).
- dx y dy están en las unidades del CRS (metros, o grados si es EPSG:4326).
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import numpy as np

CRS_GEOGRAFICO = "EPSG:4326"
METROS_POR_GRADO_LON = 111_320.0  # en el ecuador
METROS_POR_GRADO_LAT = 110_574.0


@dataclass(eq=False)
class Grid:
    z: np.ndarray
    dx: float
    dy: float
    origen: tuple[float, float] = (0.0, 0.0)
    crs: str = ""
    nodata: float = np.nan

    def __post_init__(self):
        self.z = np.array(self.z, dtype=float)  # copia propia
        if self.z.ndim != 2 or self.z.size == 0:
            raise ValueError("z debe ser una matriz 2D no vacía")

        self.dx = float(self.dx)
        self.dy = float(self.dy)
        if not (np.isfinite(self.dx) and np.isfinite(self.dy)):
            raise ValueError("dx y dy deben ser finitos")
        if self.dx <= 0 or self.dy <= 0:
            raise ValueError("dx y dy deben ser positivos")

        if len(self.origen) != 2 or not np.all(np.isfinite(self.origen)):
            raise ValueError("origen debe ser un par (x, y) de números finitos")
        self.origen = (float(self.origen[0]), float(self.origen[1]))

        self.crs = str(self.crs)
        self.nodata = float(self.nodata)

    @property
    def shape(self) -> tuple[int, int]:
        return self.z.shape

    @property
    def validos(self) -> np.ndarray:
        """Máscara booleana: True donde hay un dato real."""
        mascara = np.isfinite(self.z)
        if not np.isnan(self.nodata):
            mascara &= self.z != self.nodata
        return mascara

    def z_con_nan(self) -> np.ndarray:
        """Copia de z con las celdas sin dato convertidas en NaN."""
        return np.where(self.validos, self.z, np.nan)

    def coordenadas(self) -> tuple[np.ndarray, np.ndarray]:
        """Matrices X, Y con las coordenadas del centro de cada celda."""
        filas, columnas = self.shape
        x = self.origen[0] + np.arange(columnas) * self.dx
        y = self.origen[1] + np.arange(filas) * self.dy
        return np.meshgrid(x, y)

    def paso_en_metros(self) -> tuple[float, float]:
        """Tamaño de celda (dx, dy) en metros.

        Si el CRS es geográfico, convierte los grados usando la latitud
        central de la rejilla. En otro caso asume que ya son metros.
        """
        if self.crs.upper() != CRS_GEOGRAFICO:
            return self.dx, self.dy
        lat_central = self.origen[1] + (self.shape[0] - 1) * self.dy / 2
        dx_m = METROS_POR_GRADO_LON * np.cos(np.radians(lat_central)) * self.dx
        dy_m = METROS_POR_GRADO_LAT * self.dy
        return float(dx_m), float(dy_m)

    def _campos(self) -> dict:
        return {
            "z": self.z,
            "dx": self.dx,
            "dy": self.dy,
            "origen": np.array(self.origen),
            "crs": self.crs,
            "nodata": self.nodata,
        }

    def guardar(self, ruta: str | Path) -> Path:
        """Guarda la rejilla en un archivo .npz y devuelve su ruta."""
        ruta = Path(ruta)
        if ruta.suffix != ".npz":
            ruta = ruta.with_name(ruta.name + ".npz")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(ruta, **self._campos())
        return ruta

    def a_bytes(self) -> bytes:
        """El contenido de un .npz en memoria, para guardarlo en una base de datos."""
        buffer = BytesIO()
        np.savez_compressed(buffer, **self._campos())
        return buffer.getvalue()

    @classmethod
    def desde_bytes(cls, datos: bytes) -> "Grid":
        """Reconstruye una rejilla guardada con a_bytes()."""
        return cls.cargar(BytesIO(bytes(datos)))

    @classmethod
    def cargar(cls, ruta: "str | Path | BinaryIO") -> "Grid":
        """Reconstruye una rejilla guardada con guardar()."""
        with np.load(ruta, allow_pickle=False) as datos:
            return cls(
                z=datos["z"],
                dx=datos["dx"].item(),
                dy=datos["dy"].item(),
                origen=tuple(datos["origen"].tolist()),
                crs=datos["crs"].item(),
                nodata=datos["nodata"].item(),
            )
