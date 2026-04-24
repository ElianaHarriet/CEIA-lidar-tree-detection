"""
Tests for check_ground_baseline.py (HU2): per-tile ground Z baseline audit.

Coverage:
  - load_params: defaults and yaml-driven config
  - analyze_tile_baseline: ground stats, decision logic, edge cases
  - build_report: overall status propagation and summary fields
  - main: exits non-zero on error; writes report on success
"""

import importlib
import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.03_normalization.check_ground_baseline")
load_params = _mod.load_params
analyze_tile_baseline = _mod.analyze_tile_baseline
build_report = _mod.build_report
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR

_DEFAULT_PARAMS = {
    "ground_class": 2,
    "autodetect_abs_hag_p95_max": 1.5,
    "autodetect_z_std_max": 2.0,
}


def _write_laz(path: Path, classifications: list[int], z_values: list[float] | None = None):
    """Write a minimal LAZ file with given classifications and Z values."""
    n = len(classifications)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rng = np.random.default_rng(42)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    if n > 0:
        rec.x = rng.uniform(500000, 500100, n)
        rec.y = rng.uniform(4500000, 4500100, n)
        rec.z = np.array(z_values, dtype=np.float64) if z_values is not None else rng.uniform(0, 20, n)
        rec.classification = np.array(classifications, dtype=np.uint8)

    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


# ---------------------------------------------------------------------------
# TestLoadParams
# ---------------------------------------------------------------------------


class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "missing.yaml")
        assert params["ground_class"] == 2
        assert params["autodetect_abs_hag_p95_max"] == 1.5
        assert params["autodetect_z_std_max"] == 2.0

    def test_reads_preprocess_and_classification_sections(self, tmp_path):
        cfg = {
            "preprocess": {
                "autodetect_abs_hag_p95_max": 3.0,
                "autodetect_z_std_max": 4.5,
            },
            "classification": {
                "ground_class": 2,
            },
        }
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg))

        params = load_params(params_file)

        assert params["ground_class"] == 2
        assert params["autodetect_abs_hag_p95_max"] == 3.0
        assert params["autodetect_z_std_max"] == 4.5

    def test_partial_yaml_falls_back_to_defaults(self, tmp_path):
        cfg = {"preprocess": {}}
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg))

        params = load_params(params_file)

        assert params["ground_class"] == 2
        assert params["autodetect_abs_hag_p95_max"] == 1.5
        assert params["autodetect_z_std_max"] == 2.0


# ---------------------------------------------------------------------------
# TestAnalyzeTileBaseline
# ---------------------------------------------------------------------------


