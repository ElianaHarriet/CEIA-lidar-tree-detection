# Índice de figuras y visuales

> **Documento archivado - plan de trabajo de junio de 2026. Conservado por historial.**
>
> Índice histórico de visuales previstos para tesis. No forma parte de la entrega; se conserva por trazabilidad.

> Última actualización: septiembre de 2026 (archivado; original 5 de junio de 2026)
> Propósito: catalogar visuales generados para reutilización en informe/tesis.

---

## 1. Visuales de exploración y calidad (pipeline)

Fuente vigente: `forest_lidar_pipeline/data/06_reporting/figures/`
(Ruta histórica `forest_lidar_pipeline/outputs/figures/` obsoleta; reemplazada por `data/06_reporting/figures/`)

| Archivo | Tipo | Uso sugerido en tesis |
|---|---|---|
| `density_comparison.png` | gráfico comparativo | justificar heterogeneidad de densidad por tesela |
| `height_distributions.png` | distribuciones | describir perfil vertical del conjunto de datos |
| `quality_summary.png` | resumen QA | mostrar chequeos de calidad iniciales |
| `spatial_coverage.png` | cobertura espacial | visualizar extensión del vuelo procesado |
| `tiles_profile_lateral.png` | perfil lateral | explicar estructura vertical de puntos |
| `tiles_validation.png` | validación de teselas | soporte para controles de ingesta |
| `tiles_validation_simple.png` | validación simplificada | versión sintética para anexos |
| `Pasto_tile_000_000_3d.png` | render 3D demo | material didáctico de configuración inicial |
| `Taller UNJu_tile_000_000_3d.png` | render 3D demo | material didáctico de configuración inicial |
| `Taller UNJu_tile_000_001_3d.png` | render 3D demo | material didáctico de configuración inicial |

---

## 2. Inspección por árbol

Fuente vigente:

- `forest_lidar_pipeline/data/06_reporting/figures/tree_inspection/`

Rutas históricas obsoletas (conservadas por trazabilidad, no vigentes): `forest_lidar_pipeline/outputs/figures/tree_inspection/`, `outputs/figures/tree_inspection/`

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
- Casos representativos en capítulo de resultados.
- Casos de borde o sobresegmentación en capítulo de discusión.

---

## 3. Figuras recomendadas por capítulo

| Capítulo | Figura sugerida |
|---|---|
| Datos y preprocesamiento | `spatial_coverage.png`, `height_distributions.png` |
| QA de ingesta | `quality_summary.png`, `tiles_validation_simple.png` |
| Segmentación | 2-3 imágenes `tree_inspection/tree_*.png` |
| Discusión de límites | caso de borde desde `tree_inspection` + metadato JSON |

---

## 4. Trazabilidad de generación

Scripts y fuentes relacionadas:
- [../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py)
- [../../forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py](../../forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py)
- [../../forest_lidar_pipeline/steps/06_site_summary/generate_site_summary.py](../../forest_lidar_pipeline/steps/06_site_summary/generate_site_summary.py)

Nota operativa:
- Si se regeneran figuras, actualizar este índice con fecha y nuevos nombres de archivo.
