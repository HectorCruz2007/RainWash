/*
 * Mapa del análisis de flujo de un DEM (RF-05.9): polígono de la parcela, rutas de
 * escurrimiento (más gruesas donde se acumula más agua) y puntos de concentración.
 * Lee los datos del script #datos-flujo que escribe terreno/detalle.html.
 */
(function () {
  "use strict";

  const datos = MapaBase.leerDatos("datos-flujo");
  if (!datos || !document.getElementById("mapa-flujo")) {
    return;
  }
  const mapa = MapaBase.crear("mapa-flujo");
  const capas = L.featureGroup().addTo(mapa);

  if (datos.parcela) {
    L.geoJSON(datos.parcela, {
      style: { color: "#198754", weight: 2, fillOpacity: 0.05 },
    }).addTo(capas);
  }

  const rutas = (datos.rutas && datos.rutas.features) || [];
  const maxima = Math.max(1, ...rutas.map((f) => f.properties.acumulacion || 1));

  L.geoJSON(datos.rutas, {
    style: (f) =>
      f.geometry.type === "Point"
        ? { color: "#dc3545", fillColor: "#dc3545", fillOpacity: 0.8, weight: 2 }
        : {
            color: "#0d6efd",
            // Grosor según la raíz de la acumulación: el cauce principal resalta.
            weight: 1.5 + 5 * Math.sqrt((f.properties.acumulacion || 1) / maxima),
            opacity: 0.9,
          },
    pointToLayer: (f, latlng) =>
      L.circleMarker(latlng, { radius: 7 }),
    onEachFeature: (f, capa) => {
      const p = f.properties;
      const nombre = p.tipo === "ruta" ? "Ruta de escurrimiento" : "Punto de concentración (" + p.tipo + ")";
      capa.bindPopup(nombre + "<br>Acumulación: " + Math.round(p.acumulacion) + " celdas");
    },
  }).addTo(capas);

  MapaBase.encuadrar(mapa, capas);
})();
