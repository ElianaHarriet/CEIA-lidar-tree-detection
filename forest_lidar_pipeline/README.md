# Forest LiDAR Pipeline

Pipeline de ingesta, validación y análisis de datos LiDAR para detección de árboles.

## Quick Start

```bash
# Instalar dependencias
uv sync --all-groups

# Ejecutar TODO el pipeline
uv run dvc repro

# Ejecutar bloque específico (Ingesta y Validación)
uv run dvc repro consistency_check
```

---

## Pipeline Overview

```
INPUT: data/01_raw/
       ├─ LAS/LAZ files (nube de puntos masiva)
       └─ data/02_external/ (shapefiles: copas, árboles)
           ↓
    [01_INGESTION & VALIDATION BLOCK]
           ↓
    [02_CLASSIFICATION BLOCK]
           ↓
    [03_NORMALIZATION BLOCK]
           ↓
    [04_RASTERIZATION BLOCK]
           ↓
    [05_SEGMENTATION BLOCK]
           ↓
    [06_SITE SUMMARY BLOCK]
            ↓
    [07_FEATURE EXTRACTION BLOCK]   ← extrae 24 features estructurales por árbol
            ↓
    [08_RGB INTEGRATION BLOCK]      ← extrae 84 features espectrales RGB por árbol
            ↓
OUTPUT: data/04_features/normalized_tiles/      (tiles HAG, listos para feature engineering)
        data/04_features/dtm/                   (Digital Terrain Model, 2m res.)
        data/04_features/dsm/                   (Digital Surface Model, 2m res.)
        data/04_features/segmented_tiles/       (árboles individuales: HeightAboveGround + treeID)
        data/04_features/segmented_tiles_dedup/ (tiles LAZ con treeIDs de borde saneados)
        data/04_features/tree_features.parquet  (24 features estructurales, 2442 árboles)
        data/04_features/tree_features_with_rgb.parquet (108 features totales, 2442 árboles)
        data/06_reporting/
        ├─ eda_report.json                      (densidad, alturas, gaps)
        ├─ label_ingestion_report.json          (validación CRS/overlap)
        ├─ consistency_report.json              (controles por copa)
        ├─ classification_report.json           (distribución de clases por tile)
        ├─ ground_baseline_report.json          (auditoría baseline de suelo)
        ├─ normalization_report.json            (HAG por tile)
        ├─ dtm_report.json                      (cobertura DTM por tile)
        ├─ dsm_report.json                      (cobertura DSM por tile)
        ├─ cleanup_classified_report.json       (archivos intermedios eliminados)
        ├─ param_sweep_results.json             (mejor combo de hiperparámetros)
        ├─ segmentation_report.json             (árboles detectados por tile)
        ├─ segmentation_validation_report.json  (recall/precisión/F1 contra Copa.shp)
        ├─ global_ids_report.json               (verificación de IDs globales únicos)
        ├─ trees.gpkg                           (2.442 árboles: capas apices + crowns, EPSG:5346)
        ├─ tree_outputs_report.json             (estadísticas por árbol + dedup de bordes)
        ├─ site_summary_table.csv               (tabla resumen por sitio: conteo, densidad, cobertura)
        ├─ site_summary_report.json             (reporte consolidado con quality checks)
        ├─ features_dictionary.yaml             (diccionario de 56 variables por árbol)
        ├─ features_qc_report.json              (QC de features estructurales HU5)
        └─ rgb_qc_report.json                   (QC de features espectrales RGB HU6)
```

---

## Bloques del Pipeline

### **01 — Ingestion & Validation**

