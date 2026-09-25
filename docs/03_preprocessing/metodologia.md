# Bloque 03: normalización de alturas y auditoría de base de suelo

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la normalización de alturas y la auditoría previa de la base de suelo que habilitan la rasterización y la segmentación posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Para que los rasgos de altura sean comparables entre teselas, cada punto debe expresarse como altura sobre el suelo local.

En este bloque se generan dos artefactos ráster y un conjunto de teselas normalizadas que sirven como contrato para la segmentación y la extracción de características: el *DTM*, que corresponde a *Digital Terrain Model* y describe la superficie del terreno; el *DSM*, que corresponde a *Digital Surface Model* y describe la envolvente superior de la nube; y las teselas normalizadas con altura sobre el suelo, que corresponde a *HeightAboveGround*.

## Objetivos de este bloque

* contar con una referencia del terreno mediante el *DTM* para calcular alturas relativas;
* contar con la cota superior de la vegetación mediante el *DSM* para derivar el modelo de altura de copas en etapas posteriores;
* expresar cada punto como altura sobre el suelo local para que los rasgos de altura sean comparables entre teselas;
* dejar reportes auditables por tesela con estado `OK`, `WARNING` o `ERROR`.

## Contexto y decisiones metodológicas

Tras la clasificación del bloque anterior, las teselas en `data/04_features/classified_tiles/` contienen puntos con clase ASPRS asignada pero en coordenadas absolutas. Para el modelado de detección de árboles resulta necesario normalizar y rasterizar con criterios reproducibles.

Se tomaron las siguientes decisiones:

| Decisión | Alternativa descartada | Razón |
|---|---|---|
| *DTM* por red irregular de triángulos con interpolación de Delaunay | IDW, kriging | estándar en literatura forestal y robusto ante distribución irregular de puntos de suelo |
| *DSM* por binning de máximo Z vectorizado con relleno por red irregular | IDW sobre todos los puntos | captura la envolvente superior sin distorsión y con costo lineal mediante `np.maximum.at` |
| altura sobre el suelo con `filters.hag_nn` de PDAL | substracción directa del *DTM* | interpolación local por vecinos, más robusta ante microtopografía |
| resolución de 2,0 metros | 0,5 metros, 1,0 metro | coherente con la densidad del conjunto y evita sobreajuste al ruido del sensor |
| sistema de referencia EPSG:5346 | WGS84 | sistema de origen del conjunto, que corresponde a POSGAR 2007 / Argentina Zona 4 |

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `pdal` para el filtro `hag_nn`, `laspy` con `lazrs` para lectura y escritura de archivos `.laz`, `scipy` para interpolación con `LinearNDInterpolator` y triangulación de Delaunay, `numpy` para métricas vectorizadas, `rasterio` para escritura de GeoTIFF y `geopandas` para manejo de sistema de referencia. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Pipeline con DVC

Las cinco etapas se orquestan con DVC desde `forest_lidar_pipeline/`. Antes de ejecutar comandos conviene verificar que los parámetros de `params.yaml` reflejen el sistema de referencia, la resolución y los umbrales deseados, ya que esas cinco etapas comparten la misma configuración.

Para ejecutar etapas individuales:

```bash
uv run dvc repro check_ground_baseline
uv run dvc repro normalize_heights
uv run dvc repro generate_dtm
uv run dvc repro generate_dsm
uv run dvc repro cleanup_classified
```

Para la cadena completa:

```bash
uv run dvc repro
```

### Flujo de datos con patrón de centinela

Los directorios de teselas LAZ clasificadas en `data/04_features/classified_tiles/` no se versionan de forma directa con DVC. En su lugar se usan reportes en formato JSON como centinelas para ordenar el grafo: `classification_report.json` habilita `check_ground_baseline` y `ground_baseline_report.json` habilita `normalize_heights`. Una vez que `normalize_heights`, `generate_dtm` y `generate_dsm` finalizan, la etapa `cleanup_classified` elimina las teselas del disco para liberar espacio.

