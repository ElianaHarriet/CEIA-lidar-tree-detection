# Herramientas para INTA — Uso de resultados sin instalar el pipeline

> Carpeta pensada para público técnico y no técnico. Todo lo liviano se abre sin Python: QGIS y un navegador para el visor. Lo pesado queda como muestra de 3 a 5 árboles.

## Qué hay

| Carpeta | Para quién | Qué abre sin Python |
|---|---|---|
| `qgis/` | No técnico | QGIS con proyecto ya estilizado |
| `viewer/` | No técnico | `index.html` en el navegador con mapa satelital |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |

## Uso rápido no técnico

1. Abrir `qgis/INTA_Bosque_Yuto.qgz` en QGIS. Ya tiene `trees.gpkg` con 2442 árboles y `species_predictions.gpkg` coloreado por Dominante y Subdominante con transparencia por probabilidad.
2. O abrir `viewer/index.html` con doble clic. No requiere instalar nada más que un navegador.

## Peso

La carpeta pesa menos de 20 MB con 3 a 5 LAZ de ejemplo más 12 PNG de inspección. No incluye los 1,6 GB completos de `predicted_las`.

## Datos

Todos los datos de ejemplo provienen de `forest_lidar_pipeline/data/06_reporting/` con 38 árboles vinculados a 7,0 metros y 2442 segmentados. Ver `docs/entregables.md` para el detalle completo.
