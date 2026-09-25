# Bloque 08: ablación de características RGB y clasificación por grupos ecológicos

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la clasificación supervisada de árboles del Bosque Los Monges a partir de características estructurales y espectrales. El propósito es medir el aporte de la información RGB, HU6, y establecer líneas de base tabulares con validación cruzada espacial, HU7, para la clasificación taxonómica por grupos ecológicos, con la clasificación a nivel de especie como borrador aspiracional, HU8.

El proyecto se basa en un vuelo *LiDAR*, que corresponde a *Light Detection and Ranging*, de 200 a 300 hectáreas con 120 árboles georreferenciados, de los que 38 se vincularon con la nube segmentada mediante un umbral de 7,0 metros. El pipeline segmentó 2442 árboles individuales. La taxonomía se organiza con `config/taxonomy.yaml`, que mapea cada código de especie a su familia y a su grupo ecológico.

Para facilitar la lectura no técnica: la *macro-F1* es el promedio no ponderado de la medida *F1* por clase y resume el equilibrio entre precisión y exhaustividad; la validación cruzada espacial divide el predio en franjas geográficas para probar la generalización a zonas no vistas; y *SHAP*, que corresponde a *SHapley Additive exPlanations*, explica la importancia de cada variable en el modelo.

![Matriz de confusión normalizada por grupo ecológico](../assets/confusion_grupo.png)
*Matriz de confusión normalizada para los dos grupos ecológicos. Las filas corresponden al grupo real y las columnas al grupo predicho. Los valores se expresan en proporción por fila.*

## Objetivos y criterios de aceptación

### Objetivos

* determinar la contribución incremental de las características espectrales RGB frente a las características estructurales, HU5, en la clasificación supervisada;
* entrenar líneas de base tabulares con validación cruzada espacial para HU7 por grupos ecológicos y HU8 por especie como borrador;
* dejar trazabilidad completa de taxonomía, particiones espaciales y métricas para la reproducibilidad.

### Criterios de aceptación

* HU6: la información RGB se integra al pipeline final solo si mejora la *macro-F1* en al menos dos puntos porcentuales;
* HU7: se reporta desempeño por grupo ecológico con validación espacial y matrices de confusión, con umbral de referencia de 0,70 para familia y 0,50 para especie en el plan;
* HU8: al no contar con un mínimo de muestras por especie, se entrega como borrador con análisis de factibilidad y plan de muestreo.

## Definición taxonómica

### Grupos ecológicos para HU7

Las cinco especies colapsan en dos grupos según hábito y rol en el bosque, definidos en `config/taxonomy.yaml`:

* dominante y emergente del dosel: HAIM, lapacho de la familia Bignoniaceae, y SCLO, quebracho colorado de la familia Anacardiaceae, con 23 individuos;
* subdominante de sotobosque y estrato intermedio: ASQU, quebracho blanco de la familia Apocynaceae, ANCO, cebil de la familia Fabaceae, y CAPA, palo blanco de la familia Rubiaceae, con 15 individuos.

Por qué grupos y no familia: en este conjunto, familia es uno a uno con especie, es decir cinco especies corresponden a cinco familias, sin ganancia frente al desbalance. El agrupamiento ecológico reduce a dos clases más balanceadas, mejora la potencia estadística y mantiene relevancia para el manejo forestal de INTA Yuto. La taxonomía completa de especie a familia se preserva en `config/taxonomy.yaml` y puede usarse con `--taxonomy-level familia` cuando haya más especies por familia.

### Especie como borrador para HU8

Se mantiene el pipeline a nivel de especie con cinco clases y 38 muestras distribuidas en 22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO, mediante `train.taxonomy.level=especie` o `--taxonomy-level especie`. Este flujo queda como código y modelos en `baseline_results_especie/` para que INTA Yuto lo reutilice cuando acumule más etiquetas.

## Etapas del pipeline con DVC

### Unión espacial entre etiquetas y árboles detectados

La etapa `spatial_join` enlaza las etiquetas de campo con los árboles detectados mediante vecino más cercano.

Entradas: `data/02_external/Arboles/Arboles.shp` con 48 puntos etiquetados y `data/06_reporting/trees.gpkg` con la capa `apices` de 2442 árboles segmentados.

