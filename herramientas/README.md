# Herramientas para INTA — línea de comandos

Scripts CLI sobre los resultados del pipeline. Se ejecutan desde la raíz del repo.

## Contenido

| Carpeta | Contenido |
|---|---|
| `scripts/` | 6 CLI: `inspect_tree.py`, `filter_trees.py`, `site_summary.py`, `compare_models.py`, `export_subset.py`, `render_productos.py` |
| `qgis/` | `INTA_Bosque_Yuto.qgz` (lee `forest_lidar_pipeline/data/06_reporting/`, sin copias de datos), `estilos/` |

## Scripts — línea de comandos (ejecutar desde la raíz del repo)

| Script | Uso |
|---|---|
| `inspect_tree.py` | `uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3 [--level grupo] [--format json]` |
| `filter_trees.py` | `uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 [--max-height H] [--min-points N] [--input P] [--output marca.gpkg] [--format table\|csv]` |
| `site_summary.py` | `uv run --with geopandas python herramientas/scripts/site_summary.py [--tiles P] [--trees P] [--output resumen.csv]` |
| `compare_models.py` | `uv run python herramientas/scripts/compare_models.py --level grupo --metric macro_f1\|balanced_accuracy\|accuracy\|micro_f1 [--report P]` |
| `export_subset.py` | `uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "xmin,ymin,xmax,ymax" [--input P] --output subset.gpkg` |
| `render_productos.py` | `uv run --with rasterio --with geopandas --with matplotlib python herramientas/scripts/render_productos.py --tile IA_LIDAR_Data_001_tile_001_003 --level grupo --products chm_map dsm_hillshade --output-dir visuales` |

Entradas por defecto: `forest_lidar_pipeline/data/06_reporting/` (requisito: correr el pipeline antes).
`export_subset.py` usa ogr2ogr si funciona, si no cae a geopandas (`intersects`, reproyecta a EPSG:5346 si hace falta).
`compare_models.py` marca el PointNet transitorio de CPU (`macro_f1 0.0`) y lo excluye del ranking.
`inspect_tree.py` es el CLI mantenido; los `inspect_*.py` de `forest_lidar_pipeline/scripts/python/` son exploraciones de desarrollo sin cablear a DVC.

## Uso (desde la raíz del repo)

```bash
# Un árbol puntual
uv run --with pandas --with geopandas --with pyarrow python herramientas/scripts/inspect_tree.py --tree-id 3

# Filtrar para marcación/muestreo
uv run --with geopandas python herramientas/scripts/filter_trees.py --grupo Dominante --min-prob 0.7 --min-height 10 --output marca.gpkg

# Resumen por tesela
uv run --with geopandas python herramientas/scripts/site_summary.py --output resumen.csv

# Comparar modelos
uv run python herramientas/scripts/compare_models.py --level grupo --metric macro_f1

# Recorte espacial para campo
uv run --with geopandas python herramientas/scripts/export_subset.py --bbox "4444228,7514370,4445029,7515033" --output subset.gpkg
```

### Generar productos visuales (CHM con copas, relieve DSM)

```bash
uv run --with rasterio --with geopandas --with matplotlib python herramientas/scripts/render_productos.py \
  --tile IA_LIDAR_Data_001_tile_001_003 \
  --level grupo \
  --products chm_map dsm_hillshade \
  --output-dir visuales
```

Con las librerías opcionales el resultado mejora (cortes Fisher-Jenks en la leyenda,
escala gráfica y norte cartográfico):

```bash
uv run --with rasterio --with geopandas --with matplotlib \
  --with mapclassify --with matplotlib-scalebar --with matplotlib-map-utils \
  python herramientas/scripts/render_productos.py \
  --tile IA_LIDAR_Data_001_tile_001_003 --level grupo --output-dir visuales
```

Opciones: `--dpi` (300 por defecto), `--azimuth` / `--altitude` (dirección del sol para
el sombreado, 315°/50° por defecto), `--data-dir`, `--feat-dir`.

> **Nota:** En zsh/fish, usar comillas para el nivel si se usa el pipe (`--level "grupo|especie"`) o simplemente usar uno solo (`--level grupo`). Teselas disponibles:
> - `IA_LIDAR_Data_001_tile_001_003` (154 árboles)
> - `IA_LIDAR_Data_001_tile_000_003` (138 árboles)
> - `IA_LIDAR_Data_001_tile_001_004` (152 árboles)
> Ver todas: `ls forest_lidar_pipeline/data/04_features/dsm/`

## QGIS

Abrir `herramientas/qgis/INTA_Bosque_Yuto.qgz` en QGIS 3.28+. Capas: `species_predictions` (Dominante verde / Subdominante naranja), `trees` (ápices), `tiles` (54 teselas).

## Licencia y cesión

- **Código**: MIT License
- **Documentación/Resultados**: CC BY 4.0 (CEIA FIUBA + INTA Yuto)
- **Datos crudos**: propiedad de INTA Yuto