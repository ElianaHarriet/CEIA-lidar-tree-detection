# Bloque 05: rasterización con modelo digital de terreno y de superficie

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la generación de superficies ráster reproducibles que alimentan la segmentación y el control de calidad posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Este bloque expande lo introducido en el bloque de preprocesamiento y detalla la rasterización por tesela.

Nota de lectura: este documento expande la sección de rasterización de [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md) y replica parte de sus parámetros para facilitar la consulta directa.

## Objetivos de este bloque

* generar por tesela dos superficies ráster reproducibles que alimenten segmentación y control de calidad;
* producir el *DTM*, que corresponde a *Digital Terrain Model* y describe el terreno interpolado desde puntos de suelo con clase dos;
* producir el *DSM*, que corresponde a *Digital Surface Model* y describe la envolvente superior de la nube con máximos de Z;
* dejar reportes auditables por tesela y trazabilidad de la limpieza de artefactos intermedios.

Ambas capas se calculan a resolución de 2,0 metros y se escriben en formato GeoTIFF con sistema de referencia EPSG:5346.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `scipy` para interpolación con `LinearNDInterpolator` y triangulación de Delaunay en el *DTM*, `numpy` para binning vectorizado con `np.maximum.at` en el *DSM*, `rasterio` para escritura de GeoTIFF con sistema EPSG:5346 y transformación desde el origen, y `laspy` con `lazrs` para lectura de teselas en formato `.laz`. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Etapas con DVC

Las tres etapas relevantes son:

* `generate_dtm` con salida `data/04_features/dtm/*.tif` y `data/06_reporting/dtm_report.json`;
* `generate_dsm` con salida `data/04_features/dsm/*.tif` y `data/06_reporting/dsm_report.json`;
* `cleanup_classified` con salida `data/06_reporting/cleanup_classified_report.json`.

Orden operativo:

1. el pipeline consume teselas clasificadas en `data/04_features/classified_tiles/`;
2. genera *DTM* y *DSM* por tesela;
3. ejecuta la limpieza de teselas intermedias clasificadas.

Antes de ejecutar comandos conviene verificar que `params.yaml` refleje la resolución, el método de interpolación, el valor sin dato y los umbrales de cobertura deseados.

## Modelo digital de terreno: algoritmo y criterios

Módulo: `steps/04_rasterization/generate_dtm.py`.

### Lógica principal

1. leer la tesela en formato `.laz`;
2. filtrar puntos con `classification` igual a dos, que corresponde a suelo;
3. si no alcanza `min_ground_points_per_tile`, marcar `WARNING`;
4. construir grilla regular de 2,0 metros;
5. interpolar con red irregular de triángulos mediante `LinearNDInterpolator`;
6. completar celdas sin datos con `nodata_value` en menos 9999,0;
7. calcular cobertura y emitir `WARNING` si cae por debajo del umbral.

### Parámetros relevantes

| Parámetro | Valor | Rol |
|---|---|---|
| `rasterization.resolution_m` | 2,0 | resolución de salida |
| `rasterization.interpolation_method` | `tin` | interpolación del *DTM* |
| `rasterization.min_ground_points_per_tile` | diez | mínimo de puntos de suelo |
| `rasterization.min_coverage_warning_pct` | 50,0 | umbral de cobertura |
| `rasterization.nodata_value` | menos 9999,0 | valor sin dato |

### Resultado de referencia

* estado global con `WARNING`;
* teselas con `ok` en 52, con `warning` en dos y con `error` en cero;
* teselas con *DTM* en 52.

Interpretación: las advertencias se concentran en bordes o zonas con suelo escaso y no bloquean el resto del pipeline. Plan de remediación: interpolar las dos teselas desde vecinas o completar con un vuelo complementario antes de usar el DTM en análisis que exijan cobertura total.

## Modelo digital de superficie: algoritmo y criterios

Módulo: `steps/04_rasterization/generate_dsm.py`.

### Lógica principal