Procesa LAS/LAZ, divide en tiles, analiza calidad y valida etiquetas.

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Tiling** | Divide LAS masivo en tiles 100×100m | `data/01_raw/*.las` | `data/01_raw_tiles/*.laz` |
| **EDA** | Analiza densidad, alturas, gaps | `data/01_raw_tiles/` | `data/06_reporting/eda_report.json` |
| **Denoise** | Outliers + filtro Z (-10 a +100m) | `data/01_raw_tiles/` | `data/03_interim/cleaned_tiles/` |
| **Ingest Labels** | Valida CRS, overlap de shapefiles | `data/02_external/` + LAS | `data/06_reporting/label_ingestion_report.json` |
| **Consistency Check** | Conciliacion de IDs, copas vacias, bajo conteo de puntos, baja densidad | `cleaned_tiles/` + `02_external/` | `data/06_reporting/consistency_report.json` |

Para detalles técnicos: ver [01_ingestion/README.md](steps/01_ingestion/README.md)

---

### **02 — Classification (HU2)**

Valida la clasificación provista por origen, elimina ruido y deja una salida reproducible para los pasos siguientes de HU2.

Este bloque no reclasifica la nube completa en Sprint 3. Reutiliza la clasificación del proveedor (INTA), audita clases esperadas por tile y genera un reporte consolidado para trazabilidad.

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Classify Ground/Veg** | Valida clases (0/2/7), elimina clase 7 (ruido), genera reporte por tile | `data/03_interim/cleaned_tiles/` | `data/04_features/classified_tiles/` + `data/06_reporting/classification_report.json` |

Esquema de clasificación para este dataset (proveedor INTA):
- Clase 0 = no clasificado → vegetación / no suelo
- Clase 2 = suelo (ground)
- Clase 7 = punto de ruido (excluido del output)

Comportamiento esperado del reporte:
- `overall=WARNING` es posible sin bloquear el pipeline cuando aparecen tiles con `low_ground_fraction`.
- En la corrida de referencia actual: 54 tiles totales, 51 `OK`, 3 `WARNING`, 0 `ERROR`.

Para ejecutar solo este bloque:
```bash
uv run dvc repro classify_ground_veg
```

Para detalles técnicos del bloque: ver [02_classification/README.md](steps/02_classification/README.md)

---

### **03 — Normalización de Alturas (HU3)**

Normaliza la altura de cada punto LiDAR como Height Above Ground (HAG) usando PDAL `filters.hag_nn`.
Primero audita el baseline de suelo por tile (`check_ground_baseline`) y decide si forzar PDAL o hacer passthrough para tiles ya normalizados.

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Check Ground Baseline** | Audita Z de suelo por tile; decide si el dataset necesita normalización | `data/04_features/classified_tiles/` | `data/06_reporting/ground_baseline_report.json` |
| **Normalize Heights** | HAG vía PDAL `filters.hag_nn`; autodetecta tiles ya normalizados | `data/04_features/classified_tiles/` + baseline report | `data/04_features/normalized_tiles/` + `data/06_reporting/normalization_report.json` |

Para detalles técnicos: ver [docs/03_preprocessing/metodologia.md](../docs/03_preprocessing/metodologia.md)

---

### **04 — Rasterización (HU4)**

Genera DTM y DSM a 2 m de resolución por tile desde la nube clasificada.

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Generate DTM** | TIN interpolation de puntos de suelo (clase 2) | `data/04_features/classified_tiles/` | `data/04_features/dtm/` + `data/06_reporting/dtm_report.json` |
| **Generate DSM** | Max-Z binning vectorizado + gap-fill TIN | `data/04_features/classified_tiles/` | `data/04_features/dsm/` + `data/06_reporting/dsm_report.json` |
| **Cleanup Classified** | Elimina `classified_tiles/` para liberar disco | todos los reports anteriores | `data/06_reporting/cleanup_classified_report.json` |

Para detalles técnicos: ver [docs/03_preprocessing/metodologia.md](../docs/03_preprocessing/metodologia.md)

---

### **05 — Segmentación de Árboles Individuales (HU5)**

