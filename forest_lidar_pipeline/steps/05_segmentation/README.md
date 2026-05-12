# 05_segmentation — Segmentación Individual de Árboles (HU5)

Step 11 del pipeline. Detecta árboles individuales a partir de tiles LiDAR normalizados y asigna cada punto de vegetación a un árbol. El step **11a (`param_sweep`)** busca automáticamente los hiperparámetros óptimos y escribe `data/06_reporting/segmentation_params.yaml` antes de que este script se ejecute.

## Algoritmo

1. **CHM** — Canopy Height Model por max-Z binning vectorizado (`np.maximum.at`), resolución 0.5 m.
2. **Suavizado Gaussiano** — filtro Gaussiano sobre el CHM (parámetro `chm_smooth_sigma`) antes de la detección de cimas para reducir falsos picos por rugosidad de canopia. El watershed usa el CHM original.
3. **VWF pixel-level** — cimas detectadas con `scipy.ndimage.maximum_filter` y ventana por píxel proporcional a la altura local (Popescu & Wynne 2004): `w(h) = a + b×h`. Cuantizada a múltiplos de 4 px para limitar el número de llamadas a `maximum_filter`. Reemplaza el LMF tile-mean de v1 que producía oversegmentación en doseles mixtos.
4. **NMS greedy** — supresión de apices cercanos usando `cKDTree.query_ball_point` (O(n log n)). Descarta apices a menos de `apex_nms_dist` metros del más alto.
5. **Watershed marker-controlled** — delineación de copas topográfica usando los apices VWF como marcadores sobre el CHM invertido (`skimage.segmentation.watershed`). Reemplaza el KD-tree de radio fijo de v1.
6. **Filtro de área de copa** — elimina coronas watershed menores a `min_crown_area_m2`. Los IDs se renumeran contiguamente tras el filtro para preservar el contrato cross-tile.

Para la descripción completa del algoritmo, decisiones metodológicas y resultados: ver [docs/04_segmentation/metodologia.md](../../../docs/04_segmentation/metodologia.md)

## Cómo correr

```bash
# Via DVC (recomendado)
uv run dvc repro segment_trees

# Directo
uv run python steps/05_segmentation/segment_trees.py
```

## Contrato de entrada

`data/04_features/normalized_tiles/*.laz` — tiles normalizados (Z = HAG o HAG en dimensión extra `HeightAboveGround`).

Depende del sentinel: `data/06_reporting/normalization_report.json`

## Contrato de salida

`data/04_features/segmented_tiles/*.laz` — tiles con dos dimensiones extra:

| Dimensión | Tipo | Descripción |
|---|---|---|
| `HeightAboveGround` | `float64` | Altura sobre el suelo |
| `treeID` | `int64` | ID del árbol; `-1` si no asignado |

`data/06_reporting/segmentation_report.json` — sentinel para stages downstream.

## Parámetros (`params.yaml` → bloque `segmentation:`)

| Parámetro | Default | Descripción |
|---|---|---|
| `chm_resolution` | `0.5` | Resolución del CHM (m) |
| `hmin` | `3.0` | Altura mínima para detectar cima (m) |
| `window_size_a` | `3.0` | Término independiente ventana VWF (m) |
| `window_size_b` | `0.75` | Pendiente ventana VWF (m/m) |
| `max_crown_radius` | `4.0` | Conservado por compatibilidad; no usado por watershed |
| `min_veg_height` | `2.0` | Altura mínima para considerar un punto vegetación (m) |
| `watershed_compactness` | `0.1` | Compacidad del watershed (0 = topográfico; >0 = coronas más circulares) |
| `chm_smooth_sigma` | `3.0` | Sigma Gaussiano sobre CHM antes de VWF (px; 0 = desactivado) |
| `apex_nms_dist` | `0.8` | Distancia mínima entre apices NMS (m; 0 = desactivado) |
| `min_crown_area_m2` | `10.0` | Área mínima de copa watershed (m²; 0 = desactivado) |

## Tests

```bash
uv run pytest tests/test_segmentation/ -v
```

45 tests de segmentación (89 en toda la suite). Cobertura: ~90%.

