"""Tests for steps/05_segmentation/tree_data_collector.py"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.tree_data_collector")
_collect_tree_data = _mod._collect_tree_data
_hull_from_xy = _mod._hull_from_xy
_merge_hulls = _mod._merge_hulls


def _write_segmented_laz(
    path: Path,
    points: list[tuple[float, float, float, float, int]],
) -> None:
    """Write a minimal segmented LAZ with x, y, z, HeightAboveGround, treeID."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    n = len(points)
    las.x = np.array([p[0] for p in points], dtype=np.float64)
    las.y = np.array([p[1] for p in points], dtype=np.float64)
    las.z = np.array([p[2] for p in points], dtype=np.float64)
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
    las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
    las["HeightAboveGround"] = np.array([p[3] for p in points], dtype=np.float64)
    las["treeID"] = np.array([p[4] for p in points], dtype=np.int64)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


class TestHullFromXY:
    def test_empty_returns_none(self):
        assert _hull_from_xy(np.array([]), np.array([])) is None

    def test_single_point_returns_point_geometry(self):
        hull = _hull_from_xy(np.array([1.0]), np.array([2.0]))
        assert hull is not None
        assert hull.geom_type == "Point"

    def test_collinear_points_returns_linestring(self):
        hull = _hull_from_xy(np.array([0.0, 1.0, 2.0]), np.array([0.0, 0.0, 0.0]))
        assert hull is not None
        assert hull.geom_type == "LineString"

    def test_polygon_from_four_corners(self):
        hull = _hull_from_xy(
            np.array([0.0, 1.0, 1.0, 0.0]),
            np.array([0.0, 0.0, 1.0, 1.0]),
        )
        assert hull.geom_type == "Polygon"
        assert abs(hull.area - 1.0) < 1e-9


class TestMergeHulls:
    def test_merge_with_none_existing_returns_new(self):
        from shapely.geometry import Point
        point = Point(1.0, 2.0)
        assert _merge_hulls(None, point) == point

    def test_merge_with_none_new_returns_existing(self):
        from shapely.geometry import Point
        point = Point(1.0, 2.0)
        assert _merge_hulls(point, None) == point

    def test_merge_two_points_returns_linestring_or_larger(self):
        from shapely.geometry import Point
        a = Point(0.0, 0.0)
        b = Point(1.0, 1.0)
        merged = _merge_hulls(a, b)
        assert merged is not None
        assert merged.geom_type in ("LineString", "Point", "Polygon")


class TestCollectTreeData:
    def test_empty_directory_returns_empty_dict(self, tmp_path):
        result = _collect_tree_data(tmp_path)
        assert result == {}

    def test_single_tree_single_tile(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [
            (10.0, 20.0, 5.0, 5.0, 1),
            (10.5, 20.5, 8.0, 8.0, 1),
            (11.0, 21.0, 3.0, 3.0, 1),
        ])
        result = _collect_tree_data(tmp_path)
        assert 1 in result
        tree = result[1]
        assert tree["height_m"] == pytest.approx(8.0)
        assert tree["n_points"] == 3
        assert tree["hull"] is not None

    def test_skips_points_with_tree_id_minus_one(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [
            (10.0, 20.0, 5.0, 5.0, -1),
            (11.0, 21.0, 8.0, 8.0, 2),
        ])
        result = _collect_tree_data(tmp_path)
        assert -1 not in result
        assert 2 in result

    def test_apex_is_highest_point(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [
            (10.0, 20.0, 5.0, 5.0, 1),
            (99.0, 99.0, 15.0, 15.0, 1),
            (12.0, 22.0, 3.0, 3.0, 1),
        ])
        result = _collect_tree_data(tmp_path)
        assert result[1]["apex_x"] == pytest.approx(99.0)
        assert result[1]["apex_y"] == pytest.approx(99.0)
        assert result[1]["height_m"] == pytest.approx(15.0)

    def test_two_trees_separated(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [
            (10.0, 20.0, 5.0, 5.0, 1),
            (50.0, 60.0, 7.0, 7.0, 2),
        ])
        result = _collect_tree_data(tmp_path)
        assert set(result.keys()) == {1, 2}

    def test_merges_same_tree_across_two_tiles(self, tmp_path):
        _write_segmented_laz(tmp_path / "a.laz", [
            (10.0, 20.0, 5.0, 5.0, 1),
        ])
        _write_segmented_laz(tmp_path / "b.laz", [
            (10.5, 20.5, 12.0, 12.0, 1),
        ])
        result = _collect_tree_data(tmp_path)
        assert result[1]["n_points"] == 2
        assert result[1]["height_m"] == pytest.approx(12.0)
