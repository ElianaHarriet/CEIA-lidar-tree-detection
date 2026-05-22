# Data Structure And Pipeline Artifacts

Este documento resume la estructura de carpetas del proyecto y el rol de cada directorio dentro del pipeline actual en `main`.

El proyecto usa:
- **DVC** para versionado de datos y orquestación de stages
- **uv** para gestión de dependencias y ejecución reproducible

---

## Directorios De Datos

### `data/01_raw/`

Contiene los archivos LiDAR originales (`.las` / `.laz`).

- fuente primaria del pipeline
- directorio inmutable
- no debe modificarse durante el procesamiento

### `data/01_raw_tiles/`

Contiene los tiles `.laz` generados por `tiling.py`.

- salida del stage `tiling`
- entrada para `eda` y `denoise`

### `data/02_external/`

Contiene capas externas provistas por INTA.

- `Copa/` → polígonos de copas
- `Arboles/` → puntos con atributos de campo

### `data/03_interim/`

Contiene artefactos intermedios del pipeline.

En el estado actual del proyecto, el subdirectorio relevante es:

- `cleaned_tiles/` → tiles LiDAR luego del denoising

### `data/04_features/`

Contiene salidas de bloques de feature engineering, clasificación y segmentación.

Subdirectorios actuales:

- `classified_tiles/` → tiles `.laz` con ruido (clase 7) removido (HU2). Eliminado por `cleanup_classified` tras la normalización.
- `normalized_tiles/` → tiles `.laz` con `HeightAboveGround` (HAG) calculado vía PDAL (HU3)
- `dtm/` → rasters GeoTIFF del Modelo Digital de Terreno a 2 m de resolución (HU4)
- `dsm/` → rasters GeoTIFF del Modelo Digital de Superficie a 2 m de resolución (HU4)
- `segmented_tiles/` → tiles `.laz` con dims extra `HeightAboveGround` + `treeID` (HU5; 2.671 árboles, IDs globales [1..2671])
- `segmented_tiles_dedup/` → tiles `.laz` idénticos a los anteriores pero con `treeID=-1` en puntos pertenecientes a árboles de borde descartados (Step 15; 49/54 tiles parchados, 7.6M puntos reasignados)

### `data/05_models/`

Reservado para checkpoints, configuraciones de entrenamiento y artefactos de modelado.

### `data/06_reporting/`

Contiene reportes JSON y artefactos de salida del pipeline.

Reportes producidos por stage:

| Archivo | Producido por |
|---|---|
| `tiling_report.json` | `tiling` |
| `eda_report.json` | `eda` |
| `denoise_report.json` | `denoise` |
| `label_ingestion_report.json` | `ingest_labels` |
| `consistency_report.json` | `consistency_check` |
| `classification_report.json` | `classify_ground_veg` |
| `ground_baseline_report.json` | `check_ground_baseline` |
| `normalization_report.json` | `normalize_heights` |
| `dtm_report.json` | `generate_dtm` |
| `dsm_report.json` | `generate_dsm` |
| `cleanup_classified_report.json` | `cleanup_classified` |
| `param_sweep_results.json` | `param_sweep` |
| `segmentation_report.json` | `segment_trees` |
| `segmentation_validation_report.json` | `validate_segmentation` |
| `global_ids_report.json` | `consolidate_global_ids` |
| `tree_outputs_report.json` | `generate_tree_outputs` |
| `trees.gpkg` | `generate_tree_outputs` (GeoPackage: capas `apices` y `crowns`) |

---

## Estructura Del Pipeline Actual

El DAG actual definido en `dvc.yaml` tiene 17 stages:

```text
data/01_raw/ → tiling → eda
                        └─ denoise → ingest_labels → consistency_check
                                                           └─ classify_ground_veg
                                                                └─ cleanup_classified
                                                                     └─ check_ground_baseline
                                                                          └─ normalize_heights
                                                                               ├─ generate_dtm
                                                                               ├─ generate_dsm
                                                                               └─ param_sweep
                                                                                    └─ segment_trees
                                                                                         ├─ validate_segmentation
                                                                                         └─ consolidate_global_ids
                                                                                              └─ generate_tree_outputs
                                                                                                   └─ clean_border_tiles
```

Relación entre stages y carpetas:

| Stage | Lee de | Escribe en |
|---|---|---|
| `tiling` | `data/01_raw/` | `data/01_raw_tiles/` |
| `eda` | `data/01_raw_tiles/` | `data/06_reporting/eda_report.json` |
| `denoise` | `data/01_raw_tiles/` | `data/03_interim/cleaned_tiles/` |
| `ingest_labels` | `data/01_raw/`, `data/02_external/` | `data/06_reporting/label_ingestion_report.json` |
| `consistency_check` | `data/03_interim/cleaned_tiles/`, `data/02_external/` | `data/06_reporting/consistency_report.json` |
| `classify_ground_veg` | `data/03_interim/cleaned_tiles/`, `consistency_report.json` | `data/04_features/classified_tiles/`, `classification_report.json` |
| `check_ground_baseline` | `data/04_features/classified_tiles/` | `data/06_reporting/ground_baseline_report.json` |
| `normalize_heights` | `data/04_features/classified_tiles/`, `ground_baseline_report.json` | `data/04_features/normalized_tiles/`, `normalization_report.json` |
| `generate_dtm` | `data/04_features/classified_tiles/` | `data/04_features/dtm/`, `dtm_report.json` |
| `generate_dsm` | `data/04_features/classified_tiles/` | `data/04_features/dsm/`, `dsm_report.json` |
| `cleanup_classified` | reportes anteriores (sentinel) | `cleanup_classified_report.json` |
| `param_sweep` | `data/04_features/normalized_tiles/`, `data/02_external/Copa/` | `outputs/figures/param_sweep_results.json` |
| `segment_trees` | `data/04_features/normalized_tiles/`, params | `data/04_features/segmented_tiles/`, `segmentation_report.json` |
| `validate_segmentation` | `data/04_features/segmented_tiles/`, `data/02_external/Copa/` | `data/06_reporting/segmentation_validation_report.json` |
| `consolidate_global_ids` | `data/04_features/segmented_tiles/` | `data/06_reporting/global_ids_report.json` |
| `generate_tree_outputs` | `data/04_features/segmented_tiles/`, `global_ids_report.json` | `data/06_reporting/trees.gpkg`, `tree_outputs_report.json` |
| `clean_border_tiles` | `data/04_features/segmented_tiles/`, `tree_outputs_report.json` | `data/04_features/segmented_tiles_dedup/` |

---

## Convenciones

- los datos crudos no se reescriben
- cada stage escribe en su propia salida
- los reportes viven en `data/06_reporting/`
- la configuración del pipeline vive en `params.yaml`
- la definición del DAG vive en `dvc.yaml`

---

## Referencias Relacionadas

- `README.md` → entrada general al repo y comandos frecuentes
- `steps/01_ingestion/README.md` → detalle técnico del bloque de ingesta
- `DVC_GUIDE.md` → guía rápida de uso de DVC en este proyecto