Detecta árboles individuales, usa la configuración activa de `params.yaml`, valida contra etiquetas de campo y consolida IDs globales. El sweep de hiperparámetros queda como ejecución manual.

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Param Sweep** | Búsqueda de hiperparámetros óptimos bajo demanda; no corre dentro del repro normal | `normalized_tiles/` + `Copa.shp` | `outputs/figures/param_sweep_results.json` + `data/06_reporting/segmentation_params.yaml` |
| **Segment Trees** | CHM (0.5 m) + VWF pixel-level + NMS greedy + Watershed marker-controlled + filtro de área de copa | `normalized_tiles/` + `params.yaml::segmentation` | `segmented_tiles/` + `segmentation_report.json` |
| **Validate Segmentation** | Cruza apices detectados con 47 polígonos Copa.shp; calcula recall/precision/F1 | `segmented_tiles/` + `Copa.shp` | `segmentation_validation_report.json` |
| **Consolidate Global IDs** | Verifica que treeIDs sean globalmente únicos y contiguos [1..N] en todos los tiles; renumera si hay huecos | `segmented_tiles/` | `global_ids_report.json` |
| **Generate Tree Outputs** | Deduplica árboles de borde (229 removidos, 356 pares cross-tile); genera apices + coronas por árbol | `segmented_tiles/` + `global_ids_report.json` | `trees.gpkg` (capas: apices, crowns) + `tree_outputs_report.json` |
| **Clean Border Tiles** | Setea `treeID=-1` en puntos con IDs duplicados de borde en los tiles LAZ | `segmented_tiles/` + `tree_outputs_report.json` | `segmented_tiles_dedup/` (54 tiles; 7.6M puntos reasignados) |

Resultado de referencia: 2.671 árboles detectados → **2.442 tras deduplicación de bordes** (229 pares removidos, 356 pares encontrados); recall=0.8511, precision=0.7843, F1=0.8163 contra Copa.shp.

Para detalles técnicos: ver [docs/04_segmentation/metodologia.md](../docs/04_segmentation/metodologia.md)

---

### **06 — Site Summary (HU4)**

Genera tabla consolidada por sitio con conteo de árboles, densidad, cobertura de copas, capa GeoJSON por tile y chequeos de consistencia.
| **Generate Site Summary** | Calcula área del sitio desde tiles LAZ; computa densidad (ind/ha); calcula cobertura bruta y neta de copas; valida consistencia HU3 vs HU4; exporta polígonos de tiles a GeoJSON | `segmented_tiles/` + `trees.gpkg` + `tree_outputs_report.json` | `site_summary_table.csv` + `site_summary_tiles.geojson` + `site_summary_report.json` |

| Step | Descripción | Input | Output |
|------|-------------|-------|--------|
| **Generate Site Summary** | Calcula área del sitio desde tiles LAZ; computa densidad (ind/ha); calcula cobertura bruta y neta de copas; valida consistencia HU3 vs HU4 | `segmented_tiles/` + `trees.gpkg` + `tree_outputs_report.json` | `site_summary_table.csv` + `site_summary_report.json` |

**Métricas generadas:**
- **Área del sitio:** Calculada desde bbox de tiles LAZ (método primario) o desde bbox de trees.gpkg (fallback)
- **Densidad:** Árboles por hectárea (ind/ha)
- **Cobertura bruta:** Suma de áreas de todas las copas (puede exceder 100% por superposición)
- **Cobertura neta:** Área de la unión de copas (sin superposición, representa cobertura real)
- **Quality checks:** Validación de consistencia entre conteos de HU3 (tree_outputs) y HU4 (site_summary)

Resultado de referencia: 2.442 árboles, 44,14 ind/ha, cobertura neta 63,07 %

---

## Cómo Correr
```bash
unset VIRTUAL_ENV  # limpiar variable de shell si es necesario
uv run dvc repro   # Ejecuta todos los stages en orden
```
DVC detecta cambios en inputs y ejecuta sólo los stages necesarios (lazy evaluation).

