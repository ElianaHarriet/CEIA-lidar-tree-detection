# Herramientas para INTA — línea de comandos

Scripts CLI sobre los resultados del pipeline. Las rutas por defecto se resuelven
contra la raíz del repo, así que funcionan desde cualquier directorio; los
argumentos de ruta explícitos se interpretan desde donde se los tipea.

## Contenido

| Carpeta | Contenido |
|---|---|
| `scripts/` | 10 CLI que corren con el venv del proyecto (`inspect_tree.py`, `filter_trees.py`, `site_summary.py`, `compare_models.py`, `export_subset.py`, `render_productos.py`, `build_orthophoto.py`, `field_disagreements.py`, `empaquetar_entregables.py`, `verificar_reproducibilidad.py`) más `make_qgis_project.py` y `render_qgis_snapshots.py`, que necesitan PyQGIS |
| `qgis/` | `INTA_Bosque_Yuto.qgs` (5 capas: 3 de `forest_lidar_pipeline/data/06_reporting/` y 2 propias), `INTA_Bosque_Yuto_ortho.tif`, `estilos/` |
| `README_entregables.md` | El texto que se mete como `README.txt` en el zip de cesión. Se edita acá, no dentro del script |
| `referencia_metricas.json` | Los valores de referencia del pipeline y su tolerancia. Es el contrato de reproducibilidad: `verificar_reproducibilidad.py` los usa y la guía los cita. Se actualiza cuando cambia la configuración de `params.yaml` |

## Scripts — línea de comandos (ejecutar desde la raíz del repo)

| Script | Uso |
|---|---|
| `inspect_tree.py` | `uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3 [--level grupo] [--format json] [--data-dir P] [--feat-dir P] [--no-features]` |
| `filter_trees.py` | `uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 [--max-height H] [--min-points N] [--input P] [--output marca.gpkg] [--overwrite] [--format table\|csv]` |
| `site_summary.py` | `uv run --with geopandas python herramientas/scripts/site_summary.py [--level grupo\|especie] [--tiles P] [--trees P] [--output resumen.csv] [--overwrite]` |
| `compare_models.py` | `uv run python herramientas/scripts/compare_models.py --level grupo --metric macro_f1\|balanced_accuracy\|accuracy\|micro_f1 [--report P]` |
| `export_subset.py` | `uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "xmin,ymin,xmax,ymax" [--input P] --output subset.gpkg [--overwrite]` |
| `render_productos.py` | `uv run --with rasterio --with geopandas --with matplotlib python herramientas/scripts/render_productos.py --tile IA_LIDAR_Data_001_tile_001_003 --level grupo --products chm_map dsm_hillshade --output-dir visuales`, o `--list-tiles` para ver las teselas renderizables |
| `build_orthophoto.py` | `uv run --project forest_lidar_pipeline python herramientas/scripts/build_orthophoto.py [--input nube.las] [--output orto.tif] [--resolution 1.0] [--chunk-size N]` |
| `field_disagreements.py` | `uv run --project herramientas python herramientas/scripts/field_disagreements.py [--level grupo\|especie] [--max-distance M] [--only-disagreements] [--output P] [--overwrite] [--format table\|csv]`. Cruza el inventario de campo (`Arboles.shp`, 48 árboles) contra la predicción del modelo y reporta **dónde y en qué se equivocó**, para ir a revisarlo |
| `make_qgis_project.py` | PyQGIS: `herramientas/scripts/make_qgis_project.py [--output proyecto.qgs] [--ortho tif] [--copas shp] [--sin-copas]`. Tiene que correr con el intérprete de QGIS, no con el venv del proyecto |
| `render_qgis_snapshots.py` | PyQGIS: regenera las capturas del mapa que usa la wiki (`docs/assets/mapa_qgis_general.jpg`, `mapa_qgis_detalle.jpg`, `ficha_arbol_esquema.png`). También necesita el intérprete de QGIS |
| `empaquetar_entregables.py` | `uv run python herramientas/scripts/empaquetar_entregables.py [--output P] [--include-especie] [--overwrite]`. Arma el zip de cesión: reproduce la estructura de carpetas del repo para que el `.qgs` encuentre sus capas, e incluye un `README.txt` para quien no es técnico. Solo usa la biblioteca estándar |
| `verificar_reproducibilidad.py` | `uv run python herramientas/scripts/verificar_reproducibilidad.py [--referencia P] [--format table\|csv] [--output P] [--overwrite]`. Compara una corrida contra los valores de referencia de `herramientas/referencia_metricas.json` y avisa si alguna métrica se sale de la tolerancia. Sale con código 1 si hay diferencias |

