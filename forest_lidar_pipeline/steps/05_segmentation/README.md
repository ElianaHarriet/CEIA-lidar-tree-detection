# 05_segmentation — Segmentación Individual de Árboles (HU5)

Step 11 del pipeline. Detecta árboles individuales a partir de tiles LiDAR normalizados y asigna cada punto de vegetación a un árbol.

## Algoritmo

1. **CHM** — Canopy Height Model por max-Z binning vectorizado (`np.maximum.at`), resolución 0.5 m.
2. **Local maxima** — Cimas detectadas con `scipy.ndimage.maximum_filter` y ventana adaptativa `size = a + b × mean_height`.
3. **KD-tree** — Asignación de puntos de vegetación al tree top más cercano dentro del radio de corona (`scipy.spatial.cKDTree`).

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
| `window_size_a` | `2.0` | Término independiente ventana adaptativa (m) |
| `window_size_b` | `0.35` | Pendiente ventana adaptativa (m/m) |
| `max_crown_radius` | `5.0` | Radio máximo de asignación (m) |
| `min_veg_height` | `2.0` | Altura mínima para considerar un punto vegetación (m) |

## Tests

```bash
uv run pytest tests/test_segmentation/ -v
```

23 tests. Cobertura: 94%.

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
    "overall": "OK|WARNING",
    "criteria": {"recall_ok": true, "precision_ok": false, "f1_ok": false},
    "thresholds": {"recall": 0.80, "precision": 0.80, "f1": 0.75}
  },
  "summary": {
    "n_crowns": 47, "n_apices_in_labeled_zone": 1111, "n_total_apices": 8580,
    "tp": 12, "fn": 2, "fp_overseg": 33, "fp_spurious": 666,
    "recall": 0.9574, "precision": 0.3169, "f1": 0.4762
  },
  "per_crown": [{"crown_id": 0, "n_apices_inside": 1, "status": "TP"}]
}
```

### Resultado observado (dataset Yungas Jujuy, 54 tiles)

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| Recall | 0.9574 | ≥ 0.80 | ✅ |
| Precision | 0.3169 | ≥ 0.80 | ⚠️ |
| F1 | 0.4762 | ≥ 0.75 | ⚠️ |

WARNING por oversegmentación del modelo (33/47 coronas con ≥2 apices). Ajuste de parámetros en ticket [86adb570m](https://app.clickup.com/t/86adb570m).

### Tests

```bash
uv run pytest tests/test_segmentation/test_validate_segmentation.py -v
```

44 tests. Cobertura: ~90%.
