# Herramientas para INTA — Uso de resultados sin instalar el pipeline

> Carpeta pensada para público técnico y no técnico. Todo lo liviano se abre sin Python: QGIS y un navegador para el visor. Lo pesado queda como muestra de 3 a 5 árboles.

## Qué hay

| Carpeta | Para quién | Qué abre sin Python |
|---|---|---|
| `qgis/` | No técnico | QGIS con proyecto ya estilizado |
| `viewer/` | No técnico | `index.html` en el navegador con mapa satelital |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |
| `scripts/` | Técnico | `python inspect_tree.py --tree-id` para CHM |
| `dashboards/` | Técnico | `streamlit run app.py` si hay Python |
| `notebooks/` | Técnico | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` |
| `intermedio/` | Técnico | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. |

## Qué hay en cada carpeta (resumen rápido)

| Carpeta | Contenido | Peso |
|---------|-----------|------|
| `qgis/` | `INTA_Bosque_Yuto.qgz` (proyecto QGIS), `trees.gpkg` (2442 árboles), `species_predictions.gpkg` (2442 árboles con grupo + prob), `site_summary_tiles.geojson` (54 teselas), `estilos/` (QML), `muestra_laz/` (2 LAZ) | ~1.7 MB |
| `viewer/` | `index.html` (Leaflet + OSM), `data/trees.gpkg`, imágenes: `spatial_coverage.png`, `confusion_grupo.png`, `shap_bar.png`, `error_map.png`, `muestra/tree_1004.png` | ~4 MB |
| `scripts/` | `inspect_tree.py`, `compare_models.py`, `export_subset.py`, `inspect_intermedio.py` | < 100 KB |
| `dashboards/` | `app.py` (Streamlit 4 pestañas: Mapa, Tabla, SHAP, Errores) | ~2 KB |
| `notebooks/` | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` | ~50 KB |
| `intermedio/` | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. | ~40 KB |
| `scripts/` | `inspect_tree.py`, `compare_models.py`, `export_subset.py`, `inspect_intermedio.py` | < 100 KB |
| `dashboards/` | `app.py` (Streamlit 4 pestañas: Mapa, Tabla, SHAP, Errores) | ~2 KB |
| `notebooks/` | `01_mapa_no_tecnico.ipynb`, `02_exploracion_tecnica.ipynb`, `03_intermedio_tecnica.ipynb` | ~50 KB |
| `intermedio/` | `dtm_sample.tif`, `dsm_sample.tif`, `chm_sample.tif` (65×65 celdas, 2m), `README.md` con `gdal_calc.py` para CHM. `qgis/muestra_laz/` con 2 LAZ con altura sobre el suelo. | ~40 KB |

**Total: < 20 MB** (3-5 LAZ de ejemplo + 12 PNG). No incluye los 1,6 GB completos de `predicted_las`.

## Uso rápido

### No técnico (QGIS)
```bash
# 1. Abrir QGIS
# 2. Proyecto → Abrir → herramientas/qgis/INTA_Bosque_Yuto.qgz
# Ya tiene 5 capas estilizadas:
#   - species_predictions (Dominante verde / Subdominante naranja)
#   - trees (ápices + copas)
#   - tiles (54 teselas con densidad y cobertura)
```

### No técnico (Navegador)
```bash
# Opción 1: Abrir directamente en navegador
open herramientas/viewer/index.html

# O servir localmente
cd herramientas/viewer && python3 -m http.server 8000
# Wiki en http://localhost:8000
```

### Técnico (Python)
```bash
# Ver un árbol por ID
uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap \
  python herramientas/scripts/inspect_tree.py --tree-id 10 --data-dir forest_lidar_pipeline/data/06_reporting

# Comparar modelos
uv run --with pandas --with geopandas python herramientas/scripts/compare_models.py --metric macro_f1 --data-dir forest_lidar_pipeline/data/06_reporting

# Recortar GPKG por bbox
uv run --with pandas --with geopandas --with laspy --with rasterio --with pyarrow --with shap python herramientas/scripts/export_subset.py --bbox "4444228,7514370,4445029,7515033" --output test.gpkg

# Inspeccionar intermedio (DTM/DSM/CHM)
uv run --with rasterio --with laspy --with pandas python herramientas/scripts/inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002 --data-dir forest_lidar_pipeline/data/04_features
```

### Dashboard Streamlit
```bash
cd herramientas/dashboards
uv run --with streamlit --with pandas --with geopandas --with plotly --with shap streamlit run app.py --server.headless true --server.port 8501
# Abre en http://localhost:8501
```

### Notebooks
```bash
# No técnico
jupyter lab herramientas/notebooks/01_mapa_no_tecnico.ipynb
# Técnico
jupyter lab herramientas/notebooks/02_exploracion_tecnica.ipynb
jupyter lab herramientas/notebooks/03_intermedio_tecnica.ipynb
```

## QGIS — Proyecto listo `INTA_Bosque_Yuto.qgz`
- `species_predictions.gpkg` → Dominante (verde) / Subdominante (naranja) con transparencia por `prob_Dominante`
- `trees.gpkg` (ápices + copas)
- `site_summary_tiles.geojson` (54 teselas, densidad + cobertura)
- Estilos QML en `estilos/dominante_subdominante.qml` y `estilos/densidad.qml`

## Entregables principales (en `forest_lidar_pipeline/data/06_reporting/`)

| Archivo | Tamaño | Contenido | Abrir con |
|---|---|---|---|
| `species_predictions.gpkg` | 492 KB | 2442 árboles, grupo + prob | QGIS |
| `species_predictions_especie.gpkg` | 492 KB | HU8 draft 5 spp | QGIS |
| `predicted_las/` | 1.6 GB | 2443 LAZ por árbol (treeID + HAG + RGB) | CloudCompare / `laspy` |
| `trees.gpkg` | 1.7 MB | 2442 árboles, detector sin especie | QGIS |
| `consolidated_report.json` (20 KB) + `consolidated_report.md` (4.7 KB) + 4 PNG CM | — | 0,71 CV / 0,58 holdout / P/R / train 0,97 | `md` |
| `error_analysis/errors.gpkg` (96 KB) + `error_map.png` (48 KB) | 12 | holdout 12, FP/FN, zona (4,3) 67% | QGIS |
| `shap_grupo/shap_values.parquet` (80 KB) + `shap_bar.png` (51 KB) | 38×111 | `saturation_mean` 0.029, `XGB 0.112` | Python |
| `species_predictions.gpkg` | 492 KB | 2442 árboles | QGIS |

### Licencia y cesión
- **Código**: MIT License
- **Documentación/Resultados**: CC BY 4.0 (con atribución CEIA FIUBA + INTA Yuto)
- **Datos crudos**: Propiedad de INTA Yuto, requieren permiso para redistribución
- **Atribución**: "CEIA FIUBA - INTA Yuto. Detección y clasificación de árboles en bosque nativo con LiDAR e inteligencia artificial. 2026."

Para solicitudes de uso de datos o colaboración, contactar al equipo de INTA Yuto a través del director del trabajo.

---

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*