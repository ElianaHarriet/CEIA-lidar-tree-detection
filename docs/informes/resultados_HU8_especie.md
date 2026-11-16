# Resultados - Clasificación a Nivel Especie (HU8, 5 clases, Aspirational)

> **Documento vigente - resultados de HU8 a nivel especie de septiembre de 2026 (5 clases, aspirational, n=38 a 7,0 m, 2442 árboles). Sincronizado con `consolidated_report.json`. Requiere ampliación a n≥58 para estabilidad.**
>
> Capítulo 4.2-4.3 - `Estructuras Memoria Tecnica.csv:4` y `Plantilla-para-memoria`. **Datos:** `n=38` (22 SCLO Anacardiaceae / 9 CAPA Fabaceae / 5 ASQU Apocynaceae / 1 HAIM Bignoniaceae / 1 ANCO Fabaceae, `fold_assignments.csv:38` 13/13/12) con `max_distance_m 7,0`.

## Plan de Evaluación (4.1)

**Métrica:** `macro-F1` Charter `HU8:680` `≥0,50` (y `8.1:721` `≥0,60` aspirational), `balanced_accuracy`, `per_class F1` y `confusion_matrix` 5x5. **Validación:** `spatial CV 3 folds Y-contiguous` + `hold-out 26/12` (fold 2 Norte 8 SCLO/3 ASQU/1 CAPA, 0 HAIM/ANCO) sin leakage (`evaluate_holdout.py:1`). `seed 42`, `class_weight balanced` para desbalance.

## Evaluación del Modelo (4.2)

| Modelo | HP | macro-F1 CV | hold-out 12 test | Fuente |
|---|---|---|---|---|
| **RF tuned** | `425/14/8 balanced` 50 trials | **0,543** | **0,611** `[[0,0,0,0,0],[0,1,2,0,0],[0,0,1,0,0],[0,0,0,0,0],[0,1,0,0,7]]` (8 SCLO/3 ASQU/1 CAPA) | `tuning_results_especie/summary.json:1` / `holdout_especie_111.json:1` |
| RF default `100/10/2` | `100/10/2` | 0,424 | - | `baseline_results_especie/rf_metrics.json` |
| XGB del pipeline | `175/11/0,32` | **0,524** | - | `baseline_results_especie/summary.json` |
| XGB default (histórico) | `100/6/0,1` | 0,452 | - |  |
| LGBM | `-1` | 0,226 | - |  |
| PointNet tuned 12x60 `1024 pts` | `lr 0,00023` | 0,185 | - | `pointnet_tuning_especie` |
| PointNet final 60 épocas | `32 64 128` | **0,137** (folds 0,13/0,15/0,13) | - | `pointnet_results_especie/metrics.json` |

**Per-fold CV RF tuned:** 0: 0,42 [0,0, 0,3, 0,65, 0,0, 0,86] (HAIM en train), 1: 0,54 [0,0, 0,4, 0,5, 0,0, 0,93] (ANCO en val), 2: 0,61 [0,0, 0,4, 0,5, 0,0, 0,93] hold-out. **Per-class CV:** SCLO 0,86, CAPA 0,65, ASQU 0,3, HAIM 0,0, ANCO 0,0 - `confusion [[0,1,0,0,0],[0,2,2,0,1],[0,0,7,0,2],[0,0,1,0,0],[0,1,2,0,19]]` - **SCLO↔CAPA** es la confusión principal (2 CAPA→SCLO, 1 SCLO→CAPA/ASQU) por `height_m, h_p90` similares.

**Umbral Charter:** `≥0,50` **se cumple** con RF tuned `0,543` (y hold-out `0,611` con caveat de test sin raras), pero `≥0,60` aspirational **no** con CV honesto (0,543 < 0,60) por `n=1` HAIM/ANCO.

## Análisis de Errores (4.3)

- **HAIM/ANCO (n=1):** F1 0 en 2 folds - no aprendibles, solo sirven para informe de factibilidad.
- **ASQU (n=5):** F1 0,3, confundido con CAPA/SCLO por `intensity_cv` y `saturation_mean` intermedios (Apocynaceae vs Fabaceae/Anacardiaceae).
- **CAPA→SCLO (2) y SCLO→CAPA (1):** Fabaceae vs Anacardiaceae con `area_m2, height_m` solapados; fold 1 Centro es el más difícil (macro 0,40 vs 0,54).
- **Espacial:** test Norte sin HAIM/ANCO infla hold-out a 0,611, no representativo.

## Reproducibilidad

```bash
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir baseline_results_especie
uv run python steps/08_model/tune_baselines.py --taxonomy-level especie --output-dir tuning_results_especie
uv run python steps/09_pointnet/train.py --taxonomy-level especie --output-dir pointnet_results_especie
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level especie --output-path holdout_especie_111.json
```

`dvc.yaml:train_baselines_especie` etc. Entregables: `baseline_results_especie/` + `species_predictions_especie.gpkg`/`predicted_las_especie` (2442) + `holdout_especie_111.json` y `HU8_factibilidad.md`.
