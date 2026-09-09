# Bloque 01: ingesta y validación de datos

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la ingesta y la validación de los datos de entrada que sustentan todo el pipeline posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. La evaluación se realiza con validación espacial dentro del sitio y con métricas como *macro-F1*, que corresponde al promedio no ponderado de la medida *F1* por clase.

Antes de cualquier procesamiento, el pipeline debe garantizar que la nube de puntos y las etiquetas de campo compartan sistema de referencia, cobertura espacial y calidad mínima por copa. Ese contrato se establece en este bloque.

## Objetivos de este bloque

* tomar la nube de puntos cruda y las etiquetas de campo provistas por INTA Yuto y generar artefactos intermedios limpios para las etapas siguientes;
* fraccionar la nube en teselas operables sin pérdida de información;
* validar coherencia global entre archivos vectoriales y nube *LiDAR*;
* verificar consistencia local copa por copa y emitir reportes auditables por etapa.

## Origen y contexto de los datos

### Conjunto inicial y planificación de entregas

El primer conjunto de trabajo fue compartido por Martín Mosciaro el 13 de abril de 2026 vía Google Drive para pruebas preliminares. Corresponde a un vuelo *LiDAR* de bosque nativo en Yungas, Jujuy, ya clasificado y con correcciones aplicadas.

La planificación de datos futuros informada al inicio del bloque contempló:

* alrededor de 300 árboles adicionales para fin de abril;
* alrededor de 300 árboles más previstos para mayo;
* una nueva campaña de campo posible para validación posterior.

### Archivos recibidos

| Archivo | Tipo | Descripción |
|---|---|---|
| `IA LIDAR Data 001.las` | nube de puntos | *LiDAR* clasificado, cerca de 40 hectáreas, alrededor de 131 millones de puntos |
| `Copa.shp` | polígonos | 47 copas de árboles medidas a campo |
| `Arboles.shp` | puntos | 48 árboles con atributos de campo (`Arbol`, `Especie`, `Perimetro`, `Altura`, `Calidad`) |
| `chm.tif` | ráster | modelo de altura de copas |
| `dtm.tif` | ráster | modelo digital de terreno |

Sistema de referencia: EPSG:5346, que corresponde a POSGAR 2007 / Argentina Zona 4.

### Distribución de especies en `Arboles.shp`

| Especie | Cantidad |
|---|---|
| SCLO | 24 |
| CAPA | 14 |
| ASQU | seis |
| ANCO | tres |
| HAIM | uno |
| **Total** | **48** |

## Hallazgos y discrepancias del conjunto de datos

Durante la incorporación del conjunto se identificaron cuatro cuestiones relevantes para el diseño del pipeline.

### Sistema de referencia inicial incorrecto en la configuración

El archivo `params.yaml` heredado definía `ingest.crs_target` como EPSG:9266, que corresponde a Argentina Zona 6. La nube y los archivos vectoriales reales están en EPSG:5346, que corresponde a Zona 4, por lo que se corrigió la configuración antes de cualquier validación espacial.

### Columnas de identificador inconsistentes entre archivos vectoriales

El archivo `Copa.shp` identifica árboles con la columna `id`, mientras que `Arboles.shp` usa `Arbol`. Esta diferencia obligó a desacoplar la lógica de reconciliación de identificadores y a introducir una resolución explícita de columnas en el control de consistencia.

### Un árbol sin copa asociada

La reconciliación actual detecta 47 identificadores coincidentes y un registro presente en `Arboles.shp` sin polígono correspondiente en `Copa.shp` (`arboles_only_ids = ["48"]`). Este caso no bloquea el pipeline, pero deja el conjunto en estado `WARNING` a nivel global.

La inspección puntual del árbol 48 mostró además que, en la versión actual del archivo vectorial, el registro existe en `Arboles.shp` pero su geometría es nula. Por ese motivo no es posible derivar contexto espacial o *LiDAR* local a partir de ese registro sin una corrección en origen.

### El campo `Altura` no representa altura total

La comparación inicial entre métricas *LiDAR* por copa y `Arboles.Altura` produjo diferencias sistemáticas. La aclaración de INTA Yuto confirmó que `Altura` mide la altura del fuste, que corresponde al tronco hasta la primera ramificación, y no la altura total del árbol.

Consecuencias metodológicas:

* `relative_height_m` y `height_diff` se conservan como datos informativos;
* no existe validación activa por discrepancia de altura;
* las validaciones efectivas se concentran en identificadores, presencia de puntos y densidad.

## Pipeline de ingesta y validación con DVC

### Organización de etapas

El bloque se orquesta con DVC y se ejecuta desde `forest_lidar_pipeline/`. Para reproducir el flujo completo se utiliza:

```bash
uv run dvc repro
```

El flujo actual sigue el patrón de centinela:

