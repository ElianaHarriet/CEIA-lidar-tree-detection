# Referencia de salidas y reportes del pipeline

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Esta guía consolida los reportes en formato JSON y los archivos de datos que produce `forest_lidar_pipeline/data/06_reporting/` como salidas operativas del flujo. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. La evaluación se realiza con spatial cross-validation dentro del sitio y con métricas como *macro-F1*, que corresponde al promedio no ponderado de la medida *F1* por clase, y con explicabilidad mediante *SHAP*, que corresponde a *SHapley Additive exPlanations*.

Esta guía documenta 23 reportes en formato JSON y ocho archivos de datos usados como salidas operativas del pipeline, con HU7 por grupo con 0,71 en validación cruzada, 0,58 en prueba externa y análisis con *SHAP* por grupo.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para esta referencia se usan `pyarrow` para tabulares en Parquet, `geopandas` y `shapely` para capas vectoriales, `numpy` para métricas y `pyyaml` para diccionarios. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Índice rápido

| Reporte | Stage DVC | Propósito |
|---|---|---|
| `tiling_report.json` | `tiling` | resumen del fraccionamiento LAS -> tiles |
| `eda_report.json` | `eda` | calidad espacial y densidad por tile |
| `denoise_report.json` | `denoise` | limpieza de outliers y conteos de salida |
| `label_ingestion_report.json` | `ingest_labels` | validación global de etiquetas y CRS |
| `consistency_report.json` | `consistency_check` | consistencia por copa con puntos LiDAR |
| `classification_report.json` | `classify_ground_veg` | distribución clases suelo/no-suelo/ruido |
| `ground_baseline_report.json` | `check_ground_baseline` | auditoría de baseline de suelo |
| `normalization_report.json` | `normalize_heights` | resultados de normalización HAG |
| `dtm_report.json` | `generate_dtm` | calidad/cobertura del DTM por tile |
| `dsm_report.json` | `generate_dsm` | calidad/cobertura del DSM por tile |
| `cleanup_classified_report.json` | `cleanup_classified` | limpieza de tiles clasificados |
| `segmentation_report.json` | `segment_trees` | resumen de segmentación con IDs globales |
| `segmentation_watershed_report.json` | `segment_trees` (versión watershed) | salida detallada de corrida watershed |
| `segmentation_validation_report.json` | `validate_segmentation` | métricas contra `Copa.shp` |
| `global_ids_report.json` | `consolidate_global_ids` | verificación de secuencia de IDs |
| `tree_outputs_report.json` | `generate_tree_outputs` | QA y estadísticos por árbol exportado |
| `site_summary_report.json` | `generate_site_summary` | resumen consolidado por sitio |
| `features_qc_report.json` | `extract_features` | control de calidad de características estructurales (HU5) |
| `features_dictionary.yaml` | `extract_features` | diccionario de variables estructurales (HU5) |
| `rgb_qc_report.json` | `integrate_rgb` | control de calidad de características espectrales RGB (HU6) |
| `ablation_report.json` | `train_model` | resultados del estudio de ablación RGB frente a estructural (HU6) |
| `consolidated_report.json/.md` | `generate_consolidated_report` | consolidado CV+holdout+CM plots (HU7 0,705 ±0,109 / holdout 0,580 + HU8 especie) |
| `error_analysis/error_report.json` | `analyze_errors` | análisis errores espacial holdout 26/12 + error_map/scatter |
| `shap_grupo/shap_rank.csv` | `explain_shap_grupo` | SHAP TreeSHAP grupo top15 + permutation + by_group |

**Archivos de datos asociados:**

- `site_summary_table.csv`
- `site_summary_tiles.geojson`
- `trees.gpkg`
- `tree_features.parquet`
- `tree_features.csv`
- `tree_features_with_rgb.parquet`
- `spatial_join.csv`
- `features_correlation_matrix.csv`
- `features_correlation_heatmap.png`
- `features_distributions.png`

---

## Convenciones comunes

- En reportes con `status.tiles`:
  - `total`: total de tiles procesados
  - `ok`, `warning`, `error`: distribución por estado
