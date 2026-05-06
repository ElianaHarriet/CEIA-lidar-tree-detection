"""Segment individual trees from normalized LiDAR tiles using Watershed (HU5).

Same pipeline as segment_trees.py up to tree-top detection (VWF), but replaces
the KD-tree radius assignment with a marker-controlled watershed on the CHM.

Key difference:
- VWF+KDTree  → each point goes to the nearest apex within max_crown_radius.
  Boundaries are circles.
- VWF+Watershed → boundaries follow CHM valleys (ridgelines between crowns).
  No hard radius cutoff; crown shapes emerge from canopy topography.

Reference: Meyer & Beucher 1990 (marker-controlled watershed); VWF apices
from Popescu & Wynne 2004 used as markers.

Output is written to data/04_features/segmented_tiles_watershed so both
methods can be evaluated independently via validate_segmentation.py.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np
import yaml
from scipy.ndimage import maximum_filter
from skimage.segmentation import watershed

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

_REPO = Path(__file__).resolve().parents[2]
INPUT_DIR = _REPO / "data/04_features/normalized_tiles"
OUTPUT_DIR = _REPO / "data/04_features/segmented_tiles_watershed"
PARAMS_PATH = _REPO / "params.yaml"
OUTPUT_REPORT = _REPO / "data/06_reporting/segmentation_watershed_report.json"

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS: dict = {
    "chm_resolution": 0.5,
    "hmin": 3.0,
    "window_size_a": 2.0,
    "window_size_b": 0.35,
    "max_crown_radius": 5.0,   # kept for API compat; not used in watershed
    "min_veg_height": 2.0,
    "watershed_compactness": 0.0,  # 0.0 = classic topographic; >0 = more circular
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)
    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    seg = raw.get("segmentation", {})
    result = {k: type(_DEFAULTS[k])(seg.get(k, v)) for k, v in _DEFAULTS.items()}
    return result


# ── CHM building (identical to segment_trees.py) ────────────────────────────

def _build_chm(
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    resolution: float,
) -> tuple[np.ndarray, float, float]:
    """Build Canopy Height Model raster via max-Z binning."""
    x_min, y_min = float(np.min(x)), float(np.min(y))
    x_max, y_max = float(np.max(x)), float(np.max(y))

    nx = max(1, int(np.ceil((x_max - x_min) / resolution)) + 1)
    ny = max(1, int(np.ceil((y_max - y_min) / resolution)) + 1)

    ix = np.clip(((x - x_min) / resolution).astype(int), 0, nx - 1)
    iy = np.clip(((y - y_min) / resolution).astype(int), 0, ny - 1)

    flat_idx = iy * nx + ix
    max_per_cell = np.full(nx * ny, -np.inf, dtype=np.float64)
    np.maximum.at(max_per_cell, flat_idx, hag)

    chm = max_per_cell.reshape(ny, nx)
    chm[chm == -np.inf] = np.nan
    return chm, x_min, y_min


# ── Tree top detection via VWF (identical to segment_trees.py) ──────────────

def _detect_tree_tops(
    chm: np.ndarray,
    x_min: float,
    y_min: float,
    resolution: float,
    hmin: float,
    window_size_a: float,
    window_size_b: float,
    id_offset: int = 0,
) -> list[dict]:
    """Detect tree tops via VWF (Popescu & Wynne 2004)."""
    chm_filtered = np.where(~np.isnan(chm) & (chm >= hmin), chm, 0.0)
    if not np.any(chm_filtered >= hmin):
        return []

    raw_windows = (window_size_a + window_size_b * chm_filtered) / resolution
    window_pixels = np.maximum(raw_windows.astype(int), 3)
    window_pixels += (window_pixels % 2 == 0).astype(int)

    peak_mask = np.zeros(chm_filtered.shape, dtype=bool)
    for w in np.unique(window_pixels[chm_filtered >= hmin]):
        local_max = maximum_filter(chm_filtered, size=int(w))
        peak_mask |= (
            (chm_filtered == local_max)
            & (window_pixels == int(w))
            & (chm_filtered >= hmin)
        )

    tops = []
    rows, cols = np.where(peak_mask)
    for idx, (iy, ix) in enumerate(zip(rows, cols), start=id_offset + 1):
        tops.append({
            "treeID": idx,
            "x": x_min + ix * resolution,
            "y": y_min + iy * resolution,
            "z": float(chm[iy, ix]),
        })
    return tops


# ── Watershed crown delineation ──────────────────────────────────────────────

def _watershed_crowns(
    chm: np.ndarray,
    x_min: float,
    y_min: float,
    resolution: float,
    tree_tops: list[dict],
    hmin: float,
    compactness: float = 0.0,
) -> np.ndarray:
    """Run marker-controlled watershed on the CHM.

    Returns a 2-D label array (same shape as chm):
        label > 0  → treeID of the crown that owns this pixel
        label == 0 → unassigned (below hmin or unreachable)
    """
    chm_filled = np.where(~np.isnan(chm) & (chm >= hmin), chm, 0.0)

    # Place each tree-top apex as a marker seed.
    markers = np.zeros(chm.shape, dtype=np.int64)
    for t in tree_tops:
        ix = int(round((t["x"] - x_min) / resolution))
        iy = int(round((t["y"] - y_min) / resolution))
        iy = int(np.clip(iy, 0, chm.shape[0] - 1))
        ix = int(np.clip(ix, 0, chm.shape[1] - 1))
        markers[iy, ix] = t["treeID"]

    # Watershed on the inverted CHM: peaks become basins so flooding starts
    # from the highest points (the apices) and expands outward/downward.
    mask = chm_filled >= hmin
    labels = watershed(-chm_filled, markers=markers, mask=mask, compactness=compactness)
    return labels.astype(np.int64)


def _assign_points_watershed(
    x: np.ndarray,
    y: np.ndarray,
    labels: np.ndarray,
    x_min: float,
    y_min: float,
    resolution: float,
) -> np.ndarray:
    """Map LiDAR point (x, y) coordinates to watershed crown labels.

    Returns array of treeID (int64), -1 when the point's pixel is unassigned.
    """
    n = len(x)
    tree_ids = np.full(n, -1, dtype=np.int64)
    if n == 0:
        return tree_ids

    ix = np.clip(((x - x_min) / resolution).astype(int), 0, labels.shape[1] - 1)
    iy = np.clip(((y - y_min) / resolution).astype(int), 0, labels.shape[0] - 1)

    pixel_labels = labels[iy, ix]
    assigned = pixel_labels > 0
    tree_ids[assigned] = pixel_labels[assigned]
    return tree_ids


# ── Tile processing ───────────────────────────────────────────────────────────

def segment_tile(
    input_path: Path,
    output_path: Path,
    params: dict,
    id_offset: int = 0,
) -> dict:
    """Segment a single normalized LAZ tile using watershed. Returns stats dict."""
    chm_resolution = params["chm_resolution"]
    hmin = params["hmin"]
    window_size_a = params["window_size_a"]
    window_size_b = params["window_size_b"]
    min_veg_height = params["min_veg_height"]
    compactness = params.get("watershed_compactness", 0.0)

    with laspy.open(input_path) as f:
        las = f.read()

    extra_dim_names = [d.name for d in las.point_format.extra_dimensions]
    if "HeightAboveGround" in extra_dim_names:
        hag = np.asarray(las["HeightAboveGround"], dtype=np.float64)
    else:
        hag = np.asarray(las.z, dtype=np.float64)

    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)

    def _write_output(tree_ids: np.ndarray) -> None:
        if "HeightAboveGround" not in extra_dim_names:
            las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
        if "treeID" not in extra_dim_names:
            las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
        las["HeightAboveGround"] = hag
        las["treeID"] = tree_ids
        output_path.parent.mkdir(parents=True, exist_ok=True)
        las.write(output_path)

    if len(x) == 0:
        _write_output(np.full(0, -1, dtype=np.int64))
        return {
            "file": input_path.name,
            "status": STATUS_OK,
            "n_trees": 0,
            "id_range": [0, 0],
            "n_veg_points": 0,
            "n_assigned_points": 0,
            "pct_assigned": 0.0,
        }

    veg_mask = hag >= min_veg_height
    chm, x_min, y_min = _build_chm(x, y, hag, chm_resolution)

    tree_tops = _detect_tree_tops(
        chm, x_min, y_min, chm_resolution,
        hmin, window_size_a, window_size_b,
        id_offset=id_offset,
    )

    tree_ids = np.full(len(x), -1, dtype=np.int64)
    if veg_mask.any() and tree_tops:
        labels = _watershed_crowns(
            chm, x_min, y_min, chm_resolution, tree_tops, hmin, compactness
        )
        tree_ids[veg_mask] = _assign_points_watershed(
            x[veg_mask], y[veg_mask], labels, x_min, y_min, chm_resolution
        )

    _write_output(tree_ids)

    n_veg = int(np.sum(veg_mask))
    n_assigned = int(np.sum(tree_ids != -1))
    n_trees = len(tree_tops)
    return {
        "file": input_path.name,
        "status": STATUS_OK,
        "n_trees": n_trees,
        "id_range": [id_offset + 1, id_offset + n_trees] if n_trees > 0 else [0, 0],
        "n_veg_points": n_veg,
        "n_assigned_points": n_assigned,
        "pct_assigned": round(100 * n_assigned / n_veg, 2) if n_veg > 0 else 0.0,
    }


def main() -> None:
    params = load_params(PARAMS_PATH)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    tiles = sorted(INPUT_DIR.glob("*.laz"))
    if not tiles:
        logger.error("No LAZ tiles found in %s", INPUT_DIR)
        sys.exit(1)

    results = []
    id_offset = 0
    for tile_path in tiles:
        out_path = OUTPUT_DIR / tile_path.name
        try:
            tile_result = segment_tile(tile_path, out_path, params, id_offset=id_offset)
            id_offset += tile_result["n_trees"]
            logger.info(
                "[%s] trees=%d assigned=%.1f%%",
                tile_path.name, tile_result["n_trees"], tile_result["pct_assigned"],
            )
        except Exception as exc:
            logger.error("[%s] ERROR: %s", tile_path.name, exc)
            tile_result = {"file": tile_path.name, "status": STATUS_ERROR, "error": str(exc)}
        results.append(tile_result)

    ok = sum(1 for r in results if r["status"] == STATUS_OK)
    warn = sum(1 for r in results if r["status"] == STATUS_WARNING)
    errors = sum(1 for r in results if r["status"] == STATUS_ERROR)
    total_trees = sum(r.get("n_trees", 0) for r in results)
    total_veg = sum(r.get("n_veg_points", 0) for r in results)
    total_assigned = sum(r.get("n_assigned_points", 0) for r in results)

    report = {
        "status": {
            "overall": STATUS_OK if errors == 0 else STATUS_ERROR,
            "tiles": {"total": len(results), "ok": ok, "warning": warn, "error": errors},
        },
        "segmentation": {
            "total_trees": total_trees,
            "total_veg_points": total_veg,
            "total_assigned_points": total_assigned,
            "pct_assigned": round(100 * total_assigned / total_veg, 2) if total_veg > 0 else 0.0,
        },
        "params": params,
        "tiles": results,
    }

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Segmentation (watershed) complete: %d trees across %d tiles", total_trees, len(results))


if __name__ == "__main__":
    main()
