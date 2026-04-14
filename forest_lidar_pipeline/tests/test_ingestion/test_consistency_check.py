"""
Tests for consistency_check.py — per-crown LiDAR consistency checks.
"""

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
cc = importlib.import_module("steps.01_ingestion.consistency_check")

reconcile_ids = cc.reconcile_ids
load_thresholds = cc.load_thresholds
_accumulate_crown_points = cc._accumulate_crown_points
compute_crown_stats = cc.compute_crown_stats
run_consistency_check = cc.run_consistency_check

EPSG = 5346


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_copa(tmp_path: Path, arbol_ids: list, polygons=None) -> Path:
    """Write a Copa shapefile with given Arbol IDs."""
    if polygons is None:
        polygons = [
            Polygon([(4444500 + i * 200, 7514500), (4444600 + i * 200, 7514500),
                     (4444600 + i * 200, 7514600), (4444500 + i * 200, 7514600)])
            for i in range(len(arbol_ids))
        ]
    gdf = gpd.GeoDataFrame(
        {"Arbol": arbol_ids, "geometry": polygons},
        crs=f"EPSG:{EPSG}",
    )
    path = tmp_path / "Copa" / "Copa.shp"
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path)
    return path


def _make_arboles(tmp_path: Path, arbol_ids: list, heights: list | None = None) -> Path:
    """Write an Arboles shapefile with given Arbol IDs and optional heights."""
    n = len(arbol_ids)
    if heights is None:
        heights = [5.0] * n
    pts = [Point(4444550 + i * 200, 7514550) for i in range(n)]
    gdf = gpd.GeoDataFrame(
        {
            "Arbol": arbol_ids,
            "Especie": ["SCLO"] * n,
            "Perimetro": [1.0] * n,
            "Altura": heights,
            "Calidad": ["B"] * n,
            "geometry": pts,
        },
        crs=f"EPSG:{EPSG}",
    )
    path = tmp_path / "Arboles" / "Arboles.shp"
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path)
    return path


