# Plataforma web para el análisis del escurrimiento superficial

Proyecto final de Cálculo de Varias Variables. La plataforma toma la elevación de un
terreno agrícola, más datos de lluvia y de suelo, y estima por dónde corre el agua,
cuánta escurre y dónde se acumula o erosiona.

## Estado actual

**Día 1 (A):** esqueleto del proyecto.

- Inicio y cierre de sesión (RF-11.1).
- Usuario propio con cinco roles: administrador, técnico agrícola, analista
  hidrológico, productor agrícola y usuario de consulta.
- `ProcedenciaMixin`: campos comunes para saber de dónde salió un dato y si es una
  medición o una estimación.
- CI en GitHub Actions y scripts de apoyo para `tree.txt` y para los videos.

**Día 2 (A):** parcelas sobre el mapa.

- Registrar, editar y borrar parcelas con nombre, descripción y superficie declarada
  (RF-01.6), y dibujar su polígono en un mapa (RF-01.5).
- Superficie calculada automáticamente al guardar (RF-01.7): `motor/geodesia.py`
  proyecta el polígono a metros con una proyección de área igual centrada en la parcela
  y aplica el teorema de Green (fórmula del shoelace).
- Puntos con latitud, longitud y elevación en m.s.n.m. (RF-01.1, RF-01.2), capturados
  con un clic en el mapa y mostrados sobre él (RF-01.4). Un punto fuera del polígono se
  guarda con un aviso.
- Validación de coordenadas, elevaciones y polígonos (RF-01.8): rangos posibles en la
  Tierra, al menos 3 vértices distintos y bordes que no se cruzan.
- `motor/fuentes/base.py`: cliente HTTP para las fuentes externas, con tiempo límite,
  reintentos, intervalo mínimo entre consultas y caché en `datos_cache/`.

**Días 1 y 2 (C):** hidrología y suelos.

- `motor/hidrologia.py`: escurrimiento por Curva Número (SCS-CN) a partir de la lluvia,
  el grupo hidrológico y el uso de suelo; tablas de CN por condición, infiltración
  F = P − Q, método racional y Kirpich. Pruebas en `tests/hidrologia/`.
- `motor/unidades.py`: conversiones entre mm, m, ha, m² y mm/h, con validadores.
- App `suelos` (RF-03): tipo, textura, grupo hidrológico, infiltración, permeabilidad,
  cultivo, cobertura, superficie predominante (RF-03.7), condición hidrológica y
  prácticas agrícolas; formularios,
  vistas en `/suelos/` e historial con `django-simple-history` (RF-03.10).
- App `lluvia` (RF-04): estaciones y eventos con precipitación, intensidad, duración
  e inicio/fin; importación CSV/Excel, filtros por día/mes/año y consulta a Open-Meteo
  con caché/procedencia (se guarda como estimado: es un reanálisis); `motor/lluvia.py` calcula hietogramas, P = ∫ i(t) dt y escenarios.

**Correcciones a suelos y lluvia (A):**

- Cada usuario ve solo los suelos y las estaciones de lluvia que le corresponden; el
  administrador ve todo. Las estaciones guardan quién las registró.
- La tabla de Curva Número acepta todas las opciones del formulario de suelos: se agregaron
  suelo desnudo y urbano con valores del manual TR-55, y "regular" equivale a "normal".
- Texturas completas: las 12 clases USDA.
- Open-Meteo: los eventos empiezan una hora antes del primer dato (cada valor es la lluvia
  de la hora anterior) y no se duplican al importar dos veces el mismo periodo.

**Día 1 (B):** base del motor de terreno.

- `motor/grid.py`: clase `Grid`, la rejilla regular de elevaciones (z, dx, dy, origen,
  CRS y celdas sin dato), con paso en metros aunque el CRS sea geográfico y guardado en
  `.npz`.
