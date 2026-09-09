
# Entregables

> Archivos listos en `forest_lidar_pipeline/data/06_reporting/` con sistema EPSG:5346 y 2.442 árboles para monitoreo de 200 a 300 hectáreas.

## Qué entregar

| Archivo | Tamaño | Qué es | Abrir con |
|---|---|---|---|
| `species_predictions.gpkg 492K` | `2442` filas | `HU7 grupo` `Dominante/Subdominante` `proba_*` `geom ápice` | QGIS |
| `species_predictions_especie.gpkg 492K` | `2442` | `HU8 draft 5 spp` | QGIS |
| `predicted_las/ 2443 LAZ 1.6G` | `treeID` | `HU7` por árbol `LIDAR - treeID` | CloudCompare `laspy` |
| `predicted_las_especie/ 2443 LAZ` | `treeID` | `HU8` | idem |
| `trees.gpkg 1.7M` | `2442` | `detector` sin especie `crown` | QGIS |
| `consolidated_report.json 20K` `md 4.7K` `4 PNG CM` | — | `0.705 CV` `0.580 holdout` `P/R` `train 0.974` | `md` |
| `error_analysis/errors.gpkg 96K` `error_map 48K` | `12` | `holdout 12` `FP/FN` `zona (4,3) 67%` | QGIS |
| `shap_grupo/shap_values 38×111 80K` `beeswarm 152K` | — | `saturation_mean 0.029` `XGB 0.112` | `python` |

## QGIS — 3 pasos

1. `QGIS → Capa → Añadir capa → Vector → species_predictions.gpkg` `CRS 5346`
2. `Propiedades → Simbología → Categorizado → predicted_species` `Dominante verde Subdominante naranja`
3. `Etiquetas → proba_Dominante` `>0.7` opaco, `0.5-0.7` translúcido

```bash
# verificar sin QGIS
ogrinfo forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg -al -so | head -n 20
lasinfo forest_lidar_pipeline/data/06_reporting/predicted_las/10.laz | head -n 20
```

## `predicted_las` — por árbol

`export_predicted_las` crea `10.laz` `11.laz` … `2445.laz` cada uno con puntos `treeID` `HeightAboveGround` `RGB`. Útil para `INTA` auditar copa `15-20m 62% error`.

```bash
uv run python steps/08_model/export_predicted_las.py --input data/06_reporting/trees.gpkg --output data/06_reporting/predicted_las
```

## `site_summary` + `features`

* `site_summary_table.csv` `60 ind/ha` `cobertura 380m² 15-19m`
* `tree_features.parquet 27` `tree_features_with_rgb.parquet 111` `features_dictionary.yaml 19K` para `RF` propio `INTA`

## Reproducir entregables

```bash
cd forest_lidar_pipeline
uv run dvc repro export_predictions        # HU7 GPKG
uv run dvc repro export_predictions_especie # HU8
uv run dvc repro export_predicted_las      # LAZ
uv run dvc repro generate_consolidated_report analyze_errors explain_shap_grupo
```

## Transferir a terceros

Zip `species_predictions.gpkg` + `consolidated_report.md` + `error_map.png` + `shap_beeswarm.png` + `README hand-off` `4` `md` — `CC BY` `INTA` propiedad, permiso publicación.

Ver [Operación](operacion.md) para `dvc repro`.
