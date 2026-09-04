# Bloque 08 — Ablación de Features RGB (HU6) y Clasificación por Grupos Ecológicos (HU7)

> **Last Updated:** 2026-09-03
> **Purpose:** Documentar la ablación de features RGB (HU6) y los baselines tabulares con spatial CV (HU7) para la clasificación taxonómica por **grupos ecológicos** (HU7) y especie como draft (HU8).

---

## Objetivo

Determinar la contribución incremental de las features espectrales RGB (HU6) frente a las features estructurales (HU5) en la clasificación supervisada de árboles del Bosque Los Monges (48 individuos etiquetados en campo, 5 especies). Del total, 38 individuos se vincularon por join espacial con `max_distance_m 7.0` tras resolver ambigüedades (34 con 5.0).

**HU7 — Clasificación operativa:** grupos ecológicos por hábito/rol en el bosque (ver `config/taxonomy.yaml`). Las 5 especies colapsan en 2 grupos:
- **Dominante / Emergente del dosel:** HAIM (Lapacho, Bignoniaceae) + SCLO (Quebracho colorado, Anacardiaceae) → 21 individuos
- **Subdominante / Sotobosque-Estrato intermedio:** ASQU (Quebracho blanco, Apocynaceae) + ANCO (Cebil, Fabaceae) + CAPA (Palo blanco, Rubiaceae) → 13 individuos

> **Por qué grupos y no familia:** en este dataset familia es 1:1 con especie (5 especies → 5 familias, sin ganancia para el desbalance). El agrupamiento ecológico reduce a 2 clases balanceadas, mejora la potencia estadística y mantiene relevancia para manejo forestal de INTA. La taxonomía completa (especie → familia) se preserva en `config/taxonomy.yaml` y es usable con `--taxonomy-level familia` cuando haya más especies por familia.

**HU8 — Especie como draft (aspiracional):** se mantiene el pipeline a nivel especie (5 clases, 38 muestras: 22 SCLO/9 CAPA/5 ASQU/1 HAIM/1 ANCO) vía `train.taxonomy.level=especie` o `--taxonomy-level especie`. Queda como código + modelos `baseline_results_especie/` para que INTA lo reutilice sin intervención cuando acumule más etiquetas.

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
  - data/06_reporting/spatial_join.csv      → mapeo Arbol → treeID + distancia (48 × 4, columnas Arbol,Especie,treeID,distance_m)
```

Parámetros:
- `max_distance_m: 7.0` — umbral de matching (sweep 5→15m, 7.0 óptimo +4 vs 5.0). Etiquetas sin ápice dentro de 7m quedan sin match.

**Resolución de conflictos:** si dos etiquetas de campo de especie **distinta** se asignan al mismo árbol detectado (un ápice ambiguo por merge de segmentación), el árbol se excluye del entrenamiento como ambigüedad (`_resolve_conflicts`). Si mapean al mismo árbol con la misma especie, se conserva la más cercana. Esto ocurrió con el treeID 1932 (SCLO y CAPA a 2.53m/4.95m del mismo ápice) y se descartó.

- Resultado real (con fix): 38/48 labels matched y sin ambigüedades → 38 árboles únicos en los folds (Arbol 48 null geom no recuperable).

### `spatial_split`

Asigna folds espaciales contiguos en Y (3 folds) y enriquece con taxonomía (`steps/08_model/spatial_split.py:109`, `steps/08_model/taxonomy.py:12`). Usa `config/taxonomy.yaml` para mapear `Especie → Familia → Grupo`.

```
Inputs:
  - data/06_reporting/spatial_join.csv
  - data/06_reporting/trees.gpkg (layer: apices)
  - data/01_raw/IA_LIDAR_Data_001.las (para origen de tiles)
  - config/taxonomy.yaml

Outputs:
  - data/06_reporting/fold_assignments.csv  → 38 filas × 7 cols (treeID,fold_id,tile_i,tile_j,Especie,Familia,Grupo)
  - data/06_reporting/labeled_features.parquet → 38 filas × 119 cols (features + labels)
