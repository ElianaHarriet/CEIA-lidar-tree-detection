"""
Param sweep for tree segmentation (ticket 86adb570m).

For each parameter combination, segments all normalized tiles, extracts the
apex (highest HAG point) per treeID, and computes precision/recall/F1 @5m
against GPS reference trees in data/02_external/Arboles/Arboles.shp.

- recall@5m   : fraction of GPS trees with ≥1 detected apex within 5m
- precision@5m: fraction of detected apices with ≥1 GPS tree within 5m
- F1@5m       : harmonic mean of the two — penalises over-segmentation

Usage:
    uv run python scripts/python/param_sweep_segmentation.py
"""

from __future__ import annotations

import itertools
import json
import logging
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import importlib
import laspy
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

# ── paths ────────────────────────────────────────────────────────────────────
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

segment_trees = importlib.import_module("steps.05_segmentation.segment_trees")

INPUT_DIR = REPO_ROOT / "data" / "04_features" / "normalized_tiles"
REFERENCE_SHP = REPO_ROOT / "data" / "02_external" / "Arboles" / "Arboles.shp"
OUTPUT_REPORT = REPO_ROOT / "outputs" / "figures" / "param_sweep_results.json"

MATCH_RADIUS_M = 5.0  # metres for precision/recall/F1 @5m

logging.basicConfig(level=logging.WARNING)

# ── parameter grid ───────────────────────────────────────────────────────────
GRID = {
    "hmin": [2.0, 3.0, 4.0],
    "window_size_a": [1.5, 2.0, 2.5],
    "window_size_b": [0.25, 0.35, 0.45],
    "max_crown_radius": [4.0, 5.0, 6.0],
}

# Fixed params (not swept)
FIXED = {
    "chm_resolution": 0.5,
    "min_veg_height": 2.0,
}


def _build_params(**overrides) -> dict:
    p = dict(FIXED)
    p.update(overrides)
    return p


def _extract_apices(output_dir: Path) -> np.ndarray:
    """Return (N, 2) array of (x, y) apex coordinates — highest HAG per treeID."""
    apex_map: dict[int, tuple[float, float, float]] = {}  # treeID → (x, y, hag)
    for f in sorted(output_dir.glob("*.laz")):
        las = laspy.read(f)
        try:
            hag = np.array(las["HeightAboveGround"], dtype=np.float64)
        except Exception:
            continue
        tree_ids = np.array(las["treeID"], dtype=np.int32)
        xs = np.array(las.x, dtype=np.float64)
        ys = np.array(las.y, dtype=np.float64)

        mask = tree_ids > 0
        if not np.any(mask):
            continue

        for tid in np.unique(tree_ids[mask]):
            pts_mask = mask & (tree_ids == tid)
            idx = np.argmax(hag[pts_mask])
            xs_t = xs[pts_mask]
            ys_t = ys[pts_mask]
            hag_t = hag[pts_mask]
            h = hag_t[idx]
            if tid not in apex_map or h > apex_map[tid][2]:
                apex_map[tid] = (xs_t[idx], ys_t[idx], h)

    if not apex_map:
        return np.empty((0, 2))
    coords = np.array([(v[0], v[1]) for v in apex_map.values()])
    return coords


def _precision_recall_f1(
    apices: np.ndarray,
    ref_xy: np.ndarray,
    radius: float,
) -> tuple[float, float, float]:
    """Return (precision, recall, F1) at `radius` metres.

    recall    = fraction of GPS trees with ≥1 detected apex within radius
    precision = fraction of detected apices with ≥1 GPS tree within radius
    F1        = harmonic mean — penalises both missed GPS trees and spurious detections
    """
    if len(ref_xy) == 0 or len(apices) == 0:
        return 0.0, 0.0, 0.0
    apices = apices[np.isfinite(apices).all(axis=1)]
    ref_finite = ref_xy[np.isfinite(ref_xy).all(axis=1)]
    if len(apices) == 0 or len(ref_finite) == 0:
        return 0.0, 0.0, 0.0

    # recall: for each GPS tree, nearest detected apex
    kd_apices = cKDTree(apices)
    dists_ref, _ = kd_apices.query(ref_finite, k=1)
    recall = float(np.sum(dists_ref <= radius)) / len(ref_finite)

    # precision: for each detected apex, nearest GPS tree
    kd_ref = cKDTree(ref_finite)
    dists_det, _ = kd_ref.query(apices, k=1)
    precision = float(np.sum(dists_det <= radius)) / len(apices)

    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return round(precision, 4), round(recall, 4), round(f1, 4)


def _load_reference_xy(shp_path: Path) -> np.ndarray:
    gdf = gpd.read_file(shp_path)
    gdf = gdf[gdf.geometry.notna()]
    coords = np.array([(geom.x, geom.y) for geom in gdf.geometry], dtype=np.float64)
    return coords[np.isfinite(coords).all(axis=1)]


