"""Exportar los mapas del terreno como imagen PNG o documento PDF (RF-07.10).

Arma una lámina completa, sin depender de internet: la variable con su escala de
colores, el contorno de la parcela, las rutas y los puntos de concentración, la
leyenda, una barra de escala, el norte y los datos de procedencia. Los reportes la
reutilizan para incluir mapas (RF-10.7).
"""

import math
import os
from io import BytesIO

import reportlab
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from . import mapas

# Bitstream Vera viene con ReportLab y tiene acentos y ñ (la fuente por omisión de
# Pillow no), así la lámina se ve igual en Windows y en el servidor del CI.
_FUENTES = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
ANCHO_MAPA = 820
ANCHO_PANEL = 300
MARGEN = 24
AZUL_RUTA = (13, 110, 253)
ROJO_PUNTO = (220, 53, 69)
VERDE_PARCELA = (25, 135, 84)


def _fuente(tamano, negrita=False):
    return ImageFont.truetype(os.path.join(_FUENTES, "VeraBd.ttf" if negrita else "Vera.ttf"),
                              tamano)


def _a_pixeles(limites, ancho, alto):
    (sur, oeste), (norte, este) = limites

    def convertir(longitud, latitud):
        return (
            (longitud - oeste) / (este - oeste) * ancho,
            (norte - latitud) / (norte - sur) * alto,
        )

    return convertir


def _anillos(geometria):
    if not geometria:
        return []
    if geometria["type"] == "Polygon":
        return geometria["coordinates"]
    if geometria["type"] == "MultiPolygon":
        return [anillo for poligono in geometria["coordinates"] for anillo in poligono]
    return []


def _metros_por_pixel(limites, ancho):
    (sur, oeste), (norte, este) = limites
    latitud = math.radians((sur + norte) / 2)
    return (este - oeste) * 111_320 * math.cos(latitud) / ancho


def _barra_de_escala(metros_por_pixel, ancho_maximo_px=180):
    """Longitud redonda (1, 2 o 5 × 10ⁿ m) que cabe en el ancho dado."""
    objetivo = metros_por_pixel * ancho_maximo_px
    potencia = 10 ** math.floor(math.log10(objetivo))
    for factor in (5, 2, 1):
        if factor * potencia <= objetivo:
            metros = factor * potencia
            return metros, metros / metros_por_pixel
    return potencia, potencia / metros_por_pixel


def lamina(modelo, analisis=None, variable="elevacion", *, rutas=True):
    """Imagen RGB de la lámina del mapa (PIL.Image)."""
    colores, limites, leyenda = mapas.rgba(variable, modelo, analisis, lado_maximo_px=ANCHO_MAPA)
    geojson = analisis.rutas if rutas and analisis is not None else None
    return componer(modelo, colores, limites, leyenda, geojson=geojson, analisis=analisis)


def componer(modelo, colores, limites, leyenda, *, geojson=None, analisis=None,
             etiqueta_puntos="Puntos de concentración"):
    """Lámina con cualquier capa ya coloreada (RGBA en longitud y latitud).

    `geojson` puede traer líneas (rutas) y puntos; la leyenda solo muestra lo que hay.
    """
    capa = Image.fromarray(colores)
    alto_mapa = max(int(round(ANCHO_MAPA * capa.height / capa.width)), 200)
    capa = capa.resize((ANCHO_MAPA, alto_mapa), Image.Resampling.NEAREST)

    mapa = Image.new("RGBA", capa.size, (238, 238, 238, 255))
    mapa.alpha_composite(capa)
    dibujo = ImageDraw.Draw(mapa)
    a_px = _a_pixeles(limites, ANCHO_MAPA, alto_mapa)
    for anillo in _anillos(modelo.parcela.geometria):
        dibujo.line([a_px(*p) for p in anillo], fill=VERDE_PARCELA, width=3)
    if geojson:
        _dibujar_rutas(dibujo, geojson, a_px)

    ancho_total = MARGEN * 3 + ANCHO_MAPA + ANCHO_PANEL
    alto_total = MARGEN * 2 + max(alto_mapa, 520) + 60
    hoja = Image.new("RGB", (ancho_total, alto_total), "white")
    hoja.paste(mapa.convert("RGB"), (MARGEN, MARGEN + 50))
    texto = ImageDraw.Draw(hoja)
    texto.text((MARGEN, MARGEN), f"{leyenda.titulo} · {modelo.parcela.nombre}",
               font=_fuente(24, True), fill="black")
    texto.rectangle(
        [MARGEN - 1, MARGEN + 49, MARGEN + ANCHO_MAPA, MARGEN + 50 + alto_mapa], outline="#888"
    )
    tipos = {f["geometry"]["type"] for f in (geojson or {}).get("features", [])}
    _panel(texto, modelo, analisis, leyenda, limites, tipos, etiqueta_puntos)
    return hoja


