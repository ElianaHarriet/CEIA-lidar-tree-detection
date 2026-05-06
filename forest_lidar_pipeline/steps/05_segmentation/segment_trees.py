"""Segment individual trees from normalized LiDAR tiles (HU5).

Reads tiles from data/04_features/normalized_tiles (with HeightAboveGround dimension),
builds a per-tile CHM, detects tree tops via adaptive-window local maxima,
and assigns vegetation points to trees via KD-tree proximity.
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
from scipy.spatial import cKDTree

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

INPUT_DIR = Path("data/04_features/normalized_tiles")
OUTPUT_DIR = Path("data/04_features/segmented_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/segmentation_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS: dict = {
    "chm_resolution": 0.5,
    "hmin": 3.0,
    "window_size_a": 2.0,
    "window_size_b": 0.35,
    "max_crown_radius": 5.0,
    "min_veg_height": 2.0,
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)
    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    seg = raw.get("segmentation", {})
    return {k: type(_DEFAULTS[k])(seg.get(k, v)) for k, v in _DEFAULTS.items()}


def _build_chm(
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    resolution: float,
) -> tuple[np.ndarray, float, float]:
    """Build Canopy Height Model raster via max-Z binning.

    Returns:
        chm: 2-D array (rows=y, cols=x), NaN where no points fall.
        x_min, y_min: raster origin.
    """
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
    """Detect tree tops via Variable Window Filter (VWF) local maxima on CHM.

    Each pixel receives its own search window proportional to its local height
    (Popescu & Wynne 2004), preventing tall crowns in mixed tiles from being
    fragmented into multiple false peaks.
    """
    chm_filtered = np.where(~np.isnan(chm) & (chm >= hmin), chm, 0.0)

    if not np.any(chm_filtered >= hmin):
        return []

    # VWF: window size per pixel ∝ local height. Pixels below hmin get window=3
    # (irrelevant since they are masked out of peak detection anyway).
    raw_windows = (window_size_a + window_size_b * chm_filtered) / resolution
    window_pixels = np.maximum(raw_windows.astype(int), 3)
    window_pixels += (window_pixels % 2 == 0).astype(int)  # force odd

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


def _assign_points_to_trees(
    x: np.ndarray,
    y: np.ndarray,
    tree_tops: list[dict],
    max_crown_radius: float,
) -> np.ndarray:
    """Assign each point to the nearest tree top within max_crown_radius.

    Returns array of treeID (int64), -1 when no tree is within radius.
    """
    n = len(x)
    tree_ids = np.full(n, -1, dtype=np.int64)
    if n == 0 or len(tree_tops) == 0:
        return tree_ids

    top_coords = np.array([[t["x"], t["y"]] for t in tree_tops])
    id_map = np.array([t["treeID"] for t in tree_tops], dtype=np.int64)

    kdtree = cKDTree(top_coords)
    points_xy = np.column_stack((x, y))
    distances, indices = kdtree.query(points_xy, workers=-1)

    within = distances <= max_crown_radius
    tree_ids[within] = id_map[indices[within]]
    return tree_ids


def segment_tile(
    input_path: Path,
    output_path: Path,
    params: dict,
    id_offset: int = 0,
) -> dict:
    """Segment a single normalized LAZ tile. Returns per-tile stats dict."""
    chm_resolution = params["chm_resolution"]
    hmin = params["hmin"]
    window_size_a = params["window_size_a"]
    window_size_b = params["window_size_b"]
    max_crown_radius = params["max_crown_radius"]
    min_veg_height = params["min_veg_height"]

    with laspy.open(input_path) as f:
        las = f.read()

    extra_dim_names = [d.name for d in las.point_format.extra_dimensions]
    if "HeightAboveGround" in extra_dim_names:
        hag = np.asarray(las["HeightAboveGround"], dtype=np.float64)
    else:
        # Tiles where Z is already height above ground (already_normalized_autodetected)
        hag = np.asarray(las.z, dtype=np.float64)

    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)

    def _write_output(tree_ids: np.ndarray) -> None:
        # Modify the loaded LAS in-place to avoid duplicating point arrays.
        # Always write HeightAboveGround as an explicit extra dim so downstream
        # steps never need to distinguish between PDAL-normalized tiles
        # (Z = absolute elevation, HAG in extra dim) and already-normalized tiles
        # (Z = HAG, no extra dim).  Both cases end up with the same output layout:
        # Z = original, HeightAboveGround = true height above ground, treeID = segment id.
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
        tree_ids[veg_mask] = _assign_points_to_trees(
            x[veg_mask], y[veg_mask], tree_tops, max_crown_radius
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
        "summary": {
            "total_trees": total_trees,
            "total_id_range": [1, total_trees] if total_trees > 0 else [0, 0],
            "total_veg_points": total_veg,
            "total_assigned_points": total_assigned,
            "pct_assigned": round(100 * total_assigned / total_veg, 2) if total_veg > 0 else 0.0,
            "params": params,
        },
        "per_tile": results,
    }

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Segmentation complete: %d trees across %d tiles", total_trees, ok)
    if errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
