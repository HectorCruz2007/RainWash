"""Casos de uso de escenarios: generarlos, compararlos y comparar periodos (RF-09)."""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Sum

from apps.lluvia.models import EventoLluvia
from apps.simulacion.servicios import ejecutar_simulacion
from motor import escenarios as motor_escenarios
from motor import flujo
from motor.lluvia import escenarios_lluvia

from .models import Escenario


def lluvias_por_nivel(precipitacion_base_mm):
    """Lluvias baja, media y alta (80, 100 y 120 %) de motor.lluvia (RF-09.3)."""
    return {
        nombre.capitalize(): lluvia
        for nombre, lluvia in escenarios_lluvia(precipitacion_base_mm).items()
    }


@transaction.atomic
def crear_con_simulaciones(
    *,
    parcela,
    nombre,
    modelo_elevacion,
    suelo,
    lluvias_mm,
    duracion_horas,
    periodo=None,
    descripcion="",
    evento=None,
):
    """Crea el escenario y una simulación por cada lluvia (RF-09.2).

    `lluvias_mm` es una lista de precipitaciones en mm. La intensidad de cada
    simulación es P / duración. Si una simulación falla, no se guarda nada.
    """
    escenario = Escenario.objects.create(
        parcela=parcela, nombre=nombre, descripcion=descripcion, periodo=periodo
    )
    for lluvia in lluvias_mm:
        simulacion = ejecutar_simulacion(
            parcela=parcela,
            modelo_elevacion=modelo_elevacion,
            suelo=suelo,
            intensidad_mm_h=float(lluvia) / float(duracion_horas),
            duracion_horas=float(duracion_horas),
            evento=evento,
        )
        escenario.simulaciones.add(simulacion)
    return escenario


@dataclass(frozen=True)
class FilaComparacion:
    simulacion: object
    precipitacion_mm: float
    escurrimiento_mm: float
    infiltracion_mm: float
    coeficiente: float
    volumen_m3: float
    area_m2: float
    area_inundada_m2: float
    volumen_retenido_m3: float
    volumen_que_sale_m3: float


@dataclass(frozen=True)
class Comparacion:
    filas: list
    area_depresiones_m2: float
    capacidad_depresiones_m3: float

    @property
    def diferencia_volumen_m3(self):
        """Volumen del escenario mayor menos el del menor (RF-09.4)."""
        volumenes = [f.volumen_m3 for f in self.filas]
        return max(volumenes) - min(volumenes) if volumenes else 0.0


def comparar(escenario):
    """Volúmenes y áreas de acumulación de cada simulación, de menor a mayor lluvia."""
    simulaciones = escenario.simulaciones.select_related("modelo_elevacion").order_by(
        "precipitacion_mm", "creado"
    )
    filas, depresiones_por_dem = [], {}
    for simulacion in simulaciones:
        dem = simulacion.modelo_elevacion
        if dem.pk not in depresiones_por_dem:
            depresiones_por_dem[dem.pk] = motor_escenarios.depresiones(dem.grid)
        depresiones = depresiones_por_dem[dem.pk]
        acumulado = motor_escenarios.acumulacion(depresiones, simulacion.volumen_m3)
        filas.append(
            FilaComparacion(
                simulacion=simulacion,
                precipitacion_mm=simulacion.precipitacion_mm,
                escurrimiento_mm=simulacion.escurrimiento_medio_mm,
                infiltracion_mm=simulacion.infiltracion_media_mm,
                coeficiente=motor_escenarios.coeficiente_de_escurrimiento(
                    simulacion.escurrimiento_medio_mm, simulacion.precipitacion_mm
                ),
                volumen_m3=simulacion.volumen_m3,
                area_m2=simulacion.area_m2,
                area_inundada_m2=acumulado.area_inundada_m2,
                volumen_retenido_m3=acumulado.volumen_retenido_m3,
                volumen_que_sale_m3=acumulado.volumen_que_sale_m3,
            )
        )
    # Con un solo DEM (lo normal) se informa su capacidad; con varios, la suma.
    return Comparacion(
        filas=filas,
        area_depresiones_m2=sum(d.area_m2 for d in depresiones_por_dem.values()),
        capacidad_depresiones_m3=sum(d.capacidad_m3 for d in depresiones_por_dem.values()),
    )


