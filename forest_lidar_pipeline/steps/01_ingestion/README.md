# Bloque 01: Ingestion & Validation

**Objetivo:** Procesar nube de puntos LiDAR masiva, dividir en tiles, analizar calidad y validar que las etiquetas (copas/árboles) alinean correctamente.

---

## Quick Reference

| Step | Archivo | Input | Output | Cmd |
|------|---------|-------|--------|-----|
| **1. Tiling** | `tiling.py` | `data/01_raw/*.las` | `data/01_raw_tiles/*.laz` | `uv run python steps/01_ingestion/tiling.py` |
| **2. EDA** | `eda_spatial.py` | `data/01_raw_tiles/` | `data/06_reporting/eda_report.json` | `uv run python steps/01_ingestion/eda_spatial.py` |
| **3. Denoise** | `denoise_data.py` | `data/01_raw_tiles/` | `data/03_interim/cleaned_tiles/` | `uv run python steps/01_ingestion/denoise_data.py` |
| **4. Ingest Labels** | `ingest_labels.py` | `data/02_external/ + data/01_raw/` | `data/06_reporting/label_ingestion_report.json` | `uv run python steps/01_ingestion/ingest_labels.py` |
| **5. Consistency Check** | `consistency_check.py` | `data/03_interim/cleaned_tiles/ + data/02_external/` | `data/06_reporting/consistency_report.json` | `uv run python steps/01_ingestion/consistency_check.py` |

---

## Steps Detallados

### **Step 1: Tiling** (`tiling.py`)

**Objetivo:** Divide LAS/LAZ masivo en tiles de 100×100 metros con overlap de 15m (evita pérdida en bordes).

**Input:**
- `data/01_raw/*.las` — Archivo(s) LAS/LAZ crudo(s)

**Output:**
- `data/01_raw_tiles/*.laz` — Tiles comprimidos en formato LAZ 1.4

**Características:**
- Procesamiento por chunks (memoria eficiente para 100M+ puntos)
- Nombres: `{original_name}_tile_{x}_{y}.laz`
- Safe para re-runs (no duplica archivos)
- ✅ 33 tests | 94% cobertura

**Ejecutar:**
```bash
uv run python steps/01_ingestion/tiling.py
```

---

### **Step 2: EDA Espacial** (`eda_spatial.py`)

**Objetivo:** Analiza la calidad de los tiles — densidad de puntos, distribución de alturas, gaps espaciales.

**Input:**
- `data/01_raw_tiles/` — Tiles generados por Step 1

**Output:**
- `data/06_reporting/eda_report.json` — JSON con métricas por tile

**Métricas calculadas por tile:**

| Métrica | Descripción | Umbral Mínimo |
|---------|-------------|---------------|
| **Densidad** | Puntos por m² | ≥ 1 pt/m² |
| **Altura** | Media, std, percentiles (p10-p90) | Mean > 2m |
| **Gaps Espaciales** | Cobertura en grilla 10×10m | ≥ 80% |
| **Cantidad de Puntos** | Total puntos por tile | ≥ 1000 |
| **Variación Z** | Std de altura | > 1m |

**Salida JSON:**
```json
{
  "summary": {
    "total_tiles": 54,
    "valid_tiles": 54,
    "tiles_passing_quality": 46,
    "total_points": 217296512
  },
  "tiles": [
    {
      "file": "IA_LIDAR_Data_001_tile_000_001.laz",
      "point_count": 7755,
      "quality_flags": { ... }
    }
  ]
}
```

**Ejecutar:**
```bash
uv run python steps/01_ingestion/eda_spatial.py
```

**Testing:** ver `tests/test_ingestion/test_eda_spatial.py`.

---

### **Step 3: Denoise** (`denoise_data.py`)

**Objetivo:** Elimina outliers estadísticos y filtra puntos fuera del rango Z válido.

**Input:**
- `data/01_raw_tiles/` — Tiles sin procesar

**Output:**
- `data/03_interim/cleaned_tiles/` — Tiles sin outliers, formato LAZ

**Filtros aplicados:**
1. **Outlier Detection** — Statistical method (mean_k=8, multiplier=3.0)
2. **Z-Range Filter** — Rango válido: -10m a +100m

**Ejecutar:**
```bash
uv run python steps/01_ingestion/denoise_data.py
```

**Testing:** ver `tests/test_ingestion/test_denoise_data.py`.

