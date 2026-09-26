# Scripts — línea de comandos (ejecutar desde la raíz del repo)

| Script | Uso |
|---|---|
| `inspect_tree.py` | `uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3 [--level grupo\|especie] [--format json]` |
| `filter_trees.py` | `uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 [--max-height H] [--min-points N] [--input P] [--output marca.gpkg] [--format table\|csv]` |
| `site_summary.py` | `uv run --with geopandas python herramientas/scripts/site_summary.py [--tiles P] [--trees P] [--output resumen.csv]` |
| `compare_models.py` | `uv run python herramientas/scripts/compare_models.py --level grupo\|especie --metric macro_f1\|balanced_accuracy\|accuracy\|micro_f1 [--report P]` |
| `export_subset.py` | `uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "xmin,ymin,xmax,ymax" [--input P] --output subset.gpkg` |
| `render_productos.py` | `uv run --with rasterio --with geopandas --with matplotlib python herramientas/scripts/render_productos.py --tile T --level grupo\|especie --products chm_copas dsm_relieve --output-dir visuales` |

Entradas por defecto: `forest_lidar_pipeline/data/06_reporting/` (requisito: correr el pipeline antes).
`export_subset.py` usa ogr2ogr si funciona, si no cae a geopandas (`intersects`, reproyecta a EPSG:5346 si hace falta).
`compare_models.py` marca el PointNet transitorio de CPU (`macro_f1 0.0`) y lo excluye del ranking.
`inspect_tree.py` es el CLI mantenido; los `inspect_*.py` de `forest_lidar_pipeline/scripts/python/` son exploraciones de desarrollo sin cablear a DVC.