- `per_tile` o `tiles` suele incluir `file`, `status`, `flags` y métricas por tile.
- Los paths de `inputs`/`outputs` son relativos al workspace del pipeline.

---

## 1) `tiling_report.json`

**Schema resumido**

```json
{
  "files_processed": 1,
  "total_tiles": 54,
  "output_dir": "data/01_raw_tiles"
}
```

**Interpretación:** confirma la partición inicial del LAS masivo en tiles operativos.

---

## 2) `eda_report.json`

**Campos clave**

- `summary.total_tiles`, `summary.valid_tiles`, `summary.tiles_passing_quality`
- `summary.density_statistics` (`min`, `max`, `mean`, `median`)
- `tiles[]`: `point_count`, `density_points_per_sqm`, `quality_flags`, `height_distribution`

**Interpretación:** permite detectar tiles con densidad anómala o vacíos antes de etapas costosas.

---

## 3) `denoise_report.json`

**Schema resumido**

```json
{
  "tiles_processed": 54,
  "total_output_points": 217296512,
  "input_dir": "data/01_raw_tiles",
  "output_dir": "data/03_interim/cleaned_tiles"
}
```

**Interpretación:** valida continuidad de volumen tras filtrado de outliers.

---

## 4) `label_ingestion_report.json`

**Campos clave**

- `status`
- `errors[]`
- `crs.expected`, `crs.copa`, `crs.arboles`
- `las_bounds`
- `copa`: `n_polygons`, `total_area_ha`, `mean_crown_area_m2`, `spatial_overlap_with_las`
- `arboles`: `n_trees`, `columns`, `species_counts`, `numeric_stats`, `spatial_overlap_with_las`

**Interpretación:** chequea coherencia global de fuentes vectoriales con la nube LiDAR.

---

## 5) `consistency_report.json`

**Campos clave**

- `status.trees.counts` y `status.dataset.overall`
- `summary.id_reconciliation` (`matched`, `copa_only_ids`, `arboles_only_ids`)
- `thresholds` (puntos mínimos, densidad mínima)
- `per_crown[]`: `n_points`, `density_pts_m2`, `relative_height_m`, `flags`, `status`
- `issues[]`

**Interpretación:** diferencia problemas de consistencia global del dataset versus calidad copa por copa.

---

## 6) `classification_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.total_points_in`, `summary.total_points_out`
- `summary.total_ground`, `summary.total_non_ground`, `summary.total_noise_removed`
- `summary.ground_fraction_overall`
- `classification_scheme`
- `per_tile[]`: `class_counts`, `ground_fraction`, `flags`, `status`

**Interpretación:** audita contrato de salida de HU2 y detecta tiles con fracción de suelo baja.

---

## 7) `ground_baseline_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.tiles_already_normalized`, `summary.tiles_needs_normalization`, `summary.tiles_no_ground`
- `summary.abs_hag_p95_threshold`, `summary.z_std_threshold`
- `per_tile[]`: `decision`, `justification`, `abs_z_p95`, `z_std`, `n_ground`, `flags`

**Interpretación:** decide si el dataset requiere normalización real o passthrough.

---

## 8) `normalization_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.tiles_with_hag`, `summary.tiles_autodetected_normalized`
- `summary.tiles_hag_below_threshold`, `summary.hag_min_warning_threshold`
- `per_tile[]`: `hag_min`, `hag_max`, `autodetect_abs_p95`, `autodetect_z_std`, `autodetect_n_ground`

**Interpretación:** confirma consistencia de HAG y detecta valores fuera de umbral.

---

## 9) `dtm_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.resolution_m`, `summary.interpolation_method`
- `summary.tiles_with_dtm`, `summary.tiles_sparse_ground`, `summary.tiles_without_ground`
- `per_tile[]`: `n_ground`, `coverage_pct`, `dtm_min`, `dtm_max`, `flags`

**Interpretación:** evalúa calidad del DTM y cobertura por tile.

---