1. leer la tesela en formato `.laz`;
2. asignar a cada celda la cota máxima con binning vectorizado de máximo Z;
3. identificar celdas vacías con `NaN`;
4. si `dsm_gap_fill` es verdadero, completar huecos con red irregular de triángulos;
5. calcular cobertura y marcar `WARNING` si corresponde;
6. escribir el GeoTIFF.

### Fundamento metodológico

* el máximo Z preserva ápices y borde de canopia mejor que media o mediana;
* el relleno de huecos mejora continuidad ráster para etapas que siguen;
* mantener la misma resolución del *DTM* evita inconsistencias de remuestreo.

### Parámetros relevantes

| Parámetro | Valor | Rol |
|---|---|---|
| `rasterization.resolution_m` | 2,0 | resolución de salida |
| `rasterization.dsm_gap_fill` | verdadero | completar huecos |
| `rasterization.dsm_min_points_per_tile` | diez | mínimo de puntos por tesela |
| `rasterization.min_coverage_warning_pct` | 50,0 | umbral de cobertura |

### Resultado de referencia

* estado global con `OK`;
* teselas con `ok` en 54, con `warning` en cero y con `error` en cero;
* teselas con *DSM* en 54.

## Contrato de salida

### `dtm_report.json`

Campos relevantes:

* `status.overall` y `status.tiles`;
* `summary.total_ground_points` y `summary.tiles_with_dtm`;
* `summary.interpolation_method` y `summary.resolution_m`;
* `per_tile` con `coverage_pct` y `flags`.

### `dsm_report.json`

Campos relevantes:

* `status.overall` y `status.tiles`;
* `summary.gap_fill` y `summary.tiles_with_dsm`;
* `summary.total_points` y `summary.resolution_m`;
* `per_tile` con `dsm_min`, `dsm_max` y `coverage_pct`.

### `cleanup_classified_report.json`

Campos relevantes:

* `cleanup_intermediate` con valor booleano;
* `deleted_tiles` con cantidad eliminada.

## Validación y reproducibilidad

Para validar tras la corrida se usa:

```bash
uv run dvc repro generate_dtm generate_dsm cleanup_classified
uv run dvc status
```

Criterios de aceptación:

* sin `ERROR` en `dtm_report.json` ni en `dsm_report.json`;
* `resolution_m` consistente entre ambos reportes;
* `cleanup_classified_report.json` con `deleted_tiles` coherente con la cantidad de teselas clasificadas.

Para pruebas asociadas se usa `uv run pytest tests/test_rasterization/ -q` desde `forest_lidar_pipeline/`.

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| *DTM* | IDW | suaviza en exceso el microrrelieve y cambia la forma local del terreno |
| *DTM* | kriging | mayor complejidad de ajuste para el alcance actual |
| *DSM* | media de Z | subestima altura de canopia en celdas mixtas |
| resolución | 1,0 metro | mayor ruido y costo sin mejora clara en este conjunto |
| resolución | 5,0 metros | pérdida de detalle para segmentación y métricas por árbol |

## Lecciones aprendidas

1. El control por cobertura por tesela evita propagar artefactos de borde sin frenar toda la corrida.
2. Mantener una única resolución para *DTM* y *DSM* reduce errores de alineación y de control posterior.
3. El reporte de limpieza con `cleanup_classified_report.json` resulta clave para trazabilidad de espacio en disco.

## Referencias cruzadas

* preprocesamiento y normalización con altura sobre el suelo: [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
* segmentación individual: [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
* esquemas de reportes en formato JSON: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
* código de generación del *DTM*: [../../forest_lidar_pipeline/steps/04_rasterization/generate_dtm.py](../../forest_lidar_pipeline/steps/04_rasterization/generate_dtm.py)
* código de generación del *DSM*: [../../forest_lidar_pipeline/steps/04_rasterization/generate_dsm.py](../../forest_lidar_pipeline/steps/04_rasterization/generate_dsm.py)
* limpieza de teselas clasificadas: [../../forest_lidar_pipeline/steps/cleanup_classified.py](../../forest_lidar_pipeline/steps/cleanup_classified.py)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