Salida: `data/06_reporting/spatial_join.csv` con el mapeo entre árbol de campo, especie, identificador de árbol y distancia en metros.

Parámetros: `max_distance_m` con valor 7,0, que surge de un barrido entre 5 y 15 metros y suma cuatro vínculos respecto de 5,0. Las etiquetas sin ápice dentro de 7,0 metros quedan sin vínculo.

Resolución de conflictos: si dos etiquetas de especie distinta se asignan al mismo árbol detectado, el árbol se excluye por ambigüedad. Si comparten la misma especie, se conserva la más cercana. Este criterio afectó al árbol 1932, con SCLO y CAPA a 2,53 y 4,95 metros del mismo ápice, que se descartó. Tras la corrección, 38 de 48 etiquetas resultaron vinculadas y sin ambigüedades, con un caso no recuperable por geometría nula.

### Partición espacial y enriquecimiento taxonómico

La etapa `spatial_split` asigna particiones espaciales contiguas en el eje Y con tres particiones y enriquece con taxonomía mediante `steps/08_model/spatial_split.py` y `steps/08_model/taxonomy.py` a partir de `config/taxonomy.yaml`.

Entradas: `spatial_join.csv`, `trees.gpkg` con ápices, `IA_LIDAR_Data_001.las` para el origen de teselas y `config/taxonomy.yaml`.

Salidas: `data/06_reporting/fold_assignments.csv` con 38 filas y siete columnas que incluyen identificador, partición, índices de tesela, especie, familia y grupo, y `data/06_reporting/labeled_features.parquet` con 38 filas y 119 columnas que combinan características y etiquetas.

El archivo `fold_assignments.csv` mantiene las tres columnas taxonómicas para trazabilidad; tanto `train_baselines` como `TreePointCloudDataset` eligen la columna de grupo para HU7 o la de especie para HU8 según `params.yaml` en `train.taxonomy.level`.

### Estudio de ablación con *Random Forest*

La etapa `train_model` ejecuta el estudio de ablación con dos clasificadores de *Random Forest* y compara la *macro-F1* con validación cruzada estratificada en cinco particiones. Este estudio se mantiene a nivel de especie con tres clases tras filtrar HAIM y ANCO por rareza, con el fin de evaluar el aporte de RGB sin afectar el objetivo de HU7.

Entradas: `data/04_features/tree_features_with_rgb.parquet` con 2442 árboles y 113 columnas, y `spatial_join.csv` con 38 etiquetas vinculadas a 7,0 metros.

Salida: `data/06_reporting/ablation_report.json` con resultados comparativos y trazabilidad en `consolidated_report.json`.

## Arquitectura del módulo

El código se encuentra en `steps/08_model/` y se organiza del siguiente modo:

| Archivo | Responsabilidad |
|---|---|
| `taxonomy.py` | mapeos de especie a familia y grupo, con funciones como `load_species_to_group` y `add_group_column`, y validación de cobertura |
| `spatial_join.py` | unión espacial entre etiquetas y árboles, con resolución de ambigüedades |
| `spatial_split.py` | partición espacial y enriquecimiento taxonómico con familia y grupo |
| `train_model.py` | Random Forest, *XGBoost* y *LightGBM* con validación cruzada espacial e importancia de variables |
| `ablation.py` | orquestación del estudio entre solo estructural y estructural más RGB |
| `train.py` | pipeline de punta a punta desde carga de datos hasta reporte en JSON |
| `train_baselines.py` | líneas de base con validación cruzada espacial para grupo y especie mediante `--taxonomy-level` |
| `tune_baselines.py` | búsqueda de hiperparámetros con Optuna y validación espacial |
| `select_features.py` | análisis de dimensionalidad y selección de características |

### Flujo de datos

El flujo combina etiquetas de campo, árboles detectados y taxonomía para alimentar los modelos tabulares:

```
Arboles.shp y trees.gpkg convergen en spatial_join y generan spatial_join.csv con especie
spatial_join.csv, trees.gpkg y config/taxonomy.yaml convergen en spatial_split y generan fold_assignments.csv con especie, familia y grupo
fold_assignments.csv y tree_features_with_rgb.parquet alimentan train_baselines para grupo en baseline_results_grupo
las mismas entradas con --taxonomy-level especie alimentan train_baselines para especie en baseline_results_especie
```

### Configuración taxonómica

En `params.yaml` dentro de `train.taxonomy`:

```yaml
taxonomy:
  level: grupo  # grupo para HU7, familia o especie para HU8 borrador
  mapping_path: config/taxonomy.yaml
  species_col: Especie
  family_col: Familia
  group_col: Grupo
```

En `config/taxonomy.yaml`:

* `species_to_family` con cinco mapeos validados con INTA Yuto;
* `species_to_group` con HAIM y SCLO en dominante con 23 casos y ASQU, ANCO y CAPA en subdominante con 15 casos;
* para reentrenar a especie: `uv run python steps/08_model/train_baselines.py --taxonomy-level especie ...`.

## Algoritmos y configuración de modelado

### Random Forest con *scikit-learn*

| Parámetro | Valor |
|---|---|
| `n_estimators` | 100 |
| `max_depth` | 10 |
| `min_samples_leaf` | 2 |
| `class_weight` | `balanced` |
| `random_state` | 42 |

La ponderación `balanced` compensa el desbalance entre clases y resulta crítica para la *macro-F1*. El ajuste con *Optuna* en HU7 selecciona `balanced_subsample` con 275, 16 y 6 según `consolidated_report.json`.

### Validación cruzada

* ablación HU6: validación estratificada con cinco particiones, mezcla con semilla 42, con filtrado de clases con menos de cinco muestras;
* líneas de base HU7 y HU8: validación cruzada espacial con tres particiones contiguas en Y, definida en `steps/08_model/spatial_split.py` en `assign_fold`, que evita fuga espacial;
* métrica primaria: *macro-F1*;
* métricas secundarias: exactitud y exactitud balanceada.

### Grupos de características

* estructurales con 27 variables: métricas de altura, volumen de copa, densidad de puntos, intensidad *LiDAR* y forma de copa, derivadas solo de geometría tridimensional;
* espectrales RGB con 84 variables: media, desvío, percentiles, cocientes, índices de vegetación, textura espectral, colores normalizados, estratificación vertical RGB y correlaciones espectrales y estructurales, derivadas de valores RGB de 16 bits del archivo LAS.

## Reporte de ablación

El archivo `ablation_report.json` contiene:

| Campo | Descripción |
|---|---|
| `struct_only_macro_f1` | *macro-F1* solo con estructurales |
| `struct_only_macro_f1_std` | desvío estándar de *macro-F1* estructural entre particiones |
| `combined_macro_f1` | *macro-F1* con estructurales más RGB |
| `combined_macro_f1_std` | desvío estándar de *macro-F1* combinado entre particiones |
| `macro_f1_delta` | diferencia entre combinado y solo estructural |
| `rgb_improvement_pp` | mejora en puntos porcentuales |
| `acceptance_threshold_pp` | umbral de aceptación, por defecto 2,0 |
| `rgb_accepted` | verdadero si la mejora alcanza el umbral |
| `struct_only_accuracy` y `combined_accuracy` | exactitud respectiva |
| `struct_n_features` y `combined_n_features` | conteo de características |
| `struct_per_class_f1` y `combined_per_class_f1` | *F1* por clase en orden alfabético |
| `top_10_struct_features` y `top_10_combined_features` | ranking de importancia |

## Resultados de la ablación

Referencia consolidada de septiembre de 2026 con *Random Forest* y `class_weight` en `balanced_subsample`, profundidad máxima de 10 y mínimo de dos muestras por hoja, con 38 árboles a 7,0 metros y validación cruzada estratificada en cinco particiones según `consolidated_report.json`:

| Métrica | Solo estructural | Estructural más RGB |
|---|---|---|
| *macro-F1* | 0,7238 con desvío 0,2613 | 0,5575 con desvío 0,1968 |
| exactitud | 0,7905 | 0,7524 |
| exactitud balanceada | 0,75 | 0,6167 |
| cantidad de características | 27 | 111 |
| cantidad de clases | tres | tres |

