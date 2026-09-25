# Bloque 07: extracción de características estructurales y espectrales

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la extracción de características por árbol que alimenta la clasificación taxonómica posterior. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Tras segmentar 2442 árboles individuales, este bloque calcula variables estructurales derivadas de la geometría tridimensional y variables espectrales derivadas del color RGB capturado por el sensor.

Para facilitar la lectura no técnica: las características estructurales describen la forma de la copa con altura, volumen, densidad y retornos *LiDAR*; las espectrales describen el color con medias y cocientes entre canales e índices de vegetación; y el control de calidad mide la proporción de valores faltantes por variable.

## Objetivos de este bloque

* calcular un conjunto de variables estructurales por árbol a partir de teselas segmentadas con `treeID` y altura sobre el suelo y del registro vectorial `trees.gpkg`;
* incorporar variables espectrales RGB por árbol sin perder la trazabilidad de las estructurales;
* dejar diccionario de variables, control de calidad y tablas listas para modelado tabular.

## Etapas con DVC

### HU5 con estructurales

Etapa `extract_features` con salidas `data/04_features/tree_features.parquet`, `data/04_features/tree_features.csv`, `data/06_reporting/features_dictionary.yaml` y `data/06_reporting/features_qc_report.json`.

Orden operativo:

1. consume teselas deduplicadas de `data/04_features/segmented_tiles_dedup/`;
2. consume el registro vectorial `data/06_reporting/trees.gpkg`;
3. procesa cada tesela por separado con paralelismo configurable vía `n_jobs`;
4. fusiona características por árbol con datos base del GeoPackage;
5. genera control de calidad y diccionario de variables.

### HU6 con espectrales RGB

Etapa `integrate_rgb` con salidas `data/04_features/tree_features_with_rgb.parquet` y `data/06_reporting/rgb_qc_report.json`.

Orden operativo:

1. lee características existentes de `tree_features.parquet`;
2. lee teselas deduplicadas de `data/04_features/segmented_tiles_dedup/`;
3. por cada tesela extrae valores `red`, `green` y `blue` de 16 bits nativos del archivo LAS y los agrupa por `treeID`;
4. calcula estadísticos RGB por árbol con media, desvío, percentiles y cocientes;
5. fusiona características RGB con la tabla base y escribe el archivo Parquet con el reporte de calidad.

Antes de ejecutar comandos conviene verificar que `params.yaml` refleje el tamaño de vóxel, los percentiles y los umbrales deseados para ambos grupos de variables.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `laspy` con `lazrs` para lectura por bloques de archivos `.laz`, `numpy` y `scipy` para percentiles, momentos y correlaciones, `pyarrow` para lectura y escritura de Parquet, `geopandas` y `shapely` para áreas y envolventes, `scikit-learn` para métricas auxiliares y `pyyaml` para el diccionario. El grupo de desarrollo incluye `pytest` para pruebas en `tests/04_features/test_feature_computations.py`. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Algoritmo con HU5 y variables estructurales

Módulos: `steps/07_features/extract_features.py` y `steps/07_features/feature_computations.py`.

### Flujo de procesamiento

1. carga del registro de árboles con lectura de `trees.gpkg` en capas `apices` y `crowns` para obtener `treeID`, `height_m`, `crown_area_m2`, `n_points` y geometría de copa;
2. lectura por bloques de teselas LAZ con iteración por `laspy.chunk_iterator` y extracción de `treeID`, `HeightAboveGround`, `intensity`, `return_number` y `number_of_returns`;
3. agrupación por árbol con filtro de puntos con `treeID` distinto de menos uno y agrupación por identificador;
4. cómputo de características por árbol mediante las funciones de `feature_computations.py`;
5. fusión con el GeoPackage y combinación de características calculadas con datos base del registro vectorial;
6. control de calidad con cálculo de tasa de valores faltantes por variable y emisión de `WARNING` si supera dos por ciento;
7. exportación con escritura de Parquet, CSV, diccionario en YAML y reporte de calidad en JSON.

### Funciones de cómputo