@dataclass(frozen=True)
class ResumenPeriodo:
    periodo: object
    eventos: int
    lluvia_registrada_mm: float
    simulaciones: int
    volumen_total_m3: float
    volumen_medio_m3: float
    coeficiente_medio: float


def comparar_periodos(periodos):
    """Lluvia registrada y resultados simulados de cada periodo agrícola (RF-09.9)."""
    resumenes = []
    for periodo in periodos:
        eventos = EventoLluvia.objects.filter(
            estacion__parcela=periodo.parcela,
            inicio__date__gte=periodo.inicio,
            inicio__date__lte=periodo.fin,
        )
        simulaciones = list(
            {s.pk: s for e in periodo.escenarios.all() for s in e.simulaciones.all()}.values()
        )
        volumenes = [s.volumen_m3 for s in simulaciones]
        coeficientes = [
            motor_escenarios.coeficiente_de_escurrimiento(
                s.escurrimiento_medio_mm, s.precipitacion_mm
            )
            for s in simulaciones
        ]
        resumenes.append(
            ResumenPeriodo(
                periodo=periodo,
                eventos=eventos.count(),
                lluvia_registrada_mm=eventos.aggregate(t=Sum("precipitacion_mm"))["t"] or 0.0,
                simulaciones=len(simulaciones),
                volumen_total_m3=sum(volumenes),
                volumen_medio_m3=sum(volumenes) / len(volumenes) if volumenes else 0.0,
                coeficiente_medio=(
                    sum(coeficientes) / len(coeficientes) if coeficientes else 0.0
                ),
            )
        )
    return resumenes


@dataclass(frozen=True)
class RutasDeSimulacion:
    simulacion: object
    cambio: object  # motor.escenarios.CambioDeRutas respecto a la menor lluvia
    geojson: object  # rutas activas en longitud y latitud, o None sin sistema de coordenadas


@dataclass(frozen=True)
class CambiosDeRutas:
    umbral_m3: float
    filas: list
    otro_dem: int  # simulaciones que no se comparan por usar otro DEM


def umbral_sugerido_m3(simulaciones):
    """2 % del mayor volumen escurrido: deja ver cómo crece la red con la lluvia."""
    mayor = max((s.volumen_m3 for s in simulaciones), default=0.0)
    return max(round(0.02 * mayor, 1), 0.1)


def cambios_de_rutas(escenario, umbral_m3=None):
    """Red de cauces activos de cada simulación y cómo cambia respecto a la menor (RF-09.6).

    Solo se comparan simulaciones sobre el mismo DEM (el de la primera).
    """
    simulaciones = list(
        escenario.simulaciones.select_related("modelo_elevacion").order_by(
            "precipitacion_mm", "creado"
        )
    )
    if not simulaciones:
        return CambiosDeRutas(0.0, [], 0)
    dem = simulaciones[0].modelo_elevacion
    mismas = [s for s in simulaciones if s.modelo_elevacion_id == dem.pk]
    umbral = float(umbral_m3 or umbral_sugerido_m3(mismas))

    grid = dem.grid
    relleno = flujo.rellenar_depresiones(grid)
    direccion = flujo.direccion_d8(relleno)
    paso = sum(abs(p) for p in grid.paso_en_metros()) / 2
    filas, base = [], None
    for simulacion in mismas:
        red, volumen = motor_escenarios.red_activa(
            relleno, direccion, simulacion.grid_escurrimiento.z, umbral
        )
        base = red if base is None else base
        geojson = None
        if grid.crs:
            tramos = flujo.rutas(grid, direccion, volumen, red)
            geojson = flujo.a_geojson(grid, tramos)
        filas.append(
            RutasDeSimulacion(
                simulacion, motor_escenarios.cambios_respecto_a(base, red, paso), geojson
            )
        )
    return CambiosDeRutas(umbral, filas, len(simulaciones) - len(mismas))
