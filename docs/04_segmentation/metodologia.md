# Bloque 04 — Segmentación Individual de Árboles (HU5)

## Objetivo

A partir de los tiles LiDAR normalizados (HAG, `data/04_features/normalized_tiles/`), detectar y delimitar árboles individuales, asignando a cada punto de vegetación un ID de árbol único. El resultado es un set de tiles LAZ enriquecidos con las dimensiones `HeightAboveGround` y `treeID`, y un reporte de segmentación reproducible.

---

## Contexto y decisión metodológica

La segmentación de árboles individuales es el paso que convierte la nube de puntos continua en unidades discretas (árboles) que pueden ser clasificadas por especie. Existen tres familias de enfoques:

| Enfoque | Descripción | Consideración para este proyecto |
|---|---|---|
| **CHM + local maxima** | Raster de altura máxima, detección de cimas como árboles | Estándar en teledetección forestal; simple, reproducible, sin datos etiquetados |
| **Watershed** | Segmentación de cuencas sobre el CHM invertido | Requiere preprocesamiento adicional; más sensible a parámetros |
| **Deep learning (PointNet++, 3D-UNET)** | Segmentación de instancias directamente sobre la nube | Requiere gran cantidad de tiles etiquetados punto a punto; no disponibles en esta etapa |

Se optó por **VWF pixel-level + Watershed marker-controlled** (Popescu & Wynne 2004; Meyer & Beucher 1990) porque:

1. No requiere datos de entrenamiento etiquetados.
2. Reemplaza el LMF de ventana adaptativa tile-mean (que producía F1=0.4762 por oversegmentación) con ventana por píxel, eliminando la ambigüedad en doseles mixtos.
3. El watershed marca contornos topográficos de copa en lugar de radio fijo, reduciendo oversegmentación sin sacrificar recall.
4. Tres filtros post-procesamiento (suavizado Gaussiano, NMS de apices, filtro de área mínima de copa) permiten ajuste paramétrico fino mediante param sweep reproducible.

**Evolución del algoritmo:**