| Función | Variables | Descripción |
|---|---|---|
| `compute_crown_volume_voxel` | `crown_volume_m3` | volumen tridimensional de copa por voxelización con vóxel de 0,5 metros |
| `compute_height_percentiles` | `h_p10`, `h_p25`, `h_p50`, `h_p75`, `h_p90`, `h_p95` | percentiles de la distribución de altura |
| `compute_vertical_stats` | `h_mean`, `h_std`, `h_skew`, `h_kurt`, `h_cv` | estadísticos de distribución vertical |
| `compute_hw_ratio` | `hw_ratio` | relación altura sobre raíz cuadrada de área de copa como esbeltez |
| `compute_elongation` | `crown_elongation` | relación de ejes de componentes principales mayor sobre menor de proyección XY de copa |
| `compute_solidity` | `crown_solidity` | área de copa sobre área de envolvente convexa de puntos como compacidad |
| `compute_intensity_stats` | `intensity_mean`, `intensity_std`, `intensity_cv` | estadísticos de intensidad de retorno *LiDAR* |
| `compute_return_stats` | `return_penetration_ratio`, `mean_return_number` | métricas de penetración de copa con retornos múltiples |
| `compute_crown_asymmetry` | `crown_asymmetry` | magnitud del tercer momento estandarizado en plano XY como asimetría horizontal |
| `compute_crown_eccentricity` | `crown_eccentricity` | distancia normalizada entre centroide y ápice sobre radio equivalente como desplazamiento del ápice |

### Variables base desde el GeoPackage

| Variable | Descripción | Unidad |
|---|---|---|
| `treeID` | identificador único de árbol | entero |
| `height_m` | altura máxima sobre el suelo del ápice | metros |
| `crown_area_m2` | área bidimensional de envolvente convexa de proyección de copa | metros cuadrados |
| `n_points` | total de puntos *LiDAR* asignados al árbol | entero |
| `point_density_2d` | puntos por metro cuadrado de área de copa | puntos por metro cuadrado |
| `point_density_3d` | puntos por metro cúbico de volumen de copa | puntos por metro cúbico |

## Parámetros

| Parámetro | Valor por defecto | Rol |
|---|---|---|
| `features.voxel_size_m` | 0,5 | tamaño de vóxel para volumen de copa en metros |
| `features.height_percentiles` | [10, 25, 50, 75, 90, 95] | percentiles de altura a calcular |
| `features.min_points_per_tree` | 20 | umbral mínimo de puntos por árbol, solo informativo |
| `features.n_jobs` | uno | cantidad de procesos paralelos, con uno para secuencial |
| `features.rgb.enable` | verdadero | activa o desactiva extracción RGB |
| `features.rgb.scale_8bit` | verdadero | normaliza de 16 bits a ocho bits con división por 256 |
| `features.rgb.brightness_threshold` | 0,5 | umbral de brillo normalizado entre cero y uno para clasificar puntos soleados y sombreados |
| `features.rgb.percentiles` | [10, 25, 50, 75, 90, 95] | percentiles RGB a calcular |

## Algoritmo con HU6 y variables espectrales RGB

Módulos: `steps/07_features/rgb_integration.py` y `steps/07_features/feature_computations.py` con `compute_rgb_stats`.

### Fundamento

Cada punto *LiDAR* en el archivo LAS crudo con formato tres contiene valores `red`, `green` y `blue` en 16 bits entre cero y 65535, capturados por el sensor durante el vuelo. La etapa `integrate_rgb` extrae esos valores por árbol y los normaliza a ocho bits entre cero y 255 con división por 256.

### Flujo de procesamiento

1. carga de características existentes con lectura de `tree_features.parquet` para obtener `treeID` y datos base;
2. lectura por bloques de teselas LAZ con `laspy.open` y extracción de `red`, `green`, `blue` y `treeID`;
3. agrupación por árbol con filtro de puntos con `treeID` distinto de menos uno;
4. cómputo de estadísticos RGB por árbol con media, desvío, mediana, percentiles y cocientes entre canales;
5. fusión con la tabla estructural mediante `treeID` con unión por la izquierda;
6. control de calidad con cálculo de tasa de valores nulos por columna y reporte por canal;
7. exportación con escritura de `tree_features_with_rgb.parquet` con 113 columnas y `rgb_qc_report.json`.