## 10) `dsm_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.resolution_m`, `summary.gap_fill`
- `summary.tiles_with_dsm`, `summary.tiles_empty`, `summary.tiles_sparse`
- `per_tile[]`: `n_points`, `coverage_pct`, `dsm_min`, `dsm_max`, `flags`

**Interpretación:** valida continuidad y cobertura del DSM.

---

## 11) `cleanup_classified_report.json`

**Schema resumido**

```json
{
  "cleanup_intermediate": true,
  "deleted_tiles": 54
}
```

**Interpretación:** deja trazabilidad explícita de limpieza de artefactos intermedios.

---

## 12) `segmentation_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `summary.total_trees`, `summary.total_id_range`
- `summary.total_veg_points`, `summary.total_assigned_points`, `summary.pct_assigned`
- `summary.params`
- `per_tile[]`: `n_trees`, `id_range`, `n_veg_points`, `n_assigned_points`, `pct_assigned`

**Interpretación:** reporte principal de segmentación para contrato de salida HU5.

---

## 13) `segmentation_watershed_report.json`

**Campos clave**

- `status.overall`, `status.tiles`
- `segmentation.total_trees`, `segmentation.total_veg_points`, `segmentation.total_assigned_points`, `segmentation.pct_assigned`
- `params` (configuración watershed)
- `tiles[]` con métricas por tile (similar a `per_tile`)

**Interpretación:** snapshot detallado de la corrida watershed y sus parámetros.

---

## 14) `segmentation_validation_report.json`

**Campos clave**

- `status.overall`
- `status.criteria` (`recall_ok`, `precision_ok`, `f1_ok`)
- `status.thresholds`
- `summary` (`tp`, `fn`, `fp_overseg`, `fp_spurious`, `recall`, `precision`, `f1`)
- `per_crown[]`: `crown_id`, `n_apices_inside`, `status`

**Interpretación:** evaluación formal frente a etiquetas de campo (Copa.shp).

---

## 15) `global_ids_report.json`

**Schema resumido**

```json
{
  "renumbered": false,
  "n_gaps_filled": 0,
  "starts_at_one": true,
  "gaps": [],
  "overlaps": [],
  "n_tiles": 54,
  "n_trees_total": 2671
}
```

**Interpretación:** garantiza unicidad y continuidad de IDs a nivel global.

---

## 16) `tree_outputs_report.json`

**Campos clave**

- `status`, `n_trees`, `crs`
- `height_stats`, `area_stats`, `n_points_stats`
- `distributions`
- `quality_checks`
- `border_dedup` (`n_trees_before`, `n_trees_after`, `pairs_found`, `removed`, `dropped_ids`)
- `inputs`, `outputs`

**Interpretación:** reporte de QA del producto final por árbol (`trees.gpkg`) y deduplicación de bordes.

---

## 17) `site_summary_report.json`

**Campos clave**

- `status`
- `site` (`name`, `area_ha`, `area_m2`, `calculation_method`)
- `trees` (`n_individuos`, `densidad_ind_ha`)
- `coverage` (`crown_area_total_*`, `crown_area_union_*`, `coverage_pct_gross`, `coverage_pct_net`)
- `quality_checks.consistency_hu3_vs_hu4`

**Interpretación:** salida consolidada para reporte de sitio y narrativa de resultados.

---

## Archivos de datos no-JSON

### `site_summary_table.csv`

Tabla plana para análisis rápido y tabulación de tesis. Incluye área, conteo, densidad y cobertura.

### `site_summary_tiles.geojson`

Capa espacial de tiles con métricas agregadas para visualización en QGIS y mapas temáticos.

### `trees.gpkg`

GeoPackage con capas `apices` y `crowns` para producto vectorial final por árbol.

---

## 18) `features_qc_report.json`

**Campos clave**

- `status`: `"OK"` si missing_rate < 2 %, `"WARNING"` en caso contrario
- `n_trees_total`, `n_trees_with_features`
- `missing_rate_pct_overall`: porcentaje global de valores faltantes
- `feature_stats`: por feature: `min`, `max`, `mean`, `median`, `std`
- `params_used`: parámetros de extracción (`voxel_size_m`, `height_percentiles`, etc.)
- `per_tile_timing` (opcional): métricas de tiempo por tile (`n_tiles`, `total_seconds`, `mean_seconds`, `median_seconds`, `min_seconds`, `max_seconds`)