Entradas por defecto: `forest_lidar_pipeline/data/06_reporting/` (requisito: correr el pipeline antes).
El formato de salida de `filter_trees.py` lo decide la extensión de `--output` (`.gpkg`,
`.geojson`, `.shp`, `.csv`); `--format` solo controla cómo se imprime en stdout. La capa del
GeoPackage siempre se llama `predictions`. Ningún script sobreescribe una salida existente sin
`--overwrite`.
`export_subset.py` usa ogr2ogr si funciona, si no cae a geopandas (`intersects`, reproyecta a EPSG:5346 si hace falta).
`compare_models.py` marca el PointNet transitorio de CPU (`macro_f1 0.0`) y lo excluye del ranking.
`inspect_tree.py` es el CLI mantenido; los `inspect_*.py` de `forest_lidar_pipeline/scripts/python/` son exploraciones de desarrollo sin cablear a DVC.
`build_orthophoto.py` es el único que no lee `data/06_reporting/`: lee la nube cruda de `data/01_raw/`, por eso
conviene invocarlo con `--project forest_lidar_pipeline` para que resuelva las dependencias de `laspy` y `rasterio`.

### `field_disagreements.py`: la coincidencia no es un accuracy

Este es el único script cuyo número se puede leer mal sin darse cuenta. Las predicciones que compara
salen de un modelo que `train_baselines` entrena *"on all labeled data for persistence"*: ya vio los 38
árboles etiquetados. Por eso la coincidencia con la etiqueta de campo da **~100%**, y ese 100% mide
memorización, no generalización. El script imprime la advertencia al lado del número y las métricas que
sí valen:

| número | valor (grupo) | qué es |
|---|---|---|
| coincidencia del script | 38/38 = 100% | memoria: el modelo entrenó con esos mismos árboles |
| cross-validation espacial | 0.705 | promedio de 3 folds, el «7 de cada 10» de la wiki |
| holdout geográfico | 0.583 | 12 árboles de una zona que el modelo nunca vio, el «6 de cada 10» |

El denominador también es fácil de malinterpretar: de los 48 árboles del inventario solo **38** son
evaluables. 8 quedaron sin match (`treeID = -1`) y 2 (el 25 y el 34) ni siquiera aparecen en
`spatial_join.csv`.

`--max-distance M` tighten el emparejamiento, pero el porcentaje que sale deja de ser comparable con el
que reporta el pipeline, y no mejora de forma monotone:

| `--max-distance` | árboles evaluados | coincide a nivel especie |
|---|---|---|
| sin filtro | 38 | 37/38 = 97% |
| 5 m | 34 | 33/34 = 97% |
| 3 m | 27 | 26/27 = 96% |
| 2 m | 20 | 19/20 = 95% |
| 1 m | 6 | 6/6 = 100% |
| 0,5 m | 3 | 3/3 = 100% |

El 100% a 1 m no es un modelo mejor: son 6 árboles, y a 0,5 m son 3. Por eso el script no filtra por
distancia salvo que se lo pidan, y avisa en el `--help` de que el resultado deja de ser comparable.

## Uso (desde la raíz del repo)

