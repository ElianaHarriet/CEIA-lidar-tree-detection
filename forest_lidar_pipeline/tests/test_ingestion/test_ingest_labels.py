"""
Tests for ingest_labels.py — CRS validation and spatial overlap checks.
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import pytest
from shapely.geometry import Point, Polygon

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
import importlib
ingest_module = importlib.import_module("steps.01_ingestion.ingest_labels")
validate_and_report = ingest_module.validate_and_report
_check_crs = ingest_module._check_crs
_bounds_overlap = ingest_module._bounds_overlap
_las_bounds = ingest_module._las_bounds


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

EPSG = 5346


def _make_gdf(geoms, crs_epsg: int, extra_cols: dict | None = None) -> gpd.GeoDataFrame:
    data = {"geometry": geoms}
    if extra_cols:
        data.update(extra_cols)
    return gpd.GeoDataFrame(data, crs=f"EPSG:{crs_epsg}")


@pytest.fixture
def copa_shp(tmp_path) -> Path:
    """Small crown polygon inside LAS bounds."""
    poly = Polygon([
        (4444500, 7514500), (4444600, 7514500),
        (4444600, 7514600), (4444500, 7514600),
    ])
    gdf = _make_gdf([poly], EPSG)
    path = tmp_path / "Copa" / "Copa.shp"
    path.parent.mkdir()
    gdf.to_file(path)
    return path


@pytest.fixture
def arboles_shp(tmp_path) -> Path:
    """Tree points inside LAS bounds with required columns."""
    pts = [Point(4444550, 7514550), Point(4444560, 7514560)]
    gdf = _make_gdf(
        pts, EPSG,
        extra_cols={
            "Arbol": [1, 2],
            "Especie": ["SCLO", "CAPA"],
            "Perimetro": [1.2, 1.5],
            "Altura": [5.0, 6.0],
            "Calidad": ["B", "B"],
        },
    )
    path = tmp_path / "Arboles" / "Arboles.shp"
    path.parent.mkdir()
    gdf.to_file(path)
    return path


@pytest.fixture
def las_file(tmp_path) -> Path:
    """Minimal LAS covering 4444222-4445034 X / 7514359-7515041 Y."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [4444222, 7514359, 0]

    n = 100
    rng = np.random.default_rng(0)
    x = rng.uniform(4444222, 4445034, n)
    y = rng.uniform(7514359, 7515041, n)
    z = rng.uniform(0, 20, n)

    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x, rec.y, rec.z = x, y, z

    path = tmp_path / "raw" / "test.las"
    path.parent.mkdir()
    with laspy.open(path, mode="w", header=header) as w:
        w.write_points(rec)
    return path


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

class TestCheckCrs:
    def test_matching_crs_returns_none(self, arboles_shp):
        gdf = gpd.read_file(arboles_shp)
        assert _check_crs(gdf, "Arboles", f"EPSG:{EPSG}") is None

    def test_mismatched_crs_returns_error_string(self, arboles_shp):
        gdf = gpd.read_file(arboles_shp).to_crs("EPSG:4326")
        result = _check_crs(gdf, "Arboles", f"EPSG:{EPSG}")
        assert result is not None
        assert "EPSG:4326" in result
        assert f"EPSG:{EPSG}" in result


class TestBoundsOverlap:
    def test_overlap_returns_true(self, copa_shp):
        gdf = gpd.read_file(copa_shp)
        bounds = {"x_min": 4444000, "x_max": 4445200,
                  "y_min": 7514000, "y_max": 7515200}
        assert _bounds_overlap(bounds, gdf) is True

    def test_no_overlap_returns_false(self, copa_shp):
        gdf = gpd.read_file(copa_shp)
        bounds = {"x_min": 0, "x_max": 100, "y_min": 0, "y_max": 100}
        assert _bounds_overlap(bounds, gdf) is False


class TestLasBounds:
    def test_returns_correct_bounds(self, las_file):
        b = _las_bounds(las_file)
        assert b["x_min"] < b["x_max"]
        assert b["y_min"] < b["y_max"]
        assert set(b.keys()) == {"x_min", "x_max", "y_min", "y_max"}


# ---------------------------------------------------------------------------
# Integration tests: validate_and_report
# ---------------------------------------------------------------------------