**Interpretación:** control de calidad de la extracción de features estructurales (HU5). Valida que todas las variables se hayan calculado correctamente para todos los árboles segmentados. Incluye métricas de performance por tile.

---

## 20) `rgb_qc_report.json`

**Campos clave**

- `status`: `"OK"` si missing_rate < 2 %, `"WARNING"` en caso contrario
- `n_trees_total`: número total de árboles en `tree_features.parquet`
- `n_with_rgb`: árboles con valores RGB válidos (no NaN)
- `missing_rate_pct_overall`: porcentaje global de valores RGB faltantes
- `channel_stats`: por canal (red, green, blue): `min`, `max`, `mean`, `median`, `std`, `pct_zero`, `p10`-`p95`
- `ratio_stats`: por ratio (rg, rb, gb): `min`, `max`, `mean`, `median`, `std`, `pct_zero`, `p10`-`p95`

**Interpretación:** control de calidad de la integración RGB (HU6). Verifica que todos los árboles tengan datos espectrales válidos y reporta estadísticos descriptivos por canal y ratio. En el dataset de referencia: 2442/2442 árboles con RGB válido, 0 % NaN, valores 16-bit nativos (~R=125, G=138, B=101 en 8-bit).

---

## 21) `features_dictionary.yaml`

**Propósito:** esquema de datos publicado con nombre, unidad, rango esperado y descripción para cada variable estructural extraída.

**Campos por feature:**

| Campo | Descripción |
|---|---|
| `description` | definición conceptual del feature |
| `unit` | unidad de medida (m, m², m³, pts/m², DN, dimensionless, etc.) |
| `range` | rango esperado `[min, max]` |
| `source` | origen: `segmentation` (proveniente de `trees.gpkg`) o `feature_extraction` |
| `formula` | (opcional) fórmula de cálculo |
| `params` | (opcional) parámetros usados (ej. `voxel_size_m`) |

**Listado completo de variables (56 features + 5 bases = 61 columnas en tree_features_with_rgb.parquet, 24 features estructurales + 27 RGB + 5 bases):**

| Variable | Unidad | Descripción | Fuente |
|---|---|---|---|
| `treeID` | integer | Identificador único de árbol | segmentation |
| `height_m` | m | Altura máxima sobre el suelo (apex) | segmentation |
| `area_m2` | m² | Área 2D convex hull de proyección de copa | segmentation |
| `n_points` | integer | Total de puntos LiDAR asignados al árbol | segmentation |
| `crown_volume_m3` | m³ | Volumen 3D de copa por voxelización (0,5 m) | feature extraction |
| `point_density_2d` | pts/m² | Puntos LiDAR por m² de área de copa | feature extraction |
| `point_density_3d` | pts/m³ | Puntos LiDAR por m³ de volumen de copa | feature extraction |
| `h_p10`-`h_p95` | m | Percentiles 10, 25, 50, 75, 90, 95 de altura | feature extraction |
| `h_mean`, `h_std` | m | Media y desvío estándar de altura | feature extraction |
| `h_skew` | con | Asimetría de la distribución de alturas | feature extraction |
| `h_kurt` | con | Curtosis de la distribución de alturas | feature extraction |
| `h_cv` | con | Coeficiente de variación de altura | feature extraction |
| `hw_ratio` | con | Relación altura/ancho (esbeltez) | feature extraction |
| `crown_elongation` | con | Relación de ejes PCA mayor/menor de copa | feature extraction |
| `crown_solidity` | con | Área de copa / área convex hull (compacidad) | feature extraction |
| `crown_asymmetry` | con | Magnitud del 3er momento estandarizado (skew) en plano XY con asimetría horizontal | feature extraction |
| `crown_eccentricity` | con | Distancia normalizada centroide-ápex / radio equivalente con desplazamiento del ápex | feature extraction |
| `intensity_mean` | DN | Intensidad media de retorno LiDAR | feature extraction |
| `intensity_std` | DN | Desvío estándar de intensidad LiDAR | feature extraction |
| `intensity_cv` | con | Coeficiente de variación de intensidad | feature extraction |
| `return_penetration_ratio` | con | Ratio mean return_number / number_of_returns (penetración de copa) | feature extraction |
| `mean_return_number` | con | Número de retorno promedio por punto | feature extraction |

