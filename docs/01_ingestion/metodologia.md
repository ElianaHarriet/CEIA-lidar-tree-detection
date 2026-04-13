# Bloque 01 — Ingesta y Validación de Datos

## Objetivo

Construir un pipeline reproducible que tome los datos crudos (nube de puntos LiDAR + shapefiles de campo) y produzca tiles limpios con etiquetas validadas, listos para feature engineering.

---

## 1. Datos de entrada

| Archivo | Tipo | Descripción |
|---|---|---|
| `Pasto.las` / `Taller UNJu.las` | Nube de puntos | LiDAR clasificado, ~40 ha, Z normalizado sobre terreno (HAG) |
| `Copa.shp` | Polígono | 47 copas de árboles medidos a campo. Columna ID: `id` |
| `Arboles.shp` | Punto | 48 árboles con atributos de campo. Columna ID: `Arbol` |
| `chm.tif` | Raster | Modelo de altura de copas derivado de la nube de puntos |
| `dtm.tif` | Raster | Modelo de elevación de terreno |

**Nota:** Copa.shp tiene 47 polígonos y Arboles.shp tiene 48 puntos. El árbol 48 (especie HAIM) no tiene polígono de copa asociado.

---

## 2. Pipeline

El pipeline está implementado con DVC (`dvc.yaml`) y se ejecuta como:

```bash
cd forest_lidar_pipeline
uv run dvc repro
```

### Paso 1 — Tiling (`tiling.py`)

**Problema:** Los archivos `.las` crudos son demasiado grandes para procesarlos en memoria. 

**Solución:** División en tiles regulares de tamaño configurable (`params.yaml: tiling.tile_size`). Cada tile se escribe como `.laz` comprimido.

**Salida:** `data/01_raw_tiles/`

---

### Paso 2 — EDA Espacial (`eda_spatial.py`)

**Objetivo:** Caracterizar la distribución espacial de los puntos antes de procesar.

**Métricas calculadas:** densidad por tile, distribución de Z, clases de puntos presentes, bounding box.

**Salida:** `data/06_reporting/eda_report.json`

---

### Paso 3 — Denoising (`denoise_data.py`)

**Pipeline PDAL aplicado a cada tile:**
1. `filters.outlier` — remoción estadística (método: `statistical`, `mean_k=8`, `multiplier=3.0`)
2. `filters.range` — clip de Z a `[-10, 100]` metros

**Decisión:** Usar `multiplier=3.0` es conservador: elimina puntos que están a más de 3 desviaciones estándar de sus vecinos más cercanos, manteniendo el dosel irregular del bosque nativo.

**Salida:** `data/03_interim/cleaned_tiles/`

---

### Paso 4 — Ingesta de Etiquetas (`ingest_labels.py`)

**Objetivo:** Cruzar los polígonos de copa (Copa.shp) con los tiles limpios para generar un dataset de puntos etiquetados por especie.

**Método:** 
- `shapely.STRtree` para índice espacial sobre polígonos
- `shapely.contains_xy()` para point-in-polygon vectorizado (shapely 2.x)
- Iteración por chunks de 500,000 puntos para eficiencia de memoria

**Salida:** `data/04_features/` (puntos LiDAR con columna de etiqueta de especie)

---

### Paso 5 — Control de Consistencia (`consistency_check.py`)

**Objetivo:** Validar que los datos de campo y la nube de puntos son coherentes antes de proceder al feature engineering.

**Checks implementados:**

| Check | Tipo | Threshold |
|---|---|---|
| Reconciliación de IDs (Copa vs Arboles) | WARNING si hay huérfanos | — |
| Corona vacía (0 puntos LiDAR dentro) | **ERROR** | 0 puntos |
| Densidad baja | WARNING | `< 10 pts/m²` |

**Checks descartados:**

| Check | Motivo |
|---|---|
| Comparación de altura (`Altura` vs `z_p95`) | `Altura` en Arboles.shp no representa la altura total del árbol (probablemente altura de fuste). Pendiente confirmar con Martín. Los valores `relative_height_m` y `height_diff` se calculan y se reportan como datos informativos. |

**Salida:** `data/06_reporting/consistency_report.json`

---

## 3. Decisiones técnicas

### Z ya está normalizado
La nube de puntos entregada tiene Z como **altura sobre el terreno (HAG)**, no como elevación absoluta. Evidencia: `z_p05 ≈ 0` en todos los árboles (los retornos de suelo dentro de la copa dan ~0m). Por eso `z_p95` es directamente la altura del árbol.

### Columnas de ID inconsistentes
`Copa.shp` usa columna `id` mientras que `Arboles.shp` usa columna `Arbol`. Se implementó `_copa_id_col()` como helper que detecta el nombre correcto en tiempo de ejecución.

### Árbol 48 sin polígono de copa
El árbol 48 (especie HAIM) aparece en `Arboles.shp` pero no tiene polígono correspondiente en `Copa.shp`. Se reporta como `arboles_only` en la reconciliación de IDs → `status: WARNING`. No bloquea el pipeline.

---

## 4. Resultados

| Métrica | Valor |
|---|---|
| Tiles generados | 4 (2 por archivo LiDAR) |
| Tiles limpiados (denoise) | 4 |
| Copas con puntos LiDAR | 47 / 47 |
| Copas vacías | 0 |
| Densidad media | ~600 pts/m² |
| Árboles huérfanos (sin copa) | 1 (Arbol 48, HAIM) |
| Tests | 95 / 95 pasando |
| Cobertura | 93% |

---

## 5. Preguntas abiertas

- [ ] ¿Qué mide exactamente el campo `Altura` en Arboles.shp? (consultado a Martín el 2026-04-13)
- [ ] ¿El árbol 48 (HAIM) tendrá polígono de copa en el próximo set de datos (~300 árboles, fin de abril)?

---

## 6. Referencias de código

| Módulo | Ruta |
|---|---|
| Tiling | [steps/01_ingestion/tiling.py](../../forest_lidar_pipeline/steps/01_ingestion/tiling.py) |
| EDA espacial | [steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py) |
| Denoising | [steps/01_ingestion/denoise_data.py](../../forest_lidar_pipeline/steps/01_ingestion/denoise_data.py) |
| Ingesta etiquetas | [steps/01_ingestion/ingest_labels.py](../../forest_lidar_pipeline/steps/01_ingestion/ingest_labels.py) |
| Consistencia | [steps/01_ingestion/consistency_check.py](../../forest_lidar_pipeline/steps/01_ingestion/consistency_check.py) |
| DVC pipeline | [forest_lidar_pipeline/dvc.yaml](../../forest_lidar_pipeline/dvc.yaml) |
| Tests | [tests/test_ingestion/](../../forest_lidar_pipeline/tests/test_ingestion/) |