class TestValidateAndReport:
    def test_ok_status_when_all_valid(self, copa_shp, arboles_shp, las_file):
        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=arboles_shp,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        assert report["status"] == "OK"
        assert report["errors"] == []

    def test_crs_mismatch_adds_error(self, copa_shp, arboles_shp, las_file, tmp_path):
        # Reproject arboles to wrong CRS and save
        arb = gpd.read_file(arboles_shp).to_crs("EPSG:4326")
        bad_path = tmp_path / "Arboles_bad" / "Arboles.shp"
        bad_path.parent.mkdir()
        arb.to_file(bad_path)

        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=bad_path,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        assert report["status"] == "ERROR"
        assert any("Arboles" in e for e in report["errors"])

    def test_no_spatial_overlap_adds_error(self, arboles_shp, las_file, tmp_path):
        # Copa far away from LAS
        poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
        gdf = _make_gdf([poly], EPSG)
        copa_far = tmp_path / "CopaFar" / "Copa.shp"
        copa_far.parent.mkdir()
        gdf.to_file(copa_far)

        report = validate_and_report(
            copa_path=copa_far,
            arboles_path=arboles_shp,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        assert report["status"] == "ERROR"
        assert any("Copa" in e for e in report["errors"])

    def test_no_las_files_adds_error(self, copa_shp, arboles_shp, tmp_path):
        empty_dir = tmp_path / "empty_raw"
        empty_dir.mkdir()
        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=arboles_shp,
            raw_dir=empty_dir,
            expected_crs=f"EPSG:{EPSG}",
        )
        assert report["status"] == "ERROR"
        assert any("No LAS" in e for e in report["errors"])

    def test_report_structure(self, copa_shp, arboles_shp, las_file):
        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=arboles_shp,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        assert "crs" in report
        assert "copa" in report
        assert "arboles" in report
        assert "las_bounds" in report
        assert report["copa"]["n_polygons"] == 1
        assert report["arboles"]["n_trees"] == 2

    def test_species_counts_populated(self, copa_shp, arboles_shp, las_file):
        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=arboles_shp,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        sc = report["arboles"]["species_counts"]
        assert "SCLO" in sc
        assert "CAPA" in sc

    def test_numeric_stats_populated(self, copa_shp, arboles_shp, las_file):
        report = validate_and_report(
            copa_path=copa_shp,
            arboles_path=arboles_shp,
            raw_dir=las_file.parent,
            expected_crs=f"EPSG:{EPSG}",
        )
        stats = report["arboles"]["numeric_stats"]
        assert "Perimetro" in stats
        assert "Altura" in stats
        assert stats["Perimetro"]["n"] == 2


# ---------------------------------------------------------------------------
# main() integration
# ---------------------------------------------------------------------------

class TestIngestLabelsMain:
    def test_main_writes_report(self, copa_shp, arboles_shp, las_file, tmp_path, monkeypatch):
        # Patch module-level constants
        monkeypatch.setattr(ingest_module, "COPA_PATH", copa_shp)
        monkeypatch.setattr(ingest_module, "ARBOLES_PATH", arboles_shp)
        monkeypatch.setattr(ingest_module, "RAW_DIR", las_file.parent)
        out = tmp_path / "report.json"
        monkeypatch.setattr(ingest_module, "OUTPUT_PATH", out)

        ingest_module.main()

        assert out.exists()
        with open(out) as f:
            data = json.load(f)
        assert data["status"] == "OK"

    def test_main_exits_on_error(self, copa_shp, arboles_shp, tmp_path, monkeypatch):
        empty_raw = tmp_path / "empty"
        empty_raw.mkdir()
        out_dir = tmp_path / "reports"
        out_dir.mkdir()
        monkeypatch.setattr(ingest_module, "COPA_PATH", copa_shp)
        monkeypatch.setattr(ingest_module, "ARBOLES_PATH", arboles_shp)
        monkeypatch.setattr(ingest_module, "RAW_DIR", empty_raw)
        monkeypatch.setattr(ingest_module, "OUTPUT_PATH", out_dir / "r.json")

        with pytest.raises(SystemExit) as exc:
            ingest_module.main()
        assert exc.value.code == 1