| Versión | Algoritmo detección | Algoritmo asignación | F1 |
|---|---|---|---|
| v1 (HU5 inicial) | LMF tile-mean + `maximum_filter` | KD-tree radio fijo | 0.4762 |
| v2 (PR #21, ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr)) | VWF pixel-level + suavizado Gaussiano + NMS | Watershed marker-controlled + filtro área corona | **0.8163** |

---

## Algoritmo

### Paso 1 — Construcción del CHM (Canopy Height Model)

El CHM es un raster 2D donde cada celda contiene la altura máxima (`HeightAboveGround`) de todos los puntos que caen dentro de esa celda.

**Implementación:** max-Z binning vectorizado con `np.maximum.at` sobre índice aplanado. Sin bucles Python.

```python
flat_idx = iy * nx + ix
max_per_cell = np.full(nx * ny, -np.inf, dtype=np.float64)
np.maximum.at(max_per_cell, flat_idx, hag)
chm = max_per_cell.reshape(ny, nx)
chm[chm == -np.inf] = np.nan
```

Celdas sin puntos quedan como `NaN`. La resolución del CHM es configurable (`chm_resolution: 0.5 m`).

### Paso 1b — Suavizado Gaussiano del CHM (opcional)

Antes de la detección de cimas, el CHM puede suavizarse con un filtro Gaussiano (`chm_smooth_sigma`). Esto reduce falsos picos debidos a rugosidad de canopia (ramas, puntos aislados) sin desplazar las cimas reales. El CHM suavizado se usa solo para detección de apices; el watershed utiliza el CHM original para preservar los contornos topográficos reales.

```python
if sigma > 0:
    nan_mask = np.isnan(chm)
    chm_smoothed = gaussian_filter(np.where(nan_mask, 0.0, chm), sigma=sigma)
    chm_for_detection = np.where(nan_mask, np.nan, chm_smoothed)
```

Con `chm_smooth_sigma=3.0` (configuración actual), el filtro equivale a un radio de ~1.5 m a 0.5 m/píxel.

### Paso 2 — Detección de cimas VWF pixel-level (Popescu & Wynne 2004)

Cada píxel del CHM recibe su propia ventana de búsqueda proporcional a su altura local. En lugar de calcular una ventana única por tile (tile-mean), cada píxel compite con su vecindario inmediato:

$$w(h) = \max\!\left(3,\ \left\lfloor\frac{a + b \cdot h}{4 \cdot res} \right\rfloor \cdot 4 + 1\right)$$

donde $a$ es `window_size_a`, $b$ es `window_size_b`, $h$ es la altura del píxel, $res$ es la resolución del CHM. La cuantización a múltiplos de 4 píxeles (resultado siempre impar) reduce el número de llamadas a `maximum_filter` ~4x con error máximo de 3 px (1.5 m).

La intuición: en doseles mixtos (árboles altos + sotobosque bajo), el LMF tile-mean calculaba una ventana demasiado pequeña para los árboles altos, fragmentando sus copas en múltiples falsos picos. El VWF pixel-level asigna la ventana correcta a cada árbol independientemente de sus vecinos.

```python
raw_windows = (window_size_a + window_size_b * chm_filtered) / resolution
window_pixels = np.maximum((raw_windows.astype(int) // 4) * 4 + 1, 3)

peak_mask = np.zeros(chm_filtered.shape, dtype=bool)
for w in np.unique(window_pixels[chm_filtered >= hmin]):
    local_max = maximum_filter(chm_filtered, size=int(w))
    peak_mask |= (chm_filtered == local_max) & (window_pixels == int(w)) & (chm_filtered >= hmin)
```

**Salida:** lista de dicts `{treeID, x, y, z}` con IDs globales únicos asignados secuencialmente desde `id_offset+1`.

### Paso 2b — Supresión de apices cercanos (NMS greedy, opcional)

Algunos píxeles adyacentes al ápice real pueden ser detectados como cimas secundarias si la cuantización de ventanas los deja fuera del radio suprimido. El NMS greedy (`apex_nms_dist`) suprime estos artefactos:

1. Ordena los apices por altura descendente.
2. Construye un `cKDTree` sobre las coordenadas XY.
3. Para cada apex (por orden), marca como suprimidos todos los apices con radio < `apex_nms_dist` metros (consultas por radio, O(n log n)).
4. Renumera los apices conservados con IDs contiguos anclados al `id_offset` mínimo original.

```python
spatial_idx = cKDTree(coords)
for i in range(len(sorted_tops)):
    if suppressed[i]: continue
    kept_idx.append(i)
    for j in spatial_idx.query_ball_point(coords[i], min_dist):
        if j > i: suppressed[j] = True
```

### Paso 3 — Delineación de copas por Watershed (Meyer & Beucher 1990)

Los apices VWF se usan como marcadores para un watershed marker-controlled sobre el CHM invertido. Los contornos siguen los valles del CHM (zonas entre copas) en lugar de un radio fijo.

```python
markers = np.zeros(chm.shape, dtype=np.int64)
for t in tree_tops:
    ix = int((t["x"] - x_min) / resolution)
    iy = int((t["y"] - y_min) / resolution)
    markers[iy, ix] = t["treeID"]
labels = watershed(-chm_filled, markers=markers, mask=(chm_filled >= hmin))
```

El resultado es una imagen de etiquetas donde cada píxel tiene el `treeID` de la copa que lo contiene (0 = no asignado o por debajo de `hmin`).

### Paso 3b — Filtro de copas pequeñas (opcional)

Las copas watershed con área en píxeles por debajo del umbral `min_crown_area_m2` se eliminan. Esto remueve fragmentos ruidosos que sobreviven el suavizado y el NMS.

Tras el filtro, los IDs de labels y tree_tops se renumeran contiguamente para que no queden huecos que rompan el contrato cross-tile de `id_offset`.

### Paso 4 — Asignación de puntos LiDAR a copas

Cada punto de vegetación (`hag >= min_veg_height`) se mapea a la celda del CHM correspondiente y toma su etiqueta del array `labels`:

```python
ix = np.clip(((x - x_min) / resolution).astype(int), 0, labels.shape[1] - 1)
iy = np.clip(((y - y_min) / resolution).astype(int), 0, labels.shape[0] - 1)
tree_ids[assigned] = labels[iy, ix]
```

Puntos con etiqueta 0 (debajo de `hmin` o fuera de cualquier copa) quedan con `treeID = -1`.

---

## Parámetros (`params.yaml` — bloque `segmentation:`)

| Parámetro | Valor actual | Descripción |
|---|---|---|
| `chm_resolution` | `0.5` | Resolución del CHM en metros |
| `hmin` | `3.0` | Altura mínima para detectar una cima (m) |
| `window_size_a` | `3.0` | Término independiente de la ventana VWF (m) — param sweep ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr) |
| `window_size_b` | `0.75` | Pendiente de la ventana VWF (m/m) — param sweep ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr) |
| `max_crown_radius` | `4.0` | Solo conservado por compatibilidad; no usado por watershed |
| `min_veg_height` | `2.0` | Altura mínima para considerar un punto como vegetación (m) |
| `watershed_compactness` | `0.1` | Compacidad del watershed (0 = topográfico; >0 = coronas más circulares) |
| `chm_smooth_sigma` | `3.0` | Sigma del filtro Gaussiano sobre el CHM antes de VWF (píxeles; 0 = desactivado) |
| `apex_nms_dist` | `0.8` | Distancia mínima entre apices en NMS (m; 0 = desactivado) |
| `min_crown_area_m2` | `10.0` | Área mínima de copa watershed para conservarla (m²; 0 = desactivado) |

