"""Prellenado del formulario de suelos con SoilGrids (textura) y WorldCover (cobertura).

Cada fuente se consulta por separado: si una falla, se usa lo que dio la otra y se
avisa al usuario. Todo lo que se prellena queda marcado como dato externo y estimado,
y el usuario lo revisa antes de guardar (RF-03, RF-09).
"""

from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.utils import timezone
from shapely import Polygon

from apps.comun.models import Origen
from motor.fuentes import soilgrids, worldcover
from motor.fuentes.base import FuenteNoDisponible
from motor.textura import propiedades_hidrologicas

from .models import Cobertura, SuperficiePredominante


def _motivo(error):
    """El mensaje del error sin la URL consultada, que no le sirve al usuario."""
    return str(error).split(": http")[0]

# Clase WorldCover -> (cobertura del formulario, superficie predominante).
# El agua permanente no tiene equivalente: el usuario elige.
COBERTURA_POR_CLASE = {
    10: (Cobertura.BOSQUE, SuperficiePredominante.VEGETACION),
    95: (Cobertura.BOSQUE, SuperficiePredominante.VEGETACION),
    20: (Cobertura.PASTIZAL, SuperficiePredominante.VEGETACION),
    30: (Cobertura.PASTIZAL, SuperficiePredominante.VEGETACION),
    90: (Cobertura.PASTIZAL, SuperficiePredominante.VEGETACION),
    100: (Cobertura.PASTIZAL, SuperficiePredominante.VEGETACION),
    40: (Cobertura.CULTIVO, SuperficiePredominante.VEGETACION),
    50: (Cobertura.URBANO, SuperficiePredominante.OTRA),
    60: (Cobertura.DESNUDO, SuperficiePredominante.DESNUDO),
    70: (Cobertura.DESNUDO, SuperficiePredominante.OTRA),
}


def consultar_soilgrids(longitud, latitud):
    """Primero los mapas de SoilGrids; si no responden, la API REST (pausada en 2026)."""
    carpeta = settings.DATOS_CACHE_DIR / "soilgrids"
    try:
        return soilgrids.consultar_archivos(longitud, latitud, carpeta)
    except FuenteNoDisponible:
        cliente = soilgrids.cliente(carpeta, reintentos=0)
        return soilgrids.consultar(longitud, latitud, cliente)


def consultar_worldcover(anillos):
    return worldcover.consultar(anillos, settings.DATOS_CACHE_DIR / "worldcover")


def prellenar(parcela, *, textura=consultar_soilgrids, cobertura=consultar_worldcover):
    """Valores iniciales para el formulario y la lista de avisos para el usuario."""
    if not parcela.geometria:
        return {}, ["La parcela no tiene polígono: dibújalo para consultar las fuentes."]

    anillos = parcela.geometria["coordinates"]
    centro = Polygon(anillos[0], anillos[1:]).representative_point()
    inicial, fuentes, notas, avisos, fechas = {}, [], [], [], []

    # Las dos fuentes se consultan al mismo tiempo: la espera es la de la más lenta.
    with ThreadPoolExecutor(max_workers=2) as hilos:
        pedido_textura = hilos.submit(textura, centro.x, centro.y)
        pedido_cobertura = hilos.submit(cobertura, anillos)

    try:
        suelo = pedido_textura.result()
    except (FuenteNoDisponible, soilgrids.SinDatosDeSuelo) as error:
        avisos.append(f"No se obtuvo la textura: {_motivo(error)}.")
    else:
        g = suelo.granulometria
        propiedades = propiedades_hidrologicas(g)
        inicial.update(
            tipo="mineral",
            textura=propiedades.textura,
            grupo_hidrologico=propiedades.grupo_hidrologico,
            infiltracion_mm_h=propiedades.infiltracion_mm_h,
            permeabilidad=propiedades.permeabilidad,
        )
        fuentes.append(suelo.fuente)
        fechas.append(suelo.fecha_consulta)
        notas.append(
            f"{suelo.fuente} (0–30 cm, centro de la parcela): arena {g.arena:.0f} %, "
            f"limo {g.limo:.0f} %, arcilla {g.arcilla:.0f} %. Grupo, infiltración y "
            "permeabilidad estimados por textura (NRCS; Rawls et al., 1982)."
        )

    try:
        uso = pedido_cobertura.result()
    except (FuenteNoDisponible, worldcover.SinDatosDeCobertura) as error:
        avisos.append(f"No se obtuvo la cobertura: {_motivo(error)}.")
    else:
        dominante = uso.clase_dominante
        if dominante in COBERTURA_POR_CLASE:
            inicial["cobertura"], inicial["superficie_predominante"] = (
                COBERTURA_POR_CLASE[dominante]
            )
        else:
            avisos.append("La cobertura dominante es agua: elige la cobertura a mano.")
        fuentes.append(uso.fuente)
        fechas.append(uso.fecha_consulta)
        reparto = ", ".join(
            f"{worldcover.CLASES.get(clase, clase)} {100 * fraccion:.0f} %"
            for clase, fraccion in uso.fracciones.items()
            if fraccion >= 0.01
        )
        notas.append(f"{uso.fuente} dentro del polígono: {reparto}.")

    if fuentes:
        inicial.update(
            origen=Origen.EXTERNA,
            fuente="; ".join(fuentes),
            fecha_consulta=timezone.localtime(max(fechas)).replace(second=0, microsecond=0),
            es_estimado=True,
            observaciones="\n".join(notas),
        )
    return inicial, avisos