```
data/06_reporting/classification_report.json  como centinela
        │
        ├──▶ check_ground_baseline ─▶ data/06_reporting/ground_baseline_report.json
        │
        │                            como centinela
        │                                     │
        │                                     └──▶ normalize_heights ──▶ data/04_features/normalized_tiles/
        │                                                                data/06_reporting/normalization_report.json
        │
        ├──▶ generate_dtm ──────▶ data/04_features/dtm/
        │                         data/06_reporting/dtm_report.json
        │
        ├──▶ generate_dsm ──────▶ data/04_features/dsm/
        │                         data/06_reporting/dsm_report.json
        │
        └──▶ cleanup_classified tras normalización, DTM y DSM
                                  data/06_reporting/cleanup_classified_report.json
                                  con eliminación de data/04_features/classified_tiles/
```

## Etapa uno: auditoría de base de suelo

Módulo: `steps/03_normalization/check_ground_baseline.py`.

Esta etapa precede a la normalización como centinela de DVC. Extrae estadísticas de Z de los puntos de suelo con clase dos de cada tesela clasificada y registra la decisión de normalización, con valores `already_normalized` o `needs_normalization`, en `data/06_reporting/ground_baseline_report.json`.

Si alguna tesela requiere normalización, `normalize_heights` fuerza PDAL para todas las teselas del conjunto y garantiza uniformidad.

### Métricas por tesela

| Campo | Descripción |
|---|---|
| `z_median`, `z_std` | mediana y desvío estándar de Z de puntos de suelo |
| `z_p5`, `z_p50`, `z_p95`, `z_p99` | percentiles del perfil vertical de suelo |
| `abs_z_p95` | percentil 95 del valor absoluto de Z como indicador de desplazamiento vertical |
| `decision` | `already_normalized`, `needs_normalization`, `no_ground_points` o `empty_tile` |
| `justification` | texto con los valores concretos que motivaron la decisión, por ejemplo `abs_z_p95=0,190 ≤ 1,500 AND z_std=0,085 ≤ 2,000` |

Criterio de decisión: `abs_z_p95 ≤ 1,5` y `z_std ≤ 2,0` implican `already_normalized`.

## Etapa dos: normalización de alturas con altura sobre el suelo

Módulo: `steps/03_normalization/normalize_heights.py`.

### Algoritmo

Para cada tesela `.laz` de entrada se sigue este orden:

1. verificar que la tesela no esté vacía;
2. si `preprocess.normalize_height` es falso, hacer pasaje directo y copiar la tesela sin procesar;
3. verificar presencia de puntos de la clase de suelo configurada, por defecto clase dos, y emitir `WARNING` con `no_ground_points` si no hay;
4. si `preprocess.auto_detect_normalized_baseline` es verdadero y no fue forzado a falso por la decisión global, estimar métricas rápidas solo sobre puntos de clase de suelo con `abs_p95` y `z_std` y, si cumple los umbrales, marcar `already_normalized_autodetected` y hacer pasaje directo sin ejecutar PDAL;
5. ejecutar el pipeline de PDAL cuando no aplique el pasaje directo con el filtro `filters.hag_nn` y parámetro `count` en ocho, que interpola la altura del suelo en cada punto con sus ocho vecinos más cercanos de clase dos y añade la dimensión `HeightAboveGround`;
6. leer la dimensión `HeightAboveGround` del archivo LAZ resultante;
7. si el mínimo de altura sobre el suelo está por debajo de menos 2,5 metros, emitir `WARNING` con `hag_min_below_threshold`;
8. si la dimensión no existe, marcar `ERROR` con `missing_hag_dimension` y eliminar el artefacto.

Decisión global previa al procesamiento: el módulo lee `ground_baseline_report.json`. Si `tiles_needs_normalization` es mayor que cero, deshabilita `auto_detect_normalized_baseline` para todas las teselas y fuerza PDAL en el conjunto completo, con el fin de evitar mezcla entre teselas normalizadas y no normalizadas.

Si el reporte de base está corrupto o trae `tiles_needs_normalization` con tipo inválido, la etapa falla con error explícito para evitar trazas ambiguas y facilitar diagnóstico operativo.

### Parámetros relevantes en `params.yaml`