**Selección de parámetros:** todos los parámetros variables fueron optimizados mediante param sweep aleatorio con semilla fija (seed=42) sobre 50 combinaciones del espacio de búsqueda más una búsqueda local enfocada alrededor del mejor resultado (`scripts/python/param_sweep_segmentation.py`, stage DVC `param_sweep`). El criterio de selección fue F-beta(0.5) máximo (pondera precisión 2x sobre recall) sobre los 47 polígonos de `Copa.shp`.

---

## Contrato de entrada y salida

### Entrada

`data/04_features/normalized_tiles/*.laz` — tiles con puntos LiDAR normalizados. Dos tipos posibles:

| Tipo | Z en el archivo | Dimensión extra `HeightAboveGround` |
|---|---|---|
| `already_normalized_autodetected` | Z = HAG | No presente |
| Normalizado por PDAL | Z = elevación absoluta | Presente como extra dim |

El step maneja ambos casos: si `HeightAboveGround` está en las dimensiones extra, la usa; si no, usa `las.z` directamente.

### Salida

`data/04_features/segmented_tiles/*.laz` — tiles con dos dimensiones extra añadidas, independientemente del tipo de input:

| Dimensión | Tipo | Descripción |
|---|---|---|
| `HeightAboveGround` | `float64` | Altura sobre el suelo del punto (copiada o derivada de Z) |
| `treeID` | `int64` | ID del árbol asignado; `-1` si no asignado |

`data/06_reporting/segmentation_report.json` — sentinel DVC. Estructura:

```json
{
  "status": {
    "overall": "OK",
    "tiles": {"total": 54, "ok": 54, "warning": 0, "error": 0}
  },
  "summary": {
    "total_trees": 2671,
    "total_id_range": [1, 2671],
    "total_veg_points": 148032361,
    "total_assigned_points": 137077971,
    "pct_assigned": 92.6,
    "params": { ... }
  },
  "per_tile": [ ... ]
}
```

---

## Problemas encontrados y resoluciones

### DT-05 — Z vs HAG en tiles autodetected

**Problema:** el step de normalización hace passthrough (`already_normalized_autodetected`) sin añadir la dimensión `HeightAboveGround` cuando los tiles ya tienen Z ≈ HAG. Los 54 tiles del dataset caen en este caso. El step de segmentación buscaba siempre la dimensión extra y fallaba al no encontrarla.