**Interpretación:** documento de referencia para downstream modeling (HU7/HU8). Cada feature incluye la metadata necesaria para su interpretación científica y reproductibilidad.

---

## Archivos de datos tabulares (HU5)

### `tree_features.parquet` / `tree_features.csv`

Tabla plana (2442 filas × 29 columnas) lista para modelado. Contiene 24 features estructurales, 4 variables base de segmentación (treeID, height_m, area_m2, n_points) y `qc_flag`.

### `tree_features_with_rgb.parquet`

Tabla plana (2442 filas × 113 columnas) que extiende `tree_features.parquet` con 84 features espectrales RGB (HU6 + Bloque 2 extendido). Lista para modelado multi-modal.

---

## 22) `ablation_report.json`

**Schema resumido**

```text
{
  "struct_only_macro_f1": 0.7238,
  "combined_macro_f1": 0.5575,
  "macro_f1_delta": -0.1663,
  "rgb_improvement_pp": -16.63,
  "acceptance_threshold_pp": 2.0,
  "rgb_accepted": false,
  "struct_only_accuracy": 0.7905,
  "combined_accuracy": 0.7524,
  "struct_n_features": 27,
  "combined_n_features": 111,
  "struct_per_class_f1": [0.5333, 0.7667, 0.8714],
  "combined_per_class_f1": [0.3333, 0.4667, 0.8724],
  "top_10_struct_features": [...],
  "top_10_combined_features": [...]
}
```

**Campos clave**

- `struct_only_macro_f1`, `combined_macro_f1`: macro-F1 promedio en 5-fold CV
- `macro_f1_delta`, `rgb_improvement_pp`: diferencia (positiva = RGB mejora)
- `rgb_accepted`: `true` si `rgb_improvement_pp >= acceptance_threshold_pp`
- `top_10_struct_features` y `top_10_combined_features`: ranking de importancia con nombre e importancia (Gini impurity)

**Interpretación:** Reporte principal del estudio de ablación (HU6). Determina si las características RGB superan el umbral de 2 puntos de mejora en *macro-F1*. En el conjunto de referencia consolidado de septiembre de 2026 con *Random Forest* tuneado (`class_weight` en `balanced_subsample`, `max_depth` en 10, `min_samples_leaf` en 2, cinco particiones y 38 muestras): `rgb_accepted` resulta falso (delta: menos 16,63 puntos), con 0,7238 solo estructural contra 0,5575 combinado. La señal RGB aparece entre las diez más importantes (`gradient_b`, `corr_hag_b` y `saturation_mean`) pero no compensa el sobreajuste con 38 muestras.

---

## Archivos de datos tabulares (HU6)

### `spatial_join.csv`

Tabla plana (48 filas × 4 columnas) que mapea los identificadores de campo (`Arbol`) a los identificadores del *pipeline* (`treeID`) por vecino más cercano (umbral 7,0 metros, con 38 vínculos, frente a 34 con 5,0 metros). Columnas: `Arbol`, `Especie`, `treeID` y `distance_m`. Las filas sin vínculo tienen `treeID` en menos uno (centinela, tipo entero de 64 bits). `Especie` es el código de campo (ASQU, ANCO, SCLO, HAIM y CAPA); la traducción a `Familia` y `Grupo` se hace en `fold_assignments.csv` vía `config/taxonomy.yaml`.

### `fold_assignments.csv` (HU7 y HU8)

Tabla plana (38 filas × 7 columnas) generada por `spatial_split` (tres particiones contiguas en Y). Columnas: `treeID,fold_id,tile_i,tile_j,Especie,Familia,Grupo`. `Grupo` con `Dominante` (HAIM y SCLO, 23) o `Codominante` (ASQU, ANCO y CAPA, 15) como objetivo de HU7. `Familia` preserva la taxonomía para futuro (cuatro familias, con Fabaceae compartida por ANCO y CAPA). HU8 usa `Especie` (cinco clases con 22, nueve, cinco, uno y uno) con 38 filas.

