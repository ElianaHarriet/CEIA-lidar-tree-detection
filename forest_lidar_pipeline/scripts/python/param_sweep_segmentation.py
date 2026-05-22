"""
Param sweep for tree segmentation against Copa.shp crown polygons (ticket 86adb570m).

For each parameter combination:
  1. Segments the tiles that overlap Copa.shp's bounding box (into a temp dir).
  2. Extracts one apex per treeID, filters to the labeled zone, deduplicates
     cross-tile duplicates.
  3. Spatial-joins apices with Copa.shp polygons (same logic as
     validate_segmentation.py) to compute polygon-based metrics:
       recall    = crowns with ≥1 apex inside / total crowns
       precision = crowns with ≥1 apex inside / apices inside any crown
       F1        = harmonic mean — penalises both missed crowns and over-segmentation

At the end, the best combo by F-beta(0.5) is written to a dedicated
segmentation params file.
Run 'dvc repro' afterwards to apply the new params through the full pipeline.

Usage:
    uv run python scripts/python/param_sweep_segmentation.py
"""

from __future__ import annotations

import importlib
import itertools
import json
import logging
import sys
import tempfile
from pathlib import Path

import argparse
import random

import laspy  # noqa: E402
import yaml

# ── paths ────────────────────────────────────────────────────────────────────
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

segment_trees = importlib.import_module("steps.05_segmentation.segment_trees")
validate_seg = importlib.import_module("steps.05_segmentation.validate_segmentation")

INPUT_DIR = REPO_ROOT / "data" / "04_features" / "normalized_tiles"
COPA_SHP = REPO_ROOT / "data" / "02_external" / "Copa" / "Copa.shp"
SEGMENTATION_PARAMS_YAML = REPO_ROOT / "data" / "06_reporting" / "segmentation_params.yaml"
OUTPUT_REPORT = REPO_ROOT / "outputs" / "figures" / "param_sweep_results.json"

logging.basicConfig(level=logging.WARNING)

# ── parameter grid ───────────────────────────────────────────────────────────
GRID = {
    "hmin": [2.0, 3.0],
    "window_size_a": [2.0, 2.5, 3.0],
    "window_size_b": [0.45, 0.55, 0.65, 0.75],
    "chm_smooth_sigma": [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0],
    "apex_nms_dist": [0.0, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0],  # metres between apices; finer near 0
    "min_crown_area_m2": [0.0, 5.0, 10.0, 15.0, 20.0],  # m²; removes fragment crowns
    "watershed_compactness": [0.0, 0.1, 0.2],  # 0=topographic; >0=more circular crowns
}

# Fixed params (not swept)
FIXED = {
    "chm_resolution": 0.5,
    "min_veg_height": 2.0,
}

# Random sweep: sample this many combos from the full grid.
# Set to None to run all combos exhaustively.
N_RANDOM = 50

# Seed for reproducible random sampling. The same seed guarantees the same
# parameter subset is evaluated on every run, making results comparable.
RANDOM_SEED = 42

# Previous best — always included so we have a known baseline for comparison.
PREV_BEST = {
    "hmin": 3.0,
    "window_size_a": 3.0,
    "window_size_b": 0.75,
    "chm_smooth_sigma": 3.0,
    "apex_nms_dist": 0.8,
    "min_crown_area_m2": 10.0,
    "watershed_compactness": 0.1,
}


def _f_beta(precision: float, recall: float, beta: float = 0.5) -> float:
    """F-beta score. beta=0.5 weights precision 2x over recall."""
    denom = beta**2 * precision + recall
    return (1 + beta**2) * precision * recall / denom if denom > 0 else 0.0


def _build_focused_grid(best: dict, grid: dict) -> list[dict]:
    """Return one-hot neighbors of *best* within *grid*.

    For each parameter, generates one combo per alternative value in that
    parameter's grid list while keeping all other parameters fixed at *best*.
    The best combo itself is not included (it will be evaluated in the random
    phase as PREV_BEST).
    """
    neighbors: list[dict] = []
    for key, values in grid.items():
        for v in values:
            if v == best[key]:
                continue
            neighbor = dict(best)
            neighbor[key] = v
            neighbors.append(neighbor)
    return neighbors


def _build_params(**overrides) -> dict:
    p = dict(FIXED)
    p.update(overrides)
    return p


def _filter_tiles_by_copa_bbox(tiles: list[Path], crowns_bbox: tuple) -> list[Path]:
    """Return tiles whose bounding box overlaps Copa.shp's total_bounds.

    Reads only the LAZ header (no full point read) for efficiency.
    crowns_bbox = (minx, miny, maxx, maxy)
    """
    cx_min, cy_min, cx_max, cy_max = crowns_bbox
    selected = []
    for tile_path in tiles:
        with laspy.open(tile_path) as f:
            mins = f.header.mins  # [x_min, y_min, z_min]
            maxs = f.header.maxs  # [x_max, y_max, z_max]
        tx_min, ty_min = float(mins[0]), float(mins[1])
        tx_max, ty_max = float(maxs[0]), float(maxs[1])
        if tx_max >= cx_min and tx_min <= cx_max and ty_max >= cy_min and ty_min <= cy_max:
            selected.append(tile_path)
    return selected