def _dibujar_rutas(dibujo, geojson, a_px):
    caracteristicas = geojson.get("features", [])
    maxima = max([f["properties"].get("acumulacion", 1) for f in caracteristicas] + [1])
    for f in caracteristicas:
        geometria = f["geometry"]
        if geometria["type"] == "LineString":
            grosor = 2 + 5 * math.sqrt(f["properties"].get("acumulacion", 1) / maxima)
            dibujo.line([a_px(*p) for p in geometria["coordinates"]], fill=AZUL_RUTA,
                        width=int(round(grosor)), joint="curve")
    for f in caracteristicas:
        if f["geometry"]["type"] == "Point":
            x, y = a_px(*f["geometry"]["coordinates"])
            dibujo.ellipse([x - 7, y - 7, x + 7, y + 7], fill=ROJO_PUNTO, outline="white", width=2)


def _panel(texto, modelo, analisis, leyenda, limites, tipos, etiqueta_puntos):
    x = MARGEN * 2 + ANCHO_MAPA
    y = MARGEN + 50
    unidad = f" ({leyenda.unidad})" if leyenda.unidad else ""
    texto.text((x, y), f"{leyenda.titulo}{unidad}", font=_fuente(15, True), fill="black")
    y += 24
    if leyenda.logaritmica:
        texto.text((x, y), "escala logarítmica", font=_fuente(12), fill="#555")
        y += 18
    for color, etiqueta in leyenda.colores:
        texto.rectangle([x, y, x + 22, y + 18], fill=color, outline="#777")
        texto.text((x + 30, y + 1), str(etiqueta), font=_fuente(13), fill="black")
        y += 24

    y += 10
    texto.line([x, y + 8, x + 26, y + 8], fill=VERDE_PARCELA, width=3)
    texto.text((x + 32, y), "Contorno de la parcela", font=_fuente(12), fill="black")
    if "LineString" in tipos:
        y += 22
        texto.line([x, y + 8, x + 26, y + 8], fill=AZUL_RUTA, width=4)
        texto.text((x + 32, y), "Rutas de escurrimiento", font=_fuente(12), fill="black")
    if "Point" in tipos:
        y += 22
        texto.ellipse([x + 7, y + 2, x + 19, y + 14], fill=ROJO_PUNTO)
        texto.text((x + 32, y), etiqueta_puntos, font=_fuente(12), fill="black")

    # Norte y barra de escala
    y += 44
    texto.polygon([(x + 14, y), (x + 4, y + 30), (x + 24, y + 30)], fill="black")
    texto.text((x + 9, y + 32), "N", font=_fuente(14, True), fill="black")
    metros, pixeles = _barra_de_escala(_metros_por_pixel(limites, ANCHO_MAPA))
    texto.rectangle([x + 50, y + 18, x + 50 + pixeles, y + 26], fill="black")
    texto.text((x + 50, y + 30), f"{metros:g} m", font=_fuente(12), fill="black")

    y += 70
    lineas = [
        f"Modelo: {modelo.nombre}",
        f"Fuente: {modelo.fuente or modelo.get_origen_display()}",
        "Dato estimado" if modelo.es_estimado else "Dato medido",
    ]
    if analisis is not None:
        lineas.append(f"Análisis: {timezone.localtime(analisis.creado):%Y-%m-%d %H:%M}")
    lineas.append(f"Generado: {timezone.localtime(timezone.now()):%Y-%m-%d %H:%M}")
    lineas.append("Coordenadas: WGS84 (longitud, latitud)")
    for linea in lineas:
        for parte in _partir(linea, 34):
            texto.text((x, y), parte, font=_fuente(12), fill="#333")
            y += 17


def _partir(texto, largo):
    palabras, lineas, actual = texto.split(), [], ""
    for palabra in palabras:
        if len(actual) + len(palabra) + 1 > largo and actual:
            lineas.append(actual)
            actual = palabra
        else:
            actual = f"{actual} {palabra}".strip()
    return lineas + ([actual] if actual else [])


def png_bytes(imagen):
    salida = BytesIO()
    imagen.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


def pdf_bytes(imagen, titulo):
    """La lámina en una hoja carta horizontal."""
    salida = BytesIO()
    ancho_hoja, alto_hoja = landscape(letter)
    hoja = canvas.Canvas(salida, pagesize=(ancho_hoja, alto_hoja))
    hoja.setTitle(titulo)
    margen = 1.2 * cm
    escala = min((ancho_hoja - 2 * margen) / imagen.width, (alto_hoja - 2 * margen) / imagen.height)
    ancho, alto = imagen.width * escala, imagen.height * escala
    hoja.drawImage(
        ImageReader(imagen), (ancho_hoja - ancho) / 2, (alto_hoja - alto) / 2, ancho, alto
    )
    hoja.showPage()
    hoja.save()
    return salida.getvalue()


def imagen_para_reporte(modelo, analisis, variable, ancho_px=900):
    """PNG más pequeño de la lámina, para meterlo en un reporte (RF-10.7)."""
    imagen = lamina(modelo, analisis, variable)
    alto = int(imagen.height * ancho_px / imagen.width)
    return png_bytes(imagen.resize((ancho_px, alto), Image.Resampling.LANCZOS))


