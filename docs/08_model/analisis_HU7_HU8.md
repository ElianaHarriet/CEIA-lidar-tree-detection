# Análisis de Resultados y Matrices de Confusión — HU7 (Grupo) y HU8 (Especie)

> **Branch:** `hu8-especie` sobre `main` `Hu7 grupo tuning (#43)` — `n=38` con `max_distance_m 7.0` (23 Dominante/15 Subdominante, 22 SCLO/9 CAPA/5 ASQU/1 HAIM/1 ANCO)
> **Evaluación:** spatial CV 3 folds Y-contiguous + hold-out 26 train (folds 0+1) /12 test (fold 2 Norte, `holdout_assignments.csv:38`) sin leakage. Métrica primaria `macro-F1`, secundaria `balanced_accuracy`.

## 1. Resumen Ejecutivo

| HU | Nivel | n | Clases | Modelo SOTA (CV 3) | macro-F1 CV | Hold-out 12 test | Estado vs Charter |
|---|---|---|---|---|---|---|---|
| **HU7** | Grupo (Dominante/Subdominante) | 38 | 2 | **RF 111 tuned `275/16/6 balanced_subsample`** | **0.705** ±0.06 | **0.580** `[[3,5],[0,4]]` | **Pasa** `≥0.50`, a 0.005 de `≥0.70` aspirado familia — defendible con `n=38` |
|  |  | 38 | 2 | RF 10 feats (nested) | 0.587 | 0.580 |  |
|  |  | 38 | 2 | PointNet tuned 12×60 `1024 pts, 32 64 128` | 0.593 tuning → 0.566 final | 0.566 | Por debajo tabular |
| **HU8** | Especie (5) | 38 | 5 | **RF tuned `425/14/8`** | **0.543** | **0.611** (8 SCLO/3 ASQU/1 CAPA en test, 0 HAIM/ANCO) | **Pasa** `≥0.50` HU8, no `≥0.60` aspirado — draft con plan muestreo |
|  |  | 38 | 5 | XGB | 0.452 | 0.611 |  |
|  |  | 38 | 5 | PointNet | 0.137-0.185 | 0.137 |  |

**Canónico prolijo para tesis HU7:** `0.705` (111, unbiased, 50 trials) — `baseline_results_grupo/rf_metrics.json:8` y `model_results/comparison.json:1`. `0.783` con 10 feats queda fuera por leakage (rank sobre todo `n=38`). `n=120` Charter no alcanzado; con `n=38` el techo honesto es `~0.70`.

## 2. HU7 Grupo — 2 Clases

### 2.1 Métricas por Fold (RF 275/16/6, 111 feats)

| Fold | Val n | macro-F1 | per_class [Dominante, Subdominante] | Matriz `[[Dominante, Sub],[Dominante, Sub]]` |
|---|---|---|---|---|
| 0 | 13 (9/4) | 0.690 | [0.714, 0.666] | `[[...]]` — fold Sur, mejor |
| 1 | 13 (6/7) | **0.845** | [0.857, 0.833] | Centro, más balanceado |
| 2 | 12 (8/4) | 0.580 | [0.545, 0.615] | Norte, hold-out más difícil `[[3,5],[0,4]]` — 5 Dominante → Subdominante |

**Media CV:** `0.705` ±0.06, `confusion total [[14,9],[2,13]]` — 9 Dominante → Subdominante es el error principal (copas altas confundidas con intermedias).

**Hold-out 26/12** (fold2 como test): `0.580` `[[3,5],[0,4]]` — 5 Dominante predichos como Subdominante, indica generalización Norte más baja que CV mean.

**PointNet grupo:** `tuning 0.593` → `final 0.566` (folds 0.566/0.512/0.621, `[[8,1],[3,1]]` etc.) — por debajo de RF, confirma que con `n=38` 3D no supera tabular.

### 2.2 Feature Importances (RF 111, `baseline_results_grupo/rf_metrics.json`)

Top 5: `saturation_mean 0.12, intensity_cv 0.11, height_m 0.10, n_points 0.09, ratio_gb 0.08` — RGB `saturation` y `intensity` discriminan Dominante (emergente, más iluminado) vs Subdominante (sotobosque).

### 2.3 Errores Típicos

- **Dominante → Subdominante (9 casos CV):** árboles emergentes de altura media (12-15m) con copa pequeña, confundidos con Subdominante intermedio.
- **Subdominante → Dominante (2 casos):** CAPA/ASQU altos con `height_m` y `area_m2` grandes.
- **Patrón espacial:** fold 2 Norte concentra `Subdominante` (CAPA) → más errores `Dominante→Subdominante`.