---

### **Step 4: Ingest Labels** (`ingest_labels.py`)

**Objetivo:** Carga y valida shapefiles de copas y árboles contra el archivo LAS original.

**Input:**
- `data/02_external/Copa/Copa.shp` — Polígonos de copas de árboles
- `data/02_external/Arboles/Arboles.shp` — Puntos de árboles con atributos (especie, DAP, altura)
- `data/01_raw/*.las` — Archivo LAS para referencia de bounds

**Output:**
- `data/06_reporting/label_ingestion_report.json` — Reporte de validación

**Validaciones realizadas:**
- ✅ CRS matching (esperado: EPSG:5346)
- ✅ Spatial overlap entre shapefiles y LAS bounding box
- 📊 Estadísticas de copas (nº polígonos, área total, área media)
- 📊 Estadísticas de árboles (nº árboles, especies, características numéricas)

**Salida JSON:**
```json
{
  "status": "OK",
  "errors": [],
  "crs": { "copa": "EPSG:5346", "arboles": "EPSG:5346" },
  "copa": {
    "n_polygons": 47,
    "total_area_ha": 0.56,
    "spatial_overlap_with_las": true
  },
  "arboles": {
    "n_trees": 48,
    "species_counts": { "SCLO": 24, "CAPA": 14, ... },
    "numeric_stats": { "Perimetro": {...}, "Altura": {...} }
  }
}
```

**Ejecutar:**
```bash
uv run python steps/01_ingestion/ingest_labels.py
```

**Testing:** ver `tests/test_ingestion/test_ingest_labels.py`.

---

### **Step 5: Consistency Check** (`consistency_check.py`)

**Objetivo:** Verifica calidad de etiquetado copa-LiDAR por árbol y consistencia global de dataset (reconciliación de IDs entre `Copa` y `Arboles`).

**Input:**
- `data/03_interim/cleaned_tiles/` — Tiles limpios (output del paso Denoise)
- `data/02_external/Copa/Copa.shp` — Polígonos de copas
- `data/02_external/Arboles/Arboles.shp` — Atributos por árbol (Especie, Altura)

**Output:**
- `data/06_reporting/consistency_report.json` — Reporte detallado por copa

**Checks realizados:**

| Check | Descripción | Flag |
|-------|-------------|------|
| **ID reconciliation** | IDs huérfanos entre `Copa` y `Arboles` (`*_only_ids`) | Afecta `status.dataset.overall` (`WARNING`) |
| **Empty crowns** | Polígonos con 0 puntos LiDAR adentro | `ERROR` por árbol |
| **Low point count** | Puntos dentro de copa < `min_points_per_crown` | `WARNING` por árbol |
| **Low density** | Densidad < `min_density_per_crown` pts/m² | `WARNING` por árbol |
| **Height diff (`height_diff`)** | `|relative_height_m - Altura|` | Solo informativo (sin flag) |

**Estrategia técnica:**
- `shapely.STRtree` para matching eficiente corona-tile
- `shapely.contains_xy()` vectorizado (shapely 2.x) para point-in-polygon masivo
- Procesamiento por chunks de 500K puntos (memoria< 2GB)

**Salida JSON:**
```json
{
  "status": {
    "trees": {
      "counts": { "OK": 47, "WARNING": 0, "ERROR": 0 },
      "percentages": { "OK": 100.0, "WARNING": 0.0, "ERROR": 0.0 }
    },
    "dataset": {
      "overall": "WARNING",
      "reasons": {
        "n_empty_crowns": 0,
        "n_low_point_count": 0,
        "n_low_density": 0,
        "n_copa_only_ids": 0,
        "n_arboles_only_ids": 1
      }
    }
  },
  "summary": {
    "n_crowns_checked": 47,
    "id_reconciliation": { "matched": 47, "copa_only_ids": [], "arboles_only_ids": ["48"] },
    "n_empty_crowns": 0,
    "n_low_point_count": 0,
    "n_low_density": 0
  },
  "thresholds": { "min_points_per_crown": 50, "min_density_per_crown": 10.0 },
  "per_crown": [
    {
      "arbol_id": "1",
      "status": "OK",
      "area_m2": 41.247,
      "n_points": 43948,
      "density_pts_m2": 1065.491,
      "z_max": 17.02,
      "z_p95": 15.71,
      "z_p05": -0.07,
      "z_mean": 8.942,
      "relative_height_m": 15.78,
      "labeled_height": 7.0,
      "height_diff": 8.78,
      "flags": []
    }
  ],
  "issues": []
}
```

