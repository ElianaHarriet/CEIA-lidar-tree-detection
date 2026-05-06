"""Tests for steps/05_segmentation/validate_segmentation.py"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import pytest
from shapely.geometry import Point, Polygon

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.validate_segmentation")
_extract_apices = _mod._extract_apices
_deduplicate_apices = _mod._deduplicate_apices
_load_crown_polygons = _mod._load_crown_polygons
_filter_apices_to_labeled_zone = _mod._filter_apices_to_labeled_zone
_compute_per_crown_metrics = _mod._compute_per_crown_metrics
_compute_summary = _mod._compute_summary
main = _mod.main


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_segmented_laz(
    path: Path,
    points: list[tuple[float, float, float, int]],
) -> None:
    """Write a minimal segmented LAZ with HeightAboveGround and treeID dims.

    points = [(x, y, hag, treeID), ...]
    """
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


def _make_crown_shp(path: Path, polygons: list) -> None:
    """Write a Copa.shp-like polygon shapefile (EPSG:5346)."""
    gdf = gpd.GeoDataFrame(
        geometry=[p for p in polygons if p is not None],
        crs="EPSG:5346",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path)


# ---------------------------------------------------------------------------
# _extract_apices
# ---------------------------------------------------------------------------

class TestExtractApices:
    def test_single_tile_single_tree(self, tmp_path):
        tile = tmp_path / "seg" / "tile.laz"
        _write_segmented_laz(tile, [(10.0, 20.0, 5.0, 1), (10.1, 20.1, 3.0, 1)])
        apices = _extract_apices(tmp_path / "seg")
        assert len(apices) == 1
        row = apices.iloc[0]
        assert row["treeID"] == 1
        # Highest HAG point is (10.0, 20.0, hag=5.0)
        assert row.geometry.x == pytest.approx(10.0)
        assert row.geometry.y == pytest.approx(20.0)

    def test_highest_hag_selected_as_apex(self, tmp_path):
        tile = tmp_path / "seg" / "tile.laz"
        # treeID=2 has 3 points; apex must be the one with hag=12.0
        _write_segmented_laz(tile, [
            (0.0, 0.0, 8.0, 2),
            (0.1, 0.1, 12.0, 2),   # ← highest
            (0.2, 0.2, 9.0, 2),
        ])
        apices = _extract_apices(tmp_path / "seg")
        assert len(apices) == 1
        assert apices.iloc[0].geometry.x == pytest.approx(0.1)
        assert apices.iloc[0].geometry.y == pytest.approx(0.1)

    def test_unassigned_points_excluded(self, tmp_path):
        # treeID=-1 means unassigned; must not appear in apices
        tile = tmp_path / "seg" / "tile.laz"
        _write_segmented_laz(tile, [(0.0, 0.0, 5.0, -1), (1.0, 1.0, 8.0, 1)])
        apices = _extract_apices(tmp_path / "seg")
        assert len(apices) == 1

    def test_multiple_tiles_merged(self, tmp_path):
        seg = tmp_path / "seg"
        _write_segmented_laz(seg / "a.laz", [(0.0, 0.0, 5.0, 1)])
        _write_segmented_laz(seg / "b.laz", [(5.0, 5.0, 8.0, 2)])
        apices = _extract_apices(seg)
        assert len(apices) == 2

    def test_same_treeID_in_different_tiles_not_collapsed(self, tmp_path):
        # Both tiles use treeID=1 for different trees (IDs restart per tile).
        # A plain-int key would collapse them to 1 apex; composite key must keep 2.
        seg = tmp_path / "seg"
        _write_segmented_laz(seg / "a.laz", [(0.0, 0.0, 5.0, 1)])
        _write_segmented_laz(seg / "b.laz", [(50.0, 50.0, 8.0, 1)])
        apices = _extract_apices(seg)
        assert len(apices) == 2

    def test_empty_directory_returns_empty_gdf(self, tmp_path):
        seg = tmp_path / "seg"
        seg.mkdir()
        apices = _extract_apices(seg)
        assert len(apices) == 0
        assert isinstance(apices, gpd.GeoDataFrame)

    def test_returns_geodataframe_with_expected_columns(self, tmp_path):
        tile = tmp_path / "seg" / "tile.laz"
        _write_segmented_laz(tile, [(0.0, 0.0, 5.0, 1)])
        apices = _extract_apices(tmp_path / "seg")
        assert "treeID" in apices.columns
        assert "hag" in apices.columns
        assert "tile" in apices.columns
        assert apices.geometry.geom_type.iloc[0] == "Point"


# ---------------------------------------------------------------------------
# _load_crown_polygons
# ---------------------------------------------------------------------------

class TestLoadCrownPolygons:
    def test_returns_geodataframe(self, tmp_path):
        shp = tmp_path / "Copa" / "Copa.shp"
        _make_crown_shp(shp, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        crowns = _load_crown_polygons(shp)
        assert isinstance(crowns, gpd.GeoDataFrame)

    def test_polygon_count(self, tmp_path):
        shp = tmp_path / "Copa" / "Copa.shp"
        _make_crown_shp(shp, [
            Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
            Polygon([(5, 5), (6, 5), (6, 6), (5, 6)]),
        ])
        crowns = _load_crown_polygons(shp)
        assert len(crowns) == 2

    def test_null_geometries_removed(self, tmp_path):
        # Write to GeoPackage (which supports null geometry) with 1 valid + 1 null.
        gpkg = tmp_path / "Copa" / "Copa.gpkg"
        gpkg.parent.mkdir(parents=True, exist_ok=True)
        gdf = gpd.GeoDataFrame(
            geometry=[Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]), None],
            crs="EPSG:5346",
        )
        gdf.to_file(gpkg)
        crowns = _load_crown_polygons(gpkg)
        assert len(crowns) == 1
        assert crowns.geometry.notna().all()

    def test_has_crown_id_column(self, tmp_path):
        shp = tmp_path / "Copa" / "Copa.shp"
        _make_crown_shp(shp, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        crowns = _load_crown_polygons(shp)
        assert "crown_id" in crowns.columns

    def test_mismatched_crs_reprojected(self, tmp_path):
        # Shapefile with WGS84 CRS must be reprojected to EPSG:5346
        gpkg = tmp_path / "Copa" / "Copa.gpkg"
        gpkg.parent.mkdir(parents=True, exist_ok=True)
        gdf = gpd.GeoDataFrame(
            geometry=[Polygon([(-65.0, -23.0), (-64.9, -23.0), (-64.9, -22.9), (-65.0, -22.9)])],
            crs="EPSG:4326",
        )
        gdf.to_file(gpkg)
        crowns = _load_crown_polygons(gpkg)
        assert crowns.crs.to_epsg() == 5346


# ---------------------------------------------------------------------------
# _deduplicate_apices
# ---------------------------------------------------------------------------

class TestDeduplicateApices:
    def _apices(self, points: list[tuple[float, float, float]], tile: str = "tile_a.laz") -> gpd.GeoDataFrame:
        records = [
            {"treeID": i + 1, "hag": h, "tile": tile, "geometry": Point(x, y)}
            for i, (x, y, h) in enumerate(points)
        ]
        return gpd.GeoDataFrame(records, crs="EPSG:5346")

    def test_distinct_trees_unchanged(self):
        # Two trees far apart in the same tile → both kept
        apices = self._apices([(0.0, 0.0, 5.0), (50.0, 50.0, 8.0)])
        result = _deduplicate_apices(apices)
        assert len(result) == 2

    def test_duplicate_at_same_location_collapsed(self):
        # Two apices from DIFFERENT tiles in the same 1-m cell → keep highest HAG
        apices = gpd.GeoDataFrame(
            {"treeID": [1, 1], "hag": [6.0, 10.0], "tile": ["a.laz", "b.laz"],
             "geometry": [Point(0.2, 0.3), Point(0.4, 0.3)]},
            crs="EPSG:5346",
        )
        result = _deduplicate_apices(apices)
        assert len(result) == 1
        assert result.iloc[0]["hag"] == pytest.approx(10.0)

    def test_same_tile_same_cell_not_collapsed(self):
        # Two apices from the SAME tile in the same 1-m cell → both kept
        # (they are distinct neighboring trees detected on the 0.5-m CHM grid)
        apices = gpd.GeoDataFrame(
            {"treeID": [1, 2], "hag": [6.0, 10.0], "tile": ["a.laz", "a.laz"],
             "geometry": [Point(0.2, 0.3), Point(0.4, 0.3)]},
            crs="EPSG:5346",
        )
        result = _deduplicate_apices(apices)
        assert len(result) == 2

    def test_three_in_same_cell_keeps_highest(self):
        # Three apices from three different tiles in the same 1-m cell → keep highest HAG
        apices = gpd.GeoDataFrame(
            {"treeID": [1, 1, 1], "hag": [4.0, 9.0, 7.0], "tile": ["a.laz", "b.laz", "c.laz"],
             "geometry": [Point(0.1, 0.1), Point(0.2, 0.2), Point(0.3, 0.1)]},
            crs="EPSG:5346",
        )
        result = _deduplicate_apices(apices)
        assert len(result) == 1
        assert result.iloc[0]["hag"] == pytest.approx(9.0)

    def test_empty_returns_empty(self):
        apices = gpd.GeoDataFrame(
            columns=["treeID", "hag"],
            geometry=gpd.GeoSeries([], dtype="geometry"),
            crs="EPSG:5346",
        )
        result = _deduplicate_apices(apices)
        assert len(result) == 0


# ---------------------------------------------------------------------------
# _filter_apices_to_labeled_zone
# ---------------------------------------------------------------------------

class TestFilterApicesToLabeledZone:
    def _apices(self, points: list[tuple[float, float]]) -> gpd.GeoDataFrame:
        records = [
            {"treeID": i + 1, "hag": 10.0, "geometry": Point(x, y)}
            for i, (x, y) in enumerate(points)
        ]
        return gpd.GeoDataFrame(records, crs="EPSG:5346")

    def _crowns(self, polygons: list) -> gpd.GeoDataFrame:
        gdf = gpd.GeoDataFrame(geometry=polygons, crs="EPSG:5346")
        gdf["crown_id"] = gdf.index
        return gdf

    def test_apex_inside_bbox_kept(self):
        apices = self._apices([(5.0, 5.0)])
        crowns = self._crowns([Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])])
        result = _filter_apices_to_labeled_zone(apices, crowns)
        assert len(result) == 1

    def test_apex_outside_bbox_removed(self):
        apices = self._apices([(50.0, 50.0)])
        crowns = self._crowns([Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])])
        result = _filter_apices_to_labeled_zone(apices, crowns)
        assert len(result) == 0

    def test_mixed_keeps_only_inside(self):
        apices = self._apices([(5.0, 5.0), (50.0, 50.0)])
        crowns = self._crowns([Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])])
        result = _filter_apices_to_labeled_zone(apices, crowns)
        assert len(result) == 1

    def test_empty_apices_returns_empty(self):
        apices = gpd.GeoDataFrame(
            columns=["treeID", "hag"],
            geometry=gpd.GeoSeries([], dtype="geometry"),
            crs="EPSG:5346",
        )
        crowns = self._crowns([Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])])
        result = _filter_apices_to_labeled_zone(apices, crowns)
        assert len(result) == 0


# ---------------------------------------------------------------------------
# _compute_per_crown_metrics
# ---------------------------------------------------------------------------

class TestComputePerCrownMetrics:
    def _apices_gdf(self, points: list[tuple[float, float]]) -> gpd.GeoDataFrame:
        records = [
            {"treeID": i + 1, "hag": 10.0, "geometry": Point(x, y)}
            for i, (x, y) in enumerate(points)
        ]
        return gpd.GeoDataFrame(records, crs="EPSG:5346")

    def _crowns_gdf(self, polygons: list) -> gpd.GeoDataFrame:
        gdf = gpd.GeoDataFrame(geometry=polygons, crs="EPSG:5346")
        gdf["crown_id"] = gdf.index
        return gdf

    def test_single_tp(self):
        apices = self._apices_gdf([(0.5, 0.5)])
        crowns = self._crowns_gdf([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        results = _compute_per_crown_metrics(apices, crowns)
        assert len(results) == 1
        assert results[0]["status"] == "TP"
        assert results[0]["n_apices_inside"] == 1

    def test_fn_when_no_apex_inside(self):
        apices = self._apices_gdf([(5.0, 5.0)])  # outside the crown
        crowns = self._crowns_gdf([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        results = _compute_per_crown_metrics(apices, crowns)
        assert results[0]["status"] == "FN"
        assert results[0]["n_apices_inside"] == 0

    def test_overseg_when_two_apices_inside(self):
        apices = self._apices_gdf([(0.3, 0.3), (0.7, 0.7)])  # both inside
        crowns = self._crowns_gdf([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        results = _compute_per_crown_metrics(apices, crowns)
        assert results[0]["status"] == "overseg"
        assert results[0]["n_apices_inside"] == 2

    def test_two_crowns_independent(self):
        apices = self._apices_gdf([(0.5, 0.5), (5.5, 5.5)])
        crowns = self._crowns_gdf([
            Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
            Polygon([(5, 5), (6, 5), (6, 6), (5, 6)]),
        ])
        results = _compute_per_crown_metrics(apices, crowns)
        assert len(results) == 2
        assert all(r["status"] == "TP" for r in results)

    def test_crown_id_preserved(self):
        apices = self._apices_gdf([(0.5, 0.5)])
        crowns = self._crowns_gdf([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        results = _compute_per_crown_metrics(apices, crowns)
        assert "crown_id" in results[0]

    def test_empty_apices_all_fn(self):
        apices = gpd.GeoDataFrame(
            columns=["treeID", "hag"],
            geometry=gpd.GeoSeries([], dtype="geometry"),
            crs="EPSG:5346",
        )
        crowns = self._crowns_gdf([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        results = _compute_per_crown_metrics(apices, crowns)
        assert len(results) == 1
        assert results[0]["status"] == "FN"


# ---------------------------------------------------------------------------
# _compute_summary
# ---------------------------------------------------------------------------

class TestComputeSummary:
    def _make_per_crown(self, statuses: list[str]) -> list[dict]:
        return [
            {
                "crown_id": i,
                "n_apices_inside": 0 if s == "FN" else (2 if s == "overseg" else 1),
                "status": s,
            }
            for i, s in enumerate(statuses)
        ]

    def test_all_tp(self):
        per_crown = self._make_per_crown(["TP", "TP", "TP"])
        summary = _compute_summary(per_crown, n_total_apices=3)
        assert summary["recall"] == pytest.approx(1.0)
        assert summary["precision"] == pytest.approx(1.0)
        assert summary["f1"] == pytest.approx(1.0)
        assert summary["tp"] == 3
        assert summary["fn"] == 0

    def test_recall_with_fn(self):
        per_crown = self._make_per_crown(["TP", "TP", "FN"])
        summary = _compute_summary(per_crown, n_total_apices=2)
        assert summary["recall"] == pytest.approx(2 / 3, abs=1e-4)
        assert summary["fn"] == 1

    def test_precision_with_spurious(self):
        # 2 crowns TP (1 apex each = 2 apices inside), 1 spurious apex outside
        # New precision = crowns_with_apex / apices_inside = 2/2 = 1.0
        # fp_spurious is still tracked as informational
        per_crown = self._make_per_crown(["TP", "TP"])
        summary = _compute_summary(per_crown, n_total_apices=3)
        assert summary["fp_spurious"] == 1
        assert summary["precision"] == pytest.approx(1.0)

    def test_overseg_counted(self):
        per_crown = [
            {"crown_id": 0, "n_apices_inside": 2, "status": "overseg"},
            {"crown_id": 1, "n_apices_inside": 1, "status": "TP"},
        ]
        summary = _compute_summary(per_crown, n_total_apices=3)
        assert summary["fp_overseg"] == 1
        assert summary["tp"] == 1

    def test_recall_threshold_ok(self):
        per_crown = self._make_per_crown(["TP"] * 9 + ["FN"])
        summary = _compute_summary(per_crown, n_total_apices=9)
        assert summary["recall"] == pytest.approx(0.9)
        assert summary["meets_recall_threshold"] is True

    def test_recall_threshold_warning(self):
        # 7 TPs + 3 FNs → recall = 0.7 < 0.80 threshold
        per_crown = self._make_per_crown(["TP"] * 7 + ["FN"] * 3)
        summary = _compute_summary(per_crown, n_total_apices=7)
        assert summary["meets_recall_threshold"] is False

    def test_f1_threshold_ok(self):
        # recall=1.0, precision=1.0 (9 apices inside 9 crowns, no spurious) → f1=1.0
        per_crown = self._make_per_crown(["TP"] * 9)
        summary = _compute_summary(per_crown, n_total_apices=9)
        assert summary["meets_f1_threshold"] is True

    def test_f1_threshold_warning(self):
        # 3 overseg crowns with 3 apices each:
        # recall=1.0, precision=3/9=0.33 → f1≈0.5 < 0.75
        per_crown = [
            {"crown_id": i, "n_apices_inside": 3, "status": "overseg"}
            for i in range(3)
        ]
        summary = _compute_summary(per_crown, n_total_apices=9)
        assert summary["meets_f1_threshold"] is False

    def test_precision_threshold_ok(self):
        # 1 TP crown, 1 apex inside, no overseg → precision = 1.0 ≥ 0.80
        per_crown = self._make_per_crown(["TP"])
        summary = _compute_summary(per_crown, n_total_apices=1)
        assert summary["meets_precision_threshold"] is True

    def test_precision_threshold_warning(self):
        # 2 overseg crowns, 4 apices each → precision = 2/8 = 0.25 < 0.80
        per_crown = [
            {"crown_id": i, "n_apices_inside": 4, "status": "overseg"}
            for i in range(2)
        ]
        summary = _compute_summary(per_crown, n_total_apices=8)
        assert summary["meets_precision_threshold"] is False

    def test_zero_apices(self):
        per_crown = self._make_per_crown(["FN", "FN"])
        summary = _compute_summary(per_crown, n_total_apices=0)
        assert summary["precision"] == pytest.approx(0.0)
        assert summary["recall"] == pytest.approx(0.0)
        assert summary["f1"] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------------

class TestMain:
    def test_writes_report_file(self, tmp_path):
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        _write_segmented_laz(seg / "t.laz", [(0.5, 0.5, 10.0, 1)])
        _make_crown_shp(copa, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        assert report.exists()

    def test_report_structure(self, tmp_path):
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        _write_segmented_laz(seg / "t.laz", [(0.5, 0.5, 10.0, 1)])
        _make_crown_shp(copa, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        data = json.loads(report.read_text())
        assert "status" in data
        assert "summary" in data
        assert "per_crown" in data
        assert data["status"]["overall"] in ("OK", "WARNING")

    def test_status_ok_when_recall_above_threshold(self, tmp_path):
        # 10 crowns, 1 apex each → recall = 1.0, precision = 1.0, f1 = 1.0 → OK
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        points = [(float(i) + 0.5, 0.5, 10.0, i + 1) for i in range(10)]
        _write_segmented_laz(seg / "t.laz", points)
        crowns = [
            Polygon([(float(i), 0), (float(i) + 1, 0), (float(i) + 1, 1), (float(i), 1)])
            for i in range(10)
        ]
        _make_crown_shp(copa, crowns)
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        data = json.loads(report.read_text())
        assert data["status"]["overall"] == "OK"
        assert data["status"]["criteria"]["recall_ok"] is True
        assert data["status"]["criteria"]["precision_ok"] is True
        assert data["status"]["criteria"]["f1_ok"] is True

    def test_status_warning_when_recall_below_threshold(self, tmp_path):
        # apex far outside the only crown → recall = 0 → WARNING
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        _write_segmented_laz(seg / "t.laz", [(100.0, 100.0, 10.0, 1)])
        _make_crown_shp(copa, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        data = json.loads(report.read_text())
        assert data["status"]["overall"] == "WARNING"

    def test_apices_outside_labeled_zone_excluded_from_precision(self, tmp_path):
        # Crown at (0,0)-(1,1); apex_1 inside (TP), apex_2 far outside labeled zone.
        # Without filtering, precision = 1/2 = 0.5.
        # With filtering, only apex_1 is in the labeled zone → precision = 1/1 = 1.0.
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        _write_segmented_laz(seg / "t.laz", [
            (0.5, 0.5, 10.0, 1),     # inside crown
            (999.0, 999.0, 10.0, 2), # far outside labeled zone
        ])
        _make_crown_shp(copa, [Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        data = json.loads(report.read_text())
        assert data["summary"]["n_apices_in_labeled_zone"] == 1
        assert data["summary"]["n_total_apices"] == 2
        assert data["summary"]["precision"] == pytest.approx(1.0)

    def test_dedup_after_filter_preserves_inside_apex(self, tmp_path):
        # A physical tree near the labeled-zone bbox edge appears in two tiles:
        #   tile a: apex at (0.2, 0.5, hag=15.0) — outside bbox (x < 0.7), same 1-m cell as b
        #   tile b: apex at (0.8, 0.5, hag=10.0) — inside bbox + inside crown
        # floor(0.2/1)=0, floor(0.8/1)=0 → same 1-m cell; tile a has higher HAG.
        # With dedup AFTER filter: tile a's apex is removed by bbox filter first,
        # so tile b's apex survives dedup → TP.
        # (Without the fix, global dedup would keep tile a's higher-HAG copy, then
        # the bbox filter would remove it → FN.)
        seg = tmp_path / "seg"
        copa = tmp_path / "copa" / "Copa.shp"
        report = tmp_path / "report.json"
        crown = Polygon([(0.7, 0), (1.7, 0), (1.7, 1), (0.7, 1)])
        _write_segmented_laz(seg / "a.laz", [(0.2, 0.5, 15.0, 1)])  # outside bbox
        _write_segmented_laz(seg / "b.laz", [(0.8, 0.5, 10.0, 1)])  # inside bbox + inside crown
        _make_crown_shp(copa, [crown])
        main(segmented_dir=seg, copa_shp=copa, output_report=report)
        data = json.loads(report.read_text())
        assert data["summary"]["tp"] == 1
        assert data["summary"]["fn"] == 0
