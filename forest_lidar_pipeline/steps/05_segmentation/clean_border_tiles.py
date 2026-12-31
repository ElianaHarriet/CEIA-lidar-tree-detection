"""Step 15 (HU3-fix): Remove border-duplicate treeIDs from segmented LAZ tiles.

Reads the `border_dedup.dropped_ids` list produced by generate_tree_outputs and
sets treeID=-1 for every point in the segmented tiles that belongs to a dropped
ID.  Writes the cleaned tiles to data/04_features/segmented_tiles_dedup/ so the
original tiles are preserved and there is no circular DVC dependency.

Usage:
    uv run python steps/05_segmentation/clean_border_tiles.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_las_header

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEGMENTED_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
CLEAN_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles_dedup"
REPORT_PATH = REPO_ROOT / "data" / "06_reporting" / "tree_outputs_report.json"


def _load_dropped_ids(report_path: Path) -> set[int]:
    """Read border_dedup.dropped_ids from the generate_tree_outputs report."""
    if not report_path.exists():
        raise FileNotFoundError(f"Report not found: {report_path}")
    with report_path.open("r", encoding="utf-8") as f:
        report = json.load(f)
    raw = report.get("border_dedup", {}).get("dropped_ids", [])
    return {int(i) for i in raw}


def _clean_tile(src: Path, dst: Path, dropped_ids_array: np.ndarray) -> int:
    """Copy src LAZ to dst, setting treeID=-1 for any point in dropped_ids_array.

    Returns the number of points patched.
    """
    with laspy.open(src) as reader:
        las = reader.read()

    tree_ids = np.asarray(las["treeID"], dtype=np.int64)
    mask = np.isin(tree_ids, dropped_ids_array)
    n_patched = int(mask.sum())

    if n_patched > 0:
        tree_ids[mask] = -1
        las["treeID"] = tree_ids

    dst.parent.mkdir(parents=True, exist_ok=True)
    pin_las_header(las.header)
    las.write(dst)
    return n_patched


def main(
    tile_dir: Path = SEGMENTED_DIR,
    output_dir: Path = CLEAN_DIR,
    report_path: Path = REPORT_PATH,
) -> dict:
    """Clean border-duplicate treeIDs from all segmented LAZ tiles."""
    logging.basicConfig(level=logging.INFO)

    dropped_ids = _load_dropped_ids(report_path)
    logger.info("Loaded %d dropped treeIDs from report", len(dropped_ids))

    tiles = sorted(tile_dir.glob("*.laz"))
    if not tiles:
        raise FileNotFoundError(f"No LAZ tiles found in {tile_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    dropped_ids_array = np.array(sorted(dropped_ids), dtype=np.int64)

    total_patched = 0
    tiles_with_patches = 0

    for tile in tiles:
        dst = output_dir / tile.name
        n = _clean_tile(tile, dst, dropped_ids_array)
        total_patched += n
        if n > 0:
            tiles_with_patches += 1
            logger.info("%s: patched %d points", tile.name, n)

    summary = {
        "status": "OK",
        "tiles_processed": len(tiles),
        "tiles_with_patches": tiles_with_patches,
        "total_points_patched": total_patched,
        "dropped_ids_count": len(dropped_ids),
        "output_dir": str(output_dir),
    }
    logger.info(
        "Done. %d/%d tiles patched, %d points reassigned to treeID=-1",
        tiles_with_patches,
        len(tiles),
        total_patched,
    )
    return summary


if __name__ == "__main__":
    import json as _json
    print(_json.dumps(main(), indent=2))
