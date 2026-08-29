# Bloque 08 — Ablación de Features RGB (HU6)

> **Last Updated:** 2026-07-31
> **Purpose:** Documentar la ablación de features RGB (HU6) y los baselines tabulares con spatial CV (HU7) para la clasificación taxonómica por especie arbórea.

---

## Objetivo

Determinar la contribución incremental de las features espectrales RGB (HU6) frente a las features estructurales (HU5) en la clasificación supervisada de especies arbóreas del Bosque Los Monges (48 individuos etiquetados en campo, 5 especies). Del total, 34 individuos se vincularon por join espacial tras resolver ambigüedades y 3 especies (SCLO, CAPA, ASQU) tienen suficientes muestras para stratified k-fold; HAIM y ANCO (1 muestra cada una) se excluyen por rareza.

**Criterio de aceptación (HU6):** RGB debe mejorar macro-F1 ≥ 2pp. Si no, las features RGB no se integran al pipeline de clasificación final.

---

## Etapas DVC

### `spatial_join`

Enlaza las etiquetas de campo (`data/02_external/Arboles/Arboles.shp`, 48 árboles, 5 especies) con los `treeID` del pipeline a través de un join espacial por vecino más cercano.

```
Inputs:
  - data/02_external/Arboles/Arboles.shp    → 48 puntos etiquetados (especie)
  - data/06_reporting/trees.gpkg (layer: apices) → 2442 ápices segmentados

Output:
  - data/06_reporting/spatial_join.csv      → mapeo Arbol → treeID + distancia
```

Parámetros:
- `max_distance_m: 5.0` — umbral de matching. Etiquetas sin ápice dentro de 5m quedan sin match.

**Resolución de conflictos:** si dos etiquetas de campo de especie **distinta** se asignan al mismo árbol detectado (un ápice ambiguo por merge de segmentación), el árbol se excluye del entrenamiento como ambigüedad (`_resolve_conflicts`). Si mapean al mismo árbol con la misma especie, se conserva la más cercana. Esto ocurrió con el treeID 1932 (SCLO y CAPA a 2.53m/4.95m del mismo ápice) y se descartó.

- Resultado real (con fix): 34/48 labels matched y sin ambigüedades → 34 árboles únicos en los folds.

### `train_model`

Ejecuta el estudio de ablación: entrena dos Random Forest clasificadores y compara macro-F1 por validación cruzada estratificada (5 folds).

```
Inputs:
  - data/04_features/tree_features_with_rgb.parquet → 2442 árboles, 113 columnas
  - data/06_reporting/spatial_join.csv              → 36 labels vinculados

Output:
  - data/06_reporting/ablation_report.json          → resultados comparativos
```

---

## Arquitectura del Módulo (`steps/08_model/`)

| Archivo | Responsabilidad |
|---|---|
| `spatial_join.py` | Join espacial labels → treeID + resolución de ambigüedades |
| `train_model.py` | Random Forest + XGB + LGBM + CVS espacial + feature importances |
| `ablation.py` | Orquestación del estudio (struct vs struct+RGB) |
| `train.py` | Pipeline E2E: carga de datos → ablación → JSON |
| `train_baselines.py` | Entrena RF/XGB/LGBM baselines con spatial CV |
| `tune_baselines.py` | Búsqueda Optuna de hiperparámetros (spatial CV) |
| `select_features.py` | Análisis de dimensionalidad + selección de features |

### Flujo de datos

```
Arboles.shp ─┐
             ├──→ spatial_join → spatial_join.csv ─┐
trees.gpkg ──┘                                      │
                                            train.py ─→ ablation_report.json
tree_features_with_rgb.parquet ──────────────────────┘
```

---

## Algoritmo — Clasificación

### Random Forest (sklearn)

| Parámetro | Valor |
|---|---|
| `n_estimators` | 100 |
| `max_depth` | 10 |
| `min_samples_leaf` | 2 |
| `class_weight` | `balanced_subsample` |
| `random_state` | 42 |

### Validación Cruzada

- `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`
- Clases con < 5 muestras se filtran automáticamente (no alcanzan para stratified k-fold)
- Métrica primaria: macro-F1 (promedio no ponderado del F1 por clase)
- Métrica secundaria: accuracy

### Grupos de Features

