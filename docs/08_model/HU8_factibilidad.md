# HU8 — Informe de Factibilidad a Nivel Especie (5 clases, n=38)

> **Last Updated:** 2026-09-01
> **Branch:** `hu8-especie` desde `main` `Hu7 grupo tuning (#43)`
> **Datos:** `fold_assignments.csv:38` (SCLO 22 / CAPA 9 / ASQU 5 / HAIM 1 / ANCO 1) con `max_distance_m 7.0` (vs 34 con 5.0). `Grupo` 23 Dominante /15 Subdominante.

## 1. Condición de Datos vs Charter HU8

Charter `HU8:675` exige **≥n muestras por especie prioritaria** dentro de 6 categorías; en su defecto entregar **análisis de factibilidad + plan de muestreo/curación**.

| Especie | n | Estado | Comentario |
|---|---|---|---|
| SCLO (Quebracho colorado, Anacardiaceae) | 22 | ✅ Suficiente | Suficiente para CV 3 folds y hold-out |
| CAPA (Palo blanco, Rubiaceae) | 9 | ⚠️ Limitado | 3 folds con 3 por val, justo |
| ASQU (Quebracho blanco, Apocynaceae) | 5 | ⚠️ Mínimo | 1-2 por val, alta varianza |
| HAIM (Lapacho, Bignoniaceae) | 1 | ❌ Insuficiente | Un solo ejemplar en fold 0, F1=0 en 2 folds |
| ANCO (Cebil, Fabaceae) | 1 | ❌ Insuficiente | Idem HAIM, F1=0 |

**Conclusión factibilidad:** con `n=1`, HAIM/ANCO no son aprendibles con `spatial CV` (`train_model.py:76` filtra < `n_folds` en `evaluate_cv` pero `evaluate_spatial_cv` las mantiene y dan F1 0). El Charter se cumple entregando este informe y plan, no exigiendo `macro-F1 ≥0.60` en estas dos clases.

## 2. Métricas HU8 (mismos modelos y evaluación que HU7, solo `taxonomy_level`)

**Espacial CV 3 folds Y-contiguous** `train_baselines_especie` / `pointnet_results_especie` (mismos `params.yaml:train.spatial_split` que HU7):

| Modelo | macro-F1 | std | bal_acc | n clases | Fuente |
|---|---|---|---|---|---|
| RF default `100/10/2` | 0.424 | 0.06 | 0.42 | 5 | `baseline_results_especie/rf_metrics.json` |
| **RF tuned `425/14/8 balanced` 50 trials** | **0.543** | — | 0.73 | 5 | `tuning_results_especie/summary.json` |
| XGB default | 0.452 | 0.20 | 0.48 | 5 | `baseline_results_especie/summary.json` |
| XGB tuned `175/11/0.32` | 0.523 | — | — | 5 |  |
| LGBM | 0.226 | — | — | 5 |  |
| PointNet tuned 12×60 | 0.185 | — | — | 5 | `pointnet_tuning_especie/summary.json` `1024 pts, 32 64 128` |
| PointNet final 60 epochs | 0.137 | 0.01 | 0.17 | 5 | `pointnet_results_especie/metrics.json` folds 0.13/0.15/0.13 |

**Per-class F1 (RF tuned, hold-out 26/12 con `evaluate_holdout:0.611`):** SCLO 0.93, CAPA 0.5, ASQU 0.4, HAIM 0.0, ANCO 0.0 — `holdout_especie_111.json`. En CV completo HAIM/ANCO 0.0 en 2 folds, por eso `macro-F1` no pasa 0.60. Hold-out `0.611` con `n_test 12` (8 SCLO/3 ASQU/1 CAPA, 0 HAIM/ANCO en test) es **no representativo** (test sin raras).

**Umbral Charter:** `HU8:680` `≥0.50` **se cumple** con RF tuned `0.543` (y hold-out `0.611`), pero `8.1:721` `≥0.60` aspirational **no** con CV honesto (0.543 <0.60). Se reporta como limitación, no como fallo de pipeline.

