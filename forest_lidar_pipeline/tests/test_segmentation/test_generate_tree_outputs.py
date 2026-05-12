"""Tests for steps/05_segmentation/generate_tree_outputs.py"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import pytest
from shapely.geometry import MultiPoint, Point

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.generate_tree_outputs")
_collect_tree_data = _mod._collect_tree_data
_build_apices_gdf = _mod._build_apices_gdf
_build_crowns_gdf = _mod._build_crowns_gdf
_compute_stats = _mod._compute_stats
main = _mod.main


def _write_segmented_laz(path: Path, points: list[tuple[float, float, float, int]]) -> None:
    """Write minimal segmented LAZ with HeightAboveGround and treeID dims."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    las.x = np.array([p[0] for p in points], dtype=np.float64)
    las.y = np.array([p[1] for p in points], dtype=np.float64)
    las.z = np.array([p[2] for p in points], dtype=np.float64)
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
    las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
    las["HeightAboveGround"] = np.array([p[2] for p in points], dtype=np.float64)
    las["treeID"] = np.array([p[3] for p in points], dtype=np.int64)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


class TestCollectTreeData:
    def test_returns_empty_for_no_trees(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [(0.0, 0.0, 5.0, -1)])
        assert _collect_tree_data(tmp_path) == {}

    def test_single_tree_single_point(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [(10.0, 20.0, 8.5, 1)])
        result = _collect_tree_data(tmp_path)

        assert 1 in result
        assert result[1]["height_m"] == pytest.approx(8.5)
        assert result[1]["apex_x"] == pytest.approx(10.0)
        assert result[1]["apex_y"] == pytest.approx(20.0)
        assert result[1]["n_points"] == 1
        assert result[1]["hull"].geom_type == "Point"

    def test_apex_is_highest_hag_point(self, tmp_path):
        _write_segmented_laz(
            tmp_path / "t.laz",
            [(1.0, 1.0, 3.0, 1), (2.0, 2.0, 9.0, 1), (3.0, 3.0, 5.0, 1)],
        )
        result = _collect_tree_data(tmp_path)

        assert result[1]["height_m"] == pytest.approx(9.0)
        assert result[1]["apex_x"] == pytest.approx(2.0)
        assert result[1]["apex_y"] == pytest.approx(2.0)
        assert result[1]["n_points"] == 3

    def test_multiple_trees_same_tile(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [(0.0, 0.0, 5.0, 1), (10.0, 10.0, 7.0, 2)])
        result = _collect_tree_data(tmp_path)
        assert set(result.keys()) == {1, 2}

    def test_accumulates_across_tiles(self, tmp_path):
        _write_segmented_laz(tmp_path / "t1.laz", [(0.0, 0.0, 5.0, 1)])
        _write_segmented_laz(tmp_path / "t2.laz", [(5.0, 5.0, 8.0, 2)])
        result = _collect_tree_data(tmp_path)
        assert set(result.keys()) == {1, 2}

    def test_sentinel_minus_one_excluded(self, tmp_path):
        _write_segmented_laz(tmp_path / "t.laz", [(0.0, 0.0, 5.0, -1), (1.0, 1.0, 6.0, 1)])
        result = _collect_tree_data(tmp_path)
        assert -1 not in result
        assert 1 in result


