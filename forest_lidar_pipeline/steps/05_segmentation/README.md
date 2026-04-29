# 05_segmentation — Segmentación Individual de Árboles (HU5)

Step 11 del pipeline. Detecta árboles individuales a partir de tiles LiDAR normalizados y asigna cada punto de vegetación a un árbol.

## Algoritmo

1. **CHM** — Canopy Height Model por max-Z binning vectorizado (`np.maximum.at`), resolución 0.5 m.
2. **Local maxima** — Cimas detectadas con `scipy.ndimage.maximum_filter` y ventana adaptativa `size = a + b × mean_height`.
3. **KD-tree** — Asignación de puntos de vegetación al tree top más cercano dentro del radio de corona (`scipy.spatial.cKDTree`).

Para la descripción completa del algoritmo, decisiones metodológicas y resultados: ver [docs/04_segmentation/metodologia.md](../../../../docs/04_segmentation/metodologia.md)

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
