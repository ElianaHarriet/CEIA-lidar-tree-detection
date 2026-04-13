# Bitácora del Proyecto — Detección de Árboles con LiDAR

Este directorio contiene la bitácora técnica del proyecto. Cada bloque temático tiene su propio subdirectorio con la documentación de metodología, decisiones técnicas y hallazgos.

Estos documentos componen la **memoria técnica del proyecto** y sirven como base para las secciones de metodología de la tesis.

## Estructura

| Directorio | Bloque | Estado |
|---|---|---|
| [`00_contexto/`](00_contexto/) | Planificación, stakeholders y setup inicial | ✅ Completo |
| [`01_ingestion/`](01_ingestion/) | Ingesta y validación de datos | ✅ Completo |
| `02_features/` | Feature engineering (por implementar) | 🔜 |
| `03_model/` | Entrenamiento del modelo | 🔜 |
| `04_evaluation/` | Evaluación y validación | 🔜 |

## Dataset

- **Vuelo LiDAR:** ~40 ha de bosque, archivo `.las` clasificado con correcciones
- **Copa.shp:** 47 polígonos de copa de árboles de gran tamaño evaluados a campo
- **Arboles.shp:** 48 puntos con atributos de campo (especie, perímetro, altura)
- **CHM:** Modelo de altura de copas (raster)
- **DTM:** Modelo de elevación de terreno (raster)
- **CRS:** EPSG:5346 (POSGAR 2007 / Argentina Zona 4)

## Especies etiquetadas

| Especie | N |
|---|---|
| SCLO | 24 |
| CAPA | 14 |
| ASQU | 6 |
| ANCO | 3 |
| HAIM | 1 |
| **Total** | **48** |