**Configuración en** `params.yaml`**:**
```yaml
consistency:
  min_points_per_crown: 50
  min_density_per_crown: 10.0
```

**Ejecutar:**
```bash
uv run python steps/01_ingestion/consistency_check.py
```

**Testing:** ver `tests/test_ingestion/test_consistency_check.py`.

---

## Cómo Correr

### Ejecutar TODO el bloque (vía DVC)
```bash
# Desde forest_lidar_pipeline/
uv run dvc repro
```
DVC ejecuta los 5 steps en orden automáticamente.

### Ejecutar hasta un step específico
```bash
# DVC ejecuta automáticamente las dependencias del stage
uv run dvc repro ingest_labels  # Corre todo hasta labels (tiling → eda → denoise → ingest_labels)
uv run dvc repro eda            # Corre todo hasta EDA (tiling → eda)
uv run dvc repro denoise        # Corre todo hasta denoise (tiling → denoise)
```

### Ejecutar UN step específico directamente
```bash
# Sin DVC (ejecutan script directamente, sin validar dependencias)
uv run python steps/01_ingestion/tiling.py
uv run python steps/01_ingestion/eda_spatial.py
uv run python steps/01_ingestion/denoise_data.py
uv run python steps/01_ingestion/ingest_labels.py
uv run python steps/01_ingestion/consistency_check.py

# Útil para debugging o ejecutar en paralelo
```

### Útiles
```bash
# Ver qué se ejecutaría sin correr
uv run dvc repro --dry

# Re-ejecutar todo aunque no haya cambios
uv run dvc repro --force
```

---

## Data Files Location

```
forest_lidar_pipeline/
├── data/
│   ├── 01_raw/                          ← INPUT: LAS/LAZ crudo
│   │   └── IA_LIDAR_Data_001.las        (131M puntos, 4.5GB)
│   ├── 01_raw_tiles/                    ← OUTPUT Tiling / INPUT EDA+Denoise
│   │   └── IA_LIDAR_Data_001_tile_*.laz (54 archivos, 1.4GB)
│   ├── 02_external/                     ← INPUT: Shapefiles
│   │   ├── Copa/Copa.shp                (47 polígonos)
│   │   └── Arboles/Arboles.shp          (48 puntos con atributos)
│   ├── 03_interim/cleaned_tiles/        ← OUTPUT Denoise
│   │   └── IA_LIDAR_Data_001_tile_*.laz (54 archivos limpios, 2.4GB)
│   └── 06_reporting/                    ← FINAL OUTPUT
│       ├── eda_report.json              (métricas de calidad)
│       ├── label_ingestion_report.json  (validación de etiquetas)
│       └── consistency_report.json      (controles de consistencia por copa)
└── steps/01_ingestion/
    ├── tiling.py
    ├── eda_spatial.py
    ├── denoise_data.py
    ├── ingest_labels.py
    └── consistency_check.py
```

---

## Testing

```bash
# Todos los tests del bloque
uv run pytest tests/test_ingestion/ -v

# Por step
uv run pytest tests/test_ingestion/test_tiling.py -v
uv run pytest tests/test_ingestion/test_eda_spatial.py -v
uv run pytest tests/test_ingestion/test_denoise_data.py -v
uv run pytest tests/test_ingestion/test_ingest_labels.py -v
uv run pytest tests/test_ingestion/test_consistency_check.py -v

# Con cobertura
uv run pytest tests/test_ingestion/ --cov=steps.01_ingestion
```

**Status:** bloque validado; verificar suite y cobertura con los comandos del README raíz.

---

## Configuración

**Parámetros en** `params.yaml`:
- `ingest.crop_buffer` — Buffer de crop en torno a polígonos (metros)
- `ingest.output_format` — Formato salida ("laz")
- `ingest.crs_target` — CRS de referencia (EPSG:5346)
- `consistency.min_points_per_crown` — Mínimo de puntos LiDAR por copa (default: 50)
- `consistency.min_density_per_crown` — Densidad mínima por copa en pts/m² (default: 10.0)
- `consistency.max_height_diff` — Diferencia máxima |z_p95 - Altura| en metros (default: 2.0)

---

## Próximos Bloques

