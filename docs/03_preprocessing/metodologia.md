# Bloque 03 — Preprocesamiento: Normalización de Alturas y Rasterización (HU3+HU4)

## Objetivo

A partir de los tiles clasificados (clase 2: suelo, clase 0: vegetación), generar dos artefactos raster y un set de tiles con alturas normalizadas que sirvan de contrato para la etapa de feature engineering:

- **DTM** (Digital Terrain Model): superficie del terreno interpolada desde puntos de suelo
- **DSM** (Digital Surface Model): envolvente superior de la nube (copas + estructuras)
- **Tiles normalizados (HAG)**: cada punto reexpresado como altura sobre el suelo local

---

## Contexto y decisión metodológica

Luego de la clasificación (bloque 02), los tiles en `data/04_features/classified_tiles/` contienen puntos con clase ASPRS asignada pero en coordenadas absolutas (Z elipsoidal). Para el modelado de detección de árboles es necesario:

1. Contar con una referencia del terreno (DTM) para calcular alturas relativas.
2. Contar con la cota superior de la vegetación (DSM) para derivar CHM (Canopy Height Model) en etapas posteriores.
3. Expresar cada punto en altura sobre el suelo local (HAG) para que los features de altura sean comparables entre tiles.

Se tomaron las siguientes decisiones:

| Decisión | Alternativa descartada | Razón |
|---|---|---|
| DTM por TIN (interpolación de Delaunay) | IDW, kriging | Estándar en literatura forestal; robusto ante distribución irregular de puntos de suelo |
| DSM por max-Z binning vectorizado + gap-fill TIN | IDW sobre todos los puntos | Captura el envelope superior sin distorsión; O(N) con `np.maximum.at` |
| HAG vía `filters.hag_nn` (PDAL) | substracción directa DTM | Interpolación local por vecinos, más robusta ante microtopografía |
| Resolución 2.0 m | 0.5 m, 1.0 m | Coherente con la densidad del dataset; evita sobreajuste a ruido de scanner |
| CRS EPSG:5346 | WGS84 | CRS de origen del dataset (POSGAR 2007 / Argentina Zona 4) |

---

## Pipeline DVC

Los cinco stages se orquestan con DVC desde `forest_lidar_pipeline/`:

```bash
uv run dvc repro check_ground_baseline  # Stage HU2 — auditoría baseline
uv run dvc repro normalize_heights    # Stage HU3 — HAG
uv run dvc repro generate_dtm         # Stage HU4a — DTM
uv run dvc repro generate_dsm         # Stage HU4b — DSM
uv run dvc repro cleanup_classified   # Stage — limpieza de tiles clasificados
```

O bien la cadena completa:

```bash
uv run dvc repro
```

### Flujo de datos (patrón sentinel)

Los directorios de tiles LAZ clasificados (`data/04_features/classified_tiles/`) no son trackeados directamente por DVC. En su lugar, se usan reportes JSON como sentinels para ordenar el DAG: `classification_report.json` habilita `check_ground_baseline`, y `ground_baseline_report.json` habilita `normalize_heights`. Una vez que `normalize_heights`, `generate_dtm` y `generate_dsm` finalizan, el stage `cleanup_classified` elimina los tiles del disco para liberar espacio.

```
data/06_reporting/classification_report.json  (sentinel)
        │
        ├──▶ check_ground_baseline ─▶ data/06_reporting/ground_baseline_report.json
        │
   │                            (sentinel)
   │                                     │
   │                                     └──▶ normalize_heights ──▶ data/04_features/normalized_tiles/
   │                                                                data/06_reporting/normalization_report.json
        │
        ├──▶ generate_dtm ──────▶ data/04_features/dtm/
        │                         data/06_reporting/dtm_report.json
        │
        ├──▶ generate_dsm ──────▶ data/04_features/dsm/
        │                         data/06_reporting/dsm_report.json
        │
        └──▶ cleanup_classified (tras normalize + DTM + DSM)
                                  data/06_reporting/cleanup_classified_report.json
                                  [elimina data/04_features/classified_tiles/]
```

---