def _filter_tiles_by_bbox(
    tiles: list[Path],
    ref_xy: np.ndarray,
    sample_fraction: float = 0.25,
) -> list[Path]:
    """Return a representative ~25% sample of tiles that overlap the GPS reference area.

    Selection strategy: rank overlapping tiles by number of GPS reference trees
    whose coordinates fall inside the tile bbox, then take the top-N by density.
    This ensures the sample covers the most GPS-rich tiles rather than being random.
    """
    x_min_g, y_min_g = ref_xy.min(axis=0)
    x_max_g, y_max_g = ref_xy.max(axis=0)

    scored: list[tuple[int, Path]] = []
    for tile_path in tiles:
        las = laspy.read(tile_path)
        tx_min = float(las.x.min())
        tx_max = float(las.x.max())
        ty_min = float(las.y.min())
        ty_max = float(las.y.max())
        # Must overlap GPS bbox
        if not (tx_max >= x_min_g and tx_min <= x_max_g and ty_max >= y_min_g and ty_min <= y_max_g):
            continue
        # Count GPS trees inside this tile's bbox
        inside = np.sum(
            (ref_xy[:, 0] >= tx_min) & (ref_xy[:, 0] <= tx_max)
            & (ref_xy[:, 1] >= ty_min) & (ref_xy[:, 1] <= ty_max)
        )
        scored.append((int(inside), tile_path))

    # Sort by GPS count descending; take top 25% (minimum 1)
    scored.sort(key=lambda x: x[0], reverse=True)
    n_select = max(1, round(len(scored) * sample_fraction))
    selected = [p for _, p in scored[:n_select]]
    return selected


def run_combination(
    tiles: list[Path],
    params: dict,
    ref_xy: np.ndarray,
) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir) / "seg"
        out_dir.mkdir()

        id_offset = 0
        n_trees_total = 0
        for tile_path in tiles:
            out_path = out_dir / tile_path.name
            try:
                result = segment_trees.segment_tile(
                    tile_path, out_path, params, id_offset=id_offset
                )
                id_offset += result["n_trees"]
                n_trees_total += result["n_trees"]
            except Exception:
                continue

        apices = _extract_apices(out_dir)
        precision, recall, f1 = _precision_recall_f1(apices, ref_xy, MATCH_RADIUS_M)

    return {
        **params,
        "n_trees": n_trees_total,
        "precision_at_5m": precision,
        "recall_at_5m": recall,
        "f1_at_5m": f1,
    }


def main() -> None:
    print(f"Loading reference trees from {REFERENCE_SHP}")
    ref_xy = _load_reference_xy(REFERENCE_SHP)
    print(f"Reference trees: {len(ref_xy)}")

    tiles = sorted(INPUT_DIR.glob("*.laz"))
    if not tiles:
        print(f"ERROR: No LAZ tiles found in {INPUT_DIR}", file=sys.stderr)
        sys.exit(1)
    print(f"Total tiles: {len(tiles)}")

    tiles = _filter_tiles_by_bbox(tiles, ref_xy)
    if not tiles:
        print("ERROR: No tiles overlap the GPS reference bbox", file=sys.stderr)
        sys.exit(1)
    print(f"Selected tiles (top 25% by GPS density): {len(tiles)}")

    keys = list(GRID.keys())
    combos = list(itertools.product(*[GRID[k] for k in keys]))
    print(f"Parameter combinations: {len(combos)}\n")

    rows: list[dict] = []
    for i, values in enumerate(combos, 1):
        combo = dict(zip(keys, values))
        params = _build_params(**combo)
        row = run_combination(tiles, params, ref_xy)
        rows.append(row)
        print(
            f"[{i:3d}/{len(combos)}] "
            f"hmin={combo['hmin']:.1f} "
            f"win_a={combo['window_size_a']:.2f} "
            f"win_b={combo['window_size_b']:.2f} "
            f"crown_r={combo['max_crown_radius']:.1f} "
            f"→ trees={row['n_trees']:5d}  "
            f"p={row['precision_at_5m']:.4f}  "
            f"r={row['recall_at_5m']:.4f}  "
            f"F1={row['f1_at_5m']:.4f}"
        )

    df = pd.DataFrame(rows)
    df = df.sort_values(["f1_at_5m", "recall_at_5m"], ascending=[False, False])

    print("\n" + "=" * 80)
    print("TOP 10 parameter combinations by F1@5m:")
    print("=" * 80)
    cols = ["chm_resolution", "min_veg_height", "hmin", "window_size_a",
            "window_size_b", "max_crown_radius", "n_trees",
            "precision_at_5m", "recall_at_5m", "f1_at_5m"]
    print(df[cols].head(10).to_string(index=False))

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    df_dict = df.to_dict(orient="records")
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "reference_trees": int(len(ref_xy)),
                "match_radius_m": MATCH_RADIUS_M,
                "n_tiles": len(tiles),
                "fixed_params": FIXED,
                "results": df_dict,
            },
            f,
            indent=2,
        )
    print(f"\nFull results written to {OUTPUT_REPORT}")

    # Highlight current defaults
    current = _build_params(
        hmin=3.0, window_size_a=2.0, window_size_b=0.35, max_crown_radius=5.0
    )
    current_rows = df[
        (df["hmin"] == current["hmin"])
        & (df["window_size_a"] == current["window_size_a"])
        & (df["window_size_b"] == current["window_size_b"])
        & (df["max_crown_radius"] == current["max_crown_radius"])
    ]
    if not current_rows.empty:
        cur = current_rows.iloc[0]
        print(
            f"\nCurrent defaults → trees={int(cur['n_trees'])}  "
            f"p={cur['precision_at_5m']:.4f}  "
            f"r={cur['recall_at_5m']:.4f}  "
            f"F1={cur['f1_at_5m']:.4f}"
        )
        best = df.iloc[0]
        delta_f1 = best["f1_at_5m"] - cur["f1_at_5m"]
        print(
            f"Best combo     → trees={int(best['n_trees'])}  "
            f"p={best['precision_at_5m']:.4f}  "
            f"r={best['recall_at_5m']:.4f}  "
            f"F1={best['f1_at_5m']:.4f}  "
            f"(ΔF1={delta_f1:+.4f})"
        )
        if delta_f1 >= 0.02:
            print("\n→ Improvement ≥2pp F1: consider updating params.yaml")
        else:
            print("\n→ Improvement <2pp F1: current defaults appear optimal")


if __name__ == "__main__":
    main()