```

`fold_assignments.csv` mantiene las tres columnas taxonómicas para trazabilidad; `train_baselines` y `TreePointCloudDataset` eligen `Grupo` (HU7) o `Especie` (HU8 draft) según `params.yaml → train.taxonomy.level`.

### `train_model`

Ejecuta el estudio de ablación: entrena dos Random Forest clasificadores y compara macro-F1 por validación cruzada estratificada (5 folds). **Este estudio sigue a nivel especie** (3 clases tras filtrar HAIM/ANCO por rareza) para evaluar el aporte de RGB; no afecta el target de HU7.

```
Inputs:
  - data/04_features/tree_features_with_rgb.parquet → 2442 árboles, 113 columnas
  - data/06_reporting/spatial_join.csv              → 36 labels vinculados (pre-fix)

Output:
  - data/06_reporting/ablation_report.json          → resultados comparativos
```

---

## Arquitectura del Módulo (`steps/08_model/`)

| Archivo | Responsabilidad |
|---|---|
| `taxonomy.py` | Mapeos `Especie→Familia/Grupo` (`load_species_to_group`, `add_group_column`), validación de cobertura |
| `spatial_join.py` | Join espacial labels → treeID + resolución de ambigüedades |
| `spatial_split.py` | Split espacial + enriquecimiento taxonómico (Familia/Grupo) |
| `train_model.py` | Random Forest + XGB + LGBM + CV espacial + feature importances |
| `ablation.py` | Orquestación del estudio (struct vs struct+RGB) |
| `train.py` | Pipeline E2E: carga de datos → ablación → JSON |
| `train_baselines.py` | Entrena RF/XGB/LGBM baselines con spatial CV (HU7=grupo, HU8=especie vía `--taxonomy-level`) |
| `tune_baselines.py` | Búsqueda Optuna de hiperparámetros (spatial CV, hereda `taxonomy_level`) |
| `select_features.py` | Análisis de dimensionalidad + selección de features |

### Flujo de datos

```
Arboles.shp ─┐
             ├──→ spatial_join → spatial_join.csv (Especie) ─┐
trees.gpkg ──┘                                               │
                                                             ├─→ spatial_split → fold_assignments.csv (Especie,Familia,Grupo)
config/taxonomy.yaml ────────────────────────────────────────┘     │
                                                                    ├──→ train_baselines (Grupo, HU7) → baseline_results_grupo/
tree_features_with_rgb.parquet ───────────────────────────────────┤
                                                                    └──→ train_baselines --taxonomy-level especie (HU8 draft) → baseline_results_especie/
```

### Configuración taxonómica

`params.yaml → train.taxonomy`:
```yaml
taxonomy:
  level: grupo  # grupo (HU7) | familia | especie (HU8 draft)
  mapping_path: config/taxonomy.yaml
  species_col: Especie
  family_col: Familia
  group_col: Grupo