Resultados por clase con *F1*:

| Clase | Solo estructural | Con RGB | Diferencia |
|---|---|---|---|
| SCLO | 0,8714 | 0,8724 | 0,0010 |
| CAPA | 0,7667 | 0,4667 | menos 0,3000 |
| ASQU | 0,5333 | 0,3333 | menos 0,2000 |

Conclusión: RGB no supera el umbral de dos puntos, con una variación de menos 16,63 puntos, por lo que `rgb_accepted` resulta falso. Con 38 muestras el incremento de dimensionalidad de 27 a 111 características introduce sobreajuste y la *macro-F1* combinada cae respecto del solo estructural. Tres variables RGB como `gradient_b`, `corr_hag_b` y `saturation_mean` aparecen entre las diez más importantes del modelo combinado, lo que indica señal espectral pero insuficiente para compensar el sobreajuste con pocas muestras.

Matices a considerar: el estudio usa 38 árboles etiquetados tras la unión espacial a 7,0 metros y tres clases tras filtrar rareza; el desbalance es marcado; la ponderación `balanced_subsample` resulta crítica; el estudio no incluye *PointNet++* ni modelos tridimensionales, que se abordan en HU7; y los resultados requieren validación con más datos.

## Conexión con la clasificación tridimensional

Los siguientes productos de HU6 quedan listos para HU7:

| Producto | Formato | Rol en HU7 |
|---|---|---|
| `segmented_tiles_dedup/` con 54 LAZ | LAZ con identificador por punto | nubes de puntos por árbol con coordenadas, RGB y altura sobre el suelo |
| `tree_features_with_rgb.parquet` | Parquet de 2442 por 113 | línea de base tabular para comparación con *Random Forest* y métodos tridimensionales |
| `spatial_join.csv` | CSV de 48 por 4 con identificador en 64 bits | mapeo entre identificador y especie para 38 árboles vinculados a 7,0 metros |
| `fold_assignments.csv` | CSV de 38 por 7 con familia y grupo | verdad de campo para HU7 por grupo y HU8 borrador por especie |
| `ablation_report.json` | JSON | decisión documentada con RGB no aceptado y variación de menos 16,63 puntos según `consolidated_report.json` |
| `params.yaml` | YAML | parámetros como `train.taxonomy.level`, `train.use_rgb` y `train.hidden_channels` con `32 64 128 256` |
| `config/taxonomy.yaml` | YAML | mapeos de especie a familia y grupo |

HU7 implementa *PointNet++* sobre nubes por árbol extraídas con `load_tree_clouds_labeled`, usa `fold_assignments.csv` en la columna de grupo como verdad de campo y compara contra `tree_features_with_rgb.parquet` como línea de base tabular. Ver `docs/09_pointnet/metodologia.md` para detalles.

## Líneas de base tabulares para HU7 por grupos ecológicos

### Partición espacial

La partición espacial contigua en Y con tres particiones asigna grupos de forma geográfica para evitar fuga espacial, a diferencia de la validación estratificada de HU6. La distribución actual por grupo es: partición cero con diez dominantes y dos subdominantes, partición uno con cuatro dominantes y siete subdominantes, y partición dos con siete dominantes y cuatro subdominantes, según `data/06_reporting/fold_assignments.csv`.

### Entrenamiento de líneas de base

La etapa `train_baselines` entrena tres modelos con validación cruzada espacial en tres particiones contiguas, por defecto sobre grupos con `--taxonomy-level grupo` y sobre especie con `--taxonomy-level especie` para el borrador.

| Modelo | Librería | Hiperparámetros clave |
|---|---|---|
| Random Forest | *scikit-learn* | `n_estimators` 100, `max_depth` 10, `min_samples_leaf` 2, `class_weight` balanceado |
| *XGBoost* | *xgboost* | `n_estimators` 100, `max_depth` 6, `learning_rate` 0,1, `class_weight` balanceado |
| *LightGBM* | *lightgbm* | `n_estimators` 100, `max_depth` -1, `learning_rate` 0,1, `class_weight` balanceado |