### Funciones de cómputo

| Función | Variables | Descripción |
|---|---|---|
| `compute_rgb_stats` | `mean_*`, `std_*`, `median_*`, `p10_*` a `p95_*`, `ratio_rg`, `ratio_rb`, `ratio_gb` | estadísticos RGB en ocho bits por árbol |
| `compute_vegetation_indices` | `gli`, `vari`, `exg`, `exgr`, `ndi`, `tgi`, `rgbvi`, `veg` | índices de vegetación visibles |
| `compute_normalized_rgb` | `r_norm`, `g_norm`, `b_norm`, `brightness`, `saturation_mean`, `saturation_std` | RGB normalizado e invariante a brillo |
| `compute_spectral_texture` | `skew_r`, `kurt_r`, `range_r` y correlaciones entre canales | textura espectral intra copa |
| `compute_apex_rgb` | `apex_r`, `apex_g`, `apex_b` | RGB en el punto más alto del árbol |
| `compute_vertical_rgb` | `upper_r`, `lower_r`, `gradient_r` y equivalentes en verde y azul | RGB estratificado verticalmente por mitad superior e inferior |
| `compute_sunlit_shaded` | `sunlit_fraction`, medias por clase soleada y sombreada | clasificación por brillo con RGB separado por clase |
| `compute_spectral_correlations` | `corr_hag_r`, `corr_intensity_r` y equivalentes | correlaciones RGB con altura e intensidad |
| `compute_crown_base` | `crown_base_height`, `ground_fraction_under_crown` | altura de base de copa y fracción de suelo bajo la copa |
| `compute_scan_features` | `intensity_corrected_mean` | intensidad corregida por ángulo de escaneo |

### Variables RGB con 84 características en total

#### Base con 30 características

| Variable | Descripción | Unidad |
|---|---|---|
| `mean_r`, `mean_g`, `mean_b` | media del canal por árbol | ocho bits entre cero y 255 |
| `std_r`, `std_g`, `std_b` | desvío estándar intra copa | ocho bits |
| `median_r`, `median_g`, `median_b` | mediana del canal | ocho bits |
| `p10_r` a `p95_r` y equivalentes en verde y azul | percentiles 10 a 95 por canal | ocho bits |
| `ratio_rg`, `ratio_rb`, `ratio_gb` | cocientes entre canales | adimensional |

#### Índices de vegetación con ocho características

| Variable | Descripción | Fórmula |
|---|---|---|
| `gli` | índice de hoja verde | media de (2G menos R menos B) sobre (2G más R más B) |
| `vari` | índice visible resistente a atmósfera | media de (G menos R) sobre (G más R menos B) |
| `exg` | exceso de verde | media de 2G menos R menos B |
| `exgr` | exceso de verde menos exceso de rojo | media de ExG menos (1,4R menos G) |
| `ndi` | índice de diferencia normalizada | media de (G menos R) sobre (G más R) |
| `tgi` | índice triangular de verdor | media de menos 0,5 por ((R menos B)(R menos G) menos (R menos B)(G menos B)) |
| `rgbvi` | índice de vegetación RGB | media de (G al cuadrado menos RB) sobre (G al cuadrado más RB) |
| `veg` | índice vegetativo | media de G sobre (R elevado a 0,667 por B elevado a 0,333) |

#### RGB normalizado con seis características

| Variable | Descripción | Unidad |
|---|---|---|
| `r_norm`, `g_norm`, `b_norm` | reflectancia normalizada R sobre (R más G más B) | adimensional |
| `brightness` | brillo medio (R más G más B) sobre tres | ocho bits |
| `saturation_mean`, `saturation_std` | saturación media y desvío con máximo menos mínimo de RGB | ocho bits |

#### Textura espectral con 12 características