**Resolución:** lógica de fallback explícita al leer la entrada:

```python
extra_dim_names = [d.name for d in las.point_format.extra_dimensions]
if "HeightAboveGround" in extra_dim_names:
    hag = np.asarray(las["HeightAboveGround"], dtype=np.float64)
else:
    hag = np.asarray(las.z, dtype=np.float64)  # already_normalized_autodetected
```

La salida siempre escribe `HeightAboveGround` como dimensión explícita.

### DT-06 — Escritura in-place del LAS (memory optimization)

**Problema:** la implementación inicial creaba un `LasData` nuevo y copiaba todos los arrays de puntos antes de añadir `HeightAboveGround` y `treeID`. Para tiles de 3–5M puntos duplicaba el pico de memoria.

**Resolución:** el objeto `las` cargado se modifica in-place añadiendo solo las dimensiones extra faltantes y escribiéndolo directamente.

### DT-07 — Vectorización del CHM

**Problema:** la primera versión de `_build_chm` iteraba punto por punto en Python. En tiles de millones de puntos era el cuello de botella principal.

**Resolución:** reemplazado por `np.maximum.at` sobre índice aplanado. Operación O(N) vectorizada.

### DT-08 — Semántica de >= vs > en umbrales

**Problema (PR review):** `chm > hmin` en `peak_mask` pero `chm >= hmin` en el filtro de celdas válidas. Una celda exactamente en `hmin` era válida para la ventana pero nunca elegible como cima.

**Resolución:** uniformizado a `>= hmin` en todos los puntos.

### DT-09 — LMF tile-mean: oversegmentación en doseles mixtos

**Problema:** la ventana adaptativa calculada sobre la altura media del tile producía ventanas demasiado pequeñas para los árboles altos cuando el tile contenía vegetación baja. Un árbol de 15 m en un tile con media 3.5 m recibía una ventana de ~9 px (radio ~4 px), lo que fragmentaba su copa si el CHM tenía cimas secundarias a 3 m del ápice. Resultado: F1=0.4762, precision=0.3169.

**Resolución:** reemplazo por VWF pixel-level. Cada píxel de 15 m recibe ventana propia de ~21 px (radio ~10 px), suprimiendo correctamente las cimas secundarias dentro de la copa.

### DT-10 — id_offset: colisiones de IDs cross-tile tras NMS

