"""Tests for generate_dtm.py stage."""

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.04_rasterization.generate_dtm")
load_params = _mod.load_params
generate_dtm_tile = _mod.generate_dtm_tile
build_report = _mod.build_report
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR

_DEFAULT_PARAMS = {
    "resolution_m": 2.0,
    "interpolation_method": "tin",
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "ground_class": 2,
    "min_ground_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def _write_laz(path: Path, classifications: list[int], z_values: list[float] | None = None):
    """Write a small LAZ file with classification and Z values."""
    n = len(classifications)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    if n > 0:
        rng = np.random.default_rng(7)
        rec.x = rng.uniform(500000, 500040, n)
        rec.y = rng.uniform(4500000, 4500040, n)
        rec.z = np.array(z_values, dtype=np.float64) if z_values is not None else rng.uniform(0, 20, n)
        rec.classification = np.array(classifications, dtype=np.uint8)

    path.parent.mkdir(parents=True, exist_ok=True)
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "missing.yaml")
        assert params["resolution_m"] == 2.0
        assert params["interpolation_method"] == "tin"
        assert params["ground_class"] == 2

    def test_reads_rasterization_section(self, tmp_path):
        cfg = {
            "rasterization": {
                "resolution_m": 5.0,
                "interpolation_method": "tin",
                "crs": "EPSG:5346",
                "nodata_value": -32768,
                "min_ground_points_per_tile": 7,
                "min_coverage_warning_pct": 25.0,
            },
            "classification": {
                "ground_class": 6,
            },
        }
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg), encoding="utf-8")

        params = load_params(params_file)

        assert params["resolution_m"] == 5.0
        assert params["ground_class"] == 6
        assert params["min_ground_points_per_tile"] == 7


class TestGenerateDtmTile:
    def test_tile_without_ground_points_returns_warning(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dtm.tif"
        _write_laz(input_path, [5] * 100)

        result = generate_dtm_tile(input_path, output_path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_WARNING
        assert "no_ground_points" in result["flags"]
        assert not output_path.exists()

    def test_valid_ground_tile_writes_dtm(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dtm.tif"
        classes = [2] * 80 + [5] * 40
        z = list(np.linspace(10.0, 15.0, len(classes)))
        _write_laz(input_path, classes, z)

        params = dict(_DEFAULT_PARAMS)
        params["min_ground_points_per_tile"] = 3
        params["min_coverage_warning_pct"] = 0.0

        result = generate_dtm_tile(input_path, output_path, params)

        assert result["status"] == STATUS_OK
        assert output_path.exists()
        assert result["dtm_min"] is not None
        assert result["dtm_max"] is not None


class TestBuildReport:
    def test_error_in_any_tile_elevates_overall(self):
        tile_results = [
            {"file": "a.laz", "status": STATUS_OK, "flags": [], "n_points": 10, "n_ground": 5, "dtm_min": 1.0, "dtm_max": 2.0, "coverage_pct": 100.0},
            {"file": "b.laz", "status": STATUS_ERROR, "flags": ["tin_failed"], "n_points": 10, "n_ground": 5, "dtm_min": None, "dtm_max": None, "coverage_pct": 0.0},
        ]

        report = build_report(tile_results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR
        assert report["status"]["tiles"]["error"] == 1


class TestMain:
    def test_main_exits_non_zero_when_overall_error(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "dtm"
        report_path = tmp_path / "dtm_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(input_dir / "tile_001.laz", [])

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1
        assert report_path.exists()