### `baseline_results_grupo/` frente a `baseline_results_especie/`

- `baseline_results_grupo/` (HU7, `Grupo`, dos clases): `summary.json` con *Random Forest* 0,705 con desvío 0,109 tuneado con 275, 16 y 6 con `balanced_subsample` y matriz `[[14, 9], [2, 13]]`, *XGBoost* 0,576 y *LightGBM* 0,386 (spatial cross-validation con tres particiones, `train.taxonomy.level` en grupo) y `holdout_grupo_111_tuned.json` con 0,580 y matriz `[[3, 5], [0, 4]]` con 26 para entrenamiento y 12 para prueba sin fuga
- `baseline_results_especie/` (HU8 borrador, `Especie`, cinco clases con 22, nueve, cinco, uno y uno): `summary.json` con *Random Forest* 0,543 con desvío 0,059, *XGBoost* 0,452 y *LightGBM* 0,086 y `holdout_especie` con 0,611 con preservado para INTA, reproducible con `--taxonomy-level especie`

### `consolidated_report.json` / `consolidated_report.md` (23)

Consolidado generado por `generate_consolidated_report.py:1` desde `baseline_results_grupo/*_metrics.json:125` + `pointnet_results/metrics.json:406` + `holdout_*.json:210`. Campos: `models_grupo` (mean±std, micro-F1, per_class `P/R/F1`, CM, fold_results), `models_especie`, `holdout` (26/12, P/R por clase), `best` `baseline_rf 0,705` por `macro_f1`, `figures` `confusion_rf_grupo_norm.png` etc. Markdown con tabla CV `macro/micro-F1 P/R` vs holdout y per-fold `fold2 Norte 0,580` (Charter 8,5).

### `error_analysis/` (24)

`error_analysis.py:1` une `fold_assignments.csv:180` + `trees.gpkg` + `holdout_grupo_111_tuned.json`. Salidas: `errors.csv` (12 holdout con `treeID,y_true,y_pred,tile_i/j,x,y,height_m,area_m2`), `error_by_tile.csv`, `error_report.json` (CV per-fold, by_tile, difficult_tile `(4,3) 67%`), `error_map.png` (x/y holdout), `error_scatter_height_area.png`. Ver `data/06_reporting/error_analysis/error_report.md`.

### `shap_grupo/` (25)

`shap_explain.py:1` `shap.TreeExplainer(RF 275/16/6 all 38)` + `permutation 50× holdout 12` honesto. Salidas: `shap_values.parquet` `38×111`, `shap_rank.csv` `mean|SHAP|`, `importance_comparison.csv` (SHAP vs Gini), `permutation_importance.csv` (holdout), `shap_by_group.json` (structural vs RGB), `shap_bar.png` top15, `shap_beeswarm.png`, `shap_dependence_saturation_mean.png` etc. Top `saturation_mean 0,029, intensity_cv 0,026, height_m 0,022` con Gini sesgo corregido.

### `species_predictions/predictions.csv` / `species_predictions.gpkg`

Predicciones para los 2442 árboles. Cuando `level=grupo`, `predicted_species` contiene `Dominante`/`Codominante` y `prob_Dominante`/`prob_Codominante` (1380/1062). El GeoPackage une con `trees.gpkg` (ápices) para mapa. HU8 draft usa `species_predictions_especie/` con `predicted_species` = especie (ASQU etc.).

---

## Dependencias cruzadas recomendadas

- Ver metodología de rasterización: [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
- Ver metodología de segmentación: [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- Ver metodología de extracción de features: [../07_features/metodologia.md](../07_features/metodologia.md)
- Ver metodología de ablación: [../08_model/metodologia.md](../08_model/metodologia.md)
- Ver resumen de sitio: [../06_site_summary/site_summary.md](../06_site_summary/site_summary.md)
