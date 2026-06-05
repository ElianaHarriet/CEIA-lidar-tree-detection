# Indice de figuras y visuales

> Last Updated: 2026-06-05
> Purpose: catalogar visuales generados para reutilizacion en informe/tesis.

---

## 1. Visuales de exploracion y calidad (pipeline)

Fuente: `forest_lidar_pipeline/outputs/figures/`

| Archivo | Tipo | Uso sugerido en tesis |
|---|---|---|
| `density_comparison.png` | grafico comparativo | justificar heterogeneidad de densidad por tile |
| `height_distributions.png` | distribuciones | describir perfil vertical del dataset |
| `quality_summary.png` | resumen QA | mostrar chequeos de calidad iniciales |
| `spatial_coverage.png` | cobertura espacial | visualizar extension del vuelo procesado |
| `tiles_profile_lateral.png` | perfil lateral | explicar estructura vertical de puntos |
| `tiles_validation.png` | validacion de tiles | soporte para controles de ingesta |
| `tiles_validation_simple.png` | validacion simplificada | version sintetica para anexos |
| `Pasto_tile_000_000_3d.png` | render 3D demo | material didactico de setup inicial |
| `Taller UNJu_tile_000_000_3d.png` | render 3D demo | material didactico de setup inicial |
| `Taller UNJu_tile_000_001_3d.png` | render 3D demo | material didactico de setup inicial |

---

## 2. Inspeccion por arbol

Fuentes:
- `forest_lidar_pipeline/outputs/figures/tree_inspection/`
- `outputs/figures/tree_inspection/`
- `forest_lidar_pipeline/data/06_reporting/figures/tree_inspection/`

### PNG disponibles (muestra)

- `tree_103.png`
- `tree_357.png`
- `tree_420.png`
- `tree_572.png`
- `tree_915.png`
- `tree_1004.png`
- `tree_1127.png`
- `tree_2234.png`
- `tree_2620.png`

### Metadatos asociados

- `batch_summary.json`
- `tree_*.json`

Uso sugerido:
- Casos representativos en capitulo de resultados.
- Casos borde o sobre-segmentacion en capitulo de discusion.

---

## 3. Figuras recomendadas por capitulo

| Capitulo | Figura sugerida |
|---|---|
| Datos y preprocesamiento | `spatial_coverage.png`, `height_distributions.png` |
| QA de ingesta | `quality_summary.png`, `tiles_validation_simple.png` |
| Segmentacion | 2-3 imagenes `tree_inspection/tree_*.png` |
| Discusion de limites | caso de borde desde `tree_inspection` + metadato JSON |

---

## 4. Trazabilidad de generacion

Scripts y fuentes relacionadas:
- [../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py)
- [../../forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py](../../forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py)
- [../../forest_lidar_pipeline/steps/06_site_summary/generate_site_summary.py](../../forest_lidar_pipeline/steps/06_site_summary/generate_site_summary.py)

Nota operativa:
- Si se regeneran figuras, actualizar este indice con fecha y nuevos nombres de archivo.
