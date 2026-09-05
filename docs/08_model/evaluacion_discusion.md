# Evaluación y discusión — HU7 grupo / HU8 especie (Sprint 11)

> **Bajado a texto para memoria** `taller/memoria` — **Sprint 11** `Generación reportes + Errores + SHAP` `feat/shap-grupo-reportes e52619c` `n=38` `7.0m` `consolidated_report` `error_analysis` `shap_grupo`

## 1. Reporte consolidado (Charter 8.5)

**HU7 grupo 23 Dominante /15 Subdominante** `RF 275/16/6 balanced_subsample 111` `SOTA 0.705 ±0.109 micro 0.711 P 0.875/0.591 R 0.609/0.867 CM [[14,9],[2,13]]` `holdout 26/12 Norte 0.580 P 1.0/0.444 R 0.375/1.0 [[3,5],[0,4]]` `train 38 0.974` referencia overfit. **HU8 especie 22/9/5/1/1** `RF 425/14/8 0.544 ±0.059 micro 0.705 P 0.0/0.50/0.58/0.0/0.86` `holdout 0.611` `HAIM/ANCO n=1 F1 0` no aprendible — draft `HU8_factibilidad` `n≥58`.

**Validación espacial intra-sitio** `Y-contiguous 3` `fold2 Norte 0.580` más difícil `8Dom/4Subd` vs `fold1 0.845` — variabilidad `std 0.109` reportada.

## 2. Errores y patrones (Charter 8.5)

**FP/FN tipificado:** `Dominante→Subdominante 5/12 holdout` `FP Subdominante 5` `FN Dominante 5` `Subd→Dom 0` — emergentes `15-20m 62% n=8` `12-15m 0%` `20-50m 0%` confundidos con intermedios; `density 150-220 44% n=9` `220-300 33% n=3` no discrimina; `zona` `tile (4,3)67% n=3` Norte concentra `Subdominante` CAPA. `CV 38` `cv_errors.gpkg 96K` `5` mismos `Dominante→Subdominante` que `holdout`. **Especie** `ASQU→CAPA 2` `SCLO→ASQU 1` `SCLO↔CAPA` `height_m h_p90` similares — `Anacardiaceae vs Rubiaceae`.

**Umbrales:** `RF argmax 0.5` sin post-hoc; no calibración `n=38` insuficiente (Charter 8.5:961).

## 3. SHAP grupo (Charter 8.5 / 12.2)

**TreeSHAP 38×111** `RF` `mean|SHAP| Subdominante` `saturation_mean 0.029 > intensity_cv 0.027 > height_m 0.023` vs `Gini 0.071/0.063/0.059` — SHAP corrige sesgo `height_m` continua; **XGB gain** `saturation_mean 0.112` confirma Charter `8.5` `RF/XGB`. `structural sum 0.207 mean/feat 0.0077 vs RGB 0.198 0.0024` — RGB aporta pero no domina. `permutation 50× holdout 0.580` honesto `height_m 0.061`. `beeswarm 152K` `Dominante -SHAP` `bar 56K` `dependence saturation_mean` umbral `≈0.15` separa; `15-19m 380m²` cluster `error_scatter`.

## 4. Discusión

`SOTA 0.705 a 0.005 de ≥0.70 familia` defendible con `n=38` vs `120` Charter; `holdout 0.580` generalización Norte menor que `CV` por `Y` desbalance. `PointNet 0.566` < tabular con `n<50` — tabular gana con pocos datos. `RGB` ya integrado `111` — `saturation_mean` top 1 valida `HU6 ≥2-3pp`. `HAIM/ANCO n=1` exige `plan muestreo n≥58 (+10 HAIM/ANCO) GNSS RTK <1m` pedemonte Norte para `≥0.60` estable.

## 5. Entregables

`consolidated_report.json:19K` `consolidated_report.md:4.7K` `error_analysis/errors.gpkg 96K` `shap_grupo/shap_values.parquet 80K` `species_predictions.gpkg 492K 2442` `predicted_las/ 2443` — `dvc repro` `consolidated_report` `error_analysis` `shap_grupo` y `docs/08_model/analisis_HU7_HU8.md:20` prolijo para `Chapter4/5`.

*Fuente: `forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.md` `error_analysis/error_report.md` `shap_grupo/shap_report.md` `HU8_factibilidad.md`.*
