# Bloque 08 — Ablación de Features RGB (HU6)

> **Last Updated:** 2026-07-31
> **Purpose:** Documentar la ablación de features RGB (HU6) y los baselines tabulares con spatial CV (HU7) para la clasificación taxonómica por especie arbórea.

---

## Objetivo

Determinar la contribución incremental de las features espectrales RGB (HU6) frente a las features estructurales (HU5) en la clasificación supervisada de especies arbóreas del Bosque Los Monges (48 individuos etiquetados en campo, 5 especies). Del total, 36 individuos se vincularon por join espacial y 3 especies (SCLO, CAPA, ASQU) tienen suficientes muestras (≥5) para stratified k-fold; HAIM y ANCO (1 muestra cada una) se excluyen por rareza.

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
- Resultado real: 36/48 labels matched. 11 sin match por distancia > 5m, 1 sin geometría.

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
| `spatial_join.py` | Join espacial labels → treeID |
| `train_model.py` | Random Forest + CV + feature importances |
| `ablation.py` | Orquestación del estudio (struct vs struct+RGB) |
| `train.py` | Pipeline E2E: carga de datos → ablación → JSON |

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

### Resultados (spatial CV, 3 folds Y-contiguous)

| Modelo | macro-F1 | accuracy | balanced_accuracy |
|---|---|---|---|
| Random Forest | 0.5261 | 0.6742 | 0.5856 |
| XGBoost | **0.5423** | 0.6995 | 0.6157 |
| LightGBM | 0.1916 | 0.3308 | 0.3889 |

XGBoost es el mejor baseline según macro-F1 en spatial CV y es el modelo usado por `predict_species` sobre los 2,442 árboles.

> **Nota:** LightGBM obtiene macro-F1 muy inferior al resto. Con 36 muestras etiquetadas, los defaults de LightGBM (boosting de gradiente con `max_depth=-1`) tienden a sobreajustar y no generalizan a los folds espaciales no vistos; los hiperparámetros no fueron tuneados.

### `predict_species`

Usa el mejor modelo (según macro-F1 en spatial CV) para inferir especie sobre los 2,442 árboles del dataset completo. Output: `predictions.csv` con columnas `treeID`, `predicted_species`, y proba por clase.

### `organize_results` y `export_predictions`

Organiza resultados por modelo en carpetas separadas, genera tabla comparativa unificada (`comparison.json`), y exporta predicciones como GeoPackage con geometrías de ápices.

---

- `scikit-learn >= 1.6.0` — Random Forest + StratifiedKFold
- `geopandas` — join espacial
- `pyarrow` — lectura de Parquet