```
tiling → eda → denoise → ingest_labels → consistency_check
```

Cada etapa produce un reporte en formato JSON como artefacto de salida de DVC. Los directorios de teselas en formato LAZ son efímeros: se generan durante la ejecución y se eliminan de forma automática cuando la etapa siguiente los consume, si `pipeline.cleanup_intermediate` es verdadero. Este diseño reduce el uso de disco sin afectar la reproducibilidad.

### Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. El principal incluye `pdal` para filtros y operaciones sobre nubes de puntos, `laspy` con `lazrs` para lectura y escritura de archivos `.las` y `.laz`, `geopandas` y `shapely` para operaciones vectoriales y sistema de referencia, `pyproj` para reproyección y `pyyaml` para configuración. El grupo de desarrollo y documentación incluye `pytest` para pruebas y `sphinx` con `myst-parser` para esta bitácora. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

### Paso uno: teselado

Módulo: `steps/01_ingestion/tiling.py`.

Problema: el archivo LAS crudo es demasiado grande para procesarlo de forma monolítica.

Solución: dividir la nube en teselas regulares de 100 por 100 metros con solape de 15 metros y guardar cada fragmento en formato `.laz` comprimido.

Resultado observado:

* alrededor de 131 millones de puntos en el LAS original;
* 54 teselas generadas en `data/01_raw_tiles/`;
* tamaño total aproximado de teselas de 1,4 gigabytes.

Salida de DVC: `data/06_reporting/tiling_report.json`.

### Paso dos: análisis exploratorio espacial

Módulo: `steps/01_ingestion/eda_spatial.py`.

Objetivo: caracterizar la calidad de las teselas antes del filtrado.

Métricas calculadas:

* densidad de puntos por tesela;
* distribución de alturas;
* rectángulo envolvente;
* cobertura espacial y banderas de calidad.

Resultado observado:

* 54 teselas analizadas;
* 46 teselas que superan los controles del análisis exploratorio;
* salida en `data/06_reporting/eda_report.json`.

### Paso tres: eliminación de ruido

Módulo: `steps/01_ingestion/denoise_data.py`.

Cada tesela se procesa con un pipeline de PDAL compuesto por:

1. `filters.outlier` con criterio estadístico y parámetros `mean_k` en ocho y `multiplier` en 3,0;
2. `filters.range` para recorte de Z en el intervalo de menos 10 a 100.

La elección de `multiplier` en 3,0 se mantuvo de forma deliberada en un valor conservador para no eliminar retornos legítimos del dosel o del sotobosque en un bosque estructuralmente irregular.

Una vez generadas las teselas limpias en `data/03_interim/cleaned_tiles/`, la etapa elimina las teselas crudas de `data/01_raw_tiles/` si `pipeline.cleanup_intermediate` es verdadero, con el fin de liberar espacio.

Salida de DVC: `data/06_reporting/denoise_report.json`.

### Paso cuatro: ingesta de etiquetas

Módulo: `steps/01_ingestion/ingest_labels.py`.

Objetivo: validar coherencia global entre archivos vectoriales y nube de puntos y producir un resumen descriptivo de las etiquetas.

Controles implementados:

* validación del sistema de referencia de `Copa` y `Arboles`;
* comparación contra el sistema esperado de la configuración;
* verificación de solape espacial global por rectángulo envolvente con el archivo LAS;
* estadísticas descriptivas de polígonos, árboles y especies.

Salidas actuales:

* estado `OK`;
* 47 polígonos de copa;
* 48 árboles con solape espacial global válido;
* reporte en `data/06_reporting/label_ingestion_report.json`.

### Paso cinco: control de consistencia por copa

Módulo: `steps/01_ingestion/consistency_check.py`.

Objetivo: verificar la consistencia copa por copa entre geometrías de campo y nube *LiDAR* ya depurada.

Validaciones activas:

| Control | Qué detecta | Impacto |
|---|---|---|
| reconciliación de identificadores | identificadores huérfanos entre `Copa` y `Arboles` | afecta el estado global del conjunto |
| copa vacía | corona con cero puntos *LiDAR* dentro del polígono | `ERROR` por árbol |
| conteo bajo de puntos | puntos dentro de copa por debajo de `min_points_per_crown` | `WARNING` por árbol |
| densidad baja | densidad por debajo de `min_density_per_crown` | `WARNING` por árbol |

Datos informativos sin marca de error:

* `relative_height_m`;
* `labeled_height`;
* `height_diff`.

Estrategia técnica:

* índice `STRtree` para consultas espaciales eficientes;
* función `contains_xy` vectorizada para punto en polígono;
* procesamiento por bloques de 500 mil puntos para controlar memoria.

Umbrales activos en `params.yaml`:

```yaml
consistency:
  min_points_per_crown: 50
  min_density_per_crown: 10.0
```