def _make_laz(tmp_path: Path, name: str, xs, ys, zs) -> Path:
    """Create a minimal LAZ file with the given point arrays."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = np.array([0.001, 0.001, 0.001])
    header.offsets = np.array([float(np.min(xs)), float(np.min(ys)), 0.0])

    n = len(xs)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x = np.asarray(xs, dtype=np.float64)
    rec.y = np.asarray(ys, dtype=np.float64)
    rec.z = np.asarray(zs, dtype=np.float64)

    path = tmp_path / "tiles" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with laspy.open(str(path), mode="w", header=header) as w:
        w.write_points(rec)
    return path.parent  # return directory


DEFAULT_THRESHOLDS = {
    "min_points_per_crown": 50,
    "min_density_per_crown": 10.0,
    "max_height_diff": 2.0,
}


def _overall_status(report: dict) -> str:
    return report["status"]["dataset"]["overall"]


def _tree_status_counts(report: dict) -> dict:
    return report["status"]["trees"]["counts"]


def _tree_status_percentages(report: dict) -> dict:
    return report["status"]["trees"]["percentages"]


# ---------------------------------------------------------------------------
# Tests: reconcile_ids
# ---------------------------------------------------------------------------

class TestReconcileIds:
    def test_all_matched(self, tmp_path):
        copa = gpd.read_file(_make_copa(tmp_path, [1, 2, 3]))
        arboles = gpd.read_file(_make_arboles(tmp_path, [1, 2, 3]))
        result = reconcile_ids(copa, arboles)
        assert result["matched"] == 3
        assert result["copa_only_ids"] == []
        assert result["arboles_only_ids"] == []

    def test_orphan_in_copa(self, tmp_path):
        copa = gpd.read_file(_make_copa(tmp_path, [1, 2, 99]))
        arboles = gpd.read_file(_make_arboles(tmp_path, [1, 2]))
        result = reconcile_ids(copa, arboles)
        assert result["matched"] == 2
        assert "99" in result["copa_only_ids"]
        assert result["arboles_only_ids"] == []

    def test_orphan_in_arboles(self, tmp_path):
        copa = gpd.read_file(_make_copa(tmp_path, [1, 2]))
        arboles = gpd.read_file(_make_arboles(tmp_path, [1, 2, 99]))
        result = reconcile_ids(copa, arboles)
        assert result["matched"] == 2
        assert result["copa_only_ids"] == []
        assert "99" in result["arboles_only_ids"]

    def test_no_overlap(self, tmp_path):
        copa = gpd.read_file(_make_copa(tmp_path, [1, 2]))
        arboles = gpd.read_file(_make_arboles(tmp_path, [3, 4]))
        result = reconcile_ids(copa, arboles)
        assert result["matched"] == 0
        assert len(result["copa_only_ids"]) == 2
        assert len(result["arboles_only_ids"]) == 2


# ---------------------------------------------------------------------------
# Tests: load_thresholds
# ---------------------------------------------------------------------------

class TestLoadThresholds:
    def test_reads_from_params_yaml(self, tmp_path):
        params_file = tmp_path / "params.yaml"
        params_file.write_text(
            "consistency:\n"
            "  min_points_per_crown: 100\n"
            "  min_density_per_crown: 5.0\n"
            "  max_height_diff: 3.0\n"
        )
        result = load_thresholds(params_file)
        assert result["min_points_per_crown"] == 100
        assert result["min_density_per_crown"] == 5.0
        assert result["max_height_diff"] == 3.0

    def test_falls_back_to_defaults_when_missing(self, tmp_path):
        result = load_thresholds(tmp_path / "nonexistent.yaml")
        assert result["min_points_per_crown"] == cc.DEFAULT_MIN_POINTS
        assert result["min_density_per_crown"] == cc.DEFAULT_MIN_DENSITY
        assert result["max_height_diff"] == cc.DEFAULT_MAX_HEIGHT_DIFF

    def test_falls_back_to_defaults_for_missing_section(self, tmp_path):
        params_file = tmp_path / "params.yaml"
        params_file.write_text("project:\n  name: test\n")
        result = load_thresholds(params_file)
        assert result["min_points_per_crown"] == cc.DEFAULT_MIN_POINTS


# ---------------------------------------------------------------------------
# Tests: _accumulate_crown_points
# ---------------------------------------------------------------------------

class TestAccumulateCrownPoints:
    def _crown_inside_tile(self, tmp_path):
        """Crown polygon entirely inside the tile extent."""
        poly = Polygon([
            (4444510, 7514510), (4444590, 7514510),
            (4444590, 7514590), (4444510, 7514590),
        ])
        copa = gpd.GeoDataFrame({"Arbol": [1], "geometry": [poly]}, crs=f"EPSG:{EPSG}")
        copa_path = tmp_path / "Copa.shp"
        copa.to_file(copa_path)
        return gpd.read_file(copa_path)

    def test_points_inside_crown_are_counted(self, tmp_path):
        copa = self._crown_inside_tile(tmp_path)
        # 200 points inside the crown polygon (X 4444510-4444590, Y 7514510-7514590)
        rng = np.random.default_rng(42)
        xs = rng.uniform(4444515, 4444585, 200)
        ys = rng.uniform(7514515, 7514585, 200)
        zs = rng.uniform(3.0, 8.0, 200)
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", xs, ys, zs)

        result = _accumulate_crown_points(copa, tiles_dir)
        assert result[0]["n"] == 200
        assert len(result[0]["z_vals"]) == 200

    def test_points_outside_crown_not_counted(self, tmp_path):
        copa = self._crown_inside_tile(tmp_path)
        # Points far from crown
        xs = np.array([4446000.0, 4446001.0])
        ys = np.array([7516000.0, 7516001.0])
        zs = np.array([5.0, 5.0])
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", xs, ys, zs)

        result = _accumulate_crown_points(copa, tiles_dir)
        assert result[0]["n"] == 0
        assert result[0]["z_vals"] == []

    def test_empty_tiles_dir(self, tmp_path):
        copa = self._crown_inside_tile(tmp_path)
        tiles_dir = tmp_path / "empty_tiles"
        tiles_dir.mkdir()
        result = _accumulate_crown_points(copa, tiles_dir)
        assert result[0]["n"] == 0


# ---------------------------------------------------------------------------
# Tests: compute_crown_stats
# ---------------------------------------------------------------------------

class TestComputeCrownStats:
    def _setup(self, tmp_path, n_pts, z_vals, labeled_height=5.0):
        poly = Polygon([
            (4444500, 7514500), (4444600, 7514500),
            (4444600, 7514600), (4444500, 7514600),
        ])
        copa = gpd.GeoDataFrame({"Arbol": [1], "geometry": [poly]}, crs=f"EPSG:{EPSG}")
        copa_p = tmp_path / "Copa.shp"
        copa.to_file(copa_p)
        copa = gpd.read_file(copa_p)

        arboles = gpd.GeoDataFrame(
            {"Arbol": [1], "Altura": [labeled_height], "geometry": [Point(4444550, 7514550)]},
            crs=f"EPSG:{EPSG}",
        )
        arb_p = tmp_path / "Arboles.shp"
        arboles.to_file(arb_p)
        arboles = gpd.read_file(arb_p)

        crown_data = {0: {"n": n_pts, "z_vals": z_vals}}
        return copa, arboles, crown_data

    def test_sufficient_points_no_flags(self, tmp_path):
        # 100m×100m polygon (10 000 m²), 200 pts → 0.02 pts/m²
        # Use permissive density + height thresholds calibrated to z spread
        # z spread [0, 5]: relative_height = z_p95 - z_p05 ≈ 4.5; labeled = 4.5
        z_vals = list(np.linspace(0.0, 5.0, 200))
        copa, arboles, crown_data = self._setup(tmp_path, 200, z_vals, labeled_height=4.5)
        thresholds = {**DEFAULT_THRESHOLDS, "min_density_per_crown": 0.01}
        result = compute_crown_stats(copa, arboles, crown_data, thresholds)
        assert result[0]["flags"] == []
        assert result[0]["status"] == "OK"
        assert result[0]["n_points"] == 200

    def test_empty_crown_flagged(self, tmp_path):
        copa, arboles, crown_data = self._setup(tmp_path, 0, [])
        result = compute_crown_stats(copa, arboles, crown_data, DEFAULT_THRESHOLDS)
        assert "empty_crown" in result[0]["flags"]
        assert result[0]["status"] == "ERROR"

    def test_low_density_flagged(self, tmp_path):
        # Crown is 100m×100m = 10000 m², 10 pts → 0.001 pts/m² (well below 10)
        copa, arboles, crown_data = self._setup(
            tmp_path, 60, [5.0] * 60, labeled_height=5.0
        )
        # Force density below threshold by using very large polygon
        large_poly = Polygon([
            (4444000, 7514000), (4445000, 7514000),
            (4445000, 7515000), (4444000, 7515000),
        ])
        copa_large = gpd.GeoDataFrame(
            {"Arbol": [1], "geometry": [large_poly]}, crs=f"EPSG:{EPSG}"
        )
        copa_p = tmp_path / "copa_large.shp"
        copa_large.to_file(copa_p)
        copa_large = gpd.read_file(copa_p)

        result = compute_crown_stats(copa_large, arboles, crown_data, DEFAULT_THRESHOLDS)
        assert "low_density" in result[0]["flags"]
        assert result[0]["status"] == "WARNING"

    def test_height_diff_computed_but_not_flagged(self, tmp_path):
        # height_diff is always informational — height_mismatch is not a flag
        # regardless of how large the difference is (Altura is not total tree height)
        copa, arboles, crown_data = self._setup(
            tmp_path, 200, list(np.linspace(2.0, 12.0, 200)), labeled_height=0.5
        )
        result = compute_crown_stats(copa, arboles, crown_data, DEFAULT_THRESHOLDS)
        assert result[0]["height_diff"] is not None
        assert result[0]["height_diff"] > 0
        assert "height_mismatch" not in result[0]["flags"]

    def test_z_stats_are_computed(self, tmp_path):
        z_vals = list(np.linspace(3.0, 9.0, 100))
        copa, arboles, crown_data = self._setup(
            tmp_path, 100, z_vals, labeled_height=5.0
        )
        result = compute_crown_stats(copa, arboles, crown_data, DEFAULT_THRESHOLDS)
        assert result[0]["z_max"] is not None
        assert result[0]["z_p95"] is not None
        assert result[0]["z_p05"] is not None
        assert result[0]["z_mean"] is not None
        assert result[0]["relative_height_m"] is not None
        assert result[0]["z_max"] >= result[0]["z_p95"] >= result[0]["z_mean"]


# ---------------------------------------------------------------------------
# Tests: run_consistency_check (integration)
# ---------------------------------------------------------------------------

class TestRunConsistencyCheck:
    def _write_params(self, tmp_path, min_pts=50, min_dens=10.0, max_hdiff=2.0):
        p = tmp_path / "params.yaml"
        p.write_text(
            f"consistency:\n"
            f"  min_points_per_crown: {min_pts}\n"
            f"  min_density_per_crown: {min_dens}\n"
            f"  max_height_diff: {max_hdiff}\n"
        )
        return p

    def _build_small_dataset(self, tmp_path, n_pts=300, labeled_height=6.0):
        """Crown 100m×100m centred at (4444550, 7514550) with many interior points."""
        copa_path = _make_copa(
            tmp_path,
            [1],
            [Polygon([(4444500, 7514500), (4444600, 7514500),
                      (4444600, 7514600), (4444500, 7514600)])],
        )
        arboles_path = _make_arboles(tmp_path, [1], [labeled_height])

        rng = np.random.default_rng(7)
        xs = rng.uniform(4444510, 4444590, n_pts)
        ys = rng.uniform(7514510, 7514590, n_pts)
        zs = rng.uniform(4.0, 8.0, n_pts)
        tiles_dir = _make_laz(tmp_path, "tile.laz", xs, ys, zs)

        return copa_path, arboles_path, tiles_dir

    def test_status_ok_with_valid_data(self, tmp_path):
        # 100m×100m polygon (10 000 m²); 500 pts → 0.05 pts/m²
        # Use permissive density + height thresholds so status is OK
        copa, arboles, tiles_dir = self._build_small_dataset(tmp_path, n_pts=500)
        params = self._write_params(tmp_path, min_pts=50, min_dens=0.01, max_hdiff=5.0)
        report = run_consistency_check(copa, arboles, tiles_dir, params)
        assert _overall_status(report) == "OK"
        assert _tree_status_counts(report) == {"OK": 1, "WARNING": 0, "ERROR": 0}
        assert _tree_status_percentages(report) == {"OK": 100.0, "WARNING": 0.0, "ERROR": 0.0}
        assert report["summary"]["n_empty_crowns"] == 0

    def test_status_error_when_empty_crown(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1], [5.0])
        empty_dir = tmp_path / "no_tiles"
        empty_dir.mkdir()
        params = self._write_params(tmp_path)

        report = run_consistency_check(copa_path, arboles_path, empty_dir, params)
        assert _overall_status(report) == "ERROR"
        assert report["per_crown"][0]["status"] == "ERROR"
        assert report["summary"]["n_empty_crowns"] == 1

    def test_report_contains_required_keys(self, tmp_path):
        copa, arboles, tiles_dir = self._build_small_dataset(tmp_path)
        params = self._write_params(tmp_path, min_pts=50, min_dens=1.0)
        report = run_consistency_check(copa, arboles, tiles_dir, params)

        required = {"status", "summary", "thresholds", "per_crown", "issues"}
        assert required.issubset(report.keys())
        assert {"trees", "dataset"}.issubset(report["status"].keys())
        assert {"counts", "percentages"}.issubset(report["status"]["trees"].keys())
        assert {"overall", "reasons"}.issubset(report["status"]["dataset"].keys())

    def test_per_crown_schema(self, tmp_path):
        copa, arboles, tiles_dir = self._build_small_dataset(tmp_path)
        params = self._write_params(tmp_path, min_pts=50, min_dens=1.0)
        report = run_consistency_check(copa, arboles, tiles_dir, params)

        crown = report["per_crown"][0]
        for key in ("arbol_id", "status", "area_m2", "n_points", "density_pts_m2",
                    "z_max", "z_p95", "z_p05", "z_mean", "relative_height_m",
                    "labeled_height", "height_diff", "flags"):
            assert key in crown, f"Missing key: {key}"

    def test_id_reconciliation_in_report(self, tmp_path):
        copa, arboles, tiles_dir = self._build_small_dataset(tmp_path)
        params = self._write_params(tmp_path, min_pts=50, min_dens=1.0)
        report = run_consistency_check(copa, arboles, tiles_dir, params)

        recon = report["summary"]["id_reconciliation"]
        assert recon["matched"] == 1
        assert recon["copa_only_ids"] == []
        assert recon["arboles_only_ids"] == []

    def test_issues_list_populated_on_empty_crown(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1])
        empty_dir = tmp_path / "no_tiles"
        empty_dir.mkdir()
        params = self._write_params(tmp_path)

        report = run_consistency_check(copa_path, arboles_path, empty_dir, params)
        types = [i["type"] for i in report["issues"]]
        assert "empty_crown" in types

    def test_issues_list_populated_on_low_point_count(self, tmp_path):
        # 30 pts inside, min_pts=50 → low_point_count flag + detail in issues
        copa, arboles, tiles_dir = self._build_small_dataset(tmp_path, n_pts=30)
        params = self._write_params(tmp_path, min_pts=50, min_dens=0.001)
        report = run_consistency_check(copa, arboles, tiles_dir, params)
        types = [i["type"] for i in report["issues"]]
        assert "low_point_count" in types
        issue = next(i for i in report["issues"] if i["type"] == "low_point_count")
        assert "30" in issue["detail"]

    def test_overall_warning_when_id_reconciliation_has_orphans(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1, 48], [5.0, 5.0])

        rng = np.random.default_rng(9)
        xs = rng.uniform(4444510, 4444590, 120)
        ys = rng.uniform(7514510, 7514590, 120)
        zs = rng.uniform(4.0, 8.0, 120)
        tiles_dir = _make_laz(tmp_path, "tile.laz", xs, ys, zs)
        params = self._write_params(tmp_path, min_pts=50, min_dens=0.001)

        report = run_consistency_check(copa_path, arboles_path, tiles_dir, params)

        assert _overall_status(report) == "WARNING"
        assert report["per_crown"][0]["status"] == "OK"
        assert _tree_status_counts(report) == {"OK": 1, "WARNING": 0, "ERROR": 0}
        assert report["status"]["dataset"]["reasons"]["n_arboles_only_ids"] == 1
        assert report["summary"]["id_reconciliation"]["arboles_only_ids"] == ["48"]


# ---------------------------------------------------------------------------
# Tests: _copa_id_col edge cases
# ---------------------------------------------------------------------------

class TestCopaIdCol:
    def test_prefers_arbol_column(self, tmp_path):
        poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
        copa = gpd.GeoDataFrame(
            {"Arbol": [1], "id": [1], "geometry": [poly]}, crs="EPSG:5346"
        )
        assert cc._copa_id_col(copa) == "Arbol"

    def test_falls_back_to_id_column(self, tmp_path):
        poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
        copa = gpd.GeoDataFrame(
            {"id": [1], "geometry": [poly]}, crs="EPSG:5346"
        )
        assert cc._copa_id_col(copa) == "id"

    def test_raises_when_no_known_id_column(self, tmp_path):
        poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
        copa = gpd.GeoDataFrame(
            {"unknown_col": [1], "geometry": [poly]}, crs="EPSG:5346"
        )
        with pytest.raises(ValueError, match="neither"):
            cc._copa_id_col(copa)


# ---------------------------------------------------------------------------
# Tests: bbox_mask miss path in _accumulate_crown_points
# ---------------------------------------------------------------------------

class TestAccumulateCrownPointsBboxMiss:
    def test_points_in_bbox_but_outside_polygon(self, tmp_path):
        """STRtree returns candidate crown but no points pass the exact bbox filter."""
        # Crown at (0,0)-(10,10) in a very different coordinate space
        poly = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
        copa = gpd.GeoDataFrame({"Arbol": [1], "geometry": [poly]}, crs="EPSG:5346")
        copa_path = tmp_path / "Copa.shp"
        copa.to_file(copa_path)
        copa = gpd.read_file(copa_path)

        # Points entirely outside bbox of crown (bbox is [0,10]×[0,10])
        xs = np.array([100.0, 101.0, 102.0])
        ys = np.array([100.0, 101.0, 102.0])
        zs = np.array([5.0, 5.0, 5.0])
        tiles_dir = _make_laz(tmp_path, "tile.laz", xs, ys, zs)

        result = _accumulate_crown_points(copa, tiles_dir)
        assert result[0]["n"] == 0