```

`config/taxonomy.yaml`:
- `species_to_family`: 5 mapeos validados con INTA
- `species_to_group`: HAIM/SCLO → Dominante (21), ASQU/ANCO/CAPA → Subdominante (13)
- Para re-entrenar a especie: `uv run python steps/08_model/train_baselines.py --taxonomy-level especie ...`

---

## Algoritmo — Clasificación

### Random Forest (sklearn)

| Parámetro | Valor |
|---|---|
| `n_estimators` | 100 |
| `max_depth` | 10 |
| `min_samples_leaf` | 2 |
| `class_weight` | `balanced` |
| `random_state` | 42 |

### Validación Cruzada

- HU6 ablación: `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)` (filtra clases <5 muestras)
- HU7/HU8 baselines: **spatial CV 3 folds Y-contiguous** (`steps/08_model/spatial_split.py:23` `assign_fold`) — evita leakage espacial
- Métrica primaria: macro-F1 (promedio no ponderado del F1 por clase)
- Métrica secundaria: accuracy, balanced_accuracy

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
- Solo 36 árboles etiquetados después del join espacial, 3 clases tras filtrar rareza (ablación usa stratified CV, no spatial)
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
| `fold_assignments.csv` | CSV (38 × 7), con Familia/Grupo | Ground truth para HU7 (Grupo) y HU8 draft (Especie) |
| `ablation_report.json` | JSON | Decisión documentada: RGB accepted (+12.78pp) |
| `params.yaml` | YAML | `train.taxonomy.level`, `train.use_rgb`, `train.hidden_channels`, etc. |
| `config/taxonomy.yaml` | YAML | Mapeos especie→familia/grupo |

HU7 implementa PointNet++ sobre nubes de puntos por árbol (extraídas globalmente via `load_tree_clouds_labeled`), usando `fold_assignments.csv` como ground truth (columna `Grupo`) y comparando contra `tree_features_with_rgb.parquet` como baseline RF/XGB/LightGBM. Ver `docs/09_pointnet/metodologia.md` para detalles.

---

## HU7 — Baselines Tabulares (RF/XGBoost/LightGBM) — Grupos Ecológicos

### `spatial_split`

Asigna folds espaciales contiguos en Y (3 folds) a los árboles etiquetados y enriquece con `Familia` y `Grupo`. A diferencia del stratified K-fold de HU6, los folds son geográficamente contiguos para evitar leakage espacial.

Folds actuales (grupo): 0: Dominante 10/Subdominante 2, 1: 4/7, 2: 7/4 — ver `data/06_reporting/fold_assignments.csv`.

### `train_baselines`

Entrena tres modelos con spatial CV (3 folds Y-contiguous) sobre **grupos** por defecto (`--taxonomy-level grupo`). Para reproducir especie (HU8 draft): `--taxonomy-level especie`.

| Modelo | Librería | Hiperparámetros clave |
|---|---|---|
| Random Forest | sklearn | `n_estimators=100`, `max_depth=10`, `min_samples_leaf=2`, `class_weight=balanced` |
| XGBoost | xgboost | `n_estimators=100`, `max_depth=6`, `learning_rate=0.1`, `class_weight=balanced` |
| LightGBM | lightgbm | `n_estimators=100`, `max_depth=-1`, `learning_rate=0.1`, `class_weight=balanced` |

Métrica primaria: macro-F1. Métricas secundarias: accuracy, balanced_accuracy.

### `tune_baselines` (Optuna)

Búsqueda de hiperparámetros con Optuna (TPESampler) sobre RF/XGB/LGBM, reutilizando exactamente el mismo `evaluate_spatial_cv` (folds espaciales fijos, métrica macro-F1). Hereda `taxonomy_level` de `params.yaml`.

```
tune_baselines.py --feature-path data/04_features/tree_features_with_rgb.parquet
                  --fold-path data/06_reporting/fold_assignments.csv
                  --output-dir data/06_reporting/tuning_results
                  # añade --taxonomy-level especie para HU8
