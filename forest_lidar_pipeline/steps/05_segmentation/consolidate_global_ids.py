"""
Step 13 (HU5): Verify and consolidate global treeIDs across all segmented tiles.

Reads all LAZ tiles in INPUT_DIR, checks that the union of treeIDs is contiguous
[1..N] with no cross-tile collisions. If gaps are found (but no overlaps), renumbers
in-place via vectorized remap. Writes a JSON report to OUTPUT_REPORT.

Exits with code 1 if cross-tile ID overlaps are detected (data integrity error).

Usage:
    uv run python steps/05_segmentation/consolidate_global_ids.py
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
INPUT_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
OUTPUT_REPORT = REPO_ROOT / "data" / "06_reporting" / "global_ids_report.json"


# ── helpers ───────────────────────────────────────────────────────────────────

def _collect_tile_ids(tile_dir: Path) -> dict[str, set[int]]:
    """Read treeID extra dim from every LAZ tile in *tile_dir*.

    Returns {filename: set(treeIDs)} excluding the sentinel value -1.
    Iterates points in chunks to keep peak memory bounded.
    """
    result: dict[str, set[int]] = {}
    for laz_file in sorted(tile_dir.glob("*.laz")):
        ids: set[int] = set()
        with laspy.open(laz_file) as reader:
            for chunk in reader.chunk_iterator(100_000):
                chunk_ids = np.asarray(chunk["treeID"], dtype=np.int64)
                ids.update(int(v) for v in chunk_ids[chunk_ids != -1])
        result[laz_file.name] = ids
    return result


def _verify_no_overlaps(tile_ids: dict[str, set[int]]) -> tuple[bool, set[int]]:
    """Check that no treeID appears in more than one tile.

    Returns (ok, overlapping_ids).  ok=True means no cross-tile collisions.
    """
    seen: set[int] = set()
    overlapping: set[int] = set()
    for ids in tile_ids.values():
        overlapping |= seen & ids
        seen |= ids
    return len(overlapping) == 0, overlapping


def _find_gaps(all_ids: set[int]) -> list[int]:
    """Return sorted list of integers missing from [1..max(all_ids)].

    The global ID contract requires IDs to be contiguous starting from 1,
    so gaps are checked from 1, not from min(all_ids).
    Returns [] for empty sets or perfectly contiguous sets starting at 1.
    """
    if not all_ids:
        return []
    hi = max(all_ids)
    return sorted(set(range(1, hi + 1)) - all_ids)


def consolidate_tile_ids(tile_dir: Path) -> dict:
    """Verify and, if needed, consolidate global treeIDs across all tiles.

    Algorithm:
    1. Collect {filename: set(treeIDs)} from all LAZ tiles.
    2. Detect cross-tile ID overlaps (always reported; never silently fixed).
    3. Detect gaps in [1..max_id].
    4. If gaps (but no overlaps), renumber all tiles in-place so the union
       becomes [1..N] with no gaps (vectorized remap per tile).
    5. Return a report dict.
    """
    tile_ids = _collect_tile_ids(tile_dir)

    all_ids: set[int] = set()
    for ids in tile_ids.values():
        all_ids |= ids

    ok, overlapping = _verify_no_overlaps(tile_ids)
    gaps = _find_gaps(all_ids)
    starts_at_one = (min(all_ids) == 1) if all_ids else True
    n_trees = len(all_ids)
    renumbered = False

    if gaps and ok:
        # Build a compact remap: old_id → new_id (fill gaps from 1..N)
        sorted_ids = sorted(all_ids)
        remap = {old: new for new, old in enumerate(sorted_ids, start=1)}

        # Dense remap array for O(1) vectorized lookup.
        # -1 sentinel is preserved via np.where on positive IDs only.
        max_old = max(all_ids)
        dense_remap = np.zeros(max_old + 1, dtype=np.int64)
        for old_id, new_id in remap.items():
            dense_remap[old_id] = new_id

        for laz_file in sorted(tile_dir.glob("*.laz")):
            with laspy.open(laz_file) as reader:
                las = reader.read()

            raw_ids = np.asarray(las["treeID"], dtype=np.int64)
            # Vectorized remap: positive IDs remapped, -1 sentinel preserved.
            clipped = np.clip(raw_ids, 0, max_old)
            new_ids = np.where(raw_ids > 0, dense_remap[clipped], raw_ids)
            las["treeID"] = new_ids

            # Write to a temp file first, then rename atomically so an
            # interrupted run never leaves tiles in a partially-renumbered state.
            tmp_file = laz_file.with_suffix(".tmp.laz")
            pin_las_header(las.header)
            las.write(tmp_file)
            tmp_file.replace(laz_file)

        n_gaps_filled = len(gaps)
        renumbered = True
        gaps = []  # gaps are resolved after renumbering
    else:
        n_gaps_filled = 0

    return {
        "renumbered": renumbered,
        "n_gaps_filled": n_gaps_filled,
        "starts_at_one": starts_at_one,
        "gaps": sorted(gaps),
        "overlaps": sorted(overlapping),
        "n_tiles": len(tile_ids),
        "n_trees_total": n_trees,
    }


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    logging.basicConfig(level=logging.INFO)

    if not INPUT_DIR.exists():
        logger.error("INPUT_DIR not found: %s", INPUT_DIR)
        sys.exit(1)

    report = consolidate_tile_ids(INPUT_DIR)

    if report["overlaps"]:
        logger.error(
            "Cross-tile treeID overlaps detected: %s — aborting. "
            "Re-run segment_trees to regenerate tiles with correct ID namespacing.",
            report["overlaps"],
        )
        _write_report(report)
        sys.exit(1)

    _write_report(report)

    if report["renumbered"]:
        logger.info(
            "Renumbered %d trees across %d tiles (filled %d gap(s)).",
            report["n_trees_total"],
            report["n_tiles"],
            report["n_gaps_filled"],
        )
    else:
        logger.info(
            "Global IDs already contiguous [1..%d] across %d tiles — no changes made.",
            report["n_trees_total"],
            report["n_tiles"],
        )


def _write_report(report: dict) -> None:
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Report written to %s", OUTPUT_REPORT)


if __name__ == "__main__":
    main()