class TestAnalyzeTileBaseline:
    def test_computes_ground_stats_correctly(self, tmp_path):
        ground_z = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
        veg_z = [5.0, 8.0, 12.0]
        classifications = [2] * len(ground_z) + [5] * len(veg_z)
        z_values = ground_z + veg_z

        path = tmp_path / "tile.laz"
        _write_laz(path, classifications, z_values)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_OK
        assert result["n_points_total"] == 9
        assert result["n_ground"] == 6
        assert abs(result["ground_fraction"] - 6 / 9) < 1e-6
        assert result["z_median"] is not None
        assert result["z_std"] is not None
        assert result["z_p5"] is not None
        assert result["z_p50"] is not None
        assert result["z_p95"] is not None
        assert result["z_p99"] is not None
        assert result["abs_z_p95"] is not None

    def test_decision_already_normalized_when_both_thresholds_met(self, tmp_path):
        # abs_z_p95 ≤ 1.5 AND z_std ≤ 2.0
        ground_z = [-0.2, 0.0, 0.1, 0.3, 0.5, 0.8, 1.0, 1.2]
        classifications = [2] * len(ground_z)
        path = tmp_path / "tile_norm.laz"
        _write_laz(path, classifications, ground_z)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["decision"] == "already_normalized"
        assert result["justification"] is not None
        assert "≤" in result["justification"]
        assert "abs_z_p95" in result["justification"]
        assert "z_std" in result["justification"]

    def test_decision_needs_normalization_when_abs_z_p95_exceeds_threshold(self, tmp_path):
        # abs_z_p95 > 1.5 → needs_normalization
        ground_z = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0]
        classifications = [2] * len(ground_z)
        path = tmp_path / "tile_notnorm.laz"
        _write_laz(path, classifications, ground_z)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["decision"] == "needs_normalization"
        assert result["justification"] is not None
        assert "abs_z_p95" in result["justification"]
        assert ">" in result["justification"]

    def test_decision_needs_normalization_when_z_std_exceeds_threshold(self, tmp_path):
        # High std (disperse terrain): z_std > 2.0
        ground_z = [0.0, 0.0, 5.0, 5.0, 10.0, 10.0]
        classifications = [2] * len(ground_z)
        path = tmp_path / "tile_highstd.laz"
        _write_laz(path, classifications, ground_z)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["decision"] == "needs_normalization"
        assert result["justification"] is not None
        assert "z_std" in result["justification"]
        assert ">" in result["justification"]

    def test_decision_no_ground_points_when_no_ground_class(self, tmp_path):
        classifications = [0, 5, 5, 0]
        z_values = [3.0, 8.0, 12.0, 2.0]
        path = tmp_path / "tile_no_ground.laz"
        _write_laz(path, classifications, z_values)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_WARNING
        assert "no_ground_points" in result["flags"]
        assert result["decision"] == "no_ground_points"
        assert result["z_median"] is None
        assert result["n_ground"] == 0
        assert result["justification"] == "no ground-class points found in tile"

    def test_empty_tile_returns_error(self, tmp_path):
        path = tmp_path / "empty.laz"
        _write_laz(path, [])

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert "empty_tile" in result["flags"]
        assert result["decision"] == "empty_tile"
        assert result["justification"] == "tile has 0 points"

    def test_result_contains_required_keys(self, tmp_path):
        path = tmp_path / "tile.laz"
        _write_laz(path, [2, 2, 0], [0.1, 0.3, 5.0])

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        required_keys = {
            "file", "status", "flags",
            "n_points_total", "n_ground", "ground_fraction",
            "z_median", "z_std", "z_p5", "z_p50", "z_p95", "z_p99",
            "abs_z_p95", "decision", "justification",
        }
        assert required_keys.issubset(result.keys())

    def test_custom_ground_class_is_respected(self, tmp_path):
        # Class 8 as ground, not class 2
        classifications = [8, 8, 0, 5]
        z_values = [0.1, 0.2, 10.0, 15.0]
        path = tmp_path / "tile_class8.laz"
        _write_laz(path, classifications, z_values)

        params = dict(_DEFAULT_PARAMS, ground_class=8)
        result = analyze_tile_baseline(path, params)

        assert result["n_ground"] == 2
        assert result["status"] != STATUS_ERROR

    def test_abs_z_p95_uses_absolute_value(self, tmp_path):
        # Negative Z ground (e.g. absolute height below sea level)
        ground_z = [-10.0, -9.0, -8.0, -8.5, -9.5, -10.0]
        classifications = [2] * len(ground_z)
        path = tmp_path / "tile_neg.laz"
        _write_laz(path, classifications, ground_z)

        result = analyze_tile_baseline(path, _DEFAULT_PARAMS)

        # abs_z_p95 should be based on |z|, so ~10.0
        assert result["abs_z_p95"] is not None
        assert result["abs_z_p95"] > 5.0


# ---------------------------------------------------------------------------
# TestBuildReport
# ---------------------------------------------------------------------------


