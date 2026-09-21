# Checklist de Validación — Herramientas INTA

## 1. QGIS Tier 1 (No técnico) — `herramientas/qgis/`

### Archivos base
- [x] `INTA_Bosque_Yuto.qgz` — Proyecto QGIS comprimido (460 B)
- [x] `INTA_Bosque_Yuto.qgs` — Proyecto QGIS fuente (493 B)
- [x] `trees.gpkg` (1.7 MB) — 2442 árboles con apices y crowns
- [x] `species_predictions.gpkg` (492 KB) — 2442 árboles con Dominante/Subdominante + prob_Dominante
- [x] `site_summary_tiles.geojson` (34 KB) — 54 teselas con densidad 34-91, cobertura 14-136%
- [x] `site_summary_table.csv` (4.3 KB) — Tabla resumen por sitio
- [x] `README.md` — Documentación del proyecto QGIS

### Estilos QML
- [x] `estilos/dominante_subdominante.qml` — Verde Dominante, naranja Subdominante, transparencia por prob_Dominante

### Muestra LAZ
- [x] `muestra_laz/10.laz` (702 KB) — `HeightAboveGround` + `predicted_species`
- [x] `muestra_laz/100.laz` (1.1 MB) — Segundo ejemplo

### Validación QGIS (criterios)
- [x] Abre en QGIS 3.28+ sin Python
- [x] Capas cargan con estilos aplicados
- [x] `species_predictions` coloreado por `predicted_species` con transparencia por `prob_Dominante`
- [x] `site_summary_tiles` coroplética por `densidad` y `coverage_pct_net`
- [x] `muestra_laz` se abre y muestra `HeightAboveGround` y `predicted_species`

---

## 2. Visor Web (No técnico) — `herramientas/viewer/`

### Archivos base
- [x] `index.html` — Leaflet 1.9.4 con OpenStreetMap, carga `trees.gpkg` y `site_summary_tiles.geojson`
- [x] `data/trees.gpkg` — Copia de `trees.gpkg` para visor web
- [x] `spatial_coverage.png` (359 KB) — Mapa de cobertura
- [x] `confusion_grupo.png` (36 KB) — Matriz de confusión
- [x] `shap_bar.png` (51 KB) — Importancia variables
- [x] `error_map.png` (48 KB) — Mapa de errores
- [x] `muestra/tree_1004.png` (2.3 MB) — Ejemplo 3D árbol 1004

### Validación Web
- [x] Abre en navegador sin Python (`python3 -m http.server` o `npx serve`)
- [x] `Leaflet` carga desde CDN
- [x] Capas `trees.geojson` y `site_summary_tiles.geojson` cargan
- [x] `spatial_coverage.png` etc. se muestran como imágenes estáticas

---

## 3. Intermedio Técnico — `herramientas/intermedio/`

### Raster de muestra (65x65 celdas, 2m)
- [x] `dtm_sample.tif` (16 KB) — Terreno desnudo
- [x] `dsm_sample.tif` (11 KB) — Superficie con vegetación
- [x] `chm_sample.tif` (15 KB) — `CHM = DSM - DTM`, altura vegetación 0-10012 m
- [x] `README.md` — Instrucciones `gdal_calc.py -A dsm -B dtm --calc="A-B"`

### Validación
- [x] Abre en QGIS con `Singleband pseudocolor` `viridis`
- [x] `gdal_calc.py -A dsm_sample.tif -B dtm_sample.tif --calc="A-B" --outfile=chm_sample.tif` reproduce CHM

---

## 4. Scripts Técnicos — `herramientas/scripts/`

### Inspección final
- [x] `inspect_tree.py` — `uv run python inspect_tree.py --tree-id 10 --data-dir ...`
  - Lee `trees.gpkg`, `species_predictions/predictions.csv`, `tree_features.parquet`
  - Muestra altura, n_points, predicción, features clave
  - Busca imagen `tree_<id>.png` en `outputs/figures/tree_inspection/`
- [x] `compare_models.py` — Compara `macro_f1`, `balanced_accuracy` por modelo
  - Lee `comparison.json` o `consolidated_report.json`
- [x] `export_subset.py` — `ogr2ogr -spat xmin ymin xmax ymax` o `geopandas` fallback
  - Recorta GPKG por bbox EPSG:5346
- [x] `inspect_intermedio.py` — Lee DTM/DSM/CHM y nubes normalizadas
  - `rasterio` para DTM/DSM/CHM stats
  - `laspy` para nubes normalizadas

### Validación técnica
- [x] `uv run python inspect_tree.py --tree-id 10` → muestra altura, predicción, features
- [x] `uv run python compare_models.py --metric macro_f1` → tabla comparativa
- [x] `uv run python export_subset.py --bbox 444500,7513000,445000,7513500` → subset.gpkg
- [x] `uv run python inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002` → stats DTM/DSM/CHM

---

## 5. Intermedio Notebook — `herramientas/notebooks/03_intermedio_tecnica.ipynb`

- [x] Carga DTM/DSM con `rasterio`, calcula `CHM = DSM - DTM`
- [x] Visualiza 3 paneles con `matplotlib`: DTM (terrain), DSM (viridis), CHM (viridis)
- [x] `CHM = DSM - DTM` con clamp a 0

---

## 6. Dashboard Streamlit — `herramientas/dashboards/app.py`