## Decisiones técnicas relevantes

### La coordenada Z ya está normalizada sobre el terreno

La nube entregada trabaja con altura sobre el terreno, que corresponde a *HeightAboveGround*. En términos prácticos, esto hace que el percentil 95 de Z sea interpretable como medida directa de altura del árbol y simplifica las etapas posteriores de extracción de características.

### Los datos crudos son inmutables

La estructura de carpetas y el pipeline se diseñaron para que cada etapa escriba en su propio directorio de salida. El archivo LAS original y los archivos vectoriales de entrada no se modifican.

### La validación global y la validación por copa son dos problemas distintos

El módulo `ingest_labels.py` resuelve coherencia global de archivos, con sistema de referencia, solape y estadísticas. El módulo `consistency_check.py` resuelve validación local por copa. La separación evitó mezclar controles baratos y globales con controles costosos y geométricamente precisos.

### La discrepancia de altura se documenta y no se trata como error

Tras la aclaración de INTA Yuto, la altura *LiDAR* y la altura de fuste dejaron de ser comparables como criterio de validación automática. Este ajuste simplificó el pipeline y eliminó advertencias sin sustento.

## Resultados actuales del bloque

Con la versión actual de `main`, el estado del bloque de ingesta es:

| Métrica | Valor |
|---|---|
| LAS crudo | alrededor de 131 millones de puntos |
| Teselas generadas | 54 |
| Teselas que superan el análisis exploratorio | 46 de 54 |
| Polígonos de copa | 47 |
| Árboles en archivo vectorial de campo | 48 |
| Identificadores reconciliados | 47 |
| `copa_only_ids` | cero |
| `arboles_only_ids` | uno, con valor 48 |
| Copas vacías | cero |
| Copas con conteo bajo de puntos | cero |
| Copas con densidad baja | cero |
| Estado por árbol | 100 por ciento `OK` |
| Estado del conjunto | `WARNING` por un árbol huérfano |

Interpretación: la calidad copa a *LiDAR* de las 47 copas evaluables es buena y la única advertencia global remanente corresponde a una discrepancia de etiquetado y geometría en el registro 48.

## Preguntas y límites abiertos

* ¿Qué patrón espacial comparten las ocho teselas que no superan el análisis exploratorio?
* ¿El registro 48 será corregido o reemplazado en futuras entregas del archivo vectorial?
* ¿La llegada de nuevas tandas de datos de campo requerirá recalibrar umbrales de consistencia o solo ampliar el universo etiquetado?

## Tickets relacionados

| Ticket | Nombre | Estado |
|---|---|---|
| [86adb56we](https://app.clickup.com/t/86adb56we) | script de ingesta y validación *LiDAR*, HU1 | cerrado |
| [86adb56wn](https://app.clickup.com/t/86adb56wn) | controles de consistencia etiquetas a *LiDAR*, HU1 | implementado y fusionado |
| [86adb56xe](https://app.clickup.com/t/86adb56xe) | redacción de metodología de ingesta de datos | en progreso |

## Referencias de código

| Módulo | Ruta |
|---|---|
| teselado | [steps/01_ingestion/tiling.py](../../forest_lidar_pipeline/steps/01_ingestion/tiling.py) |
| análisis exploratorio espacial | [steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py) |
| eliminación de ruido | [steps/01_ingestion/denoise_data.py](../../forest_lidar_pipeline/steps/01_ingestion/denoise_data.py) |
| ingesta de etiquetas | [steps/01_ingestion/ingest_labels.py](../../forest_lidar_pipeline/steps/01_ingestion/ingest_labels.py) |
| consistencia | [steps/01_ingestion/consistency_check.py](../../forest_lidar_pipeline/steps/01_ingestion/consistency_check.py) |
| pipeline con DVC | [forest_lidar_pipeline/dvc.yaml](../../forest_lidar_pipeline/dvc.yaml) |
| parámetros | [forest_lidar_pipeline/params.yaml](../../forest_lidar_pipeline/params.yaml) |
| pruebas | [tests/test_ingestion/](../../forest_lidar_pipeline/tests/test_ingestion/) |

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| tamaño de tesela | 50 por 50 metros, 200 por 200 metros | 100 por 100 metros equilibra memoria y paralelismo |
| solape | cero metros, 30 metros | 15 metros cubre mejor copas de borde sin sobredimensionar duplicados |
| eliminación de ruido | filtros más agresivos | riesgo de eliminar retornos válidos de dosel y sotobosque |

## Lecciones aprendidas

1. El solape resulta crítico para evitar árboles partidos y falsos negativos en bordes.
2. Validar el sistema de referencia al inicio evita errores costosos de detectar en etapas tardías.
3. Contar con reportes en formato JSON por etapa reduce de forma significativa el tiempo de diagnóstico.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
