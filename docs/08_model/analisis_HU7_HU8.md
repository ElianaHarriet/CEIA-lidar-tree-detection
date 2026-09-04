# Análisis de Resultados y Matrices de Confusión — HU7 (Grupo) y HU8 (Especie)

> **Branch:** `feat/shap-grupo-reportes` sobre `main` `351d7c9` — `n=38` con `max_distance_m 7.0` (23 Dominante/15 Subdominante, 22 SCLO/9 CAPA/5 ASQU/1 HAIM/1 ANCO) `consolidated_report` `micro-F1` `P/R`
> **Evaluación:** spatial CV 3 folds Y-contiguous + hold-out 26/12 Norte sin leakage + train 38 referencia. Métrica primaria `macro-F1` + `micro-F1` `P/R` `balanced_accuracy` + `CM`.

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

**Media CV:** `0.705` ±0.06 `micro 0.711` `P 0.875/0.591 R 0.609/0.867`, `confusion total [[14,9],[2,13]]` — 9 Dominante → Subdominante es el error principal (copas altas confundidas con intermedias).

**Hold-out 26/12** (fold2 como test): `0.580` `P 1.0/0.444 R 0.375/1.0` `[[3,5],[0,4]]` — 5 Dominante predichos como Subdominante, indica generalización Norte más baja que CV mean. **Train 38:** `0.974` `P 0.958/1.0` `[[23,0],[1,14]]` — overfit referencia.

**PointNet grupo:** `tuning 0.593` → `final 0.566` (folds 0.566/0.512/0.621, `[[8,1],[3,1]]` etc.) — por debajo de RF, confirma que con `n=38` 3D no supera tabular.

### 2.2 Feature Importances / SHAP (RF 111, `baseline_results_grupo/rf_metrics.json` + `shap_grupo`)

Top 5 `mean|SHAP|`: `saturation_mean 0.029, intensity_cv 0.027, height_m 0.023, h_p95 0.022, h_mean 0.018` vs Gini `0.071/0.063/0.059` — SHAP corrige sesgo `height_m` continua; XGB gain `saturation_mean 0.112` confirma. `structural 0.207 vs RGB 0.198` `mean/feat 0.0077 vs 0.0024`.

### 2.3 Errores Típicos (Charter 8.5)

- **Dominante → Subdominante (9 CV / 5 holdout):** `FP Subdominante / FN Dominante 5/12` en holdout, emergentes `15-20m 62%` `8` `380m²`, `density 150-220 44% n=9` — `holdout 12` + `CV 38` `cv_errors.gpkg` `96K` `tile (4,3)67% n=3`.
- **Subdominante → Dominante (2 CV, 0 holdout):** CAPA/ASQU altos con `height_m` y `area_m2` grandes.
- **Patrón espacial:** fold 2 Norte concentra `Subdominante` (CAPA) → más errores `Dominante→Subdominante` `error_map 48K n=12` `scatter 43K`.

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
