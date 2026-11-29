/*
 * Mapa base de la plataforma: crea mapas de Leaflet con la misma configuración en
 * todas las páginas. Lo usan parcelas.js y, más adelante, los mapas del terreno.
 * Requiere Leaflet (lo carga templates/base_mapa.html).
 */
window.MapaBase = (function () {
  "use strict";

  // Vista inicial cuando todavía no hay nada que mostrar: México y Centroamérica.
  const CENTRO_INICIAL = [17.0, -95.0];
  const ZOOM_INICIAL = 5;

  function crear(idElemento) {
    const mapa = L.map(idElemento).setView(CENTRO_INICIAL, ZOOM_INICIAL);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      // OpenStreetMap exige saber desde qué sitio se piden los mosaicos (cabecera Referer).
      // Django, por seguridad, no la envía a otros sitios; aquí se permite solo para el mapa.
      referrerPolicy: "strict-origin-when-cross-origin",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(mapa);
    L.control.scale({ imperial: false }).addTo(mapa);
    return mapa;
  }

  // Lee los datos que Django dejó en la página con el filtro json_script.
  function leerDatos(idScript) {
    const elemento = document.getElementById(idScript);
    return elemento ? JSON.parse(elemento.textContent) : null;
  }

  // Acerca el mapa para que se vea completa la capa (si tiene algo). Sin animación,
  // para que al abrir la página el mapa aparezca ya en su lugar.
  function encuadrar(mapa, capa) {
    const limites = capa.getBounds();
    if (limites.isValid()) {
      mapa.fitBounds(limites, { padding: [24, 24], maxZoom: 18, animate: false });
    }
  }

  return { crear, leerDatos, encuadrar };
})();