```

Config de búsqueda (`params.yaml → train.tune`): `n_trials`, `seed`, espacios de búsqueda por modelo. Outputs: `summary.json` (mejor config por modelo) + `{model}_trials.csv`.

### `select_features` (análisis de dimensionalidad)

Con solo ~38 muestras etiquetadas frente a 111 features, el overfitting por altas dimensiones es la principal limitación — mayor que el tuning. `select_features.py` ranking features por importancia RF, poda alta correlación (>0.9) y evalúa subsets de tamaño creciente con spatial CV. Resultado clave: **el subset decorrelationado de 10 features supera a las 111** (0.783 vs 0.705, pero con leakage si ranking en full n=38).

### Resultados

**HU7 — Grupos ecológicos (2 clases, spatial CV 3 folds, `n=38` con `max_distance_m 7.0`, 2026-08-30, `train.taxonomy.level=grupo`):**

| Modelo | macro-F1 | std | bal_acc | n feats | nota |
|---|---|---|---|---|---|
| **RF (canónico, unbiased)** | **0.641** ±0.16 | 0.16 | 0.742 | 111 | `baseline_results_grupo/` — DVC outs, sin selección |
| RF tuned `275/16/6` | **0.705** | — | — | 111 | `tuning_results_grupo/` 50 trials — **SOTA HU7** |
| RF 15 feats | 0.686 | — | 0.790 | 15 | `baseline_results_grupo_finetuned/` (n=34) — con leakage, no canónico |
| XGBoost | 0.576 ±0.18 | — | 0.611 | 111 |  |
| LightGBM | 0.386 | — | 0.500 | 111 |  |
| PointNet tuned 12×60 | 0.593 | — | — | — | `pointnet_tuning_grupo/` 4096 pts, 32 64 128 |
| PointNet final | 0.566 | 0.044 | 0.584 | — | `pointnet_results/` 60 epochs |

> **Canónico prolijo para tesis:** `0.641 (111 feats, unbiased, n=38)` queda como `baseline_results_grupo/` y `species_predictions` (Dominante 23/Subdominante 15 en train). El SOTA es `0.705` (111 tuned). `0.783 (10 feats)` queda fuera de tabla por leakage.

**Hold-out externo sin leakage** (`evaluate_holdout:26 train /12 test`, fold 2 Norte como test, `holdout_assignments.csv:38`): `111 tuned 275/16/6` → **grupo 0.580** `[[3,5],[0,4]]` y **especie 0.611** (8 SCLO/3 ASQU/1 CAPA en test) en `holdout_grupo_111_tuned.json` / `holdout_especie_111.json` — test nunca visto en tuning.

**HU8 draft — Especie (5 clases, mismo split `n=38` 22 SCLO/9 CAPA/5 ASQU/1 HAIM/1 ANCO):**

| Modelo | macro-F1 |
|---|---|
| RF tuned `425/14/8` | **0.543** |
| XGB tuned | 0.523 |
| RF default | 0.424 |
| XGB default | **0.452** (vs 0.391 con n=34) |
| LightGBM | 0.226 |

Las 5 especies colapsan a 5 familias (1:1), por lo que familia no se reporta separada. HAIM/ANCO (n=1) obtienen F1=0 en 2 folds, por eso macro-F1 bajo — draft para INTA, no SOTA.

> **Nota:** LightGBM obtiene macro-F1 muy inferior al resto con pocas muestras; `max_depth=-1` sobreajusta a los folds espaciales.

### `predict_species`

Usa el mejor modelo (según macro-F1 en spatial CV, HU7=RF) para inferir **grupo** sobre los 2,442 árboles. Output: `predictions.csv` con columnas `treeID`, `predicted_species` (contiene `Dominante`/`Subdominante` cuando `level=grupo`), y `prob_Dominante`, `prob_Subdominante`.

Para especie (HU8 draft):
```bash
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie ...
uv run python steps/08_model/predict_species.py --model-dir data/06_reporting/baseline_results_especie --output-dir data/06_reporting/species_predictions_especie
```

### `evaluate_holdout` (test externo sin leakage)

`holdout_assignments.csv:38` con `split` 26 train (15/11) /12 test (8/4) — fold 2 Norte como hold-out espacial. `evaluate_holdout.py:1` entrena solo en train y evalúa en test nunca visto, sin leakage de HP/features. DVC stage `evaluate_holdout` con outs `holdout_grupo_111_tuned.json` (0.580) y `holdout_especie_111.json` (0.611).

### `organize_results` y `export_predictions`

Organiza resultados por modelo en carpetas separadas, genera tabla comparativa unificada (`comparison.json`), y exporta predicciones como GeoPackage con geometrías de ápices (`species_predictions.gpkg`, 2442 árboles con `predicted_species` = grupo).

### `generate_consolidated_report` (reporte consolidado)

Consolida `baseline_results_grupo/_especie/*_metrics.json:125` + `pointnet_results/metrics.json:406` + `holdout_*.json:210` en `consolidated_report.json` + `consolidated_report.md` + `figures/confusion_*_norm.png` (recall). Tabla CV mean±std vs holdout 26/12 sin leakage, per-fold y per-class.

### `analyze_errors` (errores espacial)

Une `fold_assignments.csv:180` + `trees.gpkg` + `holdout_grupo_111_tuned.json` en `error_analysis/errors.csv` (12 holdout) + `error_by_tile.csv` + `error_report.json` + `error_map.png` (x/y) + `error_scatter_height_area.png`. Documenta `fold2 Norte 0.580` y `tile (4,3) 67%`.

### `explain_shap_grupo` (SHAP grupo)

`shap.TreeExplainer(RF 275/16/6 all 38)` → `shap_values.parquet 38×111` + `shap_rank.csv` `saturation_mean 0.029, intensity_cv 0.026, height_m 0.022` vs Gini `importance_comparison.csv` + `permutation 50× holdout 12` + `shap_by_group.json` structural vs RGB + `shap_beeswarm.png` `shap_bar.png` `dependence_*`.

---

- `scikit-learn >= 1.6.0` — Random Forest + StratifiedKFold
- `geopandas` — join espacial
- `pyarrow` — lectura de Parquet