## Stage 1a — Auditoría de baseline de suelo (HU2)

**Módulo:** `steps/03_normalization/check_ground_baseline.py`

Precede a `normalize_heights` como sentinel DVC. Extrae estadísticas Z de los puntos de suelo (clase 2) de cada tile clasificado y registra la decisión de normalización (`already_normalized` vs `needs_normalization`) en `data/06_reporting/ground_baseline_report.json`.

Si algún tile tiene `needs_normalization`, `normalize_heights` fuerza PDAL para **todos** los tiles del dataset, garantizando uniformidad.

### Métricas por tile

| Campo | Descripción |
|---|---|
| `z_median`, `z_std` | Mediana y desviación estándar de Z de puntos de suelo |
| `z_p5`, `z_p50`, `z_p95`, `z_p99` | Percentiles del perfil vertical de suelo |
| `abs_z_p95` | p95 del valor absoluto de Z (indicador de offset) |
| `decision` | `already_normalized` / `needs_normalization` / `no_ground_points` / `empty_tile` |
| `justification` | Texto con los valores concretos que motivaron la decisión, ej. `"abs_z_p95=0.190 ≤ 1.500 AND z_std=0.085 ≤ 2.000"` |

**Criterio de decisión:** `abs_z_p95 ≤ 1.5 m` AND `z_std ≤ 2.0 m` → `already_normalized`.

### Deuda técnica conocida

> **DT-01** — Discrepancia de población en autodetección de normalización
>
> `check_ground_baseline` evalúa la decisión usando **solo puntos de suelo** (`ground_mask`, clase 2).
> En cambio, `normalize_heights._detect_already_normalized` usa **todos los Z del tile** (todos los retornos).
>
> Para el dataset actual (ya normalizado) ambas poblaciones producen el mismo resultado porque los Z están centrados en 0 independientemente de la clase. En un dataset sin normalizar con árboles altos, la población completa tendría mayor `z_std` que la de suelo, pero igualmente ambas detectarían `needs_normalization`. El riesgo concreto es bajo, pero la asimetría conceptual podría generar confusión al interpretar los reportes si se comparan directamente.
>
> **Solución futura:** alinear `_detect_already_normalized` para usar también solo puntos de clase 2, o documentar explícitamente que los umbrales están calibrados para la población completa.

---

## Stage 1b — Normalización de alturas (HAG)

**Módulo:** `steps/03_normalization/normalize_heights.py`

### Algoritmo

**Decisión global pre-procesamiento:** Lee `ground_baseline_report.json`. Si `tiles_needs_normalization > 0`, deshabilita `auto_detect_normalized_baseline` para todos los tiles (fuerza PDAL en el dataset completo, evitando mezcla normalizado/no-normalizado).

Si el baseline report está corrupto o trae `tiles_needs_normalization` con tipo inválido, el stage falla con error explícito (`SystemExit`) para evitar trazas ambiguas y facilitar diagnóstico operativo.

Para cada tile `.laz` de entrada:

1. Verificar que el tile no esté vacío.
2. Si `preprocess.normalize_height: false`, hacer passthrough (copiar el tile sin procesar).
3. Verificar presencia de puntos de suelo (clase 2). Emitir `WARNING: no_ground_points` si no hay.
4. Si `preprocess.auto_detect_normalized_baseline: true` (y no fue forzado a `false` por el paso global), estimar métricas rápidas sobre Z del tile (`abs_p95` y `z_std`). Si cumple los umbrales configurados, marcar `already_normalized_autodetected` y hacer passthrough sin ejecutar PDAL.
5. Ejecutar pipeline PDAL cuando no aplique passthrough:
   ```json
   { "type": "filters.hag_nn", "count": 8 }
   ```
   El filtro interpola la altura del suelo en cada punto usando sus 8 vecinos más cercanos de clase 2 y añade la dimensión `HeightAboveGround`.
6. Leer la dimensión `HeightAboveGround` del LAZ resultante.
7. Si el mínimo HAG está por debajo de `-2.5 m`, emitir `WARNING: hag_min_below_threshold`.
8. Si la dimensión no existe, marcar `ERROR: missing_hag_dimension` y eliminar el artefacto.

