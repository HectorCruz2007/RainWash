"""Casos de uso de simulaciones y escenarios de escurrimiento (RF-06)."""

import numpy as np

from apps.comun.models import Origen
from motor import balance, hidrologia, lluvia
from motor.grid import Grid

from .models import Simulacion


class SimulacionInvalida(ValueError):
    """Los datos de entrada no permiten ejecutar la simulación."""


def ejecutar_simulacion(
    *,
    parcela,
    modelo_elevacion,
    suelo,
    intensidad_mm_h,
    duracion_horas,
    evento=None,
    escenario="",
    factor_escenario=None,
):
    """Calcula y guarda el escurrimiento, el ruteo y el caudal pico.

    La lluvia es P = i · d (mm). El CN sale del grupo hidrológico, la cobertura
    y la condición del suelo. El resultado incluye la rejilla Q(x, y) y la
    rejilla de volumen acumulado.
    """
    _validar_pertenencia(parcela, modelo_elevacion, suelo)
    intensidad = _validar_positivo(intensidad_mm_h, "intensidad")
    duracion = _validar_positivo(duracion_horas, "duración")
    cn = hidrologia.curva_numero(
        suelo.grupo_hidrologico, suelo.cobertura, suelo.condicion_hidrologica
    )
    lluvia_mm = intensidad * duracion

    grid = modelo_elevacion.grid
    resultado = balance.balance_distribuido(grid, lluvia_mm, cn)

    validos = grid.validos & np.isfinite(resultado.escurrimiento_mm)
    if not validos.any():
        raise SimulacionInvalida("El DEM no tiene celdas con dato para simular.")

    ruteo = balance.ruteo_distribuido(
        grid,
        resultado.escurrimiento_mm,
        lluvia_mm=lluvia_mm,
        intensidad_mm_h=intensidad,
    )
    rejilla_q = Grid(
        z=resultado.escurrimiento_mm,
        dx=grid.dx,
        dy=grid.dy,
        origen=grid.origen,
        crs=grid.crs,
        nodata=np.nan,
    )
    rejilla_acumulacion = Grid(
        z=ruteo.acumulacion_m3,
        dx=grid.dx,
        dy=grid.dy,
        origen=grid.origen,
        crs=grid.crs,
        nodata=np.nan,
    )

    if escenario:
        fuente = f"Escenario {escenario} de {modelo_elevacion.nombre}"[:120]
    else:
        fuente = f"SCS-CN sobre {modelo_elevacion.nombre}"[:120]

    simulacion = Simulacion(
        parcela=parcela,
        modelo_elevacion=modelo_elevacion,
        suelo=suelo,
        evento=evento,
        escenario=escenario,
        factor_escenario=factor_escenario,
        intensidad_mm_h=intensidad,
        duracion_horas=duracion,
        precipitacion_mm=lluvia_mm,
        cn=float(cn),
        almacenamiento_mm=float(hidrologia.almacenamiento_maximo(cn)),
        retraccion_mm=float(hidrologia.retraccion_inicial(cn)),
        escurrimiento_medio_mm=float(np.mean(resultado.escurrimiento_mm[validos])),
        infiltracion_media_mm=float(np.mean(resultado.infiltracion_mm[validos])),
        area_m2=float(resultado.area_m2),
        volumen_m3=float(resultado.volumen_m3),
        acumulacion_maxima_m3=float(ruteo.acumulacion_maxima_m3),
        celdas_aportantes_max=int(ruteo.celdas_aportantes_max),
        area_aportacion_m2=float(ruteo.area_aportacion_m2),
        longitud_flujo_m=float(ruteo.longitud_flujo_m),
        pendiente_flujo_m_m=float(ruteo.pendiente_flujo_m_m),
        tiempo_concentracion_min=float(ruteo.tiempo_concentracion_min),
        coeficiente_escurrimiento=float(ruteo.coeficiente_escurrimiento),
        caudal_pico_m3_s=float(ruteo.caudal_pico_m3_s),
        resultado=rejilla_q.a_bytes(),
        resultado_acumulacion=rejilla_acumulacion.a_bytes(),
        origen=Origen.CALCULADO,
        es_estimado=True,
        fuente=fuente,
    )
    simulacion.save()
    return simulacion


