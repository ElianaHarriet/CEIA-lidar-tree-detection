"""Tests for generate_dsm.py stage."""

import importlib
import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.04_rasterization.generate_dsm")
load_params = _mod.load_params
generate_dsm_tile = _mod.generate_dsm_tile
build_report = _mod.build_report
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR

_DEFAULT_PARAMS = {
    "resolution_m": 2.0,
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "dsm_gap_fill": True,
    "dsm_min_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def _write_laz(path: Path, n: int, z_values: list[float] | None = None):
    """Write a small LAZ file with N points and optional Z values."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    if n > 0:
        rng = np.random.default_rng(42)
        rec.x = rng.uniform(500000, 500040, n)
        rec.y = rng.uniform(4500000, 4500040, n)
        rec.z = (
            np.array(z_values, dtype=np.float64)
            if z_values is not None
            else rng.uniform(0, 25, n)
        )
        rec.classification = np.zeros(n, dtype=np.uint8)

    path.parent.mkdir(parents=True, exist_ok=True)
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "missing.yaml")
        assert params["resolution_m"] == 2.0
        assert params["dsm_gap_fill"] is True
        assert params["dsm_min_points_per_tile"] == 10

    def test_reads_rasterization_section(self, tmp_path):
        cfg = {
            "rasterization": {
                "resolution_m": 5.0,
                "dsm_gap_fill": False,
                "dsm_min_points_per_tile": 20,
                "min_coverage_warning_pct": 30.0,
            },
        }
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg), encoding="utf-8")

        params = load_params(params_file)

        assert params["resolution_m"] == 5.0
        assert params["dsm_gap_fill"] is False
        assert params["dsm_min_points_per_tile"] == 20


class TestGenerateDsmTile:
    def test_empty_tile_returns_error(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 0)

        result = generate_dsm_tile(input_path, output_path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert "empty_tile" in result["flags"]
        assert not output_path.exists()

    def test_sparse_tile_returns_warning(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 3, z_values=[1.0, 2.0, 3.0])

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 10

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["status"] == STATUS_WARNING
        assert "sparse_points" in result["flags"]

    def test_valid_tile_writes_dsm(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 200)

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 3
        params["min_coverage_warning_pct"] = 0.0

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["status"] == STATUS_OK
        assert output_path.exists()
        assert result["dsm_min"] is not None
        assert result["dsm_max"] is not None
        assert result["dsm_max"] >= result["dsm_min"]

    def test_dsm_max_captures_highest_point(self, tmp_path):
        """DSM should capture max Z, not interpolate like DTM."""
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        z_vals = [5.0] * 50 + [25.0] * 10 + [10.0] * 40
        _write_laz(input_path, 100, z_values=z_vals)

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 3
        params["min_coverage_warning_pct"] = 0.0

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["dsm_max"] >= 24.0


class TestBuildReport:
    def test_error_in_any_tile_elevates_overall(self):
        tile_results = [
            {"file": "a.laz", "status": STATUS_OK, "flags": [], "n_points": 100,
             "dsm_min": 1.0, "dsm_max": 25.0, "coverage_pct": 100.0},
            {"file": "b.laz", "status": STATUS_ERROR, "flags": ["empty_tile"], "n_points": 0,
             "dsm_min": None, "dsm_max": None, "coverage_pct": 0.0},
        ]

        report = build_report(tile_results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR
        assert report["status"]["tiles"]["error"] == 1


class TestMain:
    def test_main_exits_non_zero_on_error(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "dsm"
        report_path = tmp_path / "dsm_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(input_dir / "tile_001.laz", 0)

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1
        assert report_path.exists()
