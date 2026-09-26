# Herramientas para INTA — línea de comandos

Scripts CLI sobre los resultados del pipeline. Se ejecutan desde la raíz del repo.

## Contenido

| Carpeta | Contenido |
|---|---|
| `scripts/` | 6 CLI: `inspect_tree.py`, `filter_trees.py`, `site_summary.py`, `compare_models.py`, `export_subset.py`, `render_productos.py` |
| `qgis/` | `INTA_Bosque_Yuto.qgz` (lee `forest_lidar_pipeline/data/06_reporting/`, sin copias de datos), `estilos/` |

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

## QGIS

Abrir `herramientas/qgis/INTA_Bosque_Yuto.qgz` en QGIS 3.28+. Capas: `species_predictions` (Dominante verde / Subdominante naranja), `trees` (ápices), `tiles` (54 teselas).

### Licencia y cesión
- **Código**: MIT License
- **Documentación/Resultados**: CC BY 4.0 (CEIA FIUBA + INTA Yuto)
- **Datos crudos**: propiedad de INTA Yuto