def ejecutar_escenarios_de_evento(
    *,
    evento,
    parcela,
    modelo_elevacion,
    suelo,
    factores=None,
):
    """Ejecuta los escenarios bajo, medio y alto de un evento registrado.

    Se escala la precipitación del evento y se mantiene su duración; la
    intensidad de cada escenario sale de P / duración. Devuelve las
    simulaciones creadas, en el orden de los escenarios.
    """
    _validar_pertenencia(parcela, modelo_elevacion, suelo)
    _validar_evento(evento, parcela)
    duracion = _duracion_evento(evento)
    base = _precipitacion_evento(evento, duracion)
    escenarios = lluvia.escenarios_lluvia(base, factores)

    simulaciones = []
    for nombre, precipitacion in escenarios.items():
        intensidad = precipitacion / duracion
        factor = precipitacion / base if base > 0 else 0.0
        simulaciones.append(
            ejecutar_simulacion(
                parcela=parcela,
                modelo_elevacion=modelo_elevacion,
                suelo=suelo,
                intensidad_mm_h=intensidad,
                duracion_horas=duracion,
                evento=evento,
                escenario=nombre,
                factor_escenario=factor,
            )
        )
    return simulaciones


def comparar_escenarios_de_evento(*, evento, parcela, usuario, base=None):
    """Compara las últimas simulaciones de cada escenario de un evento.

    Devuelve la comparación y las simulaciones en el mismo orden. Si todavía
    no hay escenarios, devuelve `(None, [])`.
    """
    simulaciones = (
        Simulacion.objects.visibles_para(usuario)
        .filter(evento=evento, parcela=parcela)
        .exclude(escenario="")
        .order_by("-creado", "-id")
    )
    por_escenario = {}
    for simulacion in simulaciones:
        por_escenario.setdefault(simulacion.escenario, simulacion)

    resumenes = [
        balance.ResultadoEscenario(
            nombre=simulacion.escenario,
            factor=(
                simulacion.factor_escenario
                if simulacion.factor_escenario is not None
                else 1.0
            ),
            lluvia_mm=simulacion.precipitacion_mm,
            volumen_m3=simulacion.volumen_m3,
            acumulacion_maxima_m3=simulacion.acumulacion_maxima_m3,
            caudal_pico_m3_s=simulacion.caudal_pico_m3_s,
            tiempo_concentracion_min=simulacion.tiempo_concentracion_min,
        )
        for simulacion in por_escenario.values()
    ]
    if not resumenes:
        return None, []

    resumenes.sort(key=lambda resumen: resumen.factor)
    comparacion = balance.comparar_escenarios(resumenes, base=base)
    simulaciones_ordenadas = [
        por_escenario[fila.nombre] for fila in comparacion.filas
    ]
    return comparacion, simulaciones_ordenadas


def _validar_evento(evento, parcela):
    if evento.estacion.parcela_id not in (None, parcela.pk):
        raise SimulacionInvalida("El evento no pertenece a la parcela.")


def _duracion_evento(evento):
    duracion = float(evento.duracion_horas or 0)
    if duracion <= 0 and evento.inicio and evento.fin:
        duracion = (evento.fin - evento.inicio).total_seconds() / 3600.0
    if not np.isfinite(duracion) or duracion <= 0:
        raise SimulacionInvalida("El evento no tiene una duración válida.")
    return duracion


def _precipitacion_evento(evento, duracion):
    precipitacion = float(evento.precipitacion_mm or 0)
    if precipitacion <= 0:
        precipitacion = float(evento.intensidad_mm_h or 0) * duracion
    if not np.isfinite(precipitacion) or precipitacion <= 0:
        raise SimulacionInvalida("El evento no tiene precipitación para simular.")
    return precipitacion


def _validar_pertenencia(parcela, modelo_elevacion, suelo):
    if modelo_elevacion.parcela_id != parcela.pk:
        raise SimulacionInvalida("El modelo de elevación no pertenece a la parcela.")
    if suelo.parcela_id != parcela.pk:
        raise SimulacionInvalida("El suelo no pertenece a la parcela.")


def _validar_positivo(valor, nombre):
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise TypeError(f"{nombre} debe ser un número")
    if not np.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nombre} debe ser mayor que cero")
    return float(valor)