La métrica primaria es *macro-F1* y las secundarias son exactitud y exactitud balanceada.

### Ajuste con Optuna

La búsqueda con Optuna usa muestreo TPE sobre Random Forest, *XGBoost* y *LightGBM* y reutiliza la misma validación espacial con particiones fijas y *macro-F1* como objetivo. Hereda `taxonomy_level` de `params.yaml`.

Ejemplo de ejecución:

```
tune_baselines.py --feature-path data/04_features/tree_features_with_rgb.parquet
                  --fold-path data/06_reporting/fold_assignments.csv
                  --output-dir data/06_reporting/tuning_results
```

La configuración de búsqueda en `params.yaml` dentro de `train.tune` define cantidad de ensayos, semilla y espacios por modelo. Las salidas son `summary.json` con la mejor configuración por modelo y archivos `*_trials.csv` por modelo.

### Análisis de dimensionalidad

Con solo 38 muestras etiquetadas frente a 111 características, el sobreajuste por alta dimensionalidad es la principal limitación, por encima del ajuste fino. El script `select_features.py` ordena características por importancia de Random Forest, poda alta correlación por encima de 0,9 y evalúa subconjuntos crecientes con validación espacial. El subconjunto decorrelacionado de diez características supera a las 111 con 0,78 contra 0,71, pero con fuga si el ranking se calcula sobre las 38 muestras completas. No está cableado en `dvc.yaml` (experimental): los valores canónicos son los de 111 características en `consolidated_report.json`.

### Resultados

HU7 por grupos ecológicos con dos clases y validación cruzada espacial en tres particiones, con 38 muestras a 7,0 metros y 23 dominantes y 15 subdominantes, según `consolidated_report.json` de septiembre de 2026 con `train.taxonomy.level` en grupo:

| Modelo | *macro-F1* | Desvío | Exactitud balanceada | Cantidad de características | Nota |
|---|---|---|---|---|---|
| *Random Forest* tuneado con 275, 16 y 6 | 0,705 con desvío 0,109 | 0,109 | 0,774 | 111 | `baseline_results_grupo/` y `consolidated_report.json`, mejor HU7 |
| *Random Forest* sin ajuste | 0,64 con desvío 0,16 | 0,16 | 0,74 | 111 | 111 características sin sesgo, referencia no canónica |
| *XGBoost* | 0,576 con desvío 0,188 | 0,188 | 0,667 | 111 |  |
| *LightGBM* | 0,386 con desvío 0,026 | 0,026 | 0,50 | 111 |  |
| *PointNet++* tuneado con 12 por 60 | 0,567 con desvío 0,044 | 0,044 | 0,585 | no aplica | `pointnet_results/` con 2.048 puntos y capas `32 64 128 256`, final 60 épocas |
| *PointNet++* final | 0,567 con desvío 0,044 | 0,044 | 0,585 | no aplica | tres particiones con 0,567, 0,513 y 0,621 |

Canónico para tesis: 0,705 con 111 características y 38 muestras queda como `baseline_results_grupo/` y `species_predictions` con 23 dominantes y 15 subdominantes en entrenamiento.

```{warning}
El valor de 0,78 con diez características queda fuera de tabla por fuga: el *ranking* se calculó sobre las 38 muestras completas. No es comparable con los valores canónicos de esta tabla.
```

Prueba externa sin fuga con `evaluate_holdout` y partición 26 en entrenamiento y 12 en prueba, con la partición dos norte como prueba y `holdout_assignments.csv` con 38 filas: el modelo ajustado con 111 características y parámetros 275, 16 y 6 alcanza 0,580 por grupo con matriz `[[3, 5], [0, 4]]` y 0,611 por especie con ocho SCLO, tres ASQU y un CAPA en prueba, en `holdout_grupo_111_tuned.json` y `holdout_especie_111.json`. La prueba nunca intervino en el ajuste.

HU8 borrador por especie con cinco clases y ese mismo corte de 38 muestras con 22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO:

| Modelo | *macro-F1* |
|---|---|
| *Random Forest* tuneado con 425, 14 y 8 | 0,544 con desvío 0,059 |
| *XGBoost* tuneado | 0,524 |
| *Random Forest* por defecto | 0,424 |
| *XGBoost* por defecto | 0,452 contra 0,39 con 34 muestras |
| *LightGBM* | 0,086 |