### Parámetros relevantes (`params.yaml`)

| Parámetro | Valor | Descripción |
|---|---|---|
| `preprocess.normalize_height` | `true` | Toggle: si `false`, hace passthrough sin procesamiento |
| `preprocess.auto_detect_normalized_baseline` | `true` | Si `true`, intenta detectar tiles ya normalizados y evita re-normalización |
| `preprocess.autodetect_abs_hag_p95_max` | `1.5` | Umbral máximo de p95(|Z|) para considerar baseline ya normalizado |
| `preprocess.autodetect_z_std_max` | `2.0` | Umbral máximo de desviación estándar de Z para autodetección |
| `preprocess.hag_neighbors` | `8` | Vecinos de suelo para la interpolación HAG |
| `preprocess.hag_min_warning_threshold` | `-2.5` | Umbral de HAG mínimo para WARNING |
| `classification.ground_class` | `2` | Clase ASPRS que define puntos de suelo |

### Resultado observado

| Estado | Tiles |
|---|---|
| OK | 44 |
| WARNING | 10 |
| ERROR | 0 |

Los 10 `WARNING` corresponden a tiles con ruido de clasificación en zonas de borde (HAG < -2.5 m). No impiden el uso de los tiles normalizados en etapas siguientes.

---

## Stage 2 — DTM (Digital Terrain Model)

**Módulo:** `steps/04_rasterization/generate_dtm.py`

### Algoritmo

Para cada tile `.laz` clasificado:

1. Extraer puntos de clase 2 (suelo).
2. Verificar mínimo de puntos de suelo (`min_ground_points_per_tile: 10`). Emitir `WARNING` si insuficientes.
3. Construir grilla regular de 2.0 m sobre la extensión del tile.
4. Interpolar con `scipy.interpolate.LinearNDInterpolator` (triangulación de Delaunay) sobre los puntos de suelo.
5. Rellenar celdas vacías (fuera del casco convexo) con `nodata_value: -9999.0`.
6. Calcular cobertura válida. Emitir `WARNING: low_raster_coverage` si < 50 % de las celdas tienen valor.
7. Escribir GeoTIFF con `rasterio`, CRS EPSG:5346 y transform `from_origin`.

### Parámetros relevantes

| Parámetro | Valor | Descripción |
|---|---|---|
| `rasterization.resolution_m` | `2.0` | Resolución de la grilla de salida (metros) |
| `rasterization.interpolation_method` | `tin` | Método: TIN via Delaunay |
| `rasterization.crs` | `EPSG:5346` | CRS del GeoTIFF de salida |
| `rasterization.nodata_value` | `-9999.0` | Valor para celdas sin datos |
| `rasterization.min_ground_points_per_tile` | `10` | Mínimo de puntos de suelo para procesamiento |
| `rasterization.min_coverage_warning_pct` | `50.0` | Umbral de cobertura para WARNING |

### Resultado observado

| Estado | Tiles |
|---|---|
| OK | 52 |
| WARNING | 2 |
| ERROR | 0 |

Los 2 `WARNING` son tiles de borde con escasos puntos de suelo; no bloquean el uso del DTM.

---

## Stage 3 — DSM (Digital Surface Model)

**Módulo:** `steps/04_rasterization/generate_dsm.py`

### Algoritmo

Para cada tile `.laz`:

1. Verificar mínimo de puntos totales (`dsm_min_points_per_tile: 10`).
2. **Max-Z binning vectorizado**: asignar a cada celda de la grilla el máximo Z de todos los puntos que caen en ella.

   ```python
   grid = np.full((height, width), -np.inf)
   np.maximum.at(grid, (row, col), z)
   grid[np.isinf(grid)] = np.nan
   ```

   Implementación O(N) sin bucles Python (vectorización con `np.maximum.at`).

3. Si `rasterization.dsm_gap_fill: true` y hay celdas vacías, rellenar con TIN (`scipy.interpolate.LinearNDInterpolator`) sobre los centroides de celdas válidas.
4. Calcular cobertura. Emitir `WARNING: low_raster_coverage` si < 50 %.
5. Escribir GeoTIFF con los mismos parámetros que el DTM.

