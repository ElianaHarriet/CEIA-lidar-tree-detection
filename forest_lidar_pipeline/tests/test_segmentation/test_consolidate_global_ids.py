"""Tests for consolidate_global_ids.py (TDD — write before implementation)."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

consolidate = importlib.import_module("steps.05_segmentation.consolidate_global_ids")
_collect_tile_ids = consolidate._collect_tile_ids
_verify_no_overlaps = consolidate._verify_no_overlaps
_find_gaps = consolidate._find_gaps
consolidate_tile_ids = consolidate.consolidate_tile_ids


# ── helpers ───────────────────────────────────────────────────────────────────

def _write_laz_with_tree_ids(path: Path, tree_ids: list[int], n_pts: int = 10) -> None:
    """Write a LAZ tile with treeID extra dim. Each unique ID gets n_pts points."""
    ids_array = np.repeat(tree_ids, n_pts).astype(np.int32)
    n = len(ids_array)
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    rng = np.random.default_rng(42)
    las.x = rng.uniform(0, 50, n)
    las.y = rng.uniform(0, 50, n)
    las.z = rng.uniform(0, 20, n)
    las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int32))
    las["treeID"] = ids_array
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


# ── _collect_tile_ids ────────────────────────────────────────────────────────

class TestCollectTileIds:
    def test_returns_dict_keyed_by_filename(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "tile_a.laz", [1, 2, 3])
        result = _collect_tile_ids(tmp_path)
        assert "tile_a.laz" in result

    def test_returns_correct_ids(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "tile_a.laz", [1, 2, 3])
        result = _collect_tile_ids(tmp_path)
        assert result["tile_a.laz"] == {1, 2, 3}

    def test_excludes_minus_one(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "tile_a.laz", [-1, 1, 2])
        result = _collect_tile_ids(tmp_path)
        assert -1 not in result["tile_a.laz"]
        assert result["tile_a.laz"] == {1, 2}

    def test_multiple_tiles(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "tile_a.laz", [1, 2])
        _write_laz_with_tree_ids(tmp_path / "tile_b.laz", [3, 4])
        result = _collect_tile_ids(tmp_path)
        assert len(result) == 2
        assert result["tile_b.laz"] == {3, 4}

    def test_empty_tile(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "tile_empty.laz", [-1])
        result = _collect_tile_ids(tmp_path)
        assert result["tile_empty.laz"] == set()


# ── _verify_no_overlaps ───────────────────────────────────────────────────────

class TestVerifyNoOverlaps:
    def test_no_overlap_returns_true_empty_set(self):
        tile_ids = {"a.laz": {1, 2}, "b.laz": {3, 4}}
        ok, overlapping = _verify_no_overlaps(tile_ids)
        assert ok is True
        assert overlapping == set()

    def test_overlap_detected(self):
        tile_ids = {"a.laz": {1, 2, 3}, "b.laz": {3, 4, 5}}
        ok, overlapping = _verify_no_overlaps(tile_ids)
        assert ok is False
        assert overlapping == {3}

    def test_multiple_overlaps(self):
        tile_ids = {"a.laz": {1, 2, 3}, "b.laz": {2, 3, 4}}
        ok, overlapping = _verify_no_overlaps(tile_ids)
        assert overlapping == {2, 3}

    def test_single_tile_no_overlap(self):
        tile_ids = {"a.laz": {1, 2, 3}}
        ok, overlapping = _verify_no_overlaps(tile_ids)
        assert ok is True

    def test_empty_sets_no_overlap(self):
        tile_ids = {"a.laz": set(), "b.laz": set()}
        ok, overlapping = _verify_no_overlaps(tile_ids)
        assert ok is True


# ── _find_gaps ────────────────────────────────────────────────────────────────

class TestFindGaps:
    def test_no_gaps_contiguous(self):
        assert _find_gaps({1, 2, 3, 4}) == []

    def test_gap_in_middle(self):
        assert _find_gaps({1, 2, 4, 5}) == [3]

    def test_multiple_gaps(self):
        assert _find_gaps({1, 3, 5}) == [2, 4]

    def test_single_element(self):
        assert _find_gaps({1}) == []

    def test_empty_set(self):
        assert _find_gaps(set()) == []

    def test_starts_at_one(self):
        # If min is 1 and there are no gaps, returns []
        assert _find_gaps({1, 2, 3}) == []

    def test_does_not_require_start_at_one(self):
        # IDs not starting at 1 have gaps from 1 to min-1 as well
        assert _find_gaps({3, 4, 6}) == [1, 2, 5]

    def test_gap_at_start(self):
        # Missing ID 1 is detected as a gap
        assert _find_gaps({2, 3, 4}) == [1]


# ── consolidate_tile_ids ──────────────────────────────────────────────────────

class TestConsolidateTileIds:
    def test_contiguous_ids_no_op(self, tmp_path):
        """When IDs are already [1..N] with no gaps, files are not modified."""
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2])
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [3, 4])
        report = consolidate_tile_ids(tmp_path)
        assert report["renumbered"] is False
        assert report["gaps"] == []
        assert report["overlaps"] == []

    def test_gaps_trigger_renumbering(self, tmp_path):
        """IDs with a gap must be renumbered to fill it."""
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2])
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [4, 5])   # gap at 3
        report = consolidate_tile_ids(tmp_path)
        assert report["renumbered"] is True
        # After renumbering the union must be {1,2,3,4}
        result = _collect_tile_ids(tmp_path)
        all_ids = set().union(*result.values())
        assert all_ids == {1, 2, 3, 4}
        assert _find_gaps(all_ids) == []

    def test_renumbering_preserves_point_count(self, tmp_path):
        """Renumbering must not add or drop points."""
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2], n_pts=5)
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [5, 6], n_pts=5)  # gap at 3,4
        consolidate_tile_ids(tmp_path)
        for laz_file in sorted(tmp_path.glob("*.laz")):
            with laspy.open(laz_file) as f:
                count = f.header.point_count
            assert count == 10  # 2 trees × 5 pts

    def test_overlaps_detected_in_report(self, tmp_path):
        """Cross-tile overlapping IDs must be reported (but not crash)."""
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2, 3])
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [3, 4, 5])  # ID 3 overlaps
        report = consolidate_tile_ids(tmp_path)
        assert 3 in report["overlaps"]

    def test_report_has_required_keys(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2, 3])
        report = consolidate_tile_ids(tmp_path)
        for key in ("renumbered", "n_gaps_filled", "starts_at_one", "gaps", "overlaps", "n_tiles", "n_trees_total"):
            assert key in report, f"Missing key: {key}"

    def test_n_trees_total_correct(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2])
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [3])
        report = consolidate_tile_ids(tmp_path)
        assert report["n_trees_total"] == 3

    def test_starts_at_one_true_when_min_is_one(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2, 3])
        report = consolidate_tile_ids(tmp_path)
        assert report["starts_at_one"] is True

    def test_starts_at_one_false_when_min_is_not_one(self, tmp_path):
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [2, 3, 4])
        report = consolidate_tile_ids(tmp_path)
        assert report["starts_at_one"] is False

    def test_renumbering_uses_atomic_write(self, tmp_path):
        """After renumbering, no .tmp.laz files should remain on disk."""
        _write_laz_with_tree_ids(tmp_path / "t1.laz", [1, 2])
        _write_laz_with_tree_ids(tmp_path / "t2.laz", [4, 5])  # gap at 3
        consolidate_tile_ids(tmp_path)
        tmp_files = list(tmp_path.glob("*.tmp.laz"))
        assert tmp_files == [], f"Leftover temp files: {tmp_files}"