- `motor/sinteticos.py`: superficies con fórmula exacta (`Plano`, `Paraboloide`,
  `Silla` y `ColinaGaussiana`), con su gradiente y su Hessiana analíticos;
  `muestrear()` las convierte en un `Grid` para comprobar los cálculos por diferencias
  finitas.

**Día 3 (A):** importación, parcela activa, usuarios y DEM.

- Importar a una parcela puntos desde CSV o Excel y puntos o su polígono desde GeoJSON,
  KML o KMZ de Google Earth (RF-01.3). Acepta CSV con punto y coma y coma decimal; si una
  fila tiene un error, no se guarda nada y se indica qué corregir.
- Parcela activa (RF-01.9): se elige en la barra de navegación, se guarda en la sesión y
  se usa como valor inicial al registrar suelos y estaciones de lluvia.
- Administración de usuarios y contraseñas (RF-11.2) y permisos por rol (RF-11.3): el
  administrador crea cuentas, asigna roles, desactiva cuentas y asigna contraseñas; cada
  usuario cambia la suya. La página "Roles y permisos" resume lo que hace cada rol.
- `motor/interpolacion.py` (RF-02.3): genera el DEM de una parcela a partir de sus
  puntos con un spline de placa delgada, en metros y recortado al polígono.

**Día 4 (A):** fuentes de suelo y cobertura, capas del mapa y reportes.

- Prellenado de suelos (RF-03, RF-09): en "Nuevo suelo", "Consultar fuentes" toma la
  textura de ISRIC SoilGrids (arena, limo y arcilla de 0–30 cm en el centro de la
  parcela) y la cobertura de ESA WorldCover 2021 (clases dentro del polígono). Con la
  textura se estiman grupo hidrológico, infiltración (Rawls et al., 1982) y
  permeabilidad. Todo queda como dato externo y estimado, con fuente y fecha, y se
  revisa antes de guardar. Las dos fuentes se consultan a la vez, con un límite de 15 s
  cada una; si una falla, se usa la otra y se avisa.
- `motor/textura.py`: clase textural del triángulo USDA y sus propiedades hidrológicas.
- `motor/fuentes/soilgrids.py` y `motor/fuentes/worldcover.py`: conectores con caché en
  `datos_cache/`. SoilGrids se lee de sus mapas publicados en files.isric.org; su API
  REST (pausada por ISRIC a finales de 2026) queda solo de respaldo.
- `motor/fuentes/raster.py`: abre mapas publicados en internet con rasterio, con límite
  de tiempo.
- Capas de fondo en todos los mapas (RF-07.8): calles (OpenStreetMap), satélite (Esri)
  y topográfico (OpenTopoMap). El navegador recuerda la última elegida.
- Reportes (RF-10.3): "Reportes" muestra la precipitación de una estación en un periodo,
  con resumen y procedencia, y la descarga en PDF o Excel. `apps/reportes/pdf.py` y
  `excel.py` exportan cualquier `Reporte` (`documento.py`), para los reportes que vienen.

**Día 5 (A):** escenarios de lluvia, periodos agrícolas y reportes del terreno.

- App `escenarios` (RF-09, salvo 09.6), en Análisis → Escenarios:
  - "Generar escenario" corre varias simulaciones sobre el mismo DEM y suelo: lluvia baja,
    media y alta (80, 100 y 120 % de una lluvia base o de un evento registrado), o una
    lista de lluvias en mm (RF-09.1 a 09.3). "Agrupar simulaciones" reúne simulaciones
    ya hechas (RF-09.8).
  - La página del escenario compara P, Q, F, C = Q/P, volumen y área de acumulación de
    cada simulación (RF-09.4, 09.5) y muestra tres gráficas de Plotly: lluvia contra
    escurrimiento, la curva Q(P) del SCS-CN y volumen con área (RF-09.7).
  - Periodos agrícolas: cada escenario puede pertenecer a uno, y "Comparar periodos"
    junta la lluvia registrada y los resultados simulados de cada periodo (RF-09.9).
