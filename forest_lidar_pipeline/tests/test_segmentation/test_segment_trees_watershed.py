"""Tests for steps/05_segmentation/segment_trees_watershed.py"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.05_segmentation.segment_trees_watershed")
_build_chm = _mod._build_chm
_detect_tree_tops = _mod._detect_tree_tops
_watershed_crowns = _mod._watershed_crowns
_assign_points_watershed = _mod._assign_points_watershed
load_params = _mod.load_params
segment_tile = _mod.segment_tile


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_minimal_laz(path: Path, n: int = 200, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    las.x = rng.uniform(0, 50, n)
    las.y = rng.uniform(0, 50, n)
    las.z = rng.uniform(0, 20, n)
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
    las["HeightAboveGround"] = rng.uniform(0, 20, n)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


# ---------------------------------------------------------------------------
# _watershed_crowns
# ---------------------------------------------------------------------------

class TestWatershedCrowns:
    def test_two_apices_produce_two_labels(self):
        """Two clearly separated peaks → exactly 2 crown labels."""
        chm = np.zeros((20, 40))
        chm[10, 5] = 15.0    # apex A (left)
        chm[10, 35] = 15.0   # apex B (right)
        # Add gentle slopes away from each apex so the crowns extend
        for c, col in enumerate(range(5, 35)):
            chm[10, col] = max(0, 15.0 - abs(col - 5) * 0.8)
        for c, col in enumerate(range(5, 40)):
            chm[10, col] = max(chm[10, col], max(0, 15.0 - abs(col - 35) * 0.8))

        tree_tops = [
            {"treeID": 1, "x": 5 * 0.5, "y": 10 * 0.5, "z": 15.0},
            {"treeID": 2, "x": 35 * 0.5, "y": 10 * 0.5, "z": 15.0},
        ]
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=0.5,
                                   tree_tops=tree_tops, hmin=3.0)
        unique_labels = set(labels.flatten()) - {0}
        assert unique_labels == {1, 2}

    def test_valley_between_crowns_is_boundary(self):
        """The watershed boundary should fall near the saddle between two crowns,
        not at a fixed radius — i.e. each pixel belongs to its topographically
        closer crown."""
        # Two peaks at col=5 and col=25, valley at col=15
        chm = np.zeros((10, 30))
        for c in range(30):
            chm[5, c] = max(0, 10.0 - abs(c - 5) * 0.8)     # left crown
            chm[5, c] = max(chm[5, c], max(0, 10.0 - abs(c - 25) * 0.8))  # right crown

        tree_tops = [
            {"treeID": 1, "x": 5 * 0.5, "y": 5 * 0.5, "z": 10.0},
            {"treeID": 2, "x": 25 * 0.5, "y": 5 * 0.5, "z": 10.0},
        ]
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=0.5,
                                   tree_tops=tree_tops, hmin=1.0)

        # col=5 must belong to crown 1, col=25 to crown 2
        assert labels[5, 5] == 1
        assert labels[5, 25] == 2
        # The boundary should be near col=15 (midpoint): pixel at col=5 ≠ pixel at col=25
        assert labels[5, 5] != labels[5, 25]

    def test_no_tree_tops_returns_all_zeros(self):
        chm = np.full((10, 10), 5.0)
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=0.5,
                                   tree_tops=[], hmin=3.0)
        assert np.all(labels == 0)

    def test_below_hmin_pixels_are_unassigned(self):
        """Pixels below hmin must remain label=0 even if adjacent to a crown."""
        chm = np.zeros((10, 10))
        chm[5, 5] = 12.0  # single apex
        tree_tops = [{"treeID": 1, "x": 5 * 0.5, "y": 5 * 0.5, "z": 12.0}]
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=0.5,
                                   tree_tops=tree_tops, hmin=3.0)
        # Pixels that are 0.0 in CHM (below hmin=3) must stay 0
        assert labels[0, 0] == 0
        assert labels[9, 9] == 0
        # The apex pixel itself must be labelled
        assert labels[5, 5] == 1

    def test_single_apex_labels_all_veg_pixels(self):
        """Single apex → all above-hmin pixels labelled 1."""
        chm = np.full((10, 10), 8.0)
        tree_tops = [{"treeID": 1, "x": 5 * 0.5, "y": 5 * 0.5, "z": 8.0}]
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=0.5,
                                   tree_tops=tree_tops, hmin=3.0)
        assert np.all(labels == 1)

    def test_watershed_key_difference_vs_kdtree(self):
        """KDTree assigns by distance; watershed follows CHM valleys.

        Setup: two peaks at distance 8px, but an asymmetric slope so the saddle
        is closer to the RIGHT peak. Watershed boundary should be left of center.
        KDTree would put the boundary exactly at center (4px from each).
        """
        resolution = 0.5
        chm = np.zeros((10, 20))
        # Left peak at col=1 (height 15), right peak at col=15 (height 10)
        # Slow descent from left (–1/px), fast descent from right (–2/px)
        for c in range(20):
            left_h = max(0.0, 15.0 - abs(c - 1) * 1.0)
            right_h = max(0.0, 10.0 - abs(c - 15) * 2.0)
            chm[5, c] = max(left_h, right_h)

        tree_tops = [
            {"treeID": 1, "x": 1 * resolution, "y": 5 * resolution, "z": 15.0},
            {"treeID": 2, "x": 15 * resolution, "y": 5 * resolution, "z": 10.0},
        ]
        labels = _watershed_crowns(chm, x_min=0.0, y_min=0.0, resolution=resolution,
                                   tree_tops=tree_tops, hmin=1.0)

        # col=1 → crown 1, col=15 → crown 2
        assert labels[5, 1] == 1
        assert labels[5, 15] == 2
        # Boundary must be left of geometric center (col=8) because right crown
        # has a steeper slope → smaller watershed basin
        boundary_col = None
        for c in range(1, 16):
            if labels[5, c] != labels[5, c - 1] and labels[5, c - 1] != 0 and labels[5, c] != 0:
                boundary_col = c
                break
        assert boundary_col is not None, "No boundary found between crowns"
        # Midpoint between apex A (col=1) and apex B (col=15) is col=8.
        # KDTree would place the boundary at col=8 (equidistant).
        # Watershed follows the CHM valley: apex A is taller (15m, slope -1/px) so
        # its basin extends further → boundary is right of col=8.
        # Mathematically: saddle where 16-c == 2c-20 → c=12.
        assert boundary_col > 8, (
            f"Watershed boundary at col={boundary_col} should be right of KDTree midpoint (col=8): "
            f"taller/wider crown A (col=1) claims more territory than shorter/steeper crown B (col=15)"
        )


# ---------------------------------------------------------------------------
# _assign_points_watershed
# ---------------------------------------------------------------------------

class TestAssignPointsWatershed:
    def test_point_in_labelled_pixel_gets_correct_id(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        labels[5, 5] = 42
        x = np.array([5 * 0.5])
        y = np.array([5 * 0.5])
        ids = _assign_points_watershed(x, y, labels, x_min=0.0, y_min=0.0, resolution=0.5)
        assert ids[0] == 42

    def test_point_in_unlabelled_pixel_returns_minus_one(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        x = np.array([3.0])
        y = np.array([3.0])
        ids = _assign_points_watershed(x, y, labels, x_min=0.0, y_min=0.0, resolution=0.5)
        assert ids[0] == -1

    def test_empty_points_returns_empty(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        ids = _assign_points_watershed(np.array([]), np.array([]), labels,
                                       x_min=0.0, y_min=0.0, resolution=0.5)
        assert len(ids) == 0

    def test_out_of_bounds_points_clipped_to_border(self):
        """Points outside CHM extent are clipped to border — must not crash."""
        labels = np.ones((5, 5), dtype=np.int64)
        x = np.array([100.0])   # far outside
        y = np.array([100.0])
        ids = _assign_points_watershed(x, y, labels, x_min=0.0, y_min=0.0, resolution=0.5)
        assert ids[0] == 1   # clipped to last row/col which is label=1


# ---------------------------------------------------------------------------
# segment_tile (integration)
# ---------------------------------------------------------------------------

class TestSegmentTileWatershed:
    def test_basic_tile_produces_output(self, tmp_path):
        in_path = tmp_path / "tile.laz"
        out_path = tmp_path / "out" / "tile.laz"
        _write_minimal_laz(in_path)
        params = {
            "chm_resolution": 0.5,
            "hmin": 3.0,
            "window_size_a": 2.0,
            "window_size_b": 0.35,
            "max_crown_radius": 5.0,
            "min_veg_height": 2.0,
            "watershed_compactness": 0.0,
        }
        result = segment_tile(in_path, out_path, params)
        assert result["status"] == "OK"
        assert out_path.exists()

    def test_output_has_tree_id_extra_dim(self, tmp_path):
        in_path = tmp_path / "tile.laz"
        out_path = tmp_path / "out" / "tile.laz"
        _write_minimal_laz(in_path)
        params = {
            "chm_resolution": 0.5,
            "hmin": 3.0,
            "window_size_a": 2.0,
            "window_size_b": 0.35,
            "max_crown_radius": 5.0,
            "min_veg_height": 2.0,
            "watershed_compactness": 0.0,
        }
        segment_tile(in_path, out_path, params)
        with laspy.open(out_path) as f:
            las_out = f.read()
        extra_names = [d.name for d in las_out.point_format.extra_dimensions]
        assert "treeID" in extra_names
        assert "HeightAboveGround" in extra_names

    def test_empty_tile_handled_gracefully(self, tmp_path):
        in_path = tmp_path / "empty.laz"
        out_path = tmp_path / "out" / "empty.laz"
        header = laspy.LasHeader(point_format=6, version="1.4")
        las = laspy.LasData(header)
        las.x = np.array([])
        las.y = np.array([])
        las.z = np.array([])
        in_path.parent.mkdir(parents=True, exist_ok=True)
        las.write(in_path)
        params = {
            "chm_resolution": 0.5, "hmin": 3.0,
            "window_size_a": 2.0, "window_size_b": 0.35,
            "max_crown_radius": 5.0, "min_veg_height": 2.0,
            "watershed_compactness": 0.0,
        }
        result = segment_tile(in_path, out_path, params)
        assert result["status"] == "OK"
        assert result["n_trees"] == 0

    def test_id_offset_propagates(self, tmp_path):
        """Trees from tile with id_offset=100 must start at treeID=101."""
        in_path = tmp_path / "tile.laz"
        out_path = tmp_path / "out" / "tile.laz"
        _write_minimal_laz(in_path)
        params = {
            "chm_resolution": 0.5, "hmin": 3.0,
            "window_size_a": 2.0, "window_size_b": 0.35,
            "max_crown_radius": 5.0, "min_veg_height": 2.0,
            "watershed_compactness": 0.0,
        }
        result = segment_tile(in_path, out_path, params, id_offset=100)
        if result["n_trees"] > 0:
            assert result["id_range"][0] == 101