**Problema (PR #21, review):** `_suppress_nearby_apices` calculaba `id_offset` como `kept[0]["treeID"] - 1`, donde `kept[0]` es el apex más alto (orden de supresión greedy). Como los treeIDs se asignan en orden raster (no por altura), el apex más alto tiene un ID arbitrario. Si el apex más alto tenía treeID=103 en un tile con range [101,120], el NMS renumeraba los conservados como [103, 104, ...], dejando fuera de rango algunos IDs y causando colisiones con el siguiente tile.

**Resolución:** `id_offset = min(t["treeID"] for t in tree_tops) - 1 if tree_tops else 0` — ancla al mínimo treeID del input original, que siempre es `id_offset_entrada + 1`.

### DT-11 — Huecos de IDs tras `_filter_small_crowns`

**Problema (PR #21, review):** después de eliminar copas pequeñas, los treeIDs conservados formaban un conjunto no contiguo (p.ej. {101, 102, 104, 107}) porque los IDs de las copas eliminadas quedaban como huecos. El `main()` avanzaba `id_offset += n_trees` asumiendo que los IDs usados eran exactamente `[id_offset+1, id_offset+n_trees]`. Con huecos, el próximo tile comenzaba desde un offset incorrecto, produciendo colisiones.

**Resolución:** tras `_filter_small_crowns`, se construye un array de remapeo vectorizado que renumera contiguamente:

```python
active_ids = sorted(int(v) for v in np.unique(labels) if v > 0)
remap = np.zeros(max(active_ids) + 1, dtype=np.int64)
for new_i, old_id in enumerate(active_ids, start=id_offset + 1):
    remap[old_id] = new_i
labels = remap[labels]
tree_tops = [dict(t, treeID=int(remap[t["treeID"]])) for t in tree_tops if t["treeID"] in set(active_ids)]
```

### DT-12 — NMS O(n²) en tiles densos

**Problema (PR #21, review):** la implementación inicial del NMS calculaba distancias desde cada apex conservado a todos los restantes usando `np.hypot` sobre slices de coordenadas. En tiles densos con miles de apices pre-NMS, esto es O(n²) — potencialmente decenas de millones de operaciones.

**Resolución:** reemplazado por `cKDTree.query_ball_point` sobre la misma coordenada, que opera en O(n log n) usando un árbol espacial construido una sola vez:

```python
spatial_idx = cKDTree(coords)
for i in range(len(sorted_tops)):
    if suppressed[i]: continue
    kept_idx.append(i)
    for j in spatial_idx.query_ball_point(coords[i], min_dist):
        if j > i: suppressed[j] = True
```

### DT-13 — Reproducibilidad del param sweep

**Problema (PR #21, review):** `random.sample` sin semilla en el param sweep producía subconjuntos distintos en cada ejecución, haciendo imposible comparar corridas.

**Resolución:** `RANDOM_SEED = 42` global; `random.seed(RANDOM_SEED)` antes de cada `random.sample`. La semilla se graba en `param_sweep_results.json`.

---

## Resultado observado

### v2 — VWF + Watershed (ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr))

Corrida de referencia con los parámetros óptimos del param sweep (`hmin=3.0`, `win_a=3.0`, `win_b=0.75`, `sigma=3.0`, `nms_dist=0.8`, `min_crown_area=10.0 m²`, `watershed_compactness=0.1`):

| Métrica | Valor |
|---|---|
| Recall | 0.8511 |
| Precision | 0.7843 |
| F1 | **0.8163** |
| Estado | ⚠️ WARNING (precisión < 0.80) |

### v1 — LMF tile-mean (referencia histórica)

| Métrica | Valor |
|---|---|
| Recall | 0.9574 |
| Precision | 0.3169 |
| F1 | 0.4762 |
| Estado | ⚠️ WARNING |

---

## Validación contra etiquetas de campo

### Validación preliminar — Arboles.shp (48 puntos GPS)

Se realizó una primera validación espacial cruzando los tree tops detectados contra `Arboles.shp` (48 árboles medidos in-situ por INTA). Para cada árbol de campo, se buscó el tree top detectado más cercano. Un árbol se considera "encontrado" si hay un tree top a menos de `d` metros.

| Umbral | Árboles encontrados | Recall |
|---|---|---|
| 3 m | 37 / 48 | 76,6% |
| **5 m** | **46 / 48** | **95,7%** |
| 7 m | 47 / 48 | 97,9% |

Esta validación confirma alta sensibilidad de detección. Su limitación es que usa un umbral de distancia fijo y no penaliza la oversegmentación.

### Validación formal — Copa.shp (47 polígonos, HU5)

Implementada en `steps/05_segmentation/validate_segmentation.py`. Cruza los apices detectados con los 47 polígonos de copa de `Copa.shp`.

**Pipeline interno:**
1. Extracción de apices — punto de mayor `HeightAboveGround` por `(treeID, tile)` de todos los tiles segmentados.
2. Filtro al bbox del área etiquetada (`Copa.shp`).
3. Deduplicación cross-tile — para apices que caen en la misma celda de 1 m de grilla y provienen de tiles distintos, se conserva el de mayor HAG.
4. Spatial join `within` — cada apex se une al polígono de copa que lo contiene.

**Definición de métricas:**
- **Recall** = coronas con al menos un apex / total de coronas
- **Precision** = coronas con al menos un apex / total de apices dentro de alguna corona
- **F1** = media armónica de recall y precision

**Umbrales:** recall ≥ 0.80, precision ≥ 0.80, F1 ≥ 0.75.

**Resultados v2 — VWF + Watershed:**

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| Recall | 0.8511 | ≥ 0.80 | ✅ |
| Precision | 0.7843 | ≥ 0.80 | ⚠️ (~0.78) |
| F1 | 0.8163 | ≥ 0.75 | ✅ |

Estado general: **WARNING** por precisión < 0.80. La precisión techo del algoritmo VWF+watershed en este dataset se estabiliza alrededor de ~0.78 (múltiples combinaciones del sweep convergen al mismo F-beta=0.7968); la over-segmentación residual se origina en 9 de los 47 polígonos que contienen 2+ apices. Mejora desde WARNING con F1=0.4762 de v1.

**Resultados v1 — LMF tile-mean (referencia histórica):**

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| Recall | 0.9574 | ≥ 0.80 | ✅ |
| Precision | 0.3169 | ≥ 0.80 | ⚠️ |
| F1 | 0.4762 | ≥ 0.75 | ⚠️ |

---

## Salidas por árbol (HU3)

### Objetivo

Convertir los tiles LAZ segmentados (con `treeID` global consolidado por `consolidate_global_ids`) en capas vectoriales por árbol individual para análisis, visualización y trazabilidad en etapas posteriores.

### Implementación

El step `steps/05_segmentation/generate_tree_outputs.py` recorre todos los tiles en `data/04_features/segmented_tiles/` y, para cada `treeID`, calcula:

| Atributo | Descripción |
|---|---|
| `height_m` | Altura del ápice (máximo `HeightAboveGround`) |
| `n_points` | Cantidad total de puntos LiDAR asignados al árbol |
| `area_m2` | Área de la envolvente convexa (convex hull) en coordenadas proyectadas |

### Salida principal: `data/06_reporting/trees.gpkg`

GeoPackage con dos capas:

| Capa | Geometría | Columnas |
|---|---|---|
| `apices` | `Point` | `treeID`, `height_m`, `n_points` |
| `crowns` | `Polygon` (o geometría degenerada para copas con ≤2 puntos) | `treeID`, `area_m2`, `n_points`, `height_m` |

**CRS:** se hereda de `params.yaml` (`ingest.crs_target`, default `EPSG:5346`).

### Reporte de control

Además del GeoPackage, el step escribe `data/06_reporting/tree_outputs_report.json` con un resumen reproducible:

```json
{
    "status": "OK",
    "n_trees": 2442,
    "crs": "EPSG:5346",
    "border_dedup": {
        "n_trees_before": 2671,
        "n_trees_after": 2442,
        "pairs_found": 356,
        "removed": 229,
        "dropped_ids": [14, 27, ...],
        "tiles_checked": 54,
        "apex_dist_threshold_m": 10.0
    },
    "height_stats": { "count": 2442, "min": 4.32, "max": 23.22, "mean": 13.523, "..." },
    "area_stats": { "count": 2442, "..." },
    "n_points_stats": { "count": 2442, "..." },
    "outputs": {
        "gpkg": "data/06_reporting/trees.gpkg",
        "layers": {"apices": 2442, "crowns": 2442},
        "report_json": "data/06_reporting/tree_outputs_report.json"
    }
}
```

### Deduplicación de árboles de borde

**Problema:** un árbol cuya copa cruza el límite entre dos tiles aparece en ambos tiles con `treeID` distintos. Si no se gestiona, el GeoPackage contendrá dos entradas para el mismo árbol físico, duplicando métricas de altura, número de puntos y área de copa.

**Algoritmo:**

1. Extrae el apex de cada `(treeID, tile)` — el punto con mayor `HeightAboveGround` por árbol en cada tile.
2. Construye un `cKDTree` sobre las coordenadas XY de todos los apices.
3. Llama a `cKDTree.query_pairs(r=apex_dist_threshold_m)` (default `segmentation.dedup_apex_dist_m = 10.0`) para encontrar todos los pares de apices a menos de 10 m.
4. Para cada par de apices de **distinto tile**: descarta el de menor `n_points` (el menos informativo). Su `treeID` va a `dropped_ids`.
5. Escribe `dropped_ids` en `border_dedup.dropped_ids` del reporte para consumo en el step siguiente.

**Parámetro:** `segmentation.dedup_apex_dist_m: 10.0` en `params.yaml`.

**Resultado de referencia:**

| Paso | Número |
|---|---|
| Árboles antes de dedup | 2.671 |
| Pares de borde encontrados | 356 |
| Árboles descartados | 229 |
| Árboles en salida (`trees.gpkg`) | **2.442** |

### Integración DVC

Stage agregado al pipeline:

```yaml
generate_tree_outputs:
    cmd: uv run python steps/05_segmentation/generate_tree_outputs.py
    deps:
        - data/06_reporting/global_ids_report.json
        - data/04_features/segmented_tiles/
    outs:
        - data/06_reporting/trees.gpkg
        - data/06_reporting/tree_outputs_report.json
```

Esto fuerza que la exportación por árbol corra recién después de consolidar IDs globales, garantizando unicidad y consistencia cross-tile.

---

## Limpieza de tiles LAZ (clean_border_tiles, Step 15)

**Objetivo:** los tiles originales en `data/04_features/segmented_tiles/` aún contienen ambos `treeID` para árboles de borde. Este step escribe versiones limpias en `data/04_features/segmented_tiles_dedup/` donde los puntos de `dropped_ids` tienen `treeID=-1`, haciendo los tiles LAZ consistentes con el GeoPackage.

**Implementación:**

1. Lee `border_dedup.dropped_ids` de `data/06_reporting/tree_outputs_report.json`.
2. Para cada tile LAZ:
   a. Lee el archivo con `laspy`.
   b. Construye una máscara booleana sobre `treeID`.
   c. Setea `treeID=-1` para los puntos cuyo `treeID ∈ dropped_ids`.
   d. Escribe el tile resultante en `segmented_tiles_dedup/` (misma estructura de dims).
3. Si ningún punto del tile está en `dropped_ids`, copia el tile sin modificaciones.

**Resultado de referencia:**

| Tiles parchados | 49/54 |
|---|---|
| Puntos reasignados a `treeID=-1` | 7.639.869 |
| Tiles sin cambios | 5 |

**Integración DVC:**

```yaml
clean_border_tiles:
  desc: "Step 15 (HU3-fix): Remove border-duplicate treeIDs from segmented LAZ tiles"
  cmd: uv run python steps/05_segmentation/clean_border_tiles.py
  deps:
    - data/04_features/segmented_tiles/
    - data/06_reporting/tree_outputs_report.json
    - steps/05_segmentation/clean_border_tiles.py
  outs:
    - data/04_features/segmented_tiles_dedup/
```

Este stage corre únicamente después de `generate_tree_outputs` (que produce `tree_outputs_report.json` con `dropped_ids`), garantizando que el directorio de salida sea siempre coherente con el GeoPackage.

---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| Detección de ápices | LMF tile-mean | sobresegmentación alta en doseles mixtos |
| Delineación de copas | radio fijo / Voronoi | menor ajuste a gradientes reales del CHM |
| Resolución CHM | 0.25 m o 1.0 m | 0.25 m incrementa ruido; 1.0 m pierde detalle de ápices |
| Deduplicación de borde | heurísticas por bbox | menor robustez que criterio espacial por distancia de ápices |

## Lecciones aprendidas

1. El salto a VWF pixel-level + watershed mejora fuerte F1 sin cambiar insumos base.
2. Param sweep reproducible con semilla fija simplifica comparación entre versiones.
3. Deduplicación cross-tile es parte del algoritmo, no un post-proceso opcional.
4. Mantener IDs globales contiguos evita errores silenciosos en métricas agregadas.

---

## Referencias cruzadas

- Preprocesamiento y normalización HAG: [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
- Rasterización DTM/DSM: [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
- Salidas y schemas de reportes: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
- Resumen por sitio (HU4): [../06_site_summary/site_summary.md](../06_site_summary/site_summary.md)