- `motor/escenarios.py`: área de acumulación (el volumen escurrido llena las depresiones
  del DEM de la más profunda a la menos), curva Q(P) y coeficiente de escurrimiento.
- `motor/resumen_terreno.py`: estadísticas, clases de pendiente (FAO) y bandas de
  elevación.
- Reportes nuevos en PDF y Excel, con índice en Análisis → Reportes: topografía
  (RF-10.1), pendientes y elevaciones (RF-10.2) y volumen escurrido de un escenario o de
  una parcela en un periodo (RF-10.5). `VistaDeReporte` en `apps/reportes/views.py` es la
  base común: un reporte nuevo solo define su formulario y cómo se arma.
- El menú se agrupó en Datos (parcelas, terreno, suelos, lluvia) y Análisis
  (simulaciones, escenarios, reportes) para que quepa la parcela activa.

**Día 6 (A):** exportar mapas, reporte de flujo, gráficas y mapas en los reportes y
cambios de rutas.

- Exportar mapas (RF-07.10): en la página del DEM, "Descargar PNG" y "Descargar PDF"
  arman una lámina con la variable elegida, el contorno de la parcela, las rutas, la
  leyenda, el norte, una barra de escala y la procedencia (`apps/terreno/exportar.py`).
  No depende de internet: el fondo de calles o satélite no se incluye.
- Reporte de dirección y acumulación del flujo (RF-10.4): puntos de concentración con su
  ubicación y área drenada, longitud de cauces, convergencias y la distribución de
  direcciones, con los mapas de acumulación y de dirección.
- Gráficas y mapas en los reportes (RF-10.7, 10.8): `Reporte` acepta `graficas` y
  `imagenes`. El PDF las dibuja con ReportLab, el Excel agrega las hojas "Gráficas" (con
  gráficas nativas de Excel) y "Mapas", y la vista previa las muestra con Plotly. Los
  reportes de precipitación, topografía, pendientes, flujo y volumen ya las incluyen.
- Cambios de rutas entre escenarios (RF-09.6): en la página del escenario, cada
  simulación tiene su red de rutas activas (por donde corren al menos N m³ de agua),
  comparada con la de menor lluvia, y un mapa con una capa por lluvia. El umbral se
  puede cambiar; por omisión es el 2 % del mayor volumen escurrido.

**Día 4 (C):** balance de escurrimiento y simulaciones.

- `motor/balance.py`: balance de escurrimiento distribuido con SCS-CN celda por celda
  (RF-06.2 a 06.7). Calcula la lluvia efectiva, la lámina escurrida Q(x, y), la
  infiltración F = P − Q y el volumen V = Σ Q · Δx · Δy, ignorando las celdas sin dato.
- App `simulacion` (RF-06.9, RF-11.5): ejecuta una simulación por intensidad y duración,
  guarda CN, láminas, área, volumen y la rejilla Q(x, y), y muestra el resultado con la
  etiqueta "Estimado". Cada simulación queda en su historial con `django-simple-history`.
  Vistas en `/simulacion/`.

**Día 5 (C):** ruteo, caudal pico y escenarios.

- `motor/balance.py`: escurrimiento acumulado con `flujo.acumulacion` (RF-06.8). El peso de
  cada celda es su volumen escurrido, así que la acumulación queda en m³ y conserva el
  volumen que drena por cada salida. También calcula el área aportante y la rejilla de
  acumulación.
- Caudal pico estimado con el método racional y Kirpich: `Qp = C · i · A / 3.6` y
  `tc = 0.0195 · L^0.77 · S^-0.385`. `C = Q_medio / P`; `L` es el camino D8 más largo y
  `S` su desnivel, con un piso de `1e-4` en terreno plano. El resultado se marca como
  estimado.
- App `simulacion`: guarda acumulación máxima, área aportante, longitud y pendiente del
  flujo, tiempo de concentración, coeficiente de escurrimiento, caudal pico y la rejilla
  acumulada. El detalle muestra estos resultados.
