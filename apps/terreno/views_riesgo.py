"""Pantalla de susceptibilidad a inundación y erosión de un DEM (RF-08)."""

from django.views.generic import DetailView

from apps.comun.plotly import URL_PLOTLY_JS

from . import mapas, riesgo, visor3d
from .forms_riesgo import UmbralesForm
from .views import ModelosVisiblesMixin


class SusceptibilidadView(ModelosVisiblesMixin, DetailView):
    template_name = "terreno/susceptibilidad.html"

    def get_context_data(self, **contexto):
        contexto = super().get_context_data(**contexto)
        modelo = self.object
        datos = self.request.GET
        formulario = UmbralesForm(datos if datos else None)
        if datos and not formulario.is_valid():
            # Entradas inválidas: se muestran los errores y se calcula con los valores por omisión
            parametros = {}
        elif datos:
            parametros = formulario.cleaned_data
        else:
            parametros = {}

        evaluacion = riesgo.evaluar_modelo(
            modelo,
            umbrales=parametros.get("umbrales"),
            p_medio=parametros.get("percentil_medio", riesgo.PERCENTIL_MEDIO),
            p_alto=parametros.get("percentil_alto", riesgo.PERCENTIL_ALTO),
            pendiente_pronunciada_pct=parametros.get("pendiente_pronunciada")
            or riesgo.susceptibilidad.PENDIENTE_PRONUNCIADA_PCT,
        )
        salidas = riesgo.puntos_de_desborde(evaluacion)
        capa_3d = datos.get("capa3d", "riesgo")
        if capa_3d not in riesgo.CAPAS or not riesgo.CAPAS[capa_3d].niveles:
            capa_3d = "riesgo"

        contexto.update(
            formulario=formulario,
            evaluacion=evaluacion,
            umbrales=evaluacion.resultado.umbrales,
            estadisticas=riesgo.estadisticas(evaluacion),
            salidas=salidas,
            afectadas=riesgo.parcelas_afectadas(evaluacion, self.request.user, salidas),
            distancia_vecinas_m=riesgo.DISTANCIA_VECINAS_M,
            capas_3d=[c for c in riesgo.CAPAS.values() if c.niveles],
            capa_3d=capa_3d,
            grafica=visor3d.html(riesgo.figura_3d(evaluacion, capa_3d)),
            url_plotly=URL_PLOTLY_JS,
        )
        try:
            contexto["capas"] = riesgo.capas_para_mapa(evaluacion)
            contexto["limites"] = mapas.limites(modelo.grid)
        except (
            ValueError
        ):  # DEM sin sistema de coordenadas: no se puede ubicar en el mapa
            contexto["capas"] = []
        return contexto