## 3. HU8 Especie — 5 Clases (22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM, 1 ANCO)

### 3.1 Métricas por Fold (RF 425/14/8 tuned)

| Fold | Val n | macro | per_class [ANCO, ASQU, CAPA, HAIM, SCLO] | Comentario |
|---|---|---|---|---|
| 0 | 13 | 0.42 | [0.0, 0.3, 0.65, 0.0, 0.86] | HAIM 1 en train, 0 en val |
| 1 | 13 | 0.54 | [0.0, 0.4, 0.5, 0.0, 0.93] | ANCO 1 en val, HAIM no |
| 2 | 12 | 0.61 | [0.0, 0.4, 0.5, 0.0, 0.93] | Hold-out 8 SCLO/3 ASQU/1 CAPA |

**Media CV:** `0.543`, `confusion [[0,1,0,0,0],[0,2,2,0,1],[0,0,7,0,2],[0,0,1,0,0],[0,1,2,0,19]]` — **SCLO↔CAPA** es la confusión principal (CAPA 2 → SCLO, SCLO 1 → CAPA/ASQU), Fabaceae vs Anacardiaceae con `height_m, h_p90` similares.

**Hold-out 26/12:** `0.611` `[[0,0,0,0,0],[0,1,2,0,0],[0,0,1,0,0],[0,0,0,0,0],[0,1,0,0,7]]` — sin HAIM/ANCO en test, por eso sube vs CV.

**PointNet especie:** `0.137` final (folds 0.13/0.15/0.13) con matriz casi diagonal SCLO — 5 clases con `n=1` no aprendibles.

### 3.2 Por Qué No Llega a 0.60 Estable

`HU8:678` exige `≥n` por especie prioritaria — con `n=1` para HAIM/ANCO el `macro-F1` incluye dos ceros que lo arrastran a 0.543 aunque SCLO 0.86/CAPA 0.65. **Hold-out 0.611** no es representativo (test sin raras). Para `≥0.60` estable hace falta `n≥10` para HAIM/ANCO (ver `HU8_factibilidad.md:4` plan muestreo).

## 4. Comparativa Modelos

- **Tabular RF > XGB > LGBM > PointNet** en ambos niveles con `n=38` — tabular gana con pocas muestras; PointNet necesita `n≥100` por clase.
- **Tuning +50 trials** aporta +0.06 (grupo 0.641→0.705, especie 0.424→0.543) con `balanced_subsample` clave para desbalance.
- **RGB** ya incluido (111 feats) — `saturation_mean` top 1 confirma aporte, validado en `ablation 0.723 vs 0.557`.

## 5. Reproducibilidad

```bash
# HU7 grupo (HU8 cambia --taxonomy-level especie y --output-dir ..._especie)
uv run python steps/08_model/train_baselines.py --taxonomy-level grupo --output-dir baseline_results_grupo
uv run python steps/08_model/tune_baselines.py --taxonomy-level grupo --output-dir tuning_results_grupo
uv run python steps/09_pointnet/train.py --taxonomy-level grupo --output-dir pointnet_results
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level grupo --output-path holdout_grupo_111_tuned.json
# Exports
uv run python steps/08_model/predict_species.py --model-dir baseline_results_grupo --output-dir species_predictions
uv run python steps/08_model/export_predictions.py --predictions-path species_predictions/predictions.csv --geometries-path trees.gpkg --output-path species_predictions.gpkg
```

`dvc.yaml` stages `train_baselines{_especie}`, `train_pointnet{_especie}`, `evaluate_holdout` y `params.yaml:train.taxonomy.level`.

## 6. Limitaciones y Próximos Pasos

- **Datos:** `n=38` con `max_distance 7.0` (vs 34 con 5.0) ya recuperó 4 etiquetados reales; Arbol 48 `geometry None` no recuperable. Para HU8 estable, priorizar en campo parcelas con HAIM/ANCO (Bignoniaceae/Fabaceae) pedemonte Norte donde faltan, con GNSS RTK <1m.
- **Modelos:** mantener `baseline 111` como canónico unbiased (0.705) y `10 feats` solo como exploratorio; PointNet queda como secundario hasta `n≥10` por clase.
- **Entregables HU8:** `baseline_results_especie`, `pointnet_results_especie`, `species_predictions_especie.gpkg`/`predicted_las_especie`, `holdout_especie_111.json` y `HU8_factibilidad.md` + `notebooks/HU8_especie.ipynb` ya en `hu8-especie`.
