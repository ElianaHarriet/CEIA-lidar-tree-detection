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

import importlib
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

# When run as a script via DVC (e.g. `python steps/05_segmentation/generate_tree_outputs.py`),
# Python inserts the script's directory into sys.path[0], not the project root.
# The importlib calls below need `steps.*` to be resolvable, so we add the project root
# (forest_lidar_pipeline/) explicitly before any steps.* imports.
_project_root = Path(__file__).resolve().parents[2]
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import geopandas as gpd
import numpy as np
import yaml
from shapely.geometry import Point

from steps.timestamps import pin_gpkg_last_change

_border_dedup_mod = importlib.import_module("steps.05_segmentation.border_dedup")
_report_utils_mod = importlib.import_module("steps.05_segmentation.report_utils")
_tree_collector_mod = importlib.import_module("steps.05_segmentation.tree_data_collector")

_deduplicate_border_crowns = _border_dedup_mod._deduplicate_border_crowns
_compute_height_classes = _report_utils_mod._compute_height_classes
_compute_point_count_classes = _report_utils_mod._compute_point_count_classes
_compute_stats = _report_utils_mod._compute_stats
_relative_or_str = _report_utils_mod._relative_or_str
_collect_tree_data = _tree_collector_mod._collect_tree_data

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEGMENTED_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
OUTPUT_GPKG = REPO_ROOT / "data" / "06_reporting" / "trees.gpkg"
OUTPUT_REPORT = REPO_ROOT / "data" / "06_reporting" / "tree_outputs_report.json"
PARAMS_FILE = REPO_ROOT / "params.yaml"
DEFAULT_CRS = "EPSG:5346"
DEFAULT_DEDUP_APEX_DIST_M = 10.0


@dataclass(frozen=True)
class TreeOutputParams:
    crs: str
    dedup_apex_dist_m: float


def _load_params(params_file: Path = PARAMS_FILE) -> TreeOutputParams:
    """Read CRS and dedup distance from params.yaml in a single pass."""
    if not params_file.exists():
        return TreeOutputParams(crs=DEFAULT_CRS, dedup_apex_dist_m=DEFAULT_DEDUP_APEX_DIST_M)

    with params_file.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    return TreeOutputParams(
        crs=data.get("ingest", {}).get("crs_target", DEFAULT_CRS),
        dedup_apex_dist_m=float(
            data.get("segmentation", {}).get("dedup_apex_dist_m", DEFAULT_DEDUP_APEX_DIST_M)
        ),
    )


def _build_apices_gdf(tree_data: dict[int, dict], crs: str) -> gpd.GeoDataFrame:
    """Build apex points layer from aggregated per-tree data."""
    if not tree_data:
        return gpd.GeoDataFrame(
            columns=["treeID", "height_m", "n_points", "geometry"],
            geometry="geometry",
            crs=crs,
        )

    rows = [
        {
            "treeID": tree_id,
            "height_m": float(data["height_m"]),
            "n_points": int(data["n_points"]),
            "geometry": Point(float(data["apex_x"]), float(data["apex_y"])),
        }
        for tree_id, data in sorted(tree_data.items())
    ]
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
        hull = data["hull"] or Point(float(data["apex_x"]), float(data["apex_y"]))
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


def _build_report(
    tree_data: dict,
    apices_gdf: gpd.GeoDataFrame,
    crowns_gdf: gpd.GeoDataFrame,
    dedup_info: dict,
    tile_dir: Path,
    output_gpkg: Path,
    output_report: Path,
    final_crs: str,
) -> dict:
    """Assemble the JSON report dict."""
    height_values = apices_gdf["height_m"].to_numpy(dtype=np.float64)
    area_values = crowns_gdf["area_m2"].to_numpy(dtype=np.float64)
    n_points_values = apices_gdf["n_points"].to_numpy(dtype=np.float64)
    n_trees = int(len(apices_gdf))

    return {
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
        "border_dedup": {
            "n_trees_before": int(len(tree_data)),
            "n_trees_after": n_trees,
            **dedup_info,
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

    params = _load_params()
    final_crs = crs or params.crs
    apex_dist_m = params.dedup_apex_dist_m

    logger.info("Collecting tree-level data from %s", tile_dir)
    tree_data = _collect_tree_data(tile_dir)

    apices_gdf = _build_apices_gdf(tree_data, final_crs)
    crowns_gdf = _build_crowns_gdf(tree_data, final_crs)

    logger.info("Deduplicating border-split crowns (apex_dist_threshold=%.1fm)…", apex_dist_m)
    crowns_gdf, apices_gdf, dedup_info = _deduplicate_border_crowns(
        crowns_gdf, apices_gdf, tile_dir, apex_dist_threshold_m=apex_dist_m
    )
    if dedup_info["removed"] > 0:
        logger.info(
            "Removed %d duplicate border crowns (%d pairs found across %d tiles)",
            dedup_info["removed"],
            dedup_info["pairs_found"],
            dedup_info["tiles_checked"],
        )
    else:
        logger.info("No border duplicates found.")

    output_gpkg.parent.mkdir(parents=True, exist_ok=True)
    apices_gdf.to_file(output_gpkg, layer="apices", driver="GPKG", mode="w")
    crowns_gdf.to_file(output_gpkg, layer="crowns", driver="GPKG", mode="a")
    # Fijar last_change DESPUÉS de escribir todas las capas (cada to_file lo reescribe)
    pin_gpkg_last_change(output_gpkg)

    report = _build_report(
        tree_data, apices_gdf, crowns_gdf, dedup_info,
        tile_dir, output_gpkg, output_report, final_crs,
    )

    output_report.parent.mkdir(parents=True, exist_ok=True)
    with output_report.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Wrote %s (layers: apices, crowns)", output_gpkg)
    logger.info("Wrote %s", output_report)


if __name__ == "__main__":
    main()