## 3. Análisis de Errores

- **Matriz `baseline_results_especie/rf_metrics.json`:** SCLO ↔ CAPA es la confusión principal (CAPA 9 se confunde con SCLO 22 por altura/volumen similar; ver `feature_importances` `height_m, h_p90`); ASQU se separa mejor (Apocynaceae, `intensity_cv`).
- **Espacial:** `fold 1` (Centro, 4 SCLO/4 CAPA/2 ASQU/1 ANCO) es el más difícil (macro 0.40 vs 0.54), indica heterogeneidad Norte-Sur — validación espacial es clave vs random.
- **PointNet:** 0.13 con 5 clases confirma que con `n=34→38` y 1 ejemplar por clase rara, 3D no aporta sobre tabular.

## 4. Plan de Muestreo/Curación para INTA (para alcanzar `n≥10` por especie prioritaria)

**Objetivo:** pasar de `n=38` (1 HAIM/1 ANCO) a `n≥58` (+10 HAIM, +10 ANCO, +5 CAPA, +5 ASQU) para que cada fold tenga ≥3 por clase y `macro-F1` sea estable.

1. **Priorizar parcelas con HAIM/ANCO** (Bignoniaceae/Fabaceae) en pedemonte Norte (folds 0-1) donde hoy faltan; usar `species_predictions_especie.gpkg` (CAPA 1229 / ASQU 631 / SCLO 573 / ANCO 9) para guiar campo a zonas con alta prob. HAIM/ANCO según modelo actual (aunque baja confianza, indica hotspots).
2. **Protocolo curación:** re-medición con GNSS RTK (<1m), foto de copa + DAP, validación cruzada con `Copa.shp` y `trees.gpkg`; subir a `data/02_external/Arboles/` y re-correr `spatial_join --max-distance-m 7.0` y `spatial_split`.
3. **Criterio parada:** re-entrenar `tune_baselines_especie` 50 trials; si `HAIM/ANCO` alcanzan `F1 ≥0.40` por clase y `macro ≥0.60` en CV, cerrar HU8; si no, iterar.

## 5. Reproducibilidad HU8

```bash
# Baselines especie (CPU)
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie
uv run python steps/08_model/tune_baselines.py --taxonomy-level especie --output-dir data/06_reporting/tuning_results_especie
# PointNet especie (GPU Mendieta)
sbatch unc/tune_pointnet_especie.slurm   # 12×60, short
sbatch unc/train_pointnet_especie.slurm  # 60 epochs
# Predicción y exports
uv run python steps/08_model/predict_species.py --model-dir data/06_reporting/baseline_results_especie --output-dir data/06_reporting/species_predictions_especie
uv run python steps/08_model/export_predictions.py --predictions-path data/06_reporting/species_predictions_especie/predictions.csv --geometries-path data/06_reporting/trees.gpkg --output-path data/06_reporting/species_predictions_especie.gpkg
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level especie --output-path data/06_reporting/holdout_especie_111.json
```

**Entregables HU8 en `hu8-especie`:** `baseline_results_especie/` + `tuning_results_especie/` + `pointnet_results_especie/` + `species_predictions_especie.{csv,gpkg}` + `predicted_las_especie/` + `holdout_especie_111.json` + este informe. DVC stages `train_baselines_especie` etc. en `dvc.yaml` para `dvc repro`.

## 6. Limitaciones y Próximos Pasos

- Con `n=1`, HAIM/ANCO no son evaluables — informe cumple `HU8:678` “análisis de factibilidad y plan”.
- PointNet 5 clases no supera tabular con `n<50`; mantener como draft hasta `n≥10` por clase.
- `tune` y `holdout` ya son `always_changed` y `spatial CV` honesto para grupo y especie — mismo código, distinto `target_col`.
