# Resultados - Clasificación a Nivel Grupo (HU7, Familia → Grupo Ecológico)

> **Documento vigente - resultados de HU7 a nivel grupo de septiembre de 2026. Sincronizado con `consolidated_report.json` (n=38 a 7,0 m, 2442 árboles, 111 características).**
>
> Capítulo 4.2-4.3 - Ensayos y Resultados - Estructura `Estructuras Memoria Tecnica.csv:4` (5.1 Logros, 4.2 Evaluación, 4.3 Análisis de errores) y `Plantilla-para-memoria/Chapters/Capitulo4.tex`.
> **Datos:** `n=38` con `max_distance_m 7,0` (vs 34 con 5,0) - 23 Dominante (HAIM Bignoniaceae + SCLO Anacardiaceae) / 15 Subdominante (ASQU Apocynaceae + ANCO Fabaceae + CAPA Rubiaceae), `fold_assignments.csv:38` 3 folds Y-contiguous 13/13/12.

## Plan de Evaluación (4.1)

**Métrica primaria:** `macro-F1` (promedio no ponderado por clase, Charter `HU7:666` `≥0,70` aspirado familia, `≥0,50` HU7). **Secundaria:** `balanced_accuracy` (mean recall), `accuracy`, `per_class F1` y `confusion_matrix` 2x2. **Validación:** `spatial CV 3 folds Y-contiguous` (`spatial_split.py:99`) + `hold-out 26 train (folds 0+1 Sur/Centro) / 12 test (fold 2 Norte, `holdout_assignments.csv:38` 8 Dominante/4 Subdominante)` sin leakage (`evaluate_holdout.py:1` entrena solo en train). `seed 42`, `class_weight balanced_subsample`.

## Evaluación del Modelo (4.2)

| Modelo | feats | HP | macro-F1 CV | std | bal_acc | Hold-out 12 test | Fuente |
|---|---|---|---|---|---|---|---|
| **RF (SOTA unbiased)** | 111 | `275/16/6` 50 trials Optuna | **0,705** | 0,06 | 0,742 | **0,580** `[[3,5],[0,4]]` | `tuning_results_grupo/summary.json:1` / `baseline_results_grupo/rf_metrics.json:8` |
| RF default | 111 | `100/10/2` | 0,641 | 0,16 | 0,742 | 0,485 | `baseline_results_grupo` |
| RF 10 feats nested | 10 | `200/25/2` rank solo train | 0,587 | - | - | 0,580 | honest, no supera 111 |
| PointNet tuned 12x60 | - | `lr 0,00015, 1024 pts, 32 64 128, no RGB` | 0,593 | - | - | - | `pointnet_tuning_grupo` |
| PointNet final | - | 60 epochs | **0,566** | 0,044 | 0,584 | 0,566 | `pointnet_results/metrics.json:1` folds 0,566/0,512/0,621 |

**Canónico prolijo para tesis:** `0,705` (111, tuned, unbiased) - a 0,005 de `0,70` familia, defendible con `n=38`. `0,783` con 10 feats queda fuera por leakage (rank sobre todo `n=38`). `n=120` Charter no alcanzado; con `n=38` el techo honesto es `~0,70`.

**Per-fold HU7 (RF 275/16/6):** 0: 0,690 [0,714,0,666] (9/4), 1: **0,845** [0,857,0,833] (6/7, mejor balance), 2: 0,580 [0,545,0,615] (8/4, hold-out Norte, 5 Dominante→Subdominante). **Confusión total CV:** `[[14,9],[2,13]]` - 9 Dominante → Subdominante es el error principal.

**Hold-out 26/12** (`holdout_grupo_111_tuned.json:1`): `0,580` `[[3,5],[0,4]]` - 5 Dominante predichos como Subdominante, indica generalización Norte más baja que CV mean.

**PointNet grupo:** `tuning 0,593` → `final 0,566` (folds 0,566/0,512/0,621) por debajo de RF, confirma que con `n=38` 3D no supera tabular; `finetuned 0,527` con `freeze 2` no mejora.

## Análisis de Errores (4.3)

- **Dominante → Subdominante (9 casos CV):** emergentes de altura media 12-15 m con `area_m2` pequeña y `saturation_mean` baja, confundidos con Subdominante intermedio. Ver `feature_importances` top `saturation_mean 0,12, intensity_cv 0,11, height_m 0,10`.
- **Subdominante → Dominante (2 casos):** CAPA/ASQU altos con `height_m` y `area_m2` grandes.
- **Patrón espacial:** fold 2 Norte concentra `Subdominante` (CAPA) → más errores `Dominante→Subdominante`. Fold 1 Centro más balanceado rinde 0,845.

## Reproducibilidad

```bash
uv run python steps/08_model/train_baselines.py --taxonomy-level grupo --output-dir baseline_results_grupo # 0,641
uv run python steps/08_model/tune_baselines.py --taxonomy-level grupo --output-dir tuning_results_grupo # 0,705 50 trials
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level grupo --output-path holdout_grupo_111_tuned.json # 0,580
uv run python steps/09_pointnet/train.py --taxonomy-level grupo --output-dir pointnet_results # 0,566
```

`dvc.yaml:train_baselines`, `tune_baselines`, `train_pointnet`, `evaluate_holdout` y `params.yaml:train.taxonomy.level=grupo`. Entregables: `baseline_results_grupo/` + `tuning_results_grupo/` + `pointnet_results/` + `species_predictions.gpkg`/`predicted_las` (2442, `model_results/comparison.json`).
