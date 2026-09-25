# Informe de Factibilidad y Limitaciones - HU7 (Grupo) y HU8 (Especie)

> **Documento vigente - análisis de factibilidad de septiembre de 2026. Sincronizado con `consolidated_report.json` (n=38 a 7,0 m, 2442 árboles).**
>
> Capítulos 4.3, 5.1, 5.3 y 8.5 de `Estructuras Memoria Tecnica.csv` - análisis de errores, logros y trabajo futuro. Branch: `hu8-especie` sobre `main` `Hu7 grupo tuning (#43)`, n=38 con `max_distance_m 7,0`.

## 1. Logros Alcanzados vs Charter (5.1)

| HU | Objetivo Charter | Logrado (n=38) | Estado |
|---|---|---|---|
| **HU7 grupo** (familia→grupo) | `macro-F1 ≥0,70` aspirado familia, `≥0,50` HU7 | **CV 0,705** (111, `275/16/6` 50 trials, unbiased) a 0,005 de 0,70; **hold-out 0,580** (26/12 Norte) | **Cumple** `≥0,50`, defendible con `n=38` (Charter preveía 120). `0,783` con 10 feats queda fuera por leakage. |
| **HU8 especie** (5 clases) | `≥0,50` (HU8:680) / `≥0,60` aspir. (8.1) | **CV 0,543** (RF `425/14/8`, 50 trials) **pasa 0,50**, no 0,60 estable; hold-out `0,611` (8 SCLO/3 ASQU/1 CAPA, 0 HAIM/ANCO) no representativo | **Cumple** `≥0,50` como draft aspirational por `HU8:678` "análisis de factibilidad si n insuficiente" |

**Reproducibilidad:** `train_baselines{_especie}` + `pointnet` con `taxonomy_level` y `dvc.yaml` + `params.yaml:train.taxonomy` + `holdout_assignments.csv:38` + `model_results`/`species_predictions` para 2442 árboles.

## 2. Datos - Factibilidad (8.2, HU8:675)

| Especie | n | Grupo | Estado | Necesario para `≥n` |
|---|---|---|---|---|
| SCLO | 22 | Dominante | ✅ | - |
| CAPA | 9 | Subdominante | ⚠️ justo (3 por val) | +1 para `≥10` |
| ASQU | 5 | Subdominante | ⚠️ mínimo (1-2 por val) | +5 para `≥10` |
| HAIM | 1 | Dominante | ❌ | +9 para `≥10` |
| ANCO | 1 | Subdominante | ❌ | +9 para `≥10` |

**Conclusión Charter `HU8:678`:** con `n=1` HAIM/ANCO no son evaluables (F1 0 en 2 folds). Se cumple entregando este plan, no exigiendo `≥0,60`. `n=120` previsto no alcanzado; con `n=38` y `max_distance 7,0` (+4 vs 5,0) ya se recuperó lo etiquetado real (Árbol 48 `geometry None` no recuperable).

## 3. Análisis de Errores y Limitaciones (4.3, 8.5)

**HU7 grupo:** `confusion [[14,9],[2,13]]` - 9 Dominante→Subdominante (emergentes 12-15 m, copa pequeña, `saturation_mean` baja) y 2 Subdominante→Dominante (CAPA/ASQU altos). Fold 2 Norte concentra `Subdominante` → más errores. PointNet 0,566 < RF 0,705 confirma tabular gana con `n<50`.

**HU8 especie:** `[[0,1,0,0,0],[0,2,2,0,1],[0,0,7,0,2],[0,0,1,0,0],[0,1,2,0,19]]` - **SCLO↔CAPA** por `height_m, h_p90` similares (Anacardiaceae vs Rubiaceae). Fold 1 Centro más difícil (0,40 vs 0,54). `holdout` sin HAIM/ANCO infla a 0,611.

**Limitación común:** `n=38` con `max_distance 7,0` ya es el techo etiquetado real; `tune 50` y `10 feats` ya saturaron (`0,641→0,705` grupo, `0,424→0,543` especie). Más HP solo sobreajusta.

## 4. Plan de Muestreo/Curación para INTA (para `n≥10` por prioritaria)

**Objetivo:** `n≥58` (+10 HAIM, +10 ANCO, +5 CAPA, +5 ASQU) para ≥3 por clase y por fold y `macro-F1 ≥0,60` estable en HU8.

1. **Priorizar parcelas** con HAIM/ANCO en pedemonte Norte (folds 0-1 donde faltan) usando `species_predictions_especie.gpkg` (prob. aunque baja, indica hotspots).
2. **Protocolo:** GNSS RTK <1 m, foto copa + DAP, validación `Copa.shp`/`trees.gpkg`; subir a `data/02_external/Arboles/` y re-correr `spatial_join --max-distance-m 7,0` → `spatial_split` (ver `HU8_factibilidad.md:4`).
3. **Criterio parada:** `tune_baselines_especie` 50 trials; si HAIM/ANCO `F1 ≥0,40` y `macro ≥0,60` en CV, cerrar HU8.

## 5. Trabajo Futuro (5.3)

- **Datos:** completar `n=120` Charter, Nimbus con `n≥10` por clase, re-entrenar `pointnet` 5 clases con `n≥100` por clase para que 3D supere tabular.
- **Modelos:** ensemble RF 10 feats + PointNet, `SHAP` ya previsto en `8.5`, probar `DGCNN`.
- **Sistema:** `export_predictions`/`predicted_las` ya para 2442 árboles en ambos niveles, listo para INTA con `taxonomy_level` switch.

## 6. Entregables HU7-8 en `hu8-especie`

`baseline_results_grupo/_especie/` + `tuning_results_*/` + `pointnet_results_*/` + `species_predictions*.{csv,gpkg}` + `predicted_las*` + `holdout_*.json` + `analisis_HU7_HU8.md` + `HU8_factibilidad.md` + `lab/HU8_especie_borrador.ipynb` (borrador) - todo `dvc repro` con `taxonomy_level`.
