/*
 * Mapas de las páginas de parcelas (RF-01.1, RF-01.4, RF-01.5).
 *   ParcelasMapa.lista   — todas las parcelas visibles, con enlace a cada una.
 *   ParcelasMapa.dibujo  — dibujar o editar el polígono; lo escribe en un campo oculto.
 *   ParcelasMapa.puntos  — polígono y puntos de una parcela; un clic llena lat y lon.
 * Requiere Leaflet y mapa_base.js; el modo dibujo requiere además Leaflet-Geoman.
 */
window.ParcelasMapa = (function () {
  "use strict";

  const ESTILO_PARCELA = { color: "#198754", weight: 2, fillOpacity: 0.15 };
  const COLOR_PUNTO = { dentro: "#198754", fuera: "#ffc107", sinPoligono: "#6c757d" };

  function escapar(texto) {
    const div = document.createElement("div");
    div.textContent = texto == null ? "" : String(texto);
    return div.innerHTML;
  }

  function lista(idMapa, idDatos) {
    const mapa = MapaBase.crear(idMapa);
    const capa = L.geoJSON(MapaBase.leerDatos(idDatos), {
      style: ESTILO_PARCELA,
      onEachFeature: function (rasgo, capaRasgo) {
        const p = rasgo.properties;
        const superficie = p.superficie_ha == null ? "" : "<br>" + p.superficie_ha.toFixed(2) + " ha";
        capaRasgo.bindPopup(
          '<a href="' + encodeURI(p.url) + '">' + escapar(p.nombre) + "</a>" + superficie
        );
      },
    }).addTo(mapa);
    MapaBase.encuadrar(mapa, capa);
    return mapa;
  }

  // Lee el GeoJSON del campo oculto; si está vacío o no es un polígono, devuelve null.
  function geometriaDelCampo(campo) {
    try {
      const geometria = JSON.parse(campo.value || "null");
      return geometria && geometria.type === "Polygon" ? geometria : null;
    } catch (error) {
      return null;
    }
  }

  function dibujo(idMapa, idCampo) {
    const mapa = MapaBase.crear(idMapa);
    const campo = document.getElementById(idCampo);
    let poligono = null;

    function guardar() {
      campo.value = poligono ? JSON.stringify(poligono.toGeoJSON(7).geometry) : "";
    }

    function usar(capa) {
      if (poligono && poligono !== capa) {
        mapa.removeLayer(poligono);
      }
      poligono = capa;
      poligono.setStyle(ESTILO_PARCELA);
      poligono.on("pm:edit pm:dragend", guardar);
      guardar();
    }

    const inicial = geometriaDelCampo(campo);
    if (inicial) {
      const capa = L.geoJSON(inicial).getLayers()[0];
      capa.addTo(mapa);
      usar(capa);
      MapaBase.encuadrar(mapa, L.featureGroup([capa]));
    }

    mapa.pm.setLang("es");
    mapa.pm.addControls({
      position: "topleft",
      drawMarker: false,
      drawCircleMarker: false,
      drawPolyline: false,
      drawCircle: false,
      drawText: false,
      cutPolygon: false,
      rotateMode: false,
      drawRectangle: true,
      drawPolygon: true,
      editMode: true,
      dragMode: true,
      removalMode: true,
    });
    mapa.pm.setGlobalOptions({ allowSelfIntersection: false });

    mapa.on("pm:create", function (evento) {
      usar(evento.layer);
    });
    mapa.on("pm:remove", function (evento) {
      if (evento.layer === poligono) {
        poligono = null;
        guardar();
      }
    });
    return mapa;
  }

  function colorDe(punto) {
    if (punto.dentro === null) return COLOR_PUNTO.sinPoligono;
    return punto.dentro ? COLOR_PUNTO.dentro : COLOR_PUNTO.fuera;
  }

  function puntos(idMapa, idDatos, idLatitud, idLongitud, idElevacion) {
    const mapa = MapaBase.crear(idMapa);
    const datos = MapaBase.leerDatos(idDatos);
    const todo = L.featureGroup().addTo(mapa);

    if (datos.parcela) {
      L.geoJSON(datos.parcela, { style: ESTILO_PARCELA }).addTo(todo);
    }
    datos.puntos.forEach(function (punto) {
      L.circleMarker([punto.latitud, punto.longitud], {
        radius: 6,
        color: "#fff",
        weight: 1.5,
        fillColor: colorDe(punto),
        fillOpacity: 1,
      })
        .bindPopup(
          punto.latitud.toFixed(6) + ", " + punto.longitud.toFixed(6) +
          "<br><strong>" + punto.elevacion + " m.s.n.m.</strong>" +
          (punto.descripcion ? "<br>" + escapar(punto.descripcion) : "") +
          (punto.url_editar ? '<br><a href="' + encodeURI(punto.url_editar) + '">Editar</a>' : "")
        )
        .addTo(todo);
    });
    MapaBase.encuadrar(mapa, todo);

    // Un clic en el mapa copia la posición al formulario y marca dónde quedará el punto.
    // Si la página no tiene formulario (el rol solo puede consultar), el clic no hace nada.
    const campoLatitud = document.getElementById(idLatitud);
    const campoLongitud = document.getElementById(idLongitud);
    if (!campoLatitud || !campoLongitud) return mapa;
    let marcaNueva = null;
    mapa.on("click", function (evento) {
      campoLatitud.value = evento.latlng.lat.toFixed(6);
      campoLongitud.value = evento.latlng.lng.toFixed(6);
      if (marcaNueva) mapa.removeLayer(marcaNueva);
      marcaNueva = L.circleMarker(evento.latlng, { radius: 7, color: "#0d6efd" }).addTo(mapa);
      const campoElevacion = document.getElementById(idElevacion);
      if (campoElevacion) campoElevacion.focus();
    });
    return mapa;
  }

  return { lista, dibujo, puntos };
})();