class TestBuildApicesGdf:
    @staticmethod
    def _make_tree_data() -> dict[int, dict]:
        return {
            1: {
                "apex_x": 10.0,
                "apex_y": 20.0,
                "height_m": 8.5,
                "n_points": 3,
                "hull": MultiPoint([(10.0, 20.0), (11.0, 21.0), (12.0, 22.0)]).convex_hull,
            },
            2: {
                "apex_x": 50.0,
                "apex_y": 60.0,
                "height_m": 5.0,
                "n_points": 1,
                "hull": MultiPoint([(50.0, 60.0)]).convex_hull,
            },
        }

    def test_returns_geodataframe(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        assert isinstance(gdf, gpd.GeoDataFrame)

    def test_row_count_matches_tree_count(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        assert len(gdf) == 2

    def test_geometry_is_point(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        assert all(isinstance(g, Point) for g in gdf.geometry)

    def test_apex_coords_match(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        row = gdf[gdf["treeID"] == 1].iloc[0]
        assert row.geometry.x == pytest.approx(10.0)
        assert row.geometry.y == pytest.approx(20.0)

    def test_columns_present(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        for col in ("treeID", "height_m", "n_points"):
            assert col in gdf.columns

    def test_crs_is_set(self):
        gdf = _build_apices_gdf(self._make_tree_data(), "EPSG:5346")
        assert gdf.crs.to_epsg() == 5346

    def test_empty_tree_data_returns_empty_gdf(self):
        gdf = _build_apices_gdf({}, "EPSG:5346")
        assert len(gdf) == 0


class TestBuildCrownsGdf:
    @staticmethod
    def _make_tree_data() -> dict[int, dict]:
        return {
            1: {
                "apex_x": 0.0,
                "apex_y": 0.0,
                "height_m": 9.0,
                "n_points": 4,
                "hull": MultiPoint([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]).convex_hull,
            },
            2: {
                "apex_x": 5.0,
                "apex_y": 5.0,
                "height_m": 6.0,
                "n_points": 1,
                "hull": MultiPoint([(5.0, 5.0)]).convex_hull,
            },
        }

    def test_returns_geodataframe(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        assert isinstance(gdf, gpd.GeoDataFrame)

    def test_row_count_matches_tree_count(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        assert len(gdf) == 2

    def test_columns_present(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        for col in ("treeID", "area_m2", "n_points", "height_m"):
            assert col in gdf.columns

    def test_polygon_area_approx(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        row = gdf[gdf["treeID"] == 1].iloc[0]
        assert row["area_m2"] == pytest.approx(100.0, abs=0.1)

    def test_single_point_tree_does_not_crash(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        row = gdf[gdf["treeID"] == 2].iloc[0]
        assert row["area_m2"] == pytest.approx(0.0)

    def test_crs_is_set(self):
        gdf = _build_crowns_gdf(self._make_tree_data(), "EPSG:5346")
        assert gdf.crs.to_epsg() == 5346

    def test_empty_returns_empty_gdf(self):
        gdf = _build_crowns_gdf({}, "EPSG:5346")
        assert len(gdf) == 0


class TestComputeStats:
    def test_empty_array(self):
        stats = _compute_stats(np.array([]))
        assert stats["count"] == 0
        assert stats["min"] == 0.0
        assert stats["max"] == 0.0
        assert stats["mean"] == 0.0
        assert stats["median"] == 0.0
        assert stats["std"] == 0.0
        assert stats["sum"] == 0.0
        assert stats["p05"] == 0.0
        assert stats["p25"] == 0.0
        assert stats["p75"] == 0.0
        assert stats["p95"] == 0.0

    def test_rounding(self):
        stats = _compute_stats(np.array([1.1114, 2.2225]))
        assert stats["count"] == 2
        assert stats["min"] == 1.111
        assert stats["max"] == 2.223
        assert stats["mean"] == 1.667
        assert stats["median"] == 1.667
        assert stats["sum"] == 3.334


class TestMain:
    @staticmethod
    def _write_tile(tmp_path: Path) -> None:
        _write_segmented_laz(
            tmp_path / "segmented_tiles" / "t1.laz",
            [
                (0.0, 0.0, 5.0, 1),
                (10.0, 0.0, 5.0, 1),
                (10.0, 10.0, 9.0, 1),
                (0.0, 10.0, 5.0, 1),
                (50.0, 50.0, 7.0, 2),
            ],
        )

    def test_gpkg_created(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")

        assert gpkg.exists()

    def test_gpkg_has_apices_layer(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")
        gdf = gpd.read_file(gpkg, layer="apices")

        assert len(gdf) == 2

    def test_gpkg_has_crowns_layer(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")
        gdf = gpd.read_file(gpkg, layer="crowns")

        assert len(gdf) == 2

    def test_report_json_has_required_keys(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")
        data = json.loads(report.read_text(encoding="utf-8"))

        for key in (
            "status",
            "n_trees",
            "crs",
            "height_stats",
            "area_stats",
            "n_points_stats",
            "distributions",
            "quality_checks",
            "inputs",
            "outputs",
        ):
            assert key in data

    def test_report_distributions_sum_to_n_trees(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")
        data = json.loads(report.read_text(encoding="utf-8"))

        h_classes = data["distributions"]["height_classes"]
        p_classes = data["distributions"]["point_count_classes"]

        assert sum(h_classes.values()) == data["n_trees"]
        assert sum(p_classes.values()) == data["n_trees"]

    def test_report_n_trees_correct(self, tmp_path):
        self._write_tile(tmp_path)
        gpkg = tmp_path / "trees.gpkg"
        report = tmp_path / "tree_outputs_report.json"

        main(tmp_path / "segmented_tiles", gpkg, report, "EPSG:5346")
        data = json.loads(report.read_text(encoding="utf-8"))

        assert data["n_trees"] == 2
