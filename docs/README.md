# Bitácora Del Proyecto — Detección De Árboles Con LiDAR

Este directorio concentra la memoria técnica del proyecto. Su función es documentar el contexto, la metodología y las decisiones relevantes de cada bloque de trabajo sin depender del historial de tickets o PRs.

Estos documentos sirven como base de redacción para la tesis y como referencia técnica del estado actual de `main`.

## Índice

| Directorio | Contenido | Estado |
|---|---|---|
| [`00_contexto/`](00_contexto/) | origen del proyecto, stakeholders, decisiones de stack y setup inicial | ✅ Completo |
| [`01_ingestion/`](01_ingestion/) | incorporación del dataset, validaciones, pipeline DVC y resultados del bloque de ingesta | ✅ Completo |
| [`02_classification/`](02_classification/) | clasificación suelo/no-suelo de HU2, decisiones metodológicas y contrato de salida | ✅ Completo |
| [`03_preprocessing/`](03_preprocessing/) | normalización HAG (HU3) y rasterización DTM/DSM (HU4): algoritmos, parámetros y resultados | ✅ Completo |
| [`04_segmentation/`](04_segmentation/) | segmentación individual de árboles (HU5): VWF pixel-level + watershed marker-controlled, F1=0.8163, IDs globales consolidados | ✅ Completo |
| `05_features/` | feature engineering por árbol individual | 🔜 Pendiente |
| `06_model/` | entrenamiento y experimentación | 🔜 Pendiente |
| `07_evaluation/` | evaluación y validación final | 🔜 Pendiente |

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

## Estado Actual

La documentación consolidada hasta ahora cubre de forma estable:

- contexto del proyecto
- origen y validación inicial del dataset LiDAR
- pipeline de ingesta y consistencia en `main`
- clasificación suelo/no-suelo de HU2 y su reporte reproducible
- normalización HAG (HU3) y rasterización DTM/DSM (HU4)
- segmentación individual de árboles (HU5) — **v2: VWF pixel-level + Watershed marker-controlled** (ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr)): recall=0.8511 ✅, precision=0.7843 ⚠️, F1=**0.8163** ✅ — mejora desde F1=0.4762 de v1 (LMF tile-mean + KD-tree). 2671 árboles detectados en 54 tiles con IDs globales únicos y contiguos [1..2671]

Las etapas de feature engineering, entrenamiento y evaluación del modelo todavía no están documentadas en esta bitácora.