| Parámetro | Valor | Descripción |
|---|---|---|
| `preprocess.normalize_height` | verdadero | si es falso, hace pasaje directo sin procesamiento |
| `preprocess.auto_detect_normalized_baseline` | verdadero | si es verdadero, intenta detectar teselas ya normalizadas y evita renormalización |
| `preprocess.autodetect_abs_hag_p95_max` | 1,5 | umbral máximo de percentil 95 del valor absoluto de Z para considerar base ya normalizada |
| `preprocess.autodetect_z_std_max` | 2,0 | umbral máximo de desvío estándar de Z para autodetección |
| `preprocess.hag_neighbors` | ocho | vecinos de suelo para la interpolación de altura sobre el suelo |
| `preprocess.hag_min_warning_threshold` | menos 2,5 | umbral de altura mínima sobre el suelo para advertencia |
| `classification.ground_class` | dos | clase ASPRS que define puntos de suelo |

### Resultado observado

| Estado | Teselas |
|---|---|
| `OK` | 44 |
| `WARNING` | diez |
| `ERROR` | cero |

Las diez advertencias corresponden a teselas con ruido de clasificación en zonas de borde con altura sobre el suelo por debajo de menos 2,5 metros y no impiden el uso de las teselas normalizadas en etapas siguientes.

## Etapa tres: modelo digital de terreno

Módulo: `steps/04_rasterization/generate_dtm.py`.

### Algoritmo

Para cada tesela `.laz` clasificada:

1. extraer puntos de clase dos, que corresponde a suelo;
2. verificar mínimo de puntos de suelo con `min_ground_points_per_tile` en diez y emitir `WARNING` si no alcanza;
3. construir grilla regular de 2,0 metros sobre la extensión de la tesela;
4. interpolar con `scipy.interpolate.LinearNDInterpolator` mediante triangulación de Delaunay sobre los puntos de suelo;
5. rellenar celdas vacías fuera del casco convexo con valor `nodata` en menos 9999,0;
6. calcular cobertura válida y emitir `WARNING` con `low_raster_coverage` si queda por debajo de 50 por ciento de celdas con valor;
7. escribir GeoTIFF con `rasterio`, sistema EPSG:5346 y transformación desde el origen.

### Parámetros relevantes

| Parámetro | Valor | Descripción |
|---|---|---|
| `rasterization.resolution_m` | 2,0 | resolución de la grilla de salida en metros |
| `rasterization.interpolation_method` | `tin` | método con red irregular de triángulos vía Delaunay |
| `rasterization.crs` | `EPSG:5346` | sistema de referencia del GeoTIFF de salida |
| `rasterization.nodata_value` | menos 9999,0 | valor para celdas sin datos |
| `rasterization.min_ground_points_per_tile` | diez | mínimo de puntos de suelo para procesamiento |
| `rasterization.min_coverage_warning_pct` | 50,0 | umbral de cobertura para advertencia |

### Resultado observado

| Estado | Teselas |
|---|---|
| `OK` | 52 |
| `WARNING` | dos |
| `ERROR` | cero |

Las dos advertencias corresponden a teselas de borde con escasos puntos de suelo y no bloquean el uso del *DTM*.

## Etapa cuatro: modelo digital de superficie

Módulo: `steps/04_rasterization/generate_dsm.py`.

### Algoritmo

Para cada tesela `.laz`:

1. verificar mínimo de puntos totales con `dsm_min_points_per_tile` en diez;
2. aplicar binning de máximo Z vectorizado y asignar a cada celda de la grilla el máximo Z de todos los puntos que caen en ella, con implementación lineal sin bucles en Python mediante `np.maximum.at`;
3. si `rasterization.dsm_gap_fill` es verdadero y hay celdas vacías, rellenar con red irregular sobre centroides de celdas válidas;
4. calcular cobertura y emitir `WARNING` con `low_raster_coverage` si queda por debajo de 50 por ciento;
5. escribir GeoTIFF con los mismos parámetros que el *DTM*.

### Parámetros relevantes

| Parámetro | Valor | Descripción |
|---|---|---|
| `rasterization.resolution_m` | 2,0 | resolución de la grilla en metros |
| `rasterization.dsm_gap_fill` | verdadero | rellenar celdas vacías con red irregular |
| `rasterization.dsm_min_points_per_tile` | diez | mínimo de puntos para procesar la tesela |
| `rasterization.min_coverage_warning_pct` | 50,0 | umbral de cobertura para advertencia |

