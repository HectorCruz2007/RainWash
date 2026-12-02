"""Lectura de rasters publicados en internet (GeoTIFF/VRT) con rasterio.

GDAL descarga solo los bloques que se leen, con peticiones por rangos. Aquí se fijan
límites de tiempo para que una conexión trabada no deje esperando a la página.
Lo usan worldcover.py y soilgrids.py.
"""

from contextlib import contextmanager

OPCIONES_GDAL = {
    "GDAL_HTTP_TIMEOUT": 15,
    "GDAL_HTTP_CONNECTTIMEOUT": 10,
    "GDAL_HTTP_MAX_RETRY": 0,
    # No listar las carpetas del servidor ni buscar archivos auxiliares.
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.vrt",
}


@contextmanager
def abrir_remoto(url):
    """Abre el raster de la URL con los límites de OPCIONES_GDAL."""
    import rasterio

    with rasterio.Env(**OPCIONES_GDAL), rasterio.open(f"/vsicurl/{url}") as dataset:
        yield dataset