| Variable | Descripción |
|---|---|
| `skew_r`, `skew_g`, `skew_b` | asimetría de la distribución espectral por canal |
| `kurt_r`, `kurt_g`, `kurt_b` | curtosis de la distribución espectral por canal |
| `range_r`, `range_g`, `range_b` | rango entre máximo y mínimo del canal dentro de la copa |
| `corr_rg`, `corr_rb`, `corr_gb` | correlación de Pearson entre pares de canales |

#### RGB del ápice con tres características

| Variable | Descripción |
|---|---|
| `apex_r`, `apex_g`, `apex_b` | valor RGB en el punto más alto del árbol |

#### Estratificación vertical con nueve características

| Variable | Descripción |
|---|---|
| `upper_r`, `upper_g`, `upper_b` | media del canal en la mitad superior de la copa |
| `lower_r`, `lower_g`, `lower_b` | media del canal en la mitad inferior de la copa |
| `gradient_r`, `gradient_g`, `gradient_b` | diferencia entre mitad superior e inferior como gradiente vertical |

#### Soleado y sombreado con siete características

| Variable | Descripción |
|---|---|
| `sunlit_fraction` | fracción de puntos clasificados como soleados |
| `sunlit_r`, `sunlit_g`, `sunlit_b` con sufijo `_mean` | media del canal en puntos soleados |
| `shaded_r`, `shaded_g`, `shaded_b` con sufijo `_mean` | media del canal en puntos sombreados |

#### Correlaciones espectrales y estructurales con seis características

| Variable | Descripción |
|---|---|
| `corr_hag_r`, `corr_hag_g`, `corr_hag_b` | correlación RGB con altura sobre el suelo |
| `corr_intensity_r`, `corr_intensity_g`, `corr_intensity_b` | correlación RGB con intensidad *LiDAR* |

#### Base de copa con dos características

| Variable | Descripción | Unidad |
|---|---|---|
| `crown_base_height` | altura mínima de puntos de vegetación como base de copa | metros |
| `ground_fraction_under_crown` | fracción de puntos de clase suelo bajo la copa | adimensional |

#### Ángulo de escaneo con una característica

| Variable | Descripción |
|---|---|
| `intensity_corrected_mean` | intensidad media corregida por ángulo de escaneo |

### Preservación de datos RGB en el pipeline

El archivo LAS crudo tiene formato tres con RGB nativo. El RGB se perdía en dos puntos del pipeline histórico: en teselado con `steps/01_ingestion/tiling.py` que convertía de formato tres a seis sin RGB y que se corrigió a formato siete; y en eliminación de ruido con `steps/01_ingestion/denoise_data.py` con PDAL sin `extra_dims` en `all` que descartaba dimensiones extra y que se corrigió al agregar `extra_dims` en `all`.

Tras la corrección, 2442 de 2442 árboles tienen características RGB válidas con tasa de valores nulos de 0,12 por ciento y estado `OK` por debajo del umbral de dos por ciento.

## Diccionario de variables

El archivo `data/06_reporting/features_dictionary.yaml` publica el esquema con nombre, unidad, rango esperado y descripción para cada variable estructural extraída.

Campos por variable:

* `description` con definición conceptual;
* `unit` con unidad de medida;
* `range` con rango esperado entre mínimo y máximo;
* `source` con origen en `segmentation` desde `trees.gpkg` o en `feature_extraction`;
* `formula` opcional con fórmula de cálculo;
* `params` opcional con parámetros usados.

Ver referencia completa en `docs/reporting/outputs_reference.md` en la sección 19.

## Control de calidad

El reporte `features_qc_report.json` incluye:

* `status` con `OK` si la tasa de valores faltantes global es menor que dos por ciento y `WARNING` en caso contrario;
* `n_trees_total` con total de árboles en el registro;
* `n_trees_with_features` con árboles con características calculadas;
* tiempo total de referencia de 63 segundos para 2.442 árboles (objetivo operativo: menos de 300 segundos; el criterio Charter "tiempo ≤ objetivo" se verifica contra esta referencia);
* `missing_rate_pct_overall` con porcentaje global de valores faltantes;
* `feature_stats` por variable con mínimo, máximo, media, mediana y desvío;
* `params_used` con parámetros de la corrida;
* `per_tile_timing` opcional con métricas de tiempo por tesela.