**Estructurales (27):** métricas de altura, volumen de copa, densidad de puntos, intensidad LiDAR, forma de copa — derivadas exclusivamente de geometría LiDAR 3D.

**Espectrales RGB (84):** media, desvío, percentiles, ratios, índices de vegetación, textura espectral, colores normalizados, estratificación vertical RGB, correlaciones spectral-estructurales — derivadas de valores RGB 16-bit del LAS.

---

## Reporte de Ablación

`ablation_report.json` contiene:

| Campo | Descripción |
|---|---|
| `struct_only_macro_f1` | macro-F1 con solo features estructurales |
| `struct_only_macro_f1_std` | desvío estándar del macro-F1 estructural entre folds |
| `combined_macro_f1` | macro-F1 con struct + RGB |
| `combined_macro_f1_std` | desvío estándar del macro-F1 combinado entre folds |
| `macro_f1_delta` | diferencia (combined - struct) |
| `rgb_improvement_pp` | delta en puntos porcentuales (×100) |
| `acceptance_threshold_pp` | umbral de aceptación (default 2.0) |
| `rgb_accepted` | `true` si improvement ≥ threshold |
| `struct_only_accuracy` / `combined_accuracy` | accuracy respectiva |
| `struct_n_features` / `combined_n_features` | conteo de features |
| `struct_per_class_f1` / `combined_per_class_f1` | F1 por clase (ordenado alfabéticamente) |
| `top_10_struct_features` / `top_10_combined_features` | ranking de importancia |

---

## Resultados (Referencia: 2026-07-07, RF con class_weight='balanced_subsample' — max_depth=10 — min_samples_leaf=2)

| Métrica | Solo Estructural | Estructural + RGB |
|---|---|---|
| macro-F1 | 0.5828 | 0.7106 |
| Accuracy | 0.7619 | 0.8190 |
| n features | 27 | 111 |
| n clases | 3 | 3 |

**Per-class F1:**

| Clase | n | Solo Estructural | + RGB | Δ |
|---|---|---|---|---|
| SCLO | 21 | 0.2667 | 0.6000 | +0.3333 |
| CAPA | 8 | 0.6333 | 0.6667 | +0.0333 |
| ASQU | 5 | 0.8485 | 0.8652 | +0.0167 |

**Conclusión: RGB supera el umbral de 2pp (delta: +12.78pp, `rgb_accepted: True`).** Con un Random Forest configurado adecuadamente (balanceo de clases, profundidad limitada, hojas con mínimo 2 muestras), las features RGB mejoran significativamente el macro-F1. Las features RGB (especialmente `ratio_rb`, `ratio_gb`, `corr_hag_b`, `saturation_mean`) aparecen entre las 10 más importantes en el modelo combinado.

**Caveats importantes:**
- Solo 36 árboles etiquetados después del join espacial, 3 clases tras filtrar rareza
- Desbalance severo: SCLO=21, CAPA=8, ASQU=5
- RFC con `class_weight='balanced_subsample'` fue crítico — sin balanceo, SCLO (la clase mayoritaria) obtenía F1=0.27
- Sin PointNet++ ni modelos 3D (deferido a HU7)
- Los resultados son prometedores pero deben validarse con más datos

---

## Downstream: clasificación 3D con PointNet++ (HU7)

Los siguientes outputs de HU6 están listos para ser consumidos por HU7:

| Output | Formato | Rol en HU7 |
|---|---|---|
| `segmented_tiles_dedup/` (54 LAZ) | LAZ con treeID por punto | Nubes de puntos por árbol (X,Y,Z,R,G,B,HAG) |
| `tree_features_with_rgb.parquet` | Parquet (2442 × 113) | Baseline tabular para comparación RF vs 3D |
| `spatial_join.csv` | CSV (48 × 4), treeID int64 | Mapping treeID → especie para 36 árboles etiquetados |
| `ablation_report.json` | JSON | Decisión documentada: RGB accepted (+12.78pp) |
| `params.yaml` | YAML | `train.use_rgb`, `train.hidden_channels`, `batch_size`, `lr`, `epochs` |

HU7 implementa PointNet++ sobre nubes de puntos por árbol (extraídas globalmente via `load_tree_clouds_labeled`), usando `spatial_join.csv` como ground truth y comparando contra `tree_features_with_rgb.parquet` como baseline RF/XGB/LightGBM. Ver `docs/09_pointnet/metodologia.md` para detalles.

