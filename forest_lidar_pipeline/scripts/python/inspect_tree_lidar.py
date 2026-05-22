"""LiDAR tile scanning utilities for inspect_tree."""

from __future__ import annotations

from pathlib import Path

import laspy
import numpy as np
from shapely import contains_xy
from shapely.geometry import box


def _tile_bounds(tile_path: Path) -> tuple[float, float, float, float]:
    """Return (minx, miny, maxx, maxy) from a LAZ file header."""
    with laspy.open(tile_path) as reader:
        mins = reader.header.mins
        maxs = reader.header.maxs
    return float(mins[0]), float(mins[1]), float(maxs[0]), float(maxs[1])


def _find_covering_tiles(search_geometry, tiles_dir: Path) -> list[dict]:
    """Return tiles whose bounding box intersects search_geometry's envelope."""
    envelope = box(*search_geometry.bounds)
    tile_paths = sorted(tiles_dir.glob("*.laz")) + sorted(tiles_dir.glob("*.las"))
    results = []
    for tile_path in tile_paths:
        minx, miny, maxx, maxy = _tile_bounds(tile_path)
        tile_geom = box(minx, miny, maxx, maxy)
        if not tile_geom.intersects(envelope):
            continue
        results.append({
            "file": tile_path.name,
            "bounds": {
                "minx": round(minx, 3), "miny": round(miny, 3),
                "maxx": round(maxx, 3), "maxy": round(maxy, 3),
            },
        })
    return results


def _compute_lidar_stats(search_geometry, tiles_dir: Path, chunk_size: int = 500_000) -> dict:
    """Return Z-stats for all LAZ points falling inside search_geometry."""
    minx, miny, maxx, maxy = search_geometry.bounds
    z_values: list[float] = []
    tile_summaries = _find_covering_tiles(search_geometry, tiles_dir)

    for tile in tile_summaries:
        tile_path = tiles_dir / tile["file"]
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(chunk_size):
                xs = np.asarray(chunk.x, dtype=np.float64)
                ys = np.asarray(chunk.y, dtype=np.float64)
                zs = np.asarray(chunk.z, dtype=np.float64)
                bbox_mask = (xs >= minx) & (xs <= maxx) & (ys >= miny) & (ys <= maxy)
                if not bbox_mask.any():
                    continue
                inside = contains_xy(search_geometry, xs[bbox_mask], ys[bbox_mask])
                if inside.any():
                    z_values.extend(zs[bbox_mask][inside].tolist())

    if not z_values:
        return {
            "available": True, "n_points": 0,
            "z_min": None, "z_max": None, "z_mean": None, "z_p95": None,
            "tile_count": len(tile_summaries), "tiles": tile_summaries,
        }

    z_array = np.asarray(z_values, dtype=np.float64)
    return {
        "available": True,
        "n_points": int(z_array.size),
        "z_min": round(float(z_array.min()), 3),
        "z_max": round(float(z_array.max()), 3),
        "z_mean": round(float(z_array.mean()), 3),
        "z_p95": round(float(np.percentile(z_array, 95)), 3),
        "tile_count": len(tile_summaries),
        "tiles": tile_summaries,
    }