### Parámetros relevantes

| Parámetro | Valor | Descripción |
|---|---|---|
| `rasterization.resolution_m` | `2.0` | Resolución de la grilla (metros) |
| `rasterization.dsm_gap_fill` | `true` | Rellenar celdas vacías con TIN |
| `rasterization.dsm_min_points_per_tile` | `10` | Mínimo de puntos para procesar tile |
| `rasterization.min_coverage_warning_pct` | `50.0` | Umbral de cobertura para WARNING |

### Resultado observado

| Estado | Tiles |
|---|---|
| OK | 54 |
| WARNING | 0 |
| ERROR | 0 |

Cobertura total: 214.2 M puntos procesados.

---

## Reproducibilidad

```bash
# Ejecutar los tres stages
uv run dvc repro normalize_heights generate_dtm generate_dsm

# Tests unitarios
uv run pytest tests/test_normalization/ tests/test_rasterization/ -q

# Verificar estado
uv run dvc status
```

Criterio de consistencia:
- pipeline en estado `Data and pipelines are up to date`
- reportes JSON disponibles: `normalization_report.json`, `dtm_report.json`, `dsm_report.json`
- todos los tiles con estado OK o WARNING (sin ERRORs)

**Resultados de cobertura de tests:**
- 168/168 tests passing
- 87% cobertura de código

---

## Stage 4 — Limpieza de tiles clasificados

**Módulo:** `steps/cleanup_classified.py`

Después de que `normalize_heights`, `generate_dtm` y `generate_dsm` completan exitosamente, este stage elimina todos los archivos `.laz` de `data/04_features/classified_tiles/` para liberar espacio en disco. El comportamiento está controlado por `pipeline.cleanup_intermediate: true`.

Si el directorio no existe o ya fue limpiado, el stage termina sin error. El reporte `cleanup_classified_report.json` registra cuántos archivos fueron eliminados.

---

### DT-01 — Criterio de autodetección baseline (resuelto)

**Problema:** `check_ground_baseline` usaba solo clase 2 (suelo),
`normalize_heights._detect_already_normalized()` usaba todos los Z del tile.

**Solución adoptada:** Ground-only (clase 2) en ambos módulos.

**Justificación:** La normalización HAG depende de un baseline de suelo consistente.
Mezclar puntos de vegetación introduce ruido en la decisión y puede diverger en
tiles con vegetación alta aunque el suelo esté correctamente normalizado.

**Implementación:**
- `_detect_already_normalized()` ahora acepta `classifications` y `ground_class`
- Filtra `cls == ground_class` antes de calcular `abs_p95` y `z_std`
- Umbrales: `abs_p95 ≤ 1.5m` AND `z_std ≤ 2.0m` (sin cambio)
- Log incluye `ground_class`, métricas y conteo de puntos de suelo usados

**Mapeo de campos entre reportes:**
| Reporte | Campo | Descripción |
|---|---|---|
| `ground_baseline_report.json` | `n_ground` | puntos clase 2 usados en baseline |
| `normalization_report.json` | `autodetect_n_ground` | puntos clase 2 usados en autodetección |

Ambos campos representan la misma población (clase 2) sobre el mismo tile; el prefijo `autodetect_` indica que pertenece al módulo de normalización. El campo solo aparece en tiles donde `auto_detect_normalized_baseline: true`.

---

## Alcance y límites

Incluido en este bloque:
- normalización HAG de todos los tiles clasificados,
- auto-detección de tiles ya normalizados (`auto_detect_normalized_baseline`) para evitar re-normalización innecesaria,
- generación de DTM y DSM por tile a 2 m de resolución,
- reportes auditables por tile con estado OK/WARNING/ERROR,
- toggle de normalización (`normalize_height: false` para datasets ya normalizados),
- limpieza automática de tiles clasificados intermedios tras completar los tres stages (`cleanup_classified`).

Fuera de alcance (etapas futuras):
- generación del CHM (DSM − DTM),
- segmentación de copas y feature engineering por árbol.
