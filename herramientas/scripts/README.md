# Scripts — Herramientas de línea de comandos

Scripts listos para usar con `uv run --with ...` para inspección, comparación y exportación.

## Scripts disponibles

| Script | Descripción | Uso |
|--------|-------------|-----|
| `inspect_tree.py` | Inspeccionar un árbol por ID (altura, puntos, predicción, features) | `uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python inspect_tree.py --tree-id 10 --data-dir forest_lidar_pipeline/data/06_reporting` |
| `compare_models.py` | Comparar métricas (macro_f1, balanced_accuracy) entre modelos | `uv run --with pandas --with geopandas python herramientas/scripts/compare_models.py --metric macro_f1 --data-dir forest_lidar_pipeline/data/06_reporting` |
| `export_subset.py` | Recortar GPKG por bbox (usa ogr2ogr o fallback geopandas) | `uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python export_subset.py --bbox "xmin,ymin,xmax,ymax" --output subset.gpkg` |
| `inspect_intermedio.py` | Inspeccionar DTM, DSM, CHM y nubes normalizadas por tile | `uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow python herramientas/scripts/inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002 --data-dir forest_lidar_pipeline/data/04_features` |

## Uso común

```bash
# Ver un árbol específico
uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python herramientas/scripts/inspect_tree.py --tree-id 10 --data-dir forest_lidar_pipeline/data/06_reporting

# Comparar modelos (macro_f1, balanced_accuracy, etc.)
uv run --with pandas --with geopandas python herramientas/scripts/compare_models.py --metric macro_f1 --data-dir forest_lidar_pipeline/data/06_reporting

# Exportar subconjunto por bbox
uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python herramientas/scripts/export_subset.py --bbox "4444228,7514370,4445029,7515033" --output test.gpkg

# Inspeccionar intermedio (DTM/DSM/CHM + nubes normalizadas)
uv run --with rasterio --with laspy --with pandas python herramientas/scripts/inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002 --data-dir forest_lidar_pipeline/data/04_features
```

## Entradas/Salidas por script

| Script | Inputs | Outputs |
|--------|--------|---------|
| `inspect_tree.py` | `trees.gpkg`, `predictions.csv`, `tree_features.parquet` | Consola: altura, n_points, predicción, features |
| `compare_models.py` | `comparison.json` / `consolidated_report.json` | Consola: tabla macro_f1 por modelo |
| `export_subset.py` | `species_predictions.gpkg` + bbox | `subset.gpkg` recortado |
| `inspect_intermedio.py` | `dtm/`, `dsm/`, `normalized_tiles/` | Consola: stats DTM/DSM/CHM + nube normalizada |

## Requisitos comunes

```bash
uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python script.py ...
```

## Notas

- Todos los scripts usan `uv run --with ...` para instalar dependencias on-demand
- Las rutas por defecto apuntan a `forest_lidar_pipeline/data/06_reporting/`
- Para `export_subset.py`, si `ogr2ogr` falla, cae a `geopandas` automáticamente
- `inspect_intermedio.py` requiere `rasterio` y `laspy` para leer TIFF y LAZ