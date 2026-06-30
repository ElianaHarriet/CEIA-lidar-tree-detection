# Bitácora Del Proyecto — Detección De Árboles Con LiDAR

Este directorio concentra la memoria técnica del proyecto. Su función es documentar el contexto, la metodología y las decisiones relevantes de cada bloque de trabajo sin depender del historial de tickets o PRs.

Estos documentos sirven como base de redacción para la tesis y como referencia técnica del estado actual de `main`.

## Índice

| Directorio | Contenido | Estado |
|---|---|---|
| [`00_contexto/`](00_contexto/) | origen del proyecto, stakeholders, decisiones de stack y setup inicial | ✅ Completo |
| [`01_ingestion/`](01_ingestion/) | incorporación del dataset, validaciones, pipeline DVC y resultados del bloque de ingesta | ✅ Completo |
| [`02_classification/`](02_classification/) | clasificación suelo/no-suelo de HU2, decisiones metodológicas y contrato de salida | ✅ Completo |
| [`03_preprocessing/`](03_preprocessing/) | normalización HAG (HU3): baseline de suelo, `filters.hag_nn`, controles y reportes por tile | ✅ Completo |
| [`04_segmentation/`](04_segmentation/) | segmentación individual de árboles (HU5): VWF pixel-level + watershed marker-controlled, F1=0.8163, IDs globales consolidados | ✅ Completo |
| [`05_rasterization/`](05_rasterization/) | generación de DTM y DSM: algoritmos TIN y Max-Z binning, reportes por tile | ✅ Completo |
| [`06_site_summary/`](06_site_summary/) | resumen por sitio: conteo, densidad, cobertura de copas y exportación GeoJSON | ✅ Completo |
| [`07_features/`](07_features/) | extracción de features estructurales (HU5) y espectrales RGB (HU6) por árbol | ✅ Completo |
| `06_model/` | entrenamiento y experimentación | 🔜 Pendiente |
| `07_evaluation/` | evaluación y validación final | 🔜 Pendiente |

## Mapeo De Directorios

La numeración entre `steps/`, `data/` y `docs/` es histórica. Esta tabla clarifica la correspondencia:

| Stage | `steps/` | `data/` | `docs/` | DVC stages |
|---|---|---|---|---|
| Ingesta | `01_ingestion` | `01_raw`, `01_raw_tiles`, `03_interim` | `01_ingestion` | `tiling`, `eda`, `denoise`, `ingest_labels`, `consistency_check` |
| Clasificación | `02_classification` | `04_features/classified_tiles` | `02_classification` | `classify_ground_veg` |
| Normalización | `03_normalization` | `04_features/normalized_tiles` | `03_preprocessing` | `check_ground_baseline`, `normalize_heights` |
| Rasterización | `04_rasterization` | `04_features/dtm`, `04_features/dsm` | `05_rasterization` | `generate_dtm`, `generate_dsm`, `cleanup_classified` |
| Segmentación | `05_segmentation` | `04_features/segmented_tiles`, `06_reporting` | `04_segmentation` | `segment_trees`, `validate_segmentation`, `consolidate_global_ids`, `generate_tree_outputs`, `clean_border_tiles` |
| Site summary | `06_site_summary` | `06_reporting` | `06_site_summary` | `generate_site_summary` |
| Feature extraction | `07_features` | `04_features`, `06_reporting` | `07_features` | `extract_features` |
| RGB integration | `07_features` | `04_features`, `06_reporting` | `07_features` | `integrate_rgb` |

**Nota:** `data/` usa nombres funcionales (`raw`, `interim`, `features`, `reporting`) mientras que `steps/` y `docs/` usan numeración secuencial.

## Cómo Leer Esta Carpeta

- empezar por [`00_contexto/`](00_contexto/) para entender el problema, el vínculo con INTA y las decisiones fundacionales
- seguir con [`01_ingestion/`](01_ingestion/) para ver cómo se incorporó y validó el primer dataset real
- continuar con [`02_classification/`](02_classification/) para ver la decisión de reutilizar clasificación del proveedor en HU2
- continuar con [`03_preprocessing/`](03_preprocessing/) para ver la normalización HAG (HU3) y la generación de DTM/DSM (HU4)
- continuar con [`04_segmentation/`](04_segmentation/) para ver la segmentación individual de árboles (HU5) y la validación contra etiquetas de campo
- usar los README del pipeline solo como apoyo operativo

## Documentación De Apoyo

Para operación y reproducibilidad del pipeline:

- [`../forest_lidar_pipeline/README.md`](../forest_lidar_pipeline/README.md)
- [`../forest_lidar_pipeline/steps/01_ingestion/README.md`](../forest_lidar_pipeline/steps/01_ingestion/README.md)
- [`../forest_lidar_pipeline/steps/02_classification/README.md`](../forest_lidar_pipeline/steps/02_classification/README.md)
- [`../forest_lidar_pipeline/steps/05_segmentation/README.md`](../forest_lidar_pipeline/steps/05_segmentation/README.md)
- [`../forest_lidar_pipeline/DATA_STRUCTURE.md`](../forest_lidar_pipeline/DATA_STRUCTURE.md)
- [`../forest_lidar_pipeline/DVC_GUIDE.md`](../forest_lidar_pipeline/DVC_GUIDE.md)

Documentación adicional de tesis:

- [`00_contexto/design_decisions.md`](00_contexto/design_decisions.md)
- [`00_contexto/development_timeline.md`](00_contexto/development_timeline.md)
- [`05_rasterization/metodologia.md`](05_rasterization/metodologia.md)
- [`reporting/outputs_reference.md`](reporting/outputs_reference.md)
- [`informes/thesis_structure.md`](informes/thesis_structure.md)
- [`informes/figures_index.md`](informes/figures_index.md)

## Estado Actual

La documentación consolidada cubre:

- **00_contexto:** origen del proyecto, stakeholders y decisiones de stack
- **01_ingestion:** incorporación del dataset, validaciones y pipeline DVC
- **02_classification:** clasificación suelo/no-suelo (HU2) y contrato de salida
- **03_preprocessing:** normalización HAG (HU3), baseline de suelo y parámetros
- **04_segmentation:** VWF pixel-level + watershed marker-controlled, F1=0.8163, 2442 árboles tras deduplicación
- **05_rasterization:** DTM (TIN interpolation) y DSM (Max-Z binning), resolución 2 m
- **06_site_summary:** tabla por sitio, densidad y cobertura de copas, exportación GeoJSON
- **07_features:** 24 features estructurales (volumen, altura, forma, asimetría, intensidad, retornos) + 84 features espectrales RGB (media, desvío, percentiles, índices vegetación, textura, estratificación vertical, soleado/sombreado, correlaciones, base copa), QC 0 % faltantes, diccionario publicado, matriz de correlación + visualizaciones

**Pendiente:** `06_model` y `07_evaluation`.