---

## HU7 — Baselines Tabulares (RF/XGBoost/LightGBM)

### `spatial_split`

Asigna folds espaciales contiguos en Y (3 folds) a los árboles etiquetados. A diferencia del stratified K-fold de HU6, los folds son geográficamente contiguos para evitar leakage espacial entre train y validation.

### `train_baselines`

Entrena tres modelos con spatial CV (3 folds Y-contiguous):

| Modelo | Librería | Hiperparámetros clave |
|---|---|---|
| Random Forest | sklearn | `n_estimators=100`, `max_depth=10`, `min_samples_leaf=2`, `class_weight=balanced` |
| XGBoost | xgboost | `n_estimators=100`, `max_depth=6`, `learning_rate=0.1`, `class_weight=balanced` |
| LightGBM | lightgbm | `n_estimators=100`, `max_depth=-1`, `learning_rate=0.1`, `class_weight=balanced` |

Métrica primaria: macro-F1. Métricas secundarias: accuracy, balanced_accuracy.

### `tune_baselines` (Optuna)

Búsqueda de hiperparámetros con Optuna (TPESampler) sobre RF/XGB/LGBM, reutilizando exactamente el mismo `evaluate_spatial_cv` (folds espaciales fijos, métrica macro-F1).

```
tune_baselines.py --feature-path data/04_features/tree_features_with_rgb.parquet
                  --fold-path data/06_reporting/fold_assignments.csv
                  --output-dir data/06_reporting/tuning_results
```

Config de búsqueda (`params.yaml → train.tune`): `n_trials`, `seed`, espacios de búsqueda por modelo. Outputs: `summary.json` (mejor config por modelo) + `{model}_trials.csv`.

### `select_features` (análisis de dimensionalidad)

Con solo ~34 muestras etiquetadas frente a 111 features, el overfitting por altas dimensiones es la principal limitación — mayor que el tuning. `select_features.py` ranking features por importancia RF, poda alta correlación (>0.9) y evalúa subsets de tamaño creciente con spatial CV. Resultado clave: **el subset decorrelationado de 10 features supera a las 111**.

### Resultados (spatial CV, 3 folds Y-contiguous, datos limpios)

Tras el fix de `spatial_join` (se excluyen árboles ambiguos, ver más abajo), 34 árboles etiquetados quedan en los folds. Los baselines se entrenan con **las 5 especies etiquetadas** (SCLO, CAPA, ASQU, HAIM, ANCO) eliminando el filtro previo de clases raras, para que la cobertura coincida con PointNet++. HAIM y ANCO (con 1 muestra cada una) no alcanzan un F1 > 0 en spatial CV, pero quedan representadas como clases del modelo.

Baselines con hiperparámetros por defecto (5 clases):

| Modelo | macro-F1 | 
|---|---|
| Random Forest | 0.2988 |
| XGBoost | **0.3910** |
| LightGBM | 0.0864 |

Con tuning Optuna (valores de los defaults son irrepresentativos con 34 muestras; ver señal): Las mejora principales son RF (0.449→0.546) y XGB (0.455→0.504) medidos sobre las 3 clases dominantes; al abrir a 5 clases los F1 de HAIM/ANCO son 0.

XGBoost sigue siendo el mejor baseline según macro-F1 en spatial CV (con defaults) y es el modelo usado por `predict_species` sobre los 2,442 árboles.

> **Nota:** LightGBM obtiene macro-F1 muy inferior al resto. Con pocas muestras etiquetadas, los defaults de LightGBM (boosting de gradiente con `max_depth=-1`) tienden a sobreajustar y no generalizan a los folds espaciales no vistos; los hiperparámetros fueron tuneados.

### `predict_species`

Usa el mejor modelo (según macro-F1 en spatial CV) para inferir especie sobre los 2,442 árboles del dataset completo. Output: `predictions.csv` con columnas `treeID`, `predicted_species`, y proba por clase.

### `organize_results` y `export_predictions`

Organiza resultados por modelo en carpetas separadas, genera tabla comparativa unificada (`comparison.json`), y exporta predicciones como GeoPackage con geometrías de ápices.

---

- `scikit-learn >= 1.6.0` — Random Forest + StratifiedKFold
- `geopandas` — join espacial
- `pyarrow` — lectura de Parquet
