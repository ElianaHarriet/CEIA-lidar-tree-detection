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
from scipy.ndimage import gaussian_filter, maximum_filter
from scipy.spatial import cKDTree
from skimage.segmentation import watershed

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_las_header

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
INPUT_DIR = Path("data/04_features/normalized_tiles")
OUTPUT_DIR = Path("data/04_features/segmented_tiles")
PARAMS_PATH = REPO_ROOT / "params.yaml"
OUTPUT_REPORT = Path("data/06_reporting/segmentation_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS: dict = {
    "chm_resolution": 0.5,
    "hmin": 3.0,
    "window_size_a": 2.0,
    "window_size_b": 0.35,
    "max_crown_radius": 5.0,       # unused by watershed; kept for params.yaml compat
    "min_veg_height": 2.0,
    "watershed_compactness": 0.0,  # 0.0 = topographic; >0 = more circular crowns
    "chm_smooth_sigma": 0.0,       # Gaussian sigma (pixels) applied to CHM before VWF; 0 = disabled
    "apex_nms_dist": 0.0,          # min distance (m) between apices; 0 = disabled
    "min_crown_area_m2": 0.0,      # discard crowns smaller than this area (m²); 0 = disabled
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
    # Quantize to multiples of 4 px to limit the number of maximum_filter calls
    # while keeping window-size error ≤ 3 px (1.5 m at 0.5 m resolution).
    raw_windows = (window_size_a + window_size_b * chm_filtered) / resolution
    window_pixels = np.maximum((raw_windows.astype(int) // 4) * 4 + 1, 3)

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


def _suppress_nearby_apices(
    tree_tops: list[dict],
    min_dist: float,
) -> list[dict]:
    """Greedy height-ranked NMS: keep the tallest apex; suppress any other
    apex within `min_dist` metres of a kept apex.

    Operates in 2-D (x, y). Returns a new list with treeIDs renumbered
    consecutively from the same id_offset as the input.
    """
    if min_dist <= 0 or len(tree_tops) <= 1:
        return tree_tops

    # Sort tallest first so dominance is height-based
    sorted_tops = sorted(tree_tops, key=lambda t: t["z"], reverse=True)
    coords = np.array([[t["x"], t["y"]] for t in sorted_tops])

    # Build a spatial index for O(n log n) radius queries instead of O(n²)
    spatial_idx = cKDTree(coords)
    kept_idx: list[int] = []
    suppressed = np.zeros(len(sorted_tops), dtype=bool)

    for i in range(len(sorted_tops)):
        if suppressed[i]:
            continue
        kept_idx.append(i)
        # Suppress all taller-indexed (i.e. shorter) apices within min_dist
        for j in spatial_idx.query_ball_point(coords[i], min_dist):
            if j > i:
                suppressed[j] = True

    kept = [sorted_tops[i] for i in kept_idx]

    # Anchor renumbering to the minimum treeID in the original input so the
    # kept IDs stay within [original_id_offset+1, original_id_offset+n_kept]
    # and never collide with the next tile's range.
    id_offset = min(t["treeID"] for t in tree_tops) - 1 if tree_tops else 0
    for new_id, t in enumerate(kept, start=id_offset + 1):
        t = dict(t)
        t["treeID"] = new_id
        kept[new_id - id_offset - 1] = t
    return kept


def _filter_small_crowns(labels: np.ndarray, min_area_pixels: int) -> np.ndarray:
    """Zero out watershed labels whose pixel count is below min_area_pixels.

    Removes fragment crowns caused by canopy surface noise that survive
    both Gaussian smoothing and NMS.  Returns the original array unchanged
    when min_area_pixels <= 0; otherwise returns a modified copy.
    """
    if min_area_pixels <= 0:
        return labels
    out = labels.copy()
    pos = out[out > 0]
    if pos.size == 0:
        return out
    unique, counts = np.unique(pos, return_counts=True)
    small_ids = unique[counts < min_area_pixels]
    if small_ids.size > 0:
        out[np.isin(out, small_ids)] = 0
    return out


def _watershed_crowns(
    chm: np.ndarray,
    x_min: float,
    y_min: float,
    resolution: float,
    tree_tops: list[dict],
    hmin: float,
    compactness: float = 0.0,
) -> np.ndarray:
    """Run marker-controlled watershed on the CHM (Meyer & Beucher 1990).

    VWF apices are used as markers. Boundaries follow CHM valleys instead of
    a fixed radius, producing crown shapes that match canopy topography.

    Returns a 2-D label array (same shape as chm):
        label > 0  → treeID owning this pixel
        label == 0 → unassigned (below hmin or unreachable)
    """
    chm_filled = np.where(~np.isnan(chm) & (chm >= hmin), chm, 0.0)

    markers = np.zeros(chm.shape, dtype=np.int64)
    for t in tree_tops:
        ix = int(np.clip(round((t["x"] - x_min) / resolution), 0, chm.shape[1] - 1))
        iy = int(np.clip(round((t["y"] - y_min) / resolution), 0, chm.shape[0] - 1))
        markers[iy, ix] = t["treeID"]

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
    """Map LiDAR (x, y) coordinates to watershed crown labels.

    Returns array of treeID (int64), -1 when the pixel is unassigned.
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
    min_veg_height = params["min_veg_height"]
    compactness = params.get("watershed_compactness", 0.0)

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
        pin_las_header(las.header)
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

    sigma = params.get("chm_smooth_sigma", 0.0)
    if sigma > 0:
        nan_mask = np.isnan(chm)
        chm_filled = np.where(nan_mask, 0.0, chm)
        chm_smoothed = gaussian_filter(chm_filled, sigma=float(sigma))
        chm_for_detection = np.where(nan_mask, np.nan, chm_smoothed)
    else:
        chm_for_detection = chm

    tree_tops = _detect_tree_tops(
        chm_for_detection, x_min, y_min, chm_resolution,
        hmin, window_size_a, window_size_b,
        id_offset=id_offset,
    )

    nms_dist = params.get("apex_nms_dist", 0.0)
    if nms_dist > 0:
        tree_tops = _suppress_nearby_apices(tree_tops, nms_dist)

    tree_ids = np.full(len(x), -1, dtype=np.int64)
    if veg_mask.any() and tree_tops:
        labels = _watershed_crowns(
            chm, x_min, y_min, chm_resolution, tree_tops, hmin, compactness
        )
        min_area_m2 = params.get("min_crown_area_m2", 0.0)
        if min_area_m2 > 0:
            min_pixels = int(np.ceil(min_area_m2 / chm_resolution ** 2))
            labels = _filter_small_crowns(labels, min_pixels)
            active_ids = sorted(int(v) for v in np.unique(labels) if v > 0)
            if active_ids:
                # Renumber to a contiguous range [id_offset+1, id_offset+n_kept] so
                # ID gaps from removed crowns don't break the cross-tile offset contract.
                remap = np.zeros(max(active_ids) + 1, dtype=np.int64)
                for new_i, old_id in enumerate(active_ids, start=id_offset + 1):
                    remap[old_id] = new_i
                labels = remap[labels]
                active_id_set = set(active_ids)
                tree_tops = [dict(t, treeID=int(remap[t["treeID"]]))
                             for t in tree_tops if t["treeID"] in active_id_set]
            else:
                tree_tops = []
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