```bash
# Dónde se equivocó el modelo con lo que anotó INTA en el campo
uv run --project herramientas python herramientas/scripts/field_disagreements.py --level grupo

# Solo las discrepancias, a nivel especie, como GeoPackage para abrir en QGIS
uv run --project herramientas python herramientas/scripts/field_disagreements.py \
  --level especie --only-disagreements --output discrepancias.gpkg

# Un árbol puntual
uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3

# Filtrar para marcación/muestreo
uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 --output marca.gpkg

# Resumen por tesela
uv run --with geopandas python herramientas/scripts/site_summary.py --output resumen.csv

# Comparar modelos
uv run python herramientas/scripts/compare_models.py --level grupo --metric macro_f1

# Recorte espacial para campo
uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "4444228,7514370,4445029,7515033" --output subset.gpkg

# Paquete de cesión: un zip autocontenido con el mapa y un README para quien no es técnico
uv run python herramientas/scripts/empaquetar_entregables.py
```

## Verificar que una corrida reproduce los valores de referencia

Desde la raíz del repositorio:

```bash
uv run python herramientas/scripts/verificar_reproducibilidad.py
# o, desde forest_lidar_pipeline/
make verify
```

Compara los resultados de la corrida contra `herramientas/referencia_metricas.json`
y avisa, métrica por métrica, si alguna se sale de la tolerancia. Sale con código 1
si hay diferencias, para poder usarlo como control en un script.

Con `--data-dir` se puede verificar una corrida hecha en otra máquina:

```bash
uv run python herramientas/scripts/verificar_reproducibilidad.py \
  --data-dir /ruta/otra/forest_lidar_pipeline/data/06_reporting
```

Con `--lock` compara además el `dvc.lock` byte a byte con el de referencia, que es
la versión más estricta de la misma pregunta.

### Generar productos visuales (CHM con copas, relieve DSM)

```bash
uv run --with rasterio --with geopandas --with matplotlib python herramientas/scripts/render_productos.py \
  --tile IA_LIDAR_Data_001_tile_001_003 \
  --level grupo \
  --products chm_map dsm_hillshade \
  --output-dir visuales
```

Con las librerías opcionales el resultado mejora (cortes Fisher-Jenks en la leyenda,
escala gráfica y norte cartográfico):

```bash
uv run --with rasterio --with geopandas --with matplotlib \
  --with mapclassify --with matplotlib-scalebar --with matplotlib-map-utils \
  python herramientas/scripts/render_productos.py \
  --tile IA_LIDAR_Data_001_tile_001_003 --level grupo --output-dir visuales
```

Opciones: `--dpi` (300 por defecto), `--azimuth` / `--altitude` (dirección del sol para
el sombreado, 315°/50° por defecto), `--data-dir`, `--feat-dir`.

Teselas con datos de ejemplo (número de árboles según `species_predictions.gpkg`):
- `IA_LIDAR_Data_001_tile_001_003` (154 árboles)
- `IA_LIDAR_Data_001_tile_000_003` (66 árboles)
- `IA_LIDAR_Data_001_tile_001_004` (152 árboles)

Para ver cuáles son renderizables y cuáles no:

```bash
python herramientas/scripts/render_productos.py --list-tiles
```

No alcanza con listar `04_features/dsm/`: hay más DSM que DTM, y una tesela
sin DTM no se puede renderizar porque el CHM es la resta de los dos. El
comando informa cuántas son renderizables y muestra las que faltan.

## Tests

Las dependencias viven en `herramientas/pyproject.toml`, así que no hace falta un
`--with` por librería:

```bash
uv run --project herramientas pytest herramientas -q
```

Hay que pasarle `herramientas` explícitamente: sin ese argumento pytest también
collecta los tests del pipeline, que necesitan un entorno distinto. La mayoría
se saltean si no corriste `dvc repro` antes.

## QGIS

Mapa del bosque de Yuto con los 2442 árboles clasificados por grupo ecológico.
Son 5 capas: tres de datos del pipeline y dos que viajan en el repo.

### Paso a paso

1. **QGIS 3.44 o superior.** Con 3.28 abre igual, pero avisa que el archivo es
   más nuevo y ofrece convertirlo, que no hay que aceptar.
2. **Correr el pipeline** (solo si nunca lo corriste en este clon). Las 3 capas
   de clasificación salen de ahí:

   ```bash
   cd forest_lidar_pipeline && uv run dvc repro && cd ..
   ```