def run_combination(
    tiles: list[Path],
    params: dict,
    crowns_gdf,
) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir) / "seg"
        out_dir.mkdir()

        id_offset = 0
        n_trees_total = 0
        n_failed = 0
        for tile_path in tiles:
            out_path = out_dir / tile_path.name
            try:
                result = segment_trees.segment_tile(
                    tile_path, out_path, params, id_offset=id_offset
                )
                id_offset += result["n_trees"]
                n_trees_total += result["n_trees"]
            except Exception as exc:
                logger.warning("Tile %s failed during segmentation: %s", tile_path.name, exc)
                n_failed += 1
                continue
        if n_failed > len(tiles) // 2:
            logger.error(
                "Too many tiles failed (%d/%d) — combo results may be unreliable.",
                n_failed, len(tiles),
            )

        # Polygon-based validation (same pipeline as validate_segmentation.py)
        apices_gdf = validate_seg._extract_apices(out_dir)
        apices_filtered = validate_seg._filter_apices_to_labeled_zone(apices_gdf, crowns_gdf)
        apices_deduped = validate_seg._deduplicate_apices(apices_filtered)
        per_crown = validate_seg._compute_per_crown_metrics(apices_deduped, crowns_gdf)
        summary = validate_seg._compute_summary(per_crown, len(apices_deduped))

    return {
        **params,
        "n_trees": n_trees_total,
        "n_apices_in_labeled_zone": summary["n_apices_in_labeled_zone"],
        "tp": summary["tp"],
        "fn": summary["fn"],
        "fp_overseg": summary["fp_overseg"],
        "fp_spurious": summary["fp_spurious"],
        "recall": summary["recall"],
        "precision": summary["precision"],
        "f1": summary["f1"],
        "f_beta": _f_beta(summary["precision"], summary["recall"]),
    }


