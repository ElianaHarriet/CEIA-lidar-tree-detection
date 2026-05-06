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

Se optó por **CHM + local maxima** porque:

1. No requiere datos de entrenamiento etiquetados (el dataset disponible tiene árboles etiquetados a nivel de copa, no punto a punto).
2. Es el enfoque de referencia en la literatura forestal para LiDAR aerotransportado a esta densidad.
3. Permite ajuste paramétrico directo y trazabilidad completa (cada árbol tiene coordenadas y altura de cima registradas).
4. Produce recall de 95.7% contra las 48 etiquetas de campo disponibles, suficiente para la fase de feature engineering.

---

## Algoritmo

### Paso 1 — Construcción del CHM (Canopy Height Model)

El CHM es un raster 2D donde cada celda contiene la altura máxima (`HeightAboveGround`) de todos los puntos que caen dentro de esa celda.

**Implementación:** max-Z binning vectorizado con `np.maximum.at` sobre índice aplanado. Sin bucles Python. Mismo patrón que `steps/04_rasterization/generate_dsm.py`.

```python
flat_idx = iy * nx + ix
max_per_cell = np.full(nx * ny, -np.inf, dtype=np.float64)
np.maximum.at(max_per_cell, flat_idx, hag)
chm = max_per_cell.reshape(ny, nx)
chm[chm == -np.inf] = np.nan
```

Celdas sin puntos quedan como `NaN`. La resolución del CHM es configurable (`chm_resolution: 0.5 m`).

### Paso 2 — Detección de cimas (tree tops)

Las cimas de árbol se detectan como máximos locales del CHM usando `scipy.ndimage.maximum_filter` con ventana adaptativa.

**Ventana adaptativa:**

$$\text{size} = \max\left(3,\ \left\lfloor\frac{a + b \cdot \bar{h}}{\text{res}}\right\rfloor\right)$$

donde $a$ es `window_size_a`, $b$ es `window_size_b`, $\bar{h}$ es la altura media de las celdas válidas (`≥ hmin`), y $\text{res}$ es la resolución del CHM. El resultado se fuerza a impar para que la ventana sea simétrica.

La intuición: en bosques más altos las copas son más amplias, así que la ventana de detección de cimas debe crecer con la altura del dosel.

Solo se consideran como cimas las celdas donde `chm >= hmin` (altura mínima de árbol a detectar).

**Salida:** lista de dicts `{treeID, x, y, z}` — coordenadas georreferenciadas y altura de cada cima detectada.

### Paso 3 — Asignación de puntos a árboles (KD-tree)

Cada punto de vegetación (`hag >= min_veg_height`) es asignado al tree top más cercano dentro del radio `max_crown_radius`, usando `scipy.spatial.cKDTree`.

```python
kdtree = cKDTree(top_coords)
distances, indices = kdtree.query(points_xy, workers=-1)
within = distances <= max_crown_radius
tree_ids[within] = id_map[indices[within]]
```

Puntos fuera del radio quedan con `treeID = -1` (no asignados). Puntos de suelo y puntos por debajo de `min_veg_height` también quedan con `treeID = -1`.

---

## Parámetros (`params.yaml` — bloque `segmentation:`)

| Parámetro | Valor | Descripción |
|---|---|---|
| `chm_resolution` | `0.5` | Resolución del CHM en metros |
| `hmin` | `3.0` | Altura mínima para detectar una cima (m) |
| `window_size_a` | `1.5` | Término independiente de la ventana adaptativa (m) — actualizado tras param sweep (ticket [86adb570m](https://app.clickup.com/t/86adb570m)) |
| `window_size_b` | `0.25` | Pendiente de la ventana adaptativa (m/m) — actualizado tras param sweep (ticket [86adb570m](https://app.clickup.com/t/86adb570m)) |
| `max_crown_radius` | `5.0` | Radio máximo de asignación de puntos (m) |
| `min_veg_height` | `2.0` | Altura mínima para considerar un punto como vegetación (m) |

**Justificación de `max_crown_radius = 5.0 m`:** el radio de copa promedio en el dataset (Yungas, Jujuy) es de 3–7 m según los polígonos `Copa.shp`. Un radio de 5 m equilibra recall (capturar suficientes puntos) y precisión (no asignar puntos de un árbol a su vecino).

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
    "total_trees": 16668,
    "total_id_range": [1, 16668],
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

La salida siempre escribe `HeightAboveGround` como dimensión explícita, sin importar el tipo de entrada, para garantizar uniformidad en los tiles segmentados que consuman etapas siguientes.

### DT-06 — Escritura in-place del LAS (memory optimization)

**Problema:** la implementación inicial creaba un `LasData` nuevo y copiaba todos los arrays de puntos (todos los campos estándar + extra dims) antes de añadir `HeightAboveGround` y `treeID`. Para tiles de 3–5M puntos esto duplicaba el pico de memoria.

**Resolución:** el objeto `las` cargado se modifica in-place añadiendo solo las dimensiones extra faltantes y escribiéndolo directamente:

```python
if "HeightAboveGround" not in extra_dim_names:
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
if "treeID" not in extra_dim_names:
    las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
las["HeightAboveGround"] = hag
las["treeID"] = tree_ids
las.write(output_path)
```

### DT-07 — Vectorización del CHM

**Problema:** la primera versión de `_build_chm` iteraba punto por punto en Python (`for i in range(len(hag))`). En tiles de millones de puntos, este loop era el cuello de botella principal.

**Resolución:** reemplazado por `np.maximum.at` sobre índice aplanado (mismo patrón que `generate_dsm.py`). Operación O(N) vectorizada, sin bucles Python.

### DT-08 — Semántica de >= vs > en umbrales

**Problema (detectado en PR review):** el código usaba `chm > hmin` en `peak_mask` pero `chm >= hmin` en el filtro de celdas válidas. Una celda exactamente en `hmin` era válida para el cálculo de la ventana pero nunca elegible como cima, contradiciendo el significado del parámetro.

**Resolución:** uniformizado a `>= hmin` en todos los puntos de la función. Mismo problema con `< max_crown_radius` → corregido a `<=`.

---

## Resultado observado

Corrida de referencia sobre el dataset completo (54 tiles, nube IA LIDAR Data 001, Yungas Jujuy), con parámetros actualizados tras el param sweep del ticket [86adb570m](https://app.clickup.com/t/86adb570m):

| Métrica | Valor |
|---|---|
| Árboles detectados | 16.668 |
| IDs globales únicos | [1, 16668] |
| Puntos de vegetación procesados | ~148M |
| Puntos asignados a un árbol | ~137M (92,6%) |
| Tiles procesados | 54 |
| Tiles OK | 54 |
| Tiles ERROR | 0 |

El 26% de puntos no asignados corresponde principalmente a vegetación en bordes de tile, sotobosque bajo el umbral `min_veg_height`, y puntos entre copas fuera del radio de cualquier cima.

---

## Validación contra etiquetas de campo

### Validación preliminar — Arboles.shp (48 puntos GPS)

Se realizó una primera validación espacial cruzando los tree tops detectados contra `Arboles.shp` (48 árboles medidos in-situ por INTA). Para cada árbol de campo, se buscó el tree top detectado más cercano. Un árbol se considera "encontrado" si hay un tree top a menos de `d` metros.

| Umbral | Árboles encontrados | Recall |
|---|---|---|
| 3 m | 37 / 48 | 76,6% |
| **5 m** | **46 / 48** | **95,7%** |
| 7 m | 47 / 48 | 97,9% |

Los 2 árboles no encontrados a 5 m corresponden a individuos en el borde del área de vuelo donde la densidad de puntos es baja. El árbol 48 ya aparecía sin copa asociada en la consistencia (`Copa.shp`) y tenía geometría nula.

Esta validación confirma alta sensibilidad de detección. Su limitación es que usa un umbral de distancia fijo y no penaliza la oversegmentación (múltiples cimas dentro de la misma copa).

### Validación formal — Copa.shp (47 polígonos, HU5)

Implementada en `steps/05_segmentation/validate_segmentation.py` (ticket [86ah5nh5f](https://app.clickup.com/t/86ah5nh5f)). Cruza los apices detectados con los 47 polígonos de copa de `Copa.shp`.

**Pipeline interno:**
1. Extracción de apices — punto de mayor `HeightAboveGround` por `(treeID, tile)` de todos los tiles segmentados.
2. Filtro al bbox del área etiquetada (`Copa.shp`).
3. Deduplicación cross-tile — para apices que caen en la misma celda de 1 m de grilla y provienen de tiles distintos, se conserva el de mayor HAG. Los apices del mismo tile nunca se colapsan (árbol segmentado dos veces en tiles distintos ≠ dos árboles distintos en el mismo tile).
4. Spatial join `within` — cada apex se une al polígono de copa que lo contiene.

**Definición de métricas:**
- **Recall** = coronas con al menos un apex / total de coronas
- **Precision** = coronas con al menos un apex / total de apices dentro de alguna corona (excluye apices espurios fuera de toda corona)
- **F1** = media armónica de recall y precision

**Umbrales:** recall ≥ 0.80, precision ≥ 0.80, F1 ≥ 0.75.

**Resultados (dataset Yungas Jujuy, 54 tiles):**

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| Recall | 0.9574 | ≥ 0.80 | ✅ |
| Precision | 0.3169 | ≥ 0.80 | ⚠️ |
| F1 | 0.4762 | ≥ 0.75 | ⚠️ |

Estado general: **WARNING**

Detalle: 8580 apices en 54 tiles → 1111 en zona etiquetada (tras dedup cross-tile) → 12 coronas con 1 apex (TP), 33 coronas con ≥2 apices (overseg), 2 coronas sin apex (FN).

**Interpretación:** El WARNING refleja oversegmentación del modelo, no un defecto del validador. Con los parámetros actuales (`hmin=3.0`, ventana adaptativa `2.0 + 0.35×h`), el CHM de 0.5 m resuelve múltiples cimas por copa en doseles densos. El ajuste de parámetros está cubierto en el ticket [86adb570m](https://app.clickup.com/t/86adb570m).

---

## Reproducibilidad

```bash
# Ejecutar el stage de segmentación
uv run dvc repro segment_trees

# Validación contra Copa.shp
uv run dvc repro validate_segmentation

# O todo el pipeline desde cero
uv run dvc repro

# Tests unitarios del step
uv run pytest tests/test_segmentation/ -q

# Suite completa
uv run pytest tests/ -q
```

Estado esperado tras la ejecución:
- `dvc status` → `Data and pipelines are up to date`
- `data/06_reporting/segmentation_report.json` → `"overall": "OK"`, `"total": 54`, `"error": 0`
- 54 tiles LAZ en `data/04_features/segmented_tiles/` con dims `HeightAboveGround` + `treeID`
- `data/06_reporting/segmentation_validation_report.json` → `"overall": "WARNING"` (recall ✅, precision ⚠️ por oversegmentación)

**Estado de tests:** 282 passed, 1 skipped — 72 tests para el step de segmentación (28 segment_trees + 44 validate_segmentation).

---

## Alcance y límites

Incluido en este bloque:
- Detección de cimas individuales por CHM + local maxima
- Asignación de puntos de vegetación a árboles por KD-tree
- Reporte reproducible con métricas por tile
- Validación preliminar contra 48 árboles de campo (Arboles.shp)
- Validación formal contra 47 polígonos de copa (Copa.shp, ticket [86ah5nh5f](https://app.clickup.com/t/86ah5nh5f))

Fuera de alcance (etapas siguientes):
- Clasificación de especie por árbol individual
- Feature engineering por árbol (percentiles HAG, densidad, intensidad)
- Refinamiento paramétrico sistemático (ajuste de parámetros para reducir oversegmentación, ticket [86adb570m](https://app.clickup.com/t/86adb570m))

---

## Tickets de referencia

| Sprint | Ticket | Nombre | Estado |
|---|---|---|---|
| Sprint 4 | [86adb5707](https://app.clickup.com/t/86adb5707) | Implementar segmentación de árboles (HU5) | ✅ Closed |
| Sprint 4 | [86ah5nh5f](https://app.clickup.com/t/86ah5nh5f) | Validar segmentación contra etiquetas de campo (HU5) | ✅ Closed |
| Sprint 4 | [86adb571x](https://app.clickup.com/t/86adb571x) | Redacción: metodología (segmentación) | ✅ En curso |