### **2. Bloque de Ingesta y Validación**
```bash
# Corre todos los 5 steps hasta consistency_check
uv run dvc repro consistency_check

# O hasta un step anterior:
uv run dvc repro ingest_labels   # tiling → eda → denoise → ingest_labels
uv run dvc repro denoise         # tiling → denoise
```

### **3. Un Step específico**
```bash
# Ejecutar SOLO tiling (y sus dependientes si hubo cambios)
uv run dvc repro tiling

# Ejecutar SOLO EDA
uv run dvc repro eda

# Ejecutar SOLO denoise
uv run dvc repro denoise

# Ejecutar SOLO validación de labels
uv run dvc repro ingest_labels

# Ejecutar SOLO controles de consistencia
uv run dvc repro consistency_check

# Ejecutar SOLO param sweep (y sus deps si cambiaron)
uv run dvc repro param_sweep

# Ejecutar SOLO segmentación de árboles
uv run dvc repro segment_trees

# Ejecutar SOLO validación
uv run dvc repro validate_segmentation

# Ejecutar SOLO consolidación de IDs
uv run dvc repro consolidate_global_ids

# Ejecutar SOLO generación de outputs por árbol
uv run dvc repro generate_tree_outputs

# Ejecutar SOLO limpieza de tiles LAZ
uv run dvc repro clean_border_tiles

# Ejecutar SOLO site summary
uv run dvc repro generate_site_summary

# Ejecutar SOLO feature extraction (HU5)
uv run dvc repro extract_features

# Ejecutar SOLO RGB integration (HU6)
uv run dvc repro integrate_rgb

# O correr scripts directamente sin DVC:
uv run python steps/01_ingestion/tiling.py
uv run python steps/01_ingestion/eda_spatial.py
uv run python steps/01_ingestion/denoise_data.py
uv run python steps/01_ingestion/ingest_labels.py
uv run python steps/01_ingestion/consistency_check.py
uv run python steps/05_segmentation/segment_trees.py
uv run python steps/05_segmentation/generate_tree_outputs.py
uv run python steps/06_site_summary/generate_site_summary.py
uv run python steps/05_segmentation/clean_border_tiles.py
```

---

## Data

| Carpeta | Contenido | Tamaño | Descripción |
|---------|-----------|--------|-------------|
| `data/01_raw/` | LAS/LAZ crudo | ~4.5GB | Vuelos sin procesar (IA_LIDAR_Data_001.las: 131M puntos, EPSG:5346) |
| `data/01_raw_tiles/` | Tiles `.laz` | ~1.4GB | Generado por Tiling (54 tiles) |
| `data/02_external/` | Shapefiles | ~10MB | Copa.shp (47 polígonos), Arboles.shp (48 puntos etiquetados) |
| `data/03_interim/cleaned_tiles/` | Tiles sin outliers | ~2.4GB | Generado por Denoise |
| `data/04_features/classified_tiles/` | Tiles clasificados | ~2.3GB | Generado por HU2 (clase 7 removida; clases 0/2 para consumo posterior) |
| `data/04_features/normalized_tiles/` | Tiles HAG | ~2.5GB | Generado por HU3 (Z = HeightAboveGround) |
| `data/04_features/dtm/` | GeoTIFF DTM | ~50MB | Generado por HU4 (2m res., TIN interpolation) |
| `data/04_features/dsm/` | GeoTIFF DSM | ~50MB | Generado por HU4 (2m res., max-Z binning) |
| `data/04_features/segmented_tiles/` | Tiles LAZ segmentados | ~2.5GB | Generado por HU5 (dims: HeightAboveGround + treeID; 2.671 árboles, IDs globales únicos [1..2671]) |
| `data/04_features/segmented_tiles_dedup/` | Tiles LAZ saneados | ~2.5GB | Generado por Step 15 (treeIDs de borde duplicados → -1; 49/54 tiles parchados) |
| `data/04_features/tree_features.parquet` | Features estructurales | ~2MB | 24 features + 5 columnas base (treeID, height_m, area_m2, n_points, qc_flag) |
| `data/04_features/tree_features_with_rgb.parquet` | Features RGB | ~2MB | 84 features RGB extendidos ± features estructurales (108 columnas totales) |
| `data/06_reporting/trees.gpkg` | GeoPackage por árbol | ~5MB | 2.442 árboles: capas `apices` (Point) y `crowns` (Polygon), EPSG:5346 |
| `data/06_reporting/` | Reports JSON | ~2MB | Reportes de todos los stages del pipeline |