3. **Abrir el mapa** con el `.qgs`, no con el `.qgz`:

   ```bash
   open -a QGIS herramientas/qgis/INTA_Bosque_Yuto.qgs
   ```

El `.qgz` es el mismo proyecto comprimido, pero tiene rutas relativas: si lo
movés de carpeta, QGIS muestra "Invalid Data Source". El proyecto tiene que
quedarse en `herramientas/qgis/`.

Si es tu primera vez con la herramienta y venís de la parte de campo, la
[guía de onboarding](../docs/onboarding.md) tiene el paso a paso desde cero,
con capturas de lo que vas a ver en pantalla.

Si el lienzo aparece blanco o muy alejado, hacé clic derecho sobre una capa →
**Zoom to Layer**. El proyecto ya guarda su extent, pero depende de que QGIS lo
aplique como corresponde.

### Capas, de arriba hacia abajo

| # | Capa | Qué es | De dónde sale |
|---|---|---|---|
| 1 | `species_predictions` | 2442 árboles, Dominante verde / Codominante naranja | `data/06_reporting/` |
| 2 | `trees` | ápices, puntos tenues de referencia | `data/06_reporting/` |
| 3 | `tiles` | 54 teselas, contorno gris | `data/06_reporting/` |
| 4 | `copas` | 47 polígonos de copa, contorno amarillo | `data/02_external/Copa/` |
| 5 | `orthoimage` | fondo RGB desde la nube de puntos | `herramientas/qgis/` |

El orden importa: la orthoimage va al fondo porque si queda arriba tapa los
puntos. El orden queda fijo en `make_qgis_project.py`.

`orthoimage` y `copas` se leen del propio repo, así que funcionan en un clon
limpio. Las otras tres necesitan el pipeline corrido; sin eso QGIS abre las 5
capas pero avisa que 3 no se pueden cargar y el mapa sale sin los puntos de
clasificación.

### Archivos del proyecto

* `INTA_Bosque_Yuto.qgs` es el canónico (texto, versionado, se regenera).
* `INTA_Bosque_Yuto.qgz` es el comprimido. **No hay que generarlo a mano**:
  `make_qgis_project.py` lo escribe junto al `.qgs` en cada corrida, así que no
  pueden desincronizarse. Un test compara el `.qgs` dentro del `.qgz` con el del
  repositorio.
* `INTA_Bosque_Yuto_ortho.tif` es la orthoimage (1,5 MB). Está versionada a
  propósito: sale de un `.las` de 4,4 GB que no está en el repo, así que sin el
  `.tif` el proyecto no abriría en un clon nuevo.
* `estilos/dominante_codominante.qml` es la misma simbología en formato de
  estilo, para reaplicarla a otra capa. Los colores salen de
  `herramientas/scripts/_common.py` (`GRUPO_COLORS`) y son los mismos que usa el
  mapa impreso de `render_productos.py`.

### El fondo: orthoimage desde la nube

El proyecto no tiene ortomosaico fotogramétrico, así que el fondo se arma con
`INTA_Bosque_Yuto_ortho.tif`, generado desde los canales RGB de la nube cruda
(`data/01_raw/IA_LIDAR_Data_001.las`, point format 3).

```bash
uv run --project forest_lidar_pipeline python herramientas/scripts/build_orthophoto.py
```

Tarda ~40 s (131M puntos) y escribe un GeoTIFF RGB de 3 bandas, uint8, EPSG:5346,
811×681 px a 1 m, con overviews. Es una **pseudo-orthoimage, no un ortomosaico**:
no corrige geometría de cámara y no rellena huecos. Gana por celda el punto de
mayor Z, que es aproximadamente lo que vería una cámara cenital. Las celdas sin
retornos quedan como `nodata` (26% del raster) y se ven transparentes: son
claros de dosel reales, no datos faltantes.

No hace falta correrlo para ver el mapa: el TIFF está versionado (~1,5 MB) y el
proyecto lo referencia con ruta relativa. Solo si cambiás `--resolution` o
querés regenerarla.