- Escenarios desde eventos registrados (RF-06.1): "Escenarios de un evento" ejecuta bajo,
  medio y alto con el 80 %, 100 % y 120 % de la precipitación del evento, manteniendo su
  duración. La comparación (RF-06.10) está en `/simulacion/comparar/` y muestra volumen,
  caudal pico y acumulación, con diferencias absolutas y porcentuales contra el escenario
  base (medio).

**D?a 6 (C):** resultados de simulaci?n en mapas y 3D, E2E y demo.

- Resultados de escurrimiento en mapa (RF-06.11): el detalle de una simulaci?n abre un
  mapa Leaflet con capas de escurrimiento Q(x, y) (mm) y acumulaci?n de escurrimiento
  (m?, escala logar?tmica), reproyectadas a lon/lat. Se marca como "Estimado".
- Resultados en 3D (RF-06.12): visor Plotly que colorea la superficie del DEM con Q o con
  la acumulaci?n de escurrimiento de la simulaci?n seleccionada, tambi?n marcado como
  "Estimado".
- Prueba de punta a punta con DEM sint?tico: ejecuta la simulaci?n, guarda rejillas y
  verifica mapa/visor 3D.
- Comando `cargar_demo`: carga una demo local/offline (usuario, parcela, DEM desde cach?,
  suelo, evento y simulaci?n) sin llamadas a internet.

## Tecnología

Python 3.12, Django 5.2 y SQLite en desarrollo. El historial de cambios usa
django-simple-history. Los cálculos geográficos usan pyproj y shapely; la interpolación,
scipy; los archivos KML se leen con defusedxml, las descargas usan requests y los
mosaicos de WorldCover se leen con rasterio. Las gráficas y el visor 3D usan Plotly, y
los mapas en PNG, Pillow. Los reportes se exportan con ReportLab (PDF) y openpyxl (Excel).
Las pruebas usan pytest y el estilo se revisa con ruff. La interfaz usa Bootstrap 5, y los
mapas, Leaflet con Leaflet-Geoman para dibujar.
Los mapas y las gráficas necesitan internet para cargar Leaflet, Plotly y los mosaicos de
fondo.

## Roles y permisos

| Rol | Ve | Registra | Edita datos de otros | Administra usuarios |
| --- | --- | --- | --- | --- |
| Administrador | Todo | Sí | Sí | Sí |
| Técnico agrícola | Todo | Sí | Sí | No |
| Analista hidrológico | Todo | No | No | No |
| Productor agrícola | Solo lo suyo | Sí, a su nombre | No | No |
| Usuario de consulta | Todo | No | No | No |

La matriz está en `apps/cuentas/models.py` y las vistas la consultan con
`usuario.ve_todo`, `usuario.puede_registrar` y `usuario.puede_editar(propietario_id)`.

## Puesta en marcha

Necesitas Python 3.12 y Git. En Windows (PowerShell):

