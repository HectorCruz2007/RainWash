/*
 * Mapas del DEM (RF-05.9, RF-07.1 a 07.7): una variable a la vez como imagen PNG sobre
 * el fondo elegido, con su leyenda, más las rutas de escurrimiento y los puntos de
 * concentración. Lee los datos del script #datos-flujo que escribe terreno/detalle.html.
 */
(function () {
  "use strict";

  const datos = MapaBase.leerDatos("datos-flujo");
  if (!datos || !document.getElementById("mapa-flujo")) {
    return;
  }
  const mapa = MapaBase.crear("mapa-flujo");
  const limites = L.latLngBounds(datos.limites);
  const selector = document.getElementById("variable-mapa");
  const opacidad = document.getElementById("opacidad-mapa");
  const descripcion = document.getElementById("descripcion-variable");
  const variables = Object.fromEntries(datos.variables.map((v) => [v.clave, v]));
  let imagen = null;

  // Leyenda de la variable visible (RF-07.5).
  const leyenda = L.control({ position: "bottomright" });
  leyenda.onAdd = () => {
    const div = L.DomUtil.create("div", "leaflet-bar bg-white p-2 small");
    div.id = "leyenda-mapa";
    return div;
  };
  leyenda.addTo(mapa);

  function pintarLeyenda(variable) {
    const l = variable.leyenda;
    const titulo = l.titulo + (l.unidad ? " (" + l.unidad + ")" : "") + (l.logaritmica ? ", escala log." : "");
    const filas = l.colores
      .map(
        ([color, etiqueta]) =>
          '<div><span style="display:inline-block;width:14px;height:14px;background:' +
          color + ';border:1px solid #999;vertical-align:middle;margin-right:6px"></span>' +
          etiqueta + "</div>"
      )
      .join("");
    document.getElementById("leyenda-mapa").innerHTML = "<strong>" + titulo + "</strong>" + filas;
  }

  function mostrar(clave) {
    const variable = variables[clave];
    if (imagen) {
      mapa.removeLayer(imagen);
    }
    imagen = L.imageOverlay(variable.url, limites, { opacity: Number(opacidad.value) }).addTo(mapa);
    imagen.bringToBack();
    pintarLeyenda(variable);
    if (descripcion) {
      descripcion.textContent = variable.descripcion || "";
    }
    // Exportar la variable visible (RF-07.10)
    const exportarPng = document.getElementById("exportar-png");
    const exportarPdf = document.getElementById("exportar-pdf");
    if (exportarPng && variable.url_exportar) {
      exportarPng.href = variable.url_exportar + "?formato=png";
    }
    if (exportarPdf && variable.url_exportar) {
      exportarPdf.href = variable.url_exportar + "?formato=pdf";
    }
  }

  const capas = {};
  if (datos.parcela) {
    capas["Parcela"] = L.geoJSON(datos.parcela, {
      style: { color: "#198754", weight: 2, fill: false },
    }).addTo(mapa);
  }
  if (datos.rutas) {
    const rutas = datos.rutas.features || [];
    const maxima = Math.max(1, ...rutas.map((f) => f.properties.acumulacion || 1));
    capas["Rutas y puntos de concentración"] = L.geoJSON(datos.rutas, {
      style: (f) =>
        f.geometry.type === "Point"
          ? { color: "#dc3545", fillColor: "#dc3545", fillOpacity: 0.8, weight: 2 }
          : {
              color: "#0d6efd",
              // Grosor según la raíz de la acumulación: el cauce principal resalta.
              weight: 1.5 + 5 * Math.sqrt((f.properties.acumulacion || 1) / maxima),
              opacity: 0.9,
            },
      pointToLayer: (f, latlng) => L.circleMarker(latlng, { radius: 7 }),
      onEachFeature: (f, capa) => {
        const p = f.properties;
        const nombre =
          p.tipo === "ruta" ? "Ruta de escurrimiento" : "Punto de concentración (" + p.tipo + ")";
        capa.bindPopup(nombre + "<br>Acumulación: " + Math.round(p.acumulacion) + " celdas");
      },
    }).addTo(mapa);
  }
  L.control.layers(null, capas, { position: "topleft" }).addTo(mapa);

  selector.addEventListener("change", () => mostrar(selector.value));
  opacidad.addEventListener("input", () => imagen && imagen.setOpacity(Number(opacidad.value)));
  mostrar(selector.value);
  mapa.fitBounds(limites, { padding: [24, 24], animate: false });
})();
