"""Step 14 (HU3): Generate per-tree vector outputs from segmented LAZ tiles.

Reads segmented tiles from data/04_features/segmented_tiles (with treeID and
HeightAboveGround extra dims) and builds two layers:
  - apices: one highest point per treeID (Point)
  - crowns: convex hull of all XY points per treeID (Polygon/degenerate geom)

Outputs:
  - data/06_reporting/trees.gpkg
  - data/06_reporting/tree_outputs_report.json

Usage:
    uv run python steps/05_segmentation/generate_tree_outputs.py
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import yaml
from shapely import get_coordinates
from shapely.geometry import MultiPoint, Point

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEGMENTED_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
OUTPUT_GPKG = REPO_ROOT / "data" / "06_reporting" / "trees.gpkg"
OUTPUT_REPORT = REPO_ROOT / "data" / "06_reporting" / "tree_outputs_report.json"
PARAMS_FILE = REPO_ROOT / "params.yaml"
DEFAULT_CRS = "EPSG:5346"


def _load_crs(params_file: Path = PARAMS_FILE) -> str:
    """Read ingest.crs_target from params.yaml; fall back to project default."""
    if not params_file.exists():
        return DEFAULT_CRS

    with params_file.open("r", encoding="utf-8") as f:
        params = yaml.safe_load(f) or {}

    return params.get("ingest", {}).get("crs_target", DEFAULT_CRS)


def _collect_tree_data(tile_dir: Path) -> dict[int, dict]:
    """Aggregate per-tree apex and crown hull data from all LAZ files.

    Returns a dict keyed by treeID with:
      - apex_x, apex_y, height_m
      - n_points
      - hull (incrementally merged convex hull geometry)
    """

    def _hull_from_xy(x: np.ndarray, y: np.ndarray):
        coords = np.column_stack((x, y))
        if coords.shape[0] == 0:
            return None
        return MultiPoint(coords).convex_hull

    def _merge_hulls(existing_hull, new_hull):
        if existing_hull is None:
            return new_hull
        if new_hull is None:
            return existing_hull
        merged_pts = np.vstack((get_coordinates(existing_hull), get_coordinates(new_hull)))
        return MultiPoint(merged_pts).convex_hull

    trees: dict[int, dict] = {}

    for laz_file in sorted(tile_dir.glob("*.laz")):
        with laspy.open(laz_file) as reader:
            for chunk in reader.chunk_iterator(100_000):
                ids = np.asarray(chunk["treeID"], dtype=np.int64)
                if "HeightAboveGround" in chunk.point_format.dimension_names:
                    hag = np.asarray(chunk["HeightAboveGround"], dtype=np.float64)
                else:
                    hag = np.asarray(chunk.z, dtype=np.float64)
                xs = np.asarray(chunk.x, dtype=np.float64)
                ys = np.asarray(chunk.y, dtype=np.float64)

                valid = ids != -1
                valid_ids = ids[valid]
                valid_hag = hag[valid]
                valid_x = xs[valid]
                valid_y = ys[valid]

                for raw_tid in np.unique(valid_ids):
                    tree_id = int(raw_tid)
                    mask = valid_ids == raw_tid
                    tid_hag = valid_hag[mask]
                    tid_x = valid_x[mask]
                    tid_y = valid_y[mask]

                    local_apex_idx = int(np.argmax(tid_hag))
                    local_apex_h = float(tid_hag[local_apex_idx])
                    local_apex_x = float(tid_x[local_apex_idx])
                    local_apex_y = float(tid_y[local_apex_idx])
                    local_n_points = int(tid_hag.size)
                    local_hull = _hull_from_xy(tid_x, tid_y)

                    if tree_id not in trees:
                        trees[tree_id] = {
                            "apex_x": local_apex_x,
                            "apex_y": local_apex_y,
                            "height_m": local_apex_h,
                            "n_points": local_n_points,
                            "hull": local_hull,
                        }
                        continue

                    tree = trees[tree_id]
                    tree["n_points"] += local_n_points
                    tree["hull"] = _merge_hulls(tree["hull"], local_hull)
                    if local_apex_h > tree["height_m"]:
                        tree["height_m"] = local_apex_h
                        tree["apex_x"] = local_apex_x
                        tree["apex_y"] = local_apex_y

    return trees


def _build_apices_gdf(tree_data: dict[int, dict], crs: str) -> gpd.GeoDataFrame:
    """Build apex points layer from aggregated per-tree data."""
    if not tree_data:
        return gpd.GeoDataFrame(
            columns=["treeID", "height_m", "n_points", "geometry"],
            geometry="geometry",
            crs=crs,
        )

    rows = []
    for tree_id, data in sorted(tree_data.items()):
        rows.append(
            {
                "treeID": tree_id,
                "height_m": float(data["height_m"]),
                "n_points": int(data["n_points"]),
                "geometry": Point(float(data["apex_x"]), float(data["apex_y"])),
            }
        )

    return gpd.GeoDataFrame(rows, geometry="geometry", crs=crs)


def _build_crowns_gdf(tree_data: dict[int, dict], crs: str) -> gpd.GeoDataFrame:
    """Build crown convex-hull layer from aggregated per-tree points."""
    if not tree_data:
        return gpd.GeoDataFrame(
            columns=["treeID", "area_m2", "n_points", "height_m", "geometry"],
            geometry="geometry",
            crs=crs,
        )

    rows = []
    for tree_id, data in sorted(tree_data.items()):
        hull = data["hull"]
        if hull is None:
            hull = Point(float(data["apex_x"]), float(data["apex_y"]))
        rows.append(
            {
                "treeID": tree_id,
                "area_m2": float(hull.area),
                "n_points": int(data["n_points"]),
                "height_m": float(data["height_m"]),
                "geometry": hull,
            }
        )

    return gpd.GeoDataFrame(rows, geometry="geometry", crs=crs)


def _compute_stats(values: np.ndarray) -> dict[str, float]:
    """Return descriptive stats rounded to 3 decimals."""
    if values.size == 0:
        return {
            "count": 0,
            "min": 0.0,
            "max": 0.0,
            "mean": 0.0,
            "median": 0.0,
            "std": 0.0,
            "sum": 0.0,
            "p05": 0.0,
            "p25": 0.0,
            "p75": 0.0,
            "p95": 0.0,
        }

    return {
        "count": int(values.size),
        "min": round(float(np.min(values)), 3),
        "max": round(float(np.max(values)), 3),
        "mean": round(float(np.mean(values)), 3),
        "median": round(float(np.median(values)), 3),
        "std": round(float(np.std(values)), 3),
        "sum": round(float(np.sum(values)), 3),
        "p05": round(float(np.percentile(values, 5)), 3),
        "p25": round(float(np.percentile(values, 25)), 3),
        "p75": round(float(np.percentile(values, 75)), 3),
        "p95": round(float(np.percentile(values, 95)), 3),
    }


def _compute_height_classes(heights: np.ndarray) -> dict[str, int]:
    """Return tree counts by height classes in meters."""
    if heights.size == 0:
        return {
            "lt_5m": 0,
            "5_to_10m": 0,
            "10_to_15m": 0,
            "15_to_20m": 0,
            "gte_20m": 0,
        }

    return {
        "lt_5m": int(np.sum(heights < 5.0)),
        "5_to_10m": int(np.sum((heights >= 5.0) & (heights < 10.0))),
        "10_to_15m": int(np.sum((heights >= 10.0) & (heights < 15.0))),
        "15_to_20m": int(np.sum((heights >= 15.0) & (heights < 20.0))),
        "gte_20m": int(np.sum(heights >= 20.0)),
    }


def _compute_point_count_classes(point_counts: np.ndarray) -> dict[str, int]:
    """Return tree counts by point-density classes."""
    if point_counts.size == 0:
        return {
            "1_to_5": 0,
            "6_to_20": 0,
            "21_to_50": 0,
            "gt_50": 0,
        }

    return {
        "1_to_5": int(np.sum((point_counts >= 1) & (point_counts <= 5))),
        "6_to_20": int(np.sum((point_counts >= 6) & (point_counts <= 20))),
        "21_to_50": int(np.sum((point_counts >= 21) & (point_counts <= 50))),
        "gt_50": int(np.sum(point_counts > 50)),
    }


def _relative_or_str(path: Path, base: Path) -> str:
    """Return path relative to base if possible, otherwise absolute string."""
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def main(
    tile_dir: Path = SEGMENTED_DIR,
    output_gpkg: Path = OUTPUT_GPKG,
    output_report: Path = OUTPUT_REPORT,
    crs: str | None = None,
) -> None:
    """Generate per-tree outputs and write a compact report."""
    logging.basicConfig(level=logging.INFO)

    if not tile_dir.exists():
        raise FileNotFoundError(f"Segmented tiles directory not found: {tile_dir}")

    final_crs = crs or _load_crs()

    logger.info("Collecting tree-level data from %s", tile_dir)
    tree_data = _collect_tree_data(tile_dir)

    apices_gdf = _build_apices_gdf(tree_data, final_crs)
    crowns_gdf = _build_crowns_gdf(tree_data, final_crs)

    output_gpkg.parent.mkdir(parents=True, exist_ok=True)
    apices_gdf.to_file(output_gpkg, layer="apices", driver="GPKG", mode="w")
    crowns_gdf.to_file(output_gpkg, layer="crowns", driver="GPKG", mode="a")

    height_values = apices_gdf["height_m"].to_numpy(dtype=np.float64)
    area_values = crowns_gdf["area_m2"].to_numpy(dtype=np.float64)
    n_points_values = apices_gdf["n_points"].to_numpy(dtype=np.float64)
    n_trees = int(len(tree_data))

    report = {
        "status": "OK",
        "n_trees": n_trees,
        "crs": final_crs,
        "height_stats": _compute_stats(height_values),
        "area_stats": _compute_stats(area_values),
        "n_points_stats": _compute_stats(n_points_values),
        "distributions": {
            "height_classes": _compute_height_classes(height_values),
            "point_count_classes": _compute_point_count_classes(n_points_values),
        },
        "quality_checks": {
            "trees_with_zero_area": int(np.sum(area_values == 0.0)),
            "trees_with_single_point": int(np.sum(n_points_values <= 1)),
            "trees_below_5m": int(np.sum(height_values < 5.0)),
            "trees_at_or_above_20m": int(np.sum(height_values >= 20.0)),
        },
        "inputs": {
            "segmented_tiles_dir": _relative_or_str(tile_dir, REPO_ROOT),
            "tile_count": int(len(list(tile_dir.glob("*.laz")))),
            "total_tree_points": int(np.sum(n_points_values)),
        },
        "outputs": {
            "gpkg": _relative_or_str(output_gpkg, REPO_ROOT),
            "layers": {"apices": n_trees, "crowns": n_trees},
            "report_json": _relative_or_str(output_report, REPO_ROOT),
        },
    }

    output_report.parent.mkdir(parents=True, exist_ok=True)
    with output_report.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Wrote %s (layers: apices, crowns)", output_gpkg)
    logger.info("Wrote %s", output_report)


if __name__ == "__main__":
    main()