Las cinco especies colapsan en cinco familias con correspondencia uno a uno, por lo que familia no se reporta de forma separada. HAIM y ANCO con una muestra obtienen *F1* de cero en dos particiones, por lo que la *macro-F1* permanece baja y el resultado se mantiene como borrador para INTA Yuto.

Nota: *LightGBM* obtiene *macro-F1* muy inferior con pocas muestras y `max_depth` en -1 sobreajusta a las particiones espaciales.

### Predicción sobre el bosque completo

La etapa `predict_species` usa el mejor modelo según *macro-F1* en validación espacial, que para HU7 corresponde a Random Forest, para inferir grupo sobre los 2442 árboles. La salida es `predictions.csv` con columnas `treeID` y `predicted_species`, que contiene dominante o subdominante cuando el nivel es grupo, y probabilidades `prob_Dominante` y `prob_Subdominante`.

Para especie como borrador:

```bash
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie ...
uv run python steps/08_model/predict_species.py --model-dir data/06_reporting/baseline_results_especie --output-dir data/06_reporting/species_predictions_especie
```

### Prueba externa sin fuga

El archivo `holdout_assignments.csv` con 38 filas define 26 para entrenamiento con 15 y 11 por grupo y 12 para prueba con ocho y cuatro por grupo, con la partición dos norte como prueba externa espacial. El script `evaluate_holdout.py` entrena solo en entrenamiento y evalúa en prueba nunca vista, sin fuga de hiperparámetros ni de selección de características. La etapa DVC `evaluate_holdout` genera `holdout_grupo_111_tuned.json` con 0,58 y `holdout_especie_111.json` con 0,61.

### Organización de resultados y exportación

Las etapas `organize_results` y `export_predictions` organizan resultados por modelo en carpetas separadas, generan una tabla comparativa unificada en `comparison.json` y exportan predicciones como GeoPackage con geometrías de ápices en `species_predictions.gpkg` con 2442 árboles y campo `predicted_species` con el grupo.

### Reporte consolidado

La etapa `generate_consolidated_report` consolida `baseline_results_grupo` y `_especie` con `*_metrics.json`, `pointnet_results/metrics.json` y `holdout_*.json` en `consolidated_report.json`, `consolidated_report.md` y figuras `confusion_*_norm.png` con exhaustividad. La tabla compara media y desvío de validación cruzada contra prueba externa de 26 y 12 sin fuga, con detalle por partición y por clase.

### Análisis de errores espaciales

La etapa `analyze_errors` une `fold_assignments.csv` con `trees.gpkg` y `holdout_grupo_111_tuned.json` en `error_analysis/errors.csv` con doce casos de prueba externa, `error_by_tile.csv`, `error_report.json`, `error_map.png` con coordenadas x e y y `error_scatter_height_area.png`. Documenta la partición dos norte con 0,58 y la tesela (4, 3) con 67 por ciento de error.

### Explicabilidad con SHAP por grupo

La etapa `explain_shap_grupo` con `shap.TreeExplainer` sobre Random Forest con 275, 16 y 6 y 38 muestras genera `shap_values.parquet` de 38 por 111, `shap_rank.csv` con `saturation_mean` en 0,03, `intensity_cv` en 0,03 y `height_m` en 0,02 frente a importancia de Gini en `importance_comparison.csv`, además de `permutation` con 50 repeticiones sobre la prueba externa de doce casos, `shap_by_group.json` con aporte estructural contra RGB y figuras `shap_beeswarm.png`, `shap_bar.png` y `dependence_*`.

## Dependencias

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en grupos. Para este bloque se usan `scikit-learn` en versión 1.6 o superior para Random Forest y validación estratificada, `geopandas` para unión espacial y `pyarrow` para lectura de Parquet. El grupo de modelado tabular agrega `xgboost`, `lightgbm` y `optuna` para ajuste, y `shap` para explicabilidad. El grupo de documentación usa `sphinx` con `myst-parser` y `furo` para esta wiki.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