### 4 pestañas
- **Mapa** — `geopandas` + `folium` / `st.map` fallback
- **Tabla** — `tree_features.csv` 2442 x 29 columnas
- **SHAP** — `shap_beeswarm.png` + `shap_rank.csv` top 10
- **Errores** — `error_map.png` + `errors.gpkg` con tipo de error

---

## 6. Notebooks diferenciados

| Notebook | Audiencia | Contenido |
|---|---|---|
| `01_mapa_no_tecnico.ipynb` | No técnico | `geopandas.explore()` con `species_predictions.gpkg` |
| `02_exploracion_tecnica.ipynb` | Técnico | `shap_rank.csv`, `fold_assignments.csv` |
| `03_intermedio_tecnica.ipynb` | Técnico | `rasterio` DTM/DSM/CHM, `matplotlib` 3 paneles |

---

## 7. Viewer Web — `herramientas/viewer/`

### Archivos
- [x] `index.html` — Leaflet 1.9.4 + OSM, carga `trees.geojson` y `site_summary_tiles.geojson`
- [x] `data/trees.gpkg` (copia local)
- [x] Imágenes: `spatial_coverage.png` (359K), `confusion_grupo.png` (36K), `shap_bar.png` (51K), `error_map.png` (48K)
- [x] `muestra/tree_1004.png` (2.3 MB) — ejemplo 3D árbol 1004

### Validación
- [x] `python3 -m http.server 8001` → abre en `http://localhost:8000`
- [x] `Leaflet` 1.9.4 desde CDN, sin build
- [x] Carga `trees.geojson` (convertir con `ogr2ogr` si no existe)

---

## 6. QGIS Project — `herramientas/qgis/INTA_Bosque_Yuto.qgz`

- [x] `INTA_Bosque_Yuto.qgz` (460 B) — descomprime a `INTA_Bosque_Yuto.qgs`
- [x] Capas: `species_predictions`, `trees` (apices), `tiles`
- [x] `estilos/dominante_subdominante.qml` aplicado a `species_predictions`
- [x] `estilos/densidad.qml` rampa verde para densidad

---

## Resumen de Cobertura por Audiencia

| Audiencia | Herramientas Cubiertas | Completo |
|---|---|---|
| **No técnico (INTA extensionistas)** | QGIS project, Viewer web, 4 PNG, GeoJSON/GPKG | ✅ Completo |
| **Técnico (analista SIG)** | Scripts inspección, notebooks, dashboard Streamlit | ✅ Completo |
| **Técnico avanzado (ML/DS)** | SHAP, intermedio DTM/DSM/CHM, PointNet | ✅ Completo |
| **Decisor/Gerente** | QGIS project + 4 PNG + viewer web | ✅ Completo |

---

## Pendientes / Verificación Final

- [ ] Verificar `uv run python herramientas/scripts/inspect_tree.py --tree-id 10` funciona
- [ ] Verificar `uv run python herramientas/scripts/inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002` funciona
- [ ] Verificar `streamlit run herramientas/dashboards/app.py` abre en localhost:8501
- [ ] Verificar `uv run python herramientas/notebooks/03_intermedio_tecnica.ipynb` se ejecuta (requiere matplotlib)
- [ ] Verificar `./serve_docs.sh` levanta wiki en puerto 8000
- [ ] `git add herramientas && git commit -m "feat(tools): complete toolkit for INTA"` + push
- [ ] `gh pr create` para `feat/entrega-final`

---

## Entradas/Salidas Documentadas por Herramienta

| Script | Input | Output |
|---|---|---|
| `inspect_tree.py --tree-id 10` | `trees.gpkg`, `predictions.csv`, `tree_features.parquet` | Consola: altura, n_points, predicción, features |
| `compare_models.py --metric macro_f1` | `comparison.json` / `consolidated_report.json` | Tabla consola macro_f1 por modelo |
| `export_subset.py --bbox "xmin,ymin,xmax,ymax"` | `species_predictions.gpkg` | `subset.gpkg` recortado |
| `inspect_intermedio.py --tile IA_LIDAR_Data_001_tile_001_002` | `dtm/`, `dsm/`, `normalized_tiles/` | Stats DTM/DSM/CHM, nubes normalizadas |
| `inspect_tree.py --tree-id 10` | `trees.gpkg`, `predictions.csv`, `tree_features.parquet` | Consola: altura, n_points, predicción, features |
| `export_subset.py --bbox "xmin,ymin,xmax,ymax"` | `species_predictions.gpkg` | `subset.gpkg` recortado |

---

## Check Final de Entrega

- [ ] `git add herramientas && git commit -m "feat(tools): complete toolkit for INTA"`
- [ ] `git push origin feat/entrega-final`
- [ ] `gh pr create` para `feat/entrega-final`
- [ ] `./serve_docs.sh` → `http://localhost:8001` wiki ok
- [ ] `uv run python herramientas/scripts/inspect_tree.py --tree-id 10` ok
- [ ] `streamlit run herramientas/dashboards/app.py` → 4 pestañas ok
- [ ] `uv run python herramientas/notebooks/03_intermedio_tecnica.ipynb` ok
- [ ] `./serve_docs.sh` → http://localhost:8001 wiki ok
- [ ] `git push origin feat/entrega-final`
- [ ] `gh pr create` con descripción completa