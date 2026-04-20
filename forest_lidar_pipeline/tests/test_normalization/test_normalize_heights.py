"""
Tests for normalize_heights.py (HU3): point-wise height normalization.

Coverage:
  - load_params: defaults and yaml-driven config
  - normalize_tile: error handling when ground points are missing
  - build_report: overall status propagation and summary fields
  - main: exits non-zero when any tile fails
"""

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.03_normalization.normalize_heights")
load_params = _mod.load_params
normalize_tile = _mod.normalize_tile
build_report = _mod.build_report
detect_already_normalized = _mod._detect_already_normalized
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR

_DEFAULT_PARAMS = {
    "normalize_height": True,
    "hag_neighbors": 8,
    "ground_class": 2,
    "hag_min_warning_threshold": -2.5,
    "auto_detect_normalized_baseline": True,
    "autodetect_abs_hag_p95_max": 1.5,
    "autodetect_z_std_max": 2.0,
}


def _write_laz(path: Path, classifications: list[int], z_values: list[float] | None = None):
    """Write a minimal LAZ file with classification and Z values."""
    n = len(classifications)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rng = np.random.default_rng(1)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x = rng.uniform(500000, 500100, n)
    rec.y = rng.uniform(4500000, 4500100, n)
    rec.z = np.array(z_values, dtype=np.float64) if z_values is not None else rng.uniform(0, 20, n)
    rec.classification = np.array(classifications, dtype=np.uint8)

    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "missing.yaml")
        assert params["normalize_height"] is True
        assert params["hag_neighbors"] == 8
        assert params["ground_class"] == 2
        assert params["hag_min_warning_threshold"] == -2.5
        assert params["auto_detect_normalized_baseline"] is True
        assert params["autodetect_abs_hag_p95_max"] == 1.5
        assert params["autodetect_z_std_max"] == 2.0

    def test_reads_preprocess_section(self, tmp_path):
        cfg = {
            "preprocess": {
                "normalize_height": False,
                "hag_neighbors": 12,
                "hag_min_warning_threshold": -0.8,
                "auto_detect_normalized_baseline": False,
                "autodetect_abs_hag_p95_max": 3.0,
                "autodetect_z_std_max": 4.0,
            },
            "classification": {
                "ground_class": 2,
            },
        }
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg))

        params = load_params(params_file)

        assert params["normalize_height"] is False
        assert params["hag_neighbors"] == 12
        assert params["ground_class"] == 2
        assert params["hag_min_warning_threshold"] == -0.8
        assert params["auto_detect_normalized_baseline"] is False
        assert params["autodetect_abs_hag_p95_max"] == 3.0
        assert params["autodetect_z_std_max"] == 4.0


class TestDetectAlreadyNormalized:
    def test_detects_tile_as_already_normalized(self):
        z = np.array([-0.2, 0.1, 0.4, 1.1, 1.4, 0.0], dtype=np.float64)
        params = {
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        }

        detected, metrics = detect_already_normalized(z, params)

        assert detected is True
        assert metrics["abs_p95"] <= 1.5

    def test_detects_tile_as_not_normalized_when_dispersion_is_high(self):
        z = np.array([0.0, 2.0, 7.0, 14.0, 20.0], dtype=np.float64)
        params = {
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        }

        detected, metrics = detect_already_normalized(z, params)

        assert detected is False
        assert metrics["z_std"] > 2.0


class TestNormalizeTile:
    def test_tile_without_ground_points_returns_warning(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(input_path, [0] * 100)

        result = normalize_tile(input_path, output_path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_WARNING
        assert "no_ground_points" in result["flags"]
        assert not output_path.exists()

    def test_normalize_tile_skips_pdal_when_autodetect_says_already_normalized(self, tmp_path, monkeypatch):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(
            input_path,
            [2, 2, 2, 0, 0, 0],
            z_values=[0.0, 0.3, 0.8, 0.1, 0.6, 1.1],
        )

        called = {"pdal": False}

        def _fake_run(*args, **kwargs):
            called["pdal"] = True

        monkeypatch.setattr(_mod, "_run_pdal_hag", _fake_run)

        result = normalize_tile(input_path, output_path, dict(_DEFAULT_PARAMS))

        assert result["status"] == STATUS_OK
        assert "already_normalized_autodetected" in result["flags"]
        assert called["pdal"] is False
        assert output_path.exists()


class TestBuildReport:
    def test_error_in_any_tile_elevates_overall_to_error(self):
        tile_results = [
            {
                "file": "tile_ok.laz",
                "status": STATUS_OK,
                "flags": [],
                "n_points": 100,
                "hag_min": 0.0,
                "hag_max": 4.2,
            },
            {
                "file": "tile_error.laz",
                "status": STATUS_ERROR,
                "flags": ["pdal_failed"],
                "n_points": 80,
                "hag_min": None,
                "hag_max": None,
            },
        ]

        report = build_report(tile_results, _DEFAULT_PARAMS)

        assert report["status"]["overall"] == STATUS_ERROR
        assert report["status"]["tiles"]["error"] == 1

    def test_hag_outlier_below_threshold_elevates_to_warning(self):
        tile_results = [
            {
                "file": "tile_ok.laz",
                "status": STATUS_OK,
                "flags": [],
                "n_points": 100,
                "hag_min": -2.6,
                "hag_max": 8.4,
            }
        ]

        report = build_report(tile_results, _DEFAULT_PARAMS)

        assert report["status"]["overall"] == STATUS_WARNING
        assert report["status"]["tiles"]["warning"] == 1
        assert "hag_min_below_threshold" in report["per_tile"][0]["flags"]

    def test_build_report_counts_autodetected_tiles(self):
        tile_results = [
            {
                "file": "tile_a.laz",
                "status": STATUS_OK,
                "flags": ["already_normalized_autodetected"],
                "n_points": 42,
                "hag_min": None,
                "hag_max": None,
            }
        ]

        report = build_report(tile_results, dict(_DEFAULT_PARAMS))

        assert report["summary"]["tiles_autodetected_normalized"] == 1

    def test_hag_outlier_warning_only_applies_when_hag_exists(self):
        tile_results = [
            {
                "file": "tile_auto.laz",
                "status": STATUS_OK,
                "flags": ["already_normalized_autodetected"],
                "n_points": 10,
                "hag_min": None,
                "hag_max": None,
            }
        ]

        report = build_report(tile_results, dict(_DEFAULT_PARAMS))

        assert report["status"]["overall"] == STATUS_OK


class TestMain:
    def test_main_exits_non_zero_when_overall_error(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "normalized_tiles"
        report_path = tmp_path / "normalization_report.json"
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
