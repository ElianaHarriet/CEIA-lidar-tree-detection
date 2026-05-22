"""Border deduplication logic for tree outputs.

Detects trees that span tile boundaries (appearing in two adjacent tiles as
distinct treeIDs) and removes the lower-quality duplicate from each pair.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
from scipy.spatial import cKDTree

DEFAULT_APEX_DIST_THRESHOLD_M = 10.0


def _load_tile_bounds(tile_dir: Path) -> list[tuple[float, float, float, float]]:
    """Return [(minx, miny, maxx, maxy), ...] for every LAZ tile in tile_dir."""
    bounds = []
    for laz_file in sorted(tile_dir.glob("*.laz")):
        with laspy.open(laz_file) as reader:
            header = reader.header
            bounds.append(
                (float(header.mins[0]), float(header.mins[1]),
                 float(header.maxs[0]), float(header.maxs[1]))
            )
    return bounds


def _assign_apices_to_tiles(
    apex_xy: np.ndarray,
    tile_bounds: list[tuple[float, float, float, float]],
) -> np.ndarray:
    """Return an array of tile indices (-1 = unassigned) for each apex."""
    apex_tile = np.full(len(apex_xy), -1, dtype=np.int64)
    for tidx, (minx, miny, maxx, maxy) in enumerate(tile_bounds):
        in_tile = (
            (apex_xy[:, 0] >= minx) & (apex_xy[:, 0] <= maxx) &
            (apex_xy[:, 1] >= miny) & (apex_xy[:, 1] <= maxy)
        )
        unassigned = apex_tile == -1
        apex_tile[in_tile & unassigned] = tidx
    return apex_tile


def _find_ids_to_drop(
    apex_xy: np.ndarray,
    apex_tile: np.ndarray,
    tree_ids: np.ndarray,
    n_points_arr: np.ndarray,
    apex_dist_threshold_m: float,
) -> tuple[set[int], int]:
    """Return (ids_to_drop, pairs_found) from cross-tile close-apex analysis."""
    kd = cKDTree(apex_xy)
    pairs = kd.query_pairs(apex_dist_threshold_m)

    ids_to_drop: set[int] = set()
    pairs_found = 0

    for ia, ib in pairs:
        tile_a = int(apex_tile[ia])
        tile_b = int(apex_tile[ib])
        if tile_a == tile_b or tile_a == -1 or tile_b == -1:
            continue
        pairs_found += 1
        if n_points_arr[ia] >= n_points_arr[ib]:
            ids_to_drop.add(int(tree_ids[ib]))
        else:
            ids_to_drop.add(int(tree_ids[ia]))

    return ids_to_drop, pairs_found


def _deduplicate_border_crowns(
    crowns_gdf: gpd.GeoDataFrame,
    apices_gdf: gpd.GeoDataFrame,
    tile_dir: Path,
    apex_dist_threshold_m: float = DEFAULT_APEX_DIST_THRESHOLD_M,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, dict]:
    """Remove duplicate crowns caused by trees split across tile borders.

    Strategy:
      1. Assign each apex to the tile whose bbox contains it.
      2. Use a KD-tree to find all pairs of apices within `apex_dist_threshold_m`.
      3. For each close pair belonging to *different* tiles, keep the half with
         more points; drop the other.

    Works correctly even when LAZ headers report actual-point extents that leave
    small gaps between adjacent tiles.
    """
    tile_bounds = _load_tile_bounds(tile_dir)
    empty_info = {
        "removed": 0,
        "pairs_found": 0,
        "dropped_ids": [],
        "tiles_checked": len(tile_bounds),
        "apex_dist_threshold_m": apex_dist_threshold_m,
    }
    if len(tile_bounds) < 2:
        return crowns_gdf, apices_gdf, empty_info

    apex_xy = np.column_stack([
        apices_gdf.geometry.x.to_numpy(),
        apices_gdf.geometry.y.to_numpy(),
    ])
    tree_ids = apices_gdf["treeID"].to_numpy()
    n_points_arr = apices_gdf["n_points"].to_numpy()

    apex_tile = _assign_apices_to_tiles(apex_xy, tile_bounds)
    ids_to_drop, pairs_found = _find_ids_to_drop(
        apex_xy, apex_tile, tree_ids, n_points_arr, apex_dist_threshold_m
    )

    if ids_to_drop:
        crowns_gdf = crowns_gdf[~crowns_gdf["treeID"].isin(ids_to_drop)].reset_index(drop=True)
        apices_gdf = apices_gdf[~apices_gdf["treeID"].isin(ids_to_drop)].reset_index(drop=True)

    return crowns_gdf, apices_gdf, {
        "pairs_found": pairs_found,
        "removed": len(ids_to_drop),
        "dropped_ids": sorted(ids_to_drop),
        "tiles_checked": len(tile_bounds),
        "apex_dist_threshold_m": apex_dist_threshold_m,
    }
