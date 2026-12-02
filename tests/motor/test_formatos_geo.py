import io
import json
import zipfile

import pytest

from motor.formatos_geo import FormatoInvalido, leer_geojson, leer_kml, leer_kmz

ANILLO = [[-99.0, 19.0], [-98.999, 19.0], [-98.999, 19.001], [-99.0, 19.0]]

KML = b"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder>
  <Placemark><name>Parcela</name>
    <Polygon><outerBoundaryIs><LinearRing><coordinates>
      -99.0,19.0,0 -98.999,19.0,0 -98.999,19.001,0 -99.0,19.0,0
    </coordinates></LinearRing></outerBoundaryIs></Polygon>
  </Placemark>
  <Placemark><name>Medido con GPS</name>
    <Point><altitudeMode>absolute</altitudeMode><coordinates>-98.9995,19.0005,2240.5</coordinates></Point>
  </Placemark>
  <Placemark><name>Con dato extra</name>
    <ExtendedData><Data name="elevacion"><value>2238</value></Data></ExtendedData>
    <Point><coordinates>-98.9996,19.0004,0</coordinates></Point>
  </Placemark>
  <Placemark><name>Sin elevacion</name>
    <Point><coordinates>-98.9997,19.0003,0</coordinates></Point>
  </Placemark>
</Folder></Document></kml>"""


def test_geojson_con_poligono_y_puntos():
    datos = json.dumps({
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"name": "Borde"},
             "geometry": {"type": "Polygon", "coordinates": [ANILLO]}},
            {"type": "Feature", "properties": {"nombre": "A"},
             "geometry": {"type": "Point", "coordinates": [-98.9995, 19.0005, 2240.5]}},
            {"type": "Feature", "properties": {"elevacion": 2238},
             "geometry": {"type": "Point", "coordinates": [-98.9996, 19.0004]}},
            {"type": "Feature", "properties": {},
             "geometry": {"type": "LineString", "coordinates": ANILLO}},
        ],
    })
    resultado = leer_geojson(datos)
    assert resultado.poligonos == [[ANILLO]]
    assert [(p.longitud, p.latitud, p.elevacion, p.nombre) for p in resultado.puntos] == [
        (-98.9995, 19.0005, 2240.5, "A"),
        (-98.9996, 19.0004, 2238, ""),
    ]


def test_geojson_multipoligono_y_geometria_suelta():
    multi = {"type": "MultiPolygon", "coordinates": [[ANILLO], [ANILLO]]}
    assert len(leer_geojson(json.dumps(multi)).poligonos) == 2
    assert leer_geojson(json.dumps({"type": "Polygon", "coordinates": [ANILLO]})).poligonos


@pytest.mark.parametrize("contenido", ["no es json", json.dumps({"type": "Circulo"}),
                                       json.dumps([1, 2]),
                                       json.dumps({"type": "Point", "coordinates": [1]})])
def test_geojson_invalido(contenido):
    with pytest.raises(FormatoInvalido):
        leer_geojson(contenido)


def test_kml_de_google_earth():
    resultado = leer_kml(KML)
    assert resultado.poligonos == [[[[-99.0, 19.0, 0.0], [-98.999, 19.0, 0.0],
                                      [-98.999, 19.001, 0.0], [-99.0, 19.0, 0.0]]]]
    elevaciones = {p.nombre: p.elevacion for p in resultado.puntos}
    # La altitud solo cuenta si es absoluta; si no, se usa el dato "elevacion".
    assert elevaciones == {"Medido con GPS": 2240.5, "Con dato extra": "2238",
                           "Sin elevacion": None}


def test_kmz_es_un_kml_comprimido():
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as comprimido:
        comprimido.writestr("doc.kml", KML)
    assert len(leer_kmz(memoria.getvalue()).puntos) == 3


def test_kmz_danado_o_sin_kml():
    with pytest.raises(FormatoInvalido, match="dañado"):
        leer_kmz(b"no es zip")
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as comprimido:
        comprimido.writestr("foto.png", b"...")
    with pytest.raises(FormatoInvalido, match="ningún archivo .kml"):
        leer_kmz(memoria.getvalue())


def test_kml_con_entidades_peligrosas_se_rechaza():
    bomba = b"""<?xml version="1.0"?><!DOCTYPE kml [<!ENTITY a "aaaa">
    <!ENTITY b "&a;&a;&a;&a;">]><kml><Placemark><name>&b;</name></Placemark></kml>"""
    with pytest.raises(FormatoInvalido):
        leer_kml(bomba)


def test_kml_mal_formado():
    with pytest.raises(FormatoInvalido):
        leer_kml(b"<kml><Placemark>")