def _write_segmentation_params(source_params_path: Path, output_params_path: Path, best: dict) -> None:
    """Write the segmentation block to a dedicated generated params file."""
    with source_params_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    data["segmentation"]["hmin"] = best["hmin"]
    data["segmentation"]["window_size_a"] = best["window_size_a"]
    data["segmentation"]["window_size_b"] = best["window_size_b"]
    data["segmentation"]["chm_smooth_sigma"] = best["chm_smooth_sigma"]
    data["segmentation"]["apex_nms_dist"] = best["apex_nms_dist"]
    data["segmentation"]["min_crown_area_m2"] = best["min_crown_area_m2"]
    data["segmentation"]["watershed_compactness"] = best["watershed_compactness"]

    output_params_path.parent.mkdir(parents=True, exist_ok=True)
    with output_params_path.open("w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    print(f"Segmentation params written to {output_params_path}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Parameter sweep for tree segmentation.")
    parser.add_argument(
        "--n-random",
        type=int,
        default=None,
        help=(
            "Number of random combos to evaluate (default: N_RANDOM module constant). "
            "Pass 0 or a negative value to run all combos exhaustively."
        ),
    )
    args = parser.parse_args()

    n_random = N_RANDOM
    if args.n_random is not None:
        n_random = args.n_random if args.n_random > 0 else None

    print(f"Loading crown polygons from {COPA_SHP}")
    crowns_gdf = validate_seg._load_crown_polygons(COPA_SHP)
    print(f"Crown polygons: {len(crowns_gdf)}")

    crowns_bbox = tuple(crowns_gdf.total_bounds)  # (minx, miny, maxx, maxy)

    tiles = sorted(INPUT_DIR.glob("*.laz"))
    if not tiles:
        print(f"ERROR: No LAZ tiles found in {INPUT_DIR}", file=sys.stderr)
        sys.exit(1)
    print(f"Total tiles: {len(tiles)}")

    tiles = _filter_tiles_by_copa_bbox(tiles, crowns_bbox)
    if not tiles:
        print("ERROR: No tiles overlap Copa.shp bbox", file=sys.stderr)
        sys.exit(1)
    print(f"Tiles overlapping Copa.shp bbox: {len(tiles)}")

    keys = list(GRID.keys())
    all_combos = list(itertools.product(*[GRID[k] for k in keys]))

    if n_random is not None and n_random < len(all_combos):
        prev_best_values = tuple(PREV_BEST[k] for k in keys)
        pool = [c for c in all_combos if c != prev_best_values]
        random.seed(RANDOM_SEED)
        sample = random.sample(pool, min(n_random - 1, len(pool)))
        combos = [prev_best_values] + sample
        print(f"Random sweep: {len(combos)} combos (1 baseline + {len(combos)-1} random from {len(all_combos)} total, seed={RANDOM_SEED})\n")
    else:
        combos = all_combos
        print(f"Parameter combinations: {len(combos)}\n")

    rows: list[dict] = []

    # ── Phase 1: random sweep ─────────────────────────────────────────────────
    for i, values in enumerate(combos, 1):
        combo = dict(zip(keys, values))
        params = _build_params(**combo)
        row = run_combination(tiles, params, crowns_gdf)
        rows.append(row)
        print(
            f"[{i:3d}/{len(combos)}]{'*' if dict(zip(keys, values)) == PREV_BEST else ' '} "
            f"hmin={combo['hmin']:.1f} "
            f"win_a={combo['window_size_a']:.2f} "
            f"win_b={combo['window_size_b']:.2f} "
            f"→ trees={row['n_trees']:5d}  "
            f"recall={row['recall']:.4f}  "
            f"prec={row['precision']:.4f}  "
            f"F\u03b2={row['f_beta']:.4f}"
        )

    # ── Phase 2: focused local search around best found so far ───────────────
    best_so_far = max(rows, key=lambda r: (r["f_beta"], r["precision"], r["recall"]))
    best_params = {k: best_so_far[k] for k in keys}
    focused_combos = _build_focused_grid(best_params, GRID)
    # De-duplicate: skip combos already evaluated in phase 1
    evaluated_tuples = {tuple(r[k] for k in keys) for r in rows}
    focused_combos = [c for c in focused_combos if tuple(c[k] for k in keys) not in evaluated_tuples]

    if focused_combos:
        print(f"\nFocused search: {len(focused_combos)} one-hot neighbors of best combo")
        for j, combo in enumerate(focused_combos, 1):
            params = _build_params(**combo)
            row = run_combination(tiles, params, crowns_gdf)
            rows.append(row)
            print(
                f"[F{j:2d}/{len(focused_combos)}] "
                f"hmin={combo['hmin']:.1f} "
                f"win_a={combo['window_size_a']:.2f} "
                f"win_b={combo['window_size_b']:.2f} "
                f"→ trees={row['n_trees']:5d}  "
                f"recall={row['recall']:.4f}  "
                f"prec={row['precision']:.4f}  "
                f"Fβ={row['f_beta']:.4f}"
            )

    rows_sorted = sorted(rows, key=lambda r: (r["f_beta"], r["precision"], r["recall"]), reverse=True)

    print("\n" + "=" * 80)
    print("TOP 10 parameter combinations by F-beta(0.5) — precision-weighted (polygon-based):")
    print("=" * 80)
    hdr = f"{'hmin':>5} {'win_a':>6} {'win_b':>6} {'trees':>7} {'recall':>7} {'prec':>7} {'F1':>7} {'Fb0.5':>7}"
    print(hdr)
    print("-" * len(hdr))
    for r in rows_sorted[:10]:
        print(
            f"{r['hmin']:>5.1f} {r['window_size_a']:>6.2f} {r['window_size_b']:>6.2f} "
            f"{r['n_trees']:>7d} "
            f"{r['recall']:>7.4f} {r['precision']:>7.4f} {r['f1']:>7.4f} {r['f_beta']:>7.4f}"
        )

    # Baseline for comparison
    baseline = next(
        (r for r in rows
         if r["hmin"] == 3.0 and r["window_size_a"] == 2.0
         and r["window_size_b"] == 0.35),
        None,
    )
    if baseline:
        print(
            f"\nBaseline (hmin=3.0, win_a=2.0, win_b=0.35): "
            f"recall={baseline['recall']:.4f}  prec={baseline['precision']:.4f}  "
            f"F1={baseline['f1']:.4f}"
        )

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "n_crowns": len(crowns_gdf),
                "n_tiles": len(tiles),
                "fixed_params": FIXED,
                "random_seed": RANDOM_SEED,
                "results": rows_sorted,
            },
            f,
            indent=2,
        )
    print(f"\nFull results written to {OUTPUT_REPORT}")

    best = rows_sorted[0]
    print(
        f"\nBest combo: hmin={best['hmin']}  win_a={best['window_size_a']}  "
        f"win_b={best['window_size_b']}"
    )
    print(f"  recall={best['recall']:.4f}  precision={best['precision']:.4f}  F1={best['f1']:.4f}  F-beta(0.5)={best['f_beta']:.4f}")

    print(f"\nUpdating {SEGMENTATION_PARAMS_YAML}...")
    _write_segmentation_params(REPO_ROOT / "params.yaml", SEGMENTATION_PARAMS_YAML, best)

    print("\nDone. Run 'dvc repro' to execute the full pipeline with the new params.")


if __name__ == "__main__":
    main()
