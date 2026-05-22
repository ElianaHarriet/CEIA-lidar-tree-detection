"""Aggregates per-tree apex and crown hull data from segmented LAZ tiles."""

from __future__ import annotations

from pathlib import Path

import laspy
import numpy as np
from shapely import get_coordinates
from shapely.geometry import MultiPoint

LAZ_CHUNK_SIZE = 100_000


def _hull_from_xy(x: np.ndarray, y: np.ndarray):
    """Compute convex hull from XY coordinate arrays."""
    coords = np.column_stack((x, y))
    if coords.shape[0] == 0:
        return None
    return MultiPoint(coords).convex_hull


def _merge_hulls(existing_hull, new_hull):
    """Merge two convex hull geometries into their combined convex hull."""
    if existing_hull is None:
        return new_hull
    if new_hull is None:
        return existing_hull
    merged_pts = np.vstack((get_coordinates(existing_hull), get_coordinates(new_hull)))
    return MultiPoint(merged_pts).convex_hull


def _update_tree_record(tree: dict, local_apex_h: float, local_apex_x: float,
                        local_apex_y: float, local_n_points: int, local_hull) -> None:
    """Update an existing tree record with data from a new chunk in-place.

    Mutation is intentional: this is a hot-path called millions of times during
    LAZ chunk iteration. Copying 2000+ tree dicts per chunk would degrade
    performance to an unacceptable degree with no correctness benefit.
    """
    tree["n_points"] += local_n_points
    tree["hull"] = _merge_hulls(tree["hull"], local_hull)
    if local_apex_h > tree["height_m"]:
        tree["height_m"] = local_apex_h
        tree["apex_x"] = local_apex_x
        tree["apex_y"] = local_apex_y


def _process_chunk(chunk, trees: dict[int, dict]) -> None:
    """Extract per-tree data from a single LAZ chunk and merge into trees dict."""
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
        else:
            _update_tree_record(trees[tree_id], local_apex_h, local_apex_x,
                                local_apex_y, local_n_points, local_hull)


def _collect_tree_data(tile_dir: Path) -> dict[int, dict]:
    """Aggregate per-tree apex and crown hull data from all LAZ files in tile_dir.

    Returns a dict keyed by treeID with:
      - apex_x, apex_y, height_m
      - n_points
      - hull (incrementally merged convex hull geometry)
    """
    trees: dict[int, dict] = {}
    for laz_file in sorted(tile_dir.glob("*.laz")):
        with laspy.open(laz_file) as reader:
            for chunk in reader.chunk_iterator(LAZ_CHUNK_SIZE):
                _process_chunk(chunk, trees)
    return trees