---

## Testing

```bash
# Correr todos los tests
uv run pytest tests/ -q

# Tests de un módulo específico
uv run pytest tests/test_ingestion/test_ingest_labels.py -v

# Ver cobertura
uv run pytest tests/ --cov=steps --cov-report=html
# → htmlcov/index.html
```

**Estado actual:** ver la suite real con `uv run pytest tests/ -q` y la cobertura con `uv run pytest tests/ --cov=steps --cov-report=html`.

---

## Configuración

- `params.yaml` — Hiperparámetros (CRS, tamaño tiles, umbrales de calidad)
- `dvc.yaml` — Definición del pipeline

### Configuración de los modelos

La tabla `train.baselines` de `params.yaml` es la **única definición** de los
hiperparámetros de los modelos base. La usan `train_baselines`,
`evaluate_holdout_*` y `evaluate_train_all_*`, así que el comando de cada etapa
y el artefacto que produce siempre coinciden.

```yaml
baselines:
  random_state: 42
  por_defecto: {n_estimators: 100, max_depth: 10, ...}
  grupo:
    rf:   {n_estimators: 275, max_depth: 16, min_samples_leaf: 6, class_weight: balanced_subsample}
  especie:
    rf:   {n_estimators: 425, max_depth: 14, min_samples_leaf: 8, class_weight: balanced}
```

Para cambiar el comportamiento de un modelo se edita esa tabla y se corre
`uv run dvc repro train_baselines`. El ajuste de hiperparámetros ya no es una
etapa del pipeline: es la herramienta `make tune`, que propone valores y se
copian a mano.

La ablación tiene su propia configuración (`train.ablation`), a propósito:
compara conjuntos de variables con un modelo constante, para que la diferencia
sea por las variables y no por el ajuste.

---

## Empezar de cero

```bash
make clean          # borra lo generado; conserva el vuelo y las etiquetas
uv run dvc repro    # reconstruye todo desde el vuelo crudo
```

`make clean` no toca `data/01_raw/` (el vuelo LiDAR) ni `data/02_external/`
(las etiquetas de campo): esas son las entradas.

---

## Troubleshooting

**Error: "VIRTUAL_ENV mismatch"**
```bash
unset VIRTUAL_ENV
uv run ...
```

**DVC reports "modified" pero nada cambió**
```bash
uv run dvc status    # ver qué etapa quedó desactualizada
uv run dvc repro     # re-ejecutar solo lo que hace falta
```

**El pipeline no arranca en una máquina nueva**
```bash
# el vuelo LiDAR no viene con el repositorio: va en data/01_raw/
ls -lh data/01_raw/IA_LIDAR_Data_001.las
```

**El PDAL no carga en macOS**
```bash
# se rompió la cadena de librerías nativas al actualizar Homebrew
brew reinstall libheif
```

---

## Stack

- **laspy** — Lectura/escritura LAS/LAZ
- **geopandas** — Procesamiento shapefiles (CRS, geometría)
- **pdal** — Filtrado de outliers (PDAL filters)
- **numpy** — Operaciones numéricas
- **dvc** — Orquestación de pipeline

---

## DVC Cheat Sheet

```bash
# Ver status del pipeline
uv run dvc status

# Ver DAG visual del pipeline
uv run dvc dag

# Re-ejecutar todo (incluso si no cambió)
uv run dvc repro --force

# Ver qué se ejecutaría sin ejecutar (dry-run)
uv run dvc repro --dry
```