- **02 — Feature Engineering** — Extraer descriptores por árbol
- **03 — Model Training** — PointNet2 para clasificación de especies
- Umbral mínimo: 80% de cobertura

#### Flags de Calidad
- ✅ Densidad suficiente (≥ 1 pt/m²)
- ✅ Cantidad de puntos suficiente (≥ 1000 pts)
- ✅ Presencia de vegetación (altura media > 2m)
- ✅ Buena cobertura (≥ 80%)
- ✅ Variación de altura (std > 1m)

**Salida**: JSON estructurado en `data/06_reporting/eda_report.json`

**Uso**:
```bash
uv run python steps/01_ingestion/eda_spatial.py
```

**Tests**: 18 tests | 99% cobertura
- Tests de cálculo de métricas
- Tests de detección de gaps
- Tests de evaluación de calidad
- Tests de pipeline completo

---

### 3. Visualización (`scripts/python/visualize_eda_report.py`)

**Propósito**: Genera visualizaciones interpretables del reporte EDA.

**Gráficos Generados**:

1. **Comparación de Densidad** (`density_comparison.png`)
   - Gráfico de barras con densidad por tile
   - Colores según pasan/no pasan calidad
   - Línea de referencia de densidad mínima

2. **Distribución de Alturas** (`height_distributions.png`)
   - Histogramas por tile
   - Líneas de media y mediana
   - Estadísticas de altura

3. **Cobertura Espacial** (`spatial_coverage.png`)
   - Gráficos de torta por tile
   - Ratio de celdas con datos vs vacías

4. **Resumen de Calidad** (`quality_summary.png`)
   - Panel consolidado con:
     - Estado general de tiles
     - Estadísticas de densidad
     - Matriz de flags de calidad
     - Distribución de puntos

5. **Reporte de Texto** (`eda_summary.txt`)
   - Reporte legible con todas las métricas
   - Detalle completo por tile

**Uso**:
```bash
uv run python scripts/python/visualize_eda_report.py
```

**Salida**: `outputs/figures/`

---

## Resultados del Análisis

### Dataset Actual (4 tiles)

**Estadísticas Globales**:
- Total de puntos: **8,065,151**
- Tiles analizados: **4**
- Tiles que pasan calidad: **4 (100%)**

**Densidad**:
- Rango: 22.24 - 694.65 puntos/m²
- Media: 349.41 puntos/m²
- Mediana: 340.37 puntos/m²

**Observaciones**:
- ✅ Todos los tiles tienen densidad suficiente
- ✅ Cobertura espacial 100% en todos los tiles
- ⚠️ Tiles "Pasto" tienen baja altura (< 1.5m) - no detectan vegetación
- ✅ Tiles "Taller UNJu" muestran estructura de bosque clara

---

## Pipeline DVC

El módulo está integrado con DVC para reproducibilidad:

```yaml
stages:
  tiling:
    cmd: uv run python steps/01_ingestion/tiling.py
    deps:
      - data/01_raw/
    outs:
      - data/01_raw_tiles/

  eda:
    cmd: uv run python steps/01_ingestion/eda_spatial.py
    deps:
      - data/01_raw_tiles/
    outs:
      - data/06_reporting/eda_report.json
```

---

## Próximos Pasos

1. **Denoise** (`denoise_data.py`): 
   - Remover outliers
   - Normalizar alturas respecto al suelo

2. **Feature Engineering**:
   - Extracción de características geométricas
   - Voxelización

3. **Segmentación de Árboles**:
   - Detección de copas individuales
   - Extracción de nubes de puntos por árbol

---

## Configuración

Parámetros en `params.yaml`:

```yaml
ingest:
  tile_size: 100           # Tamaño del tile en metros
  overlap: 5               # Overlap entre tiles en metros
  output_format: "laz"     # Formato de salida
  chunk_size: 1000000      # Puntos por chunk
```

---

## Dependencias

```toml
[dependencies]
laspy[lazrs] = ">=2.6.1"
numpy = ">=2.4.1"
geopandas = ">=1.1.2"

[dev-dependencies]
pytest = ">=8.0.0"
pytest-cov = ">=6.0.0"
hypothesis = ">=6.100.0"
matplotlib = ">=3.10.8"
seaborn = ">=0.13.0"
```

---

## Autor

**Eliana Harriet**  
CEIA - Proyecto Final  
Detección de Especies Forestales con LiDAR + Deep Learning