---

## validate_segmentation.py — Validación contra Copa.shp (Step 12)

Valida la segmentación cruzando los apices detectados (punto de mayor HAG por treeID) con los polígonos de copa de `Copa.shp` (47 árboles etiquetados in-situ).

**Pipeline interno:** extracción de apices → filtro al bbox de Copa.shp → dedup cross-tile (celda 1 m, solo colapsa copias de distintos tiles) → spatial join `within`.

### Cómo correr

```bash
# Via DVC (recomendado)
uv run dvc repro validate_segmentation

# Directo
uv run python steps/05_segmentation/validate_segmentation.py
```

### Contrato de entrada

- `data/04_features/segmented_tiles/*.laz` — tiles segmentados con dims `HeightAboveGround` + `treeID`
- `data/02_external/Copa/Copa.shp` — 47 polígonos de copa (EPSG:5346)
- Depende del sentinel: `data/06_reporting/segmentation_report.json`

### Contrato de salida

`data/06_reporting/segmentation_validation_report.json`:

```json
{
  "status": {
    "overall": "WARNING",
    "criteria": {"recall_ok": true, "precision_ok": false, "f1_ok": true},
    "thresholds": {"recall": 0.80, "precision": 0.80, "f1": 0.75}
  },
  "summary": {
    "n_crowns": 47, "n_apices_in_labeled_zone": ..., "n_total_apices": ...,
    "tp": ..., "fn": ..., "fp_overseg": ..., "fp_spurious": ...,
    "recall": 0.8511, "precision": 0.7843, "f1": 0.8163
  },
  "per_crown": [{"crown_id": 0, "n_apices_inside": 1, "status": "TP"}]
}
```

### Resultado observado — v2 VWF + Watershed

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| Recall | 0.8511 | ≥ 0.80 | ✅ |
| Precision | 0.7843 | ≥ 0.80 | ⚠️ (~0.78) |
| F1 | **0.8163** | ≥ 0.75 | ✅ |

Estado general: **WARNING** (precisión < 0.80). La precisión techo del algoritmo VWF+watershed en este dataset se estabiliza alrededor de ~0.78 (múltiples combinaciones del sweep convergen al mismo F-beta=0.7968).

Mejora respecto a v1 (LMF tile-mean): F1 0.4762 → **0.8163** (+71%).

### Tests

```bash
uv run pytest tests/test_segmentation/test_validate_segmentation.py -v
```

44 tests. Cobertura: ~90%.

---

## consolidate_global_ids.py — Consolidación de IDs Globales (Step 13)

Verifica que los `treeID` sean globalmente únicos y contiguos `[1..N]` a través de todos los tiles. Si hay huecos o duplicados, renumera con escritura atómica para evitar estados inconsistentes.

### Cómo correr

```bash
# Via DVC (recomendado)
uv run dvc repro consolidate_global_ids

# Directo
uv run python steps/05_segmentation/consolidate_global_ids.py
```

### Contrato de entrada

- `data/04_features/segmented_tiles/*.laz` — tiles segmentados con dim `treeID`
- Depende del sentinel: `data/06_reporting/segmentation_report.json`

### Contrato de salida

`data/06_reporting/global_ids_report.json`:

```json
{
  "renumbered": false,
  "starts_at_one": true,
  "gaps": [],
  "overlaps": [],
  "n_tiles": 54,
  "n_trees_total": 2671
}
```

| Campo | Descripción |
|---|---|
| `renumbered` | `true` si se aplicaron cambios a alguna tile |
| `starts_at_one` | `true` si el mínimo ID válido es 1 |
| `gaps` | Lista de IDs faltantes en el rango `[1..N]` |
| `overlaps` | Lista de IDs que aparecen en más de un tile |
| `n_tiles` | Número de tiles procesados |
| `n_trees_total` | Total de árboles con `treeID > 0` |

### Tests

```bash
uv run pytest tests/test_segmentation/test_consolidate_global_ids.py -v
```

26 tests. Cubre escritura atómica (`.tmp.laz` no deja residuos), flag `starts_at_one`, renumeración con huecos y solapamientos.