### Resultado observado

| Estado | Teselas |
|---|---|
| `OK` | 54 |
| `WARNING` | cero |
| `ERROR` | cero |

Cobertura total con 214,2 millones de puntos procesados.

## Etapa cinco: limpieza de teselas clasificadas

Módulo: `steps/cleanup_classified.py`.

Después de que `normalize_heights`, `generate_dtm` y `generate_dsm` completan con éxito, esta etapa elimina todos los archivos `.laz` de `data/04_features/classified_tiles/` para liberar espacio en disco. El comportamiento depende de `pipeline.cleanup_intermediate` con valor verdadero.

Si el directorio no existe o ya fue limpiado, la etapa termina sin error. El reporte `cleanup_classified_report.json` registra cuántos archivos fueron eliminados.

## Reproducibilidad

Para ejecutar las tres etapas principales y verificar el estado se usa:

```bash
uv run dvc repro normalize_heights generate_dtm generate_dsm
uv run pytest tests/test_normalization/ tests/test_rasterization/ -q
uv run dvc status
```

Criterio de consistencia: el pipeline queda en estado `Data and pipelines are up to date`, los reportes en formato JSON quedan disponibles con `normalization_report.json`, `dtm_report.json` y `dsm_report.json`, y todas las teselas quedan con estado `OK` o `WARNING` sin `ERROR`.

Cobertura de pruebas: 168 pruebas con 87 por ciento de cobertura de código.

## Nota técnica sobre autodetección de base ya normalizada

Problema inicial: `check_ground_baseline` usaba solo clase dos, mientras que la detección interna de `normalize_heights` usaba todos los valores Z de la tesela.

Solución adoptada: usar solo clase dos en ambos módulos, ya que la normalización con altura sobre el suelo depende de una base de suelo consistente y mezclar puntos de vegetación introduce ruido en la decisión.

Implementación: la función interna de autodetección ahora recibe clasificaciones y clase de suelo, filtra por igualdad con la clase de suelo y luego calcula `abs_p95` y `z_std` con umbrales en `abs_p95 ≤ 1,5` y `z_std ≤ 2,0`, con registro que incluye clase de suelo, métricas y conteo de puntos usados.

Desvío documentado respecto del Charter: el plan pedía T = ±0,10 m (ajustable a ±0,20 m) sobre la mediana de suelo. En la práctica se verificó el equivalente (`z_median` 0,0 en 54/54 en `ground_baseline_report.json`, dentro de ±0,10) y se agregaron dos compuertas de dispersión (`abs_p95`, `z_std`) más exigentes que la mediana sola para teselas de borde.

Mapeo de campos entre reportes:

| Reporte | Campo | Descripción |
|---|---|---|
| `ground_baseline_report.json` | `n_ground` | puntos de clase dos usados en la base |
| `normalization_report.json` | `autodetect_n_ground` | puntos de clase dos usados en autodetección |

Ambos campos representan la misma población de clase dos sobre la misma tesela. El prefijo `autodetect` indica que pertenece al módulo de normalización y solo aparece en teselas donde `auto_detect_normalized_baseline` es verdadero.

## Alcance y límites

Incluido en este bloque:

* normalización con altura sobre el suelo de todas las teselas clasificadas;
* autodetección de teselas ya normalizadas para evitar renormalización innecesaria;
* generación de *DTM* y *DSM* por tesela a 2,0 metros de resolución;
* reportes auditables por tesela con estado `OK`, `WARNING` o `ERROR`;
* conmutador de normalización con `normalize_height` en falso para conjuntos ya normalizados;
* limpieza automática de teselas clasificadas intermedias tras completar las tres etapas.

Fuera de alcance y previsto para etapas futuras:

* generación del modelo de altura de copas con *DSM* menos *DTM*;
* segmentación de copas y extracción de características por árbol.

## Referencias cruzadas

* rasterización detallada: [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
* segmentación individual: [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
* esquemas de reportes en formato JSON: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