class TestBuildReport:
    def _make_tile_ok(self, fname="tile_ok.laz"):
        return {
            "file": fname,
            "status": STATUS_OK,
            "flags": [],
            "n_points_total": 100,
            "n_ground": 60,
            "ground_fraction": 0.6,
            "z_median": 0.2,
            "z_std": 0.4,
            "z_p5": -0.1,
            "z_p50": 0.2,
            "z_p95": 0.9,
            "z_p99": 1.2,
            "abs_z_p95": 0.9,
            "decision": "already_normalized",
        }

    def _make_tile_warning(self, fname="tile_warn.laz"):
        return {
            "file": fname,
            "status": STATUS_WARNING,
            "flags": ["no_ground_points"],
            "n_points_total": 50,
            "n_ground": 0,
            "ground_fraction": 0.0,
            "z_median": None,
            "z_std": None,
            "z_p5": None,
            "z_p50": None,
            "z_p95": None,
            "z_p99": None,
            "abs_z_p95": None,
            "decision": "no_ground_points",
        }

    def _make_tile_error(self, fname="tile_err.laz"):
        return {
            "file": fname,
            "status": STATUS_ERROR,
            "flags": ["empty_tile"],
            "n_points_total": 0,
            "n_ground": 0,
            "ground_fraction": 0.0,
            "z_median": None,
            "z_std": None,
            "z_p5": None,
            "z_p50": None,
            "z_p95": None,
            "z_p99": None,
            "abs_z_p95": None,
            "decision": "empty_tile",
        }

    def test_all_ok_report_is_ok(self):
        report = build_report([self._make_tile_ok()], _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_OK
        assert report["status"]["tiles"]["ok"] == 1
        assert report["status"]["tiles"]["warning"] == 0
        assert report["status"]["tiles"]["error"] == 0

    def test_any_warning_elevates_overall_to_warning(self):
        tiles = [self._make_tile_ok(), self._make_tile_warning()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_WARNING

    def test_any_error_elevates_overall_to_error(self):
        tiles = [self._make_tile_ok(), self._make_tile_error()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR

    def test_error_takes_precedence_over_warning(self):
        tiles = [self._make_tile_warning(), self._make_tile_error()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR

    def test_summary_counts_already_normalized(self):
        tiles = [self._make_tile_ok("a.laz"), self._make_tile_ok("b.laz")]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["summary"]["tiles_already_normalized"] == 2

    def test_summary_counts_needs_normalization(self):
        tile = self._make_tile_ok()
        tile["decision"] = "needs_normalization"
        report = build_report([tile], _DEFAULT_PARAMS)
        assert report["summary"]["tiles_needs_normalization"] == 1

    def test_summary_counts_no_ground(self):
        tiles = [self._make_tile_warning()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["summary"]["tiles_no_ground"] == 1

    def test_summary_does_not_count_empty_tiles_as_no_ground(self):
        tiles = [self._make_tile_warning(), self._make_tile_error()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["summary"]["tiles_no_ground"] == 1

    def test_summary_includes_thresholds(self):
        report = build_report([self._make_tile_ok()], _DEFAULT_PARAMS)
        assert report["summary"]["abs_hag_p95_threshold"] == _DEFAULT_PARAMS["autodetect_abs_hag_p95_max"]
        assert report["summary"]["z_std_threshold"] == _DEFAULT_PARAMS["autodetect_z_std_max"]

    def test_per_tile_is_in_report(self):
        tiles = [self._make_tile_ok()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert "per_tile" in report
        assert len(report["per_tile"]) == 1

    def test_summary_total_points(self):
        tiles = [self._make_tile_ok("a.laz"), self._make_tile_ok("b.laz")]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["summary"]["total_points"] == 200

    def test_summary_total_ground_points(self):
        tiles = [self._make_tile_ok()]
        report = build_report(tiles, _DEFAULT_PARAMS)
        assert report["summary"]["total_ground_points"] == 60


# ---------------------------------------------------------------------------
# TestMain
# ---------------------------------------------------------------------------


class TestMain:
    def test_main_exits_nonzero_when_no_tiles(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        input_dir.mkdir(parents=True)
        report_path = tmp_path / "ground_baseline_report.json"

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1

    def test_main_writes_report_on_success(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        input_dir.mkdir(parents=True)
        report_path = tmp_path / "ground_baseline_report.json"

        # One tile with ground points that look already normalized
        _write_laz(input_dir / "tile_001.laz", [2, 2, 0], [0.1, 0.3, 5.0])

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        main()

        assert report_path.exists()
        report = json.loads(report_path.read_text())
        assert report["status"]["tiles"]["total"] == 1
        assert report["status"]["overall"] in (STATUS_OK, STATUS_WARNING)

    def test_main_exits_nonzero_when_overall_error(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        input_dir.mkdir(parents=True)
        report_path = tmp_path / "ground_baseline_report.json"

        # Empty tile → ERROR
        _write_laz(input_dir / "tile_empty.laz", [])

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1
        assert report_path.exists()

    def test_main_report_contains_per_tile(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        input_dir.mkdir(parents=True)
        report_path = tmp_path / "ground_baseline_report.json"

        _write_laz(input_dir / "tile_001.laz", [2, 2, 0], [0.1, 0.3, 5.0])
        _write_laz(input_dir / "tile_002.laz", [2, 0, 0], [0.2, 8.0, 12.0])

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        main()

        report = json.loads(report_path.read_text())
        assert len(report["per_tile"]) == 2