Resultado de referencia:

* estado `OK`;
* total de árboles en 2442 y con características en 2442;
* tasa global de valores faltantes en 0,12 por ciento;
* tiempo cercano a tres minutos con 54 teselas y `n_jobs` en uno.

El reporte `rgb_qc_report.json` replica el esquema para las 84 variables espectrales y verifica que todos los árboles tengan datos válidos por canal y cociente.

## Reproducibilidad

Para ejecutar extracción y control de calidad se usa:

```bash
uv run dvc repro extract_features integrate_rgb
uv run pytest tests/04_features/test_feature_computations.py -v
uv run dvc status
```

Criterio de consistencia: el pipeline queda en estado `Data and pipelines are up to date`, los archivos Parquet quedan disponibles con 2442 filas y columnas esperadas, y los reportes quedan con estado `OK` por debajo de dos por ciento de valores faltantes.

## Notas técnicas

### Voxelización para volumen de copa

Se optó por volumen por vóxel en lugar de envolvente convexa o alfa con cierre porque no requiere nuevas dependencias más allá de `numpy`, resulta eficiente por ocupación en grilla regular, es robusto ante distribuciones irregulares y escala de forma lineal con el número de puntos. Como limitación, el volumen es sensible al tamaño de vóxel. Con `voxel_size_m` en 0,5, un árbol típico de diez metros de altura con copa de cinco metros de ancho produce entre 500 y 1000 vóxeles ocupados.

### Compacidad invariante

La variable `crown_solidity` vale 1,0 para todos los árboles porque los polígonos de copa en `trees.gpkg` son envolventes convexas y el área del GeoPackage coincide con el área convexa de los puntos. Esta variable no resulta discriminativa en esta implementación pero se mantiene por compatibilidad con futuras versiones donde las copas puedan ser polígonos irregulares.

### Penetración de copa

La variable `return_penetration_ratio` usa `return_number` sobre `number_of_returns` como proxy de densidad de follaje. Valores cercanos a 1,0 indican que la mayoría de los retornos son últimos retornos con poco follaje, mientras que valores más bajos indican múltiples retornos dentro de la copa con follaje denso.

### Asimetría horizontal de copa

La variable `crown_asymmetry` con raíz cuadrada de la suma de cuadrados de sesgos en X e Y cuantifica la asimetría de la distribución de puntos en el plano XY con el tercer momento estandarizado. Una copa perfectamente simétrica produce asimetría cercana a cero y copas con desplazamiento lateral por competencia o iluminación direccional producen valores mayores que cero. Resulta invariante a rotación y escala.

### Excentricidad del ápice

La variable `crown_eccentricity` con distancia entre centroide XY y ápice sobre radio equivalente, donde el radio equivalente es raíz cuadrada de área sobre pi, vale cerca de cero para ápice centrado y crece con inclinación o competencia direccional.

## Pruebas

Archivo: `tests/04_features/test_feature_computations.py`.

Pruebas con 69 casos unitarios, con 31 estructurales y 38 de RGB extendido, que cubren volumen de copa con cilindro sintético y tolerancias de 15 y 20 por ciento, percentiles con valores conocidos en rango lineal, estadísticos verticales con distribución normal y constante, relación altura ancho con árboles esbeltos y achaparrados, elongación con círculo y elipse, compacidad con cuadrado, intensidad con media y desvío conocidos, retornos con últimos retornos, asimetría con nubes simétricas y asimétricas, excentricidad con casos alineados y desplazados, estadísticos RGB con casos vacíos y punto único, índices de vegetación con casos de suelo y vegetación, RGB normalizado, textura espectral, RGB de ápice y vertical, soleado y sombreado, correlaciones espectrales, base de copa y ángulo de escaneo.

## Conexión con etapas siguientes

El archivo `tree_features_with_rgb.parquet` con 2442 árboles y 113 columnas es consumido por el pipeline de ablación en `steps/08_model/`. Ver metodología de ablación en [../08_model/metodologia.md](../08_model/metodologia.md) para el análisis de contribución incremental de características RGB frente a estructurales.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