### Regenerar el proyecto

`make_qgis_project.py` reconstruye el `.qgs` y el `.qgz` desde cero, con las 5
capas, su orden, el extent y el bloque `<mapcanvas>`. Necesita PyQGIS, que no
viene con el venv del proyecto, así que corre con el intérprete de QGIS:

```bash
A=/Applications/QGIS.app
PYTHONHOME=$A/Contents/Frameworks \
PYTHONPATH=$A/Contents/Resources/python3.11/site-packages \
DYLD_LIBRARY_PATH=$A/Contents/Frameworks \
DYLD_FRAMEWORK_PATH=$A/Contents/Frameworks \
QGIS_PREFIX_PATH=$A \
PROJ_LIB=$A/Contents/Frameworks/proj \
GDAL_DATA=$A/Contents/Frameworks/gdal \
QT_PLUGIN_PATH=$A/Contents/PlugIns \
$A/Contents/MacOS/python3.12 herramientas/scripts/make_qgis_project.py
```

La línea es larga por las variables del intérprete. Sin ellas el script avisa
"falta PyQGIS" y sale limpio, sin traceback. En Linux los paths y `Contents/` no
aplican: suele bastar `python3 herramientas/scripts/make_qgis_project.py`.

Si solo querés cambiar el extent o las capas, editá el script y volvé a
correrlo. No edites el `.qgs` a mano: la próxima regeneración lo pisa.

### Las capturas de la wiki

La guía de onboarding (`docs/onboarding.md`) muestra dos imágenes del mapa y
una de la ficha de un árbol, para que quien abre el proyecto por primera vez
sepa lo que tiene que ver en pantalla. Se regeneran con:

```bash
A=/Applications/QGIS.app
PYTHONHOME=$A/Contents/Frameworks \
PYTHONPATH=$A/Contents/Resources/python3.12/site-packages \
DYLD_LIBRARY_PATH=$A/Contents/Frameworks \
DYLD_FRAMEWORK_PATH=$A/Contents/Frameworks \
QGIS_PREFIX_PATH=$A \
PROJ_LIB=$A/Contents/Frameworks/proj \
GDAL_DATA=$A/Contents/Frameworks/gdal \
QT_PLUGIN_PATH=$A/Contents/PlugIns \
$A/Contents/MacOS/python3.12 herramientas/scripts/render_qgis_snapshots.py
```

Sale `docs/assets/mapa_qgis_general.jpg`, `mapa_qgis_detalle.jpg` y
`ficha_arbol_esquema.png`. En Linux suele bastar con
`python3 herramientas/scripts/render_qgis_snapshots.py`.

Dos detalles que no son obvios:

- El render usa el **orden del árbol de capas** del proyecto, no el de
  `mapLayers()`. Con el orden del diccionario la orthoimage queda arriba y
  tapa los 2442 puntos de clasificación: la imagen sale sin árboles.
- Los dos mapas se guardan en **JPEG**, no en PNG. El fondo es una ortofoto:
  en PNG el mismo archivo pesa 1,5 MB y en JPEG 375 KB, sin diferencia visible.

### Si algo se rompe

* **Lienzo blanco**: abrí el `.qgs` desde su directorio, no el `.qgz`, y hacé
  Zoom to Layer. Si el aviso dice que el archivo es de QGIS 3.28, estás
  abriendo una copia vieja.
* **"Invalid Data Source"**: el proyecto se movió de carpeta, o el pipeline no
  se corrió (solo afecta a las 3 capas de `data/06_reporting/`).
* **La orthoimage se ve en escala de grises**: el renderer del proyecto no está
  en multiband color. Lo define `rgb_sin_ajustar()` en el generador.
* **"falta PyQGIS"**: estás corriendo el generador con el intérprete equivocado.

## Licencia y cesión

- **Código**: MIT License
- **Documentación/Resultados**: CC BY 4.0 (CEIA FIUBA + INTA Yuto)
- **Datos crudos**: propiedad de INTA Yuto