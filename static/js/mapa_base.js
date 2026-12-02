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

  // Capas de fondo (RF-07.8): calles, imagen satelital y mapa topográfico.
  // Cada una pide un objeto nuevo para poder usarla en varios mapas de la misma página.
  const CAPAS_DE_FONDO = {
    "Calles (OpenStreetMap)": () =>
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        // OpenStreetMap exige saber desde qué sitio se piden los mosaicos (cabecera Referer).
        // Django, por seguridad, no la envía a otros sitios; aquí se permite solo para el mapa.
        referrerPolicy: "strict-origin-when-cross-origin",
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      }),
    "Satélite (Esri)": () =>
      L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        {
          maxZoom: 19,
          attribution:
            "Imagen &copy; Esri, Maxar, Earthstar Geographics y la comunidad de usuarios de SIG",
        }
      ),
    "Topográfico (OpenTopoMap)": () =>
      L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
        maxZoom: 17,
        referrerPolicy: "strict-origin-when-cross-origin",
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, SRTM | ' +
          '&copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
      }),
  };
  const CLAVE_FONDO = "rainwash.capaDeFondo";

  // El fondo elegido se recuerda en este navegador; si no se puede, se usa el de calles.
  function fondoGuardado() {
    try {
      const nombre = window.localStorage.getItem(CLAVE_FONDO);
      return nombre in CAPAS_DE_FONDO ? nombre : null;
    } catch (error) {
      return null;
    }
  }

  function guardarFondo(nombre) {
    try {
      window.localStorage.setItem(CLAVE_FONDO, nombre);
    } catch (error) {
      // Sin almacenamiento (modo privado o bloqueado): solo no se recuerda.
    }
  }

  function crear(idElemento) {
    const mapa = L.map(idElemento).setView(CENTRO_INICIAL, ZOOM_INICIAL);
    const fondos = {};
    Object.keys(CAPAS_DE_FONDO).forEach((nombre) => {
      fondos[nombre] = CAPAS_DE_FONDO[nombre]();
    });
    const inicial = fondoGuardado() || Object.keys(fondos)[0];
    fondos[inicial].addTo(mapa);
    L.control.layers(fondos, null, { position: "topright" }).addTo(mapa);
    mapa.on("baselayerchange", (evento) => guardarFondo(evento.name));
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
