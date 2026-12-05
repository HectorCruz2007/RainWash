/*
 * Mapa de los cambios de rutas entre las simulaciones de un escenario (RF-09.6).
 * Una capa por lluvia, de la menor (azul claro) a la mayor (azul oscuro). Lee los datos
 * del script #datos-rutas que escribe escenarios/detalle.html.
 */
(function () {
  "use strict";

  const datos = MapaBase.leerDatos("datos-rutas");
  if (!datos || !document.getElementById("mapa-rutas")) {
    return;
  }
  const mapa = MapaBase.crear("mapa-rutas");
  const limites = L.featureGroup();
  if (datos.parcela) {
    L.geoJSON(datos.parcela, { style: { color: "#198754", weight: 2, fill: false } })
      .addTo(mapa)
      .addTo(limites);
  }
  const colores = ["#9ecae1", "#6baed6", "#3182bd", "#08519c", "#08306b"];
  const ultimo = Math.max(datos.capas.length - 1, 1);
  const capas = {};
  datos.capas.forEach((capa, k) => {
    const color = colores[Math.round((k / ultimo) * (colores.length - 1))];
    const geo = L.geoJSON(capa.geojson, {
      style: { color: color, weight: 2 + (3 * k) / ultimo, opacity: 0.9 },
    });
    capas[capa.nombre] = geo;
    limites.addLayer(L.geoJSON(capa.geojson));
    // Al inicio se ven la menor y la mayor lluvia, para comparar.
    if (k === 0 || k === datos.capas.length - 1) {
      geo.addTo(mapa);
    }
  });
  L.control.layers(null, capas, { position: "topleft", collapsed: false }).addTo(mapa);
  MapaBase.encuadrar(mapa, limites);
})();