```powershell
git clone https://github.com/HectorCruz2007/RainWash.git
cd RainWash
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Después abre <http://127.0.0.1:8000/> e inicia sesión con el usuario que creaste.

Cuando alguien agrega dependencias o migraciones, al bajar los cambios corre otra vez
`pip install -r requirements.txt` y `python manage.py migrate`.

- Si PowerShell no deja activar el entorno, corre una vez
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- En macOS o Linux cambian tres líneas: `python3.12 -m venv .venv`,
  `source .venv/bin/activate` y `cp .env.example .env`.

## Antes de abrir un Pull Request

Estos son los mismos pasos que corre el CI. Todos deben pasar en tu computadora:

```powershell
ruff check .
python -m compileall -q apps config motor scripts tests manage.py
python manage.py check
python manage.py makemigrations --check --dry-run
python scripts/actualizar_tree.py
pytest
```

`ruff check --fix .` corrige solo la mayoría de los avisos de estilo.

## Reglas de trabajo

1. Nadie hace push directo a `main`. Todo entra por un Pull Request revisado por otro
   integrante y con el CI en verde.
2. Un commit solo importa archivos que ya están en `main`. Nada de stubs ni de código
   que dependa de archivos futuros.
3. Una rama por tarea, con la letra del integrante: `a/rf01-poligonos`, `b/flujo-d8`.
   Antes de abrir el PR: `git pull --rebase origin main`.
4. Cada quien genera migraciones solo de sus apps, siempre después del rebase.
5. `motor/` es Python puro y no importa Django. Las apps llaman al motor, nunca al revés.
6. Estos archivos son compartidos y en ellos solo se agregan líneas: `config/settings.py`
   (lista `INSTALLED_APPS`, en orden alfabético), `config/urls.py`, `templates/base.html`
   (menú), `requirements.txt`, `README.md` y `tree.txt`.
7. `tree.txt` no se edita a mano: se genera con `python scripts/actualizar_tree.py`.
   Si hay un conflicto en ese archivo, se resuelve corriendo el script otra vez.

## Videos explicativos

Cada archivo nuevo con código lleva un video corto de quien lo creó. El nombre es
`INTEGRANTE_ruta.del.archivo.mp4`: cada `.` es un nivel de carpeta desde la raíz y la
extensión del archivo se omite. Por ejemplo, `motor/flujo.py` creado por B se llama
`B_motor.flujo.mp4`.

```powershell
python scripts/videos_pendientes.py A                 # archivos nuevos de mi rama
python scripts/videos_pendientes.py A --todos         # todos los archivos del repositorio
python scripts/videos_pendientes.py A --carpeta RUTA  # oculta los que ya están en RUTA
```

- Cuentan los archivos `.py`, `.js`, `.html`, `.css` y `.yml`.
- No cuentan las migraciones que genera Django ni los archivos vacíos (`__init__.py`).
- Los videos no se suben a git. Van a la carpeta compartida del equipo y el PR lleva
  la lista que imprime el script.

**Días 2 y 3 (B):** topografía, terreno y dirección del flujo.

- `motor/topografia.py`: gradiente, pendiente en grados y porcentaje, aspecto, Hessiana y
  puntos críticos (máximos, mínimos y sillas) del DEM.
- App `terreno` (RF-02.1, 02.2): modelos de elevación importados de un GeoTIFF y
  recortados al polígono, o descargados de OpenTopography (Copernicus GLO-30). Vistas en
  `/terreno/`.
- `motor/flujo.py`: relleno de depresiones (priority-flood) y dirección D8.

**Día 4 (B):** acumulación, cauces, rutas y depresiones.

- `motor/flujo.py` (RF-05.4 a 05.8, RF-02.9): acumulación de flujo (con pesos opcionales),
  cauces por umbral, convergencias, puntos de concentración (salidas y pozos), rutas de
  escurrimiento como polilíneas y en GeoJSON, y profundidad de las depresiones.
- `AnalisisTopografico` y `apps/terreno/analisis.py`: en la página de cada DEM, "Analizar"
  guarda pendiente, D8, acumulación, cauces y depresiones, y dibuja las rutas y los puntos
  de concentración sobre el mapa (RF-05.9, `static/js/terreno.js`). El umbral de cauce
  se puede cambiar; por omisión es el 5 % de las celdas.
- "Generar desde puntos" en `/terreno/` (RF-02.3): crea un DEM estimado con la
  interpolación de los puntos de la parcela (spline de placa delgada, día 3 de A).

**Día 5 (B):** mapas de variables y visor 3D.

- `apps/terreno/mapas.py` (RF-05.1, RF-07.1 a 07.7): elevación, pendiente, dirección del
  flujo, acumulación, zonas de concentración y depresiones como imágenes PNG con escala
  de colores, reproyectadas a longitud y latitud para ponerlas sobre el fondo del mapa.
  En la página del DEM se elige la variable, se ajusta la transparencia, cada una trae
  su leyenda y las rutas se muestran u ocultan con el control de capas. Sin análisis
  solo hay elevación y pendiente.
- `apps/terreno/visor3d.py` (RF-02.4 a 02.8, 02.10, 05.10): "Ver en 3D" muestra la
  superficie con Plotly (acercar, alejar, rotar e inclinar con el ratón), coloreada por
  elevación, pendiente, acumulación o depresiones, con picos y valles, rutas de
  escurrimiento y puntos de concentración encima. La exageración vertical se calcula
  sola para que un terreno casi plano se vea con relieve, y se puede cambiar.
- `apps/comun/plotly.py`: la dirección de plotly.js que usan todas las páginas con
  gráficas.

## Estructura

La estructura completa está en `tree.txt`. Cada carpeta tiene un responsable:

| Carpeta | Responsable | Contenido |
| --- | --- | --- |
| `config/` | A | Configuración y rutas principales |
| `apps/comun/` | A | Piezas compartidas: `ProcedenciaMixin` y `BootstrapMixin` para formularios |
| `apps/cuentas/` | A | Usuarios, roles e inicio de sesión (RF-11) |
| `apps/escenarios/` | A | Escenarios de lluvia y periodos agrícolas (RF-09) |
| `apps/lluvia/` | C | Estaciones y eventos de lluvia (RF-04) |
| `apps/parcelas/` | A | Parcelas y puntos de elevación sobre el mapa (RF-01) |
| `apps/terreno/` | B | Modelos de elevación, análisis topográfico, DEM desde puntos, mapas y visor 3D (RF-02, RF-05, RF-07) |
| `apps/reportes/` | A | Reportes y su exportación a PDF y Excel (RF-10) |
| `apps/simulacion/` | C | Simulaciones, ruteo, caudal pico y escenarios de escurrimiento (RF-06) |
| `apps/suelos/` | C | Suelos, cultivo y cobertura (RF-03); `prellenado.py` (A) consulta las fuentes |
| `motor/` | A, B y C | Cálculo en Python puro, un módulo por responsable |
| `motor/topografia.py` | B | Gradiente, pendiente, aspecto, Hessiana y puntos críticos |
| `motor/flujo.py` | B | Relleno, D8, acumulación, cauces, rutas y depresiones |
| `motor/balance.py` | C | Balance SCS-CN, ruteo, caudal pico y comparación de escenarios |
| `motor/geodesia.py` | A | Validación de ubicaciones y superficie por el teorema de Green |
| `motor/interpolacion.py` | A | DEM a partir de puntos (spline de placa delgada) |
| `motor/formatos_geo.py` | A | Lectura de GeoJSON, KML y KMZ |
| `motor/escenarios.py` | A | Área de acumulación, curva Q(P) y coeficiente de escurrimiento |
| `motor/resumen_terreno.py` | A | Estadísticas, clases de pendiente y bandas de elevación |
| `motor/textura.py` | A | Clase textural USDA, grupo hidrológico e infiltración |
| `motor/fuentes/` | A, B y C | Conectores a fuentes externas; `base.py` (A) es el cliente común; `soilgrids.py`, `worldcover.py` y `raster.py` (A) |
| `templates/` | A | Plantilla base, `base_mapa.html` y componentes reutilizables |
| `static/js/` | A y B | `mapa_base.js` (mapa común), `parcelas.js` y `escenarios.js` (A); `terreno.js` (B) |
| `scripts/` | A | Utilidades para `tree.txt` y para los videos |
| `tests/` | Todos | Una carpeta por módulo; cada quien escribe las suyas |

## Equipo

| Letra | Integrante | Área |
| --- | --- | --- |
| A | Hector | Plataforma y geografía |
| B | Daniela | Terreno y flujo |
| C | Abimael | Hidrología y simulación |
