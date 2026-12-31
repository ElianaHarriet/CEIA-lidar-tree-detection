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
should_force_normalization = _mod._should_force_normalization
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
        classifications = np.array([2, 2, 2, 2, 2, 2], dtype=np.uint8)
        params = {
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        }

        detected, metrics = detect_already_normalized(
            z_values=z,
            classifications=classifications,
            ground_class=2,
            params=params,
        )

        assert detected is True
        assert metrics["abs_p95"] <= 1.5

    def test_detects_tile_as_not_normalized_when_dispersion_is_high(self):
        z = np.array([0.0, 2.0, 7.0, 14.0, 20.0], dtype=np.float64)
        classifications = np.array([2, 2, 2, 2, 2], dtype=np.uint8)
        params = {
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        }

        detected, metrics = detect_already_normalized(
            z_values=z,
            classifications=classifications,
            ground_class=2,
            params=params,
        )

        assert detected is False
        assert metrics["z_std"] > 2.0

    def test_uses_only_ground_class_ignores_tall_trees(self):
        """
        REGRESSION DT-01: función debe filtrar solo clase 2 antes de calcular percentiles.

        Setup: suelo normalizado (clase 2, z≈0) + árboles altos (clase 5, z=50-100m)
        - Con ALL Z:    abs_p95 ≈ 95m → detected=False (INCORRECTO)
        - Con ground-only: abs_p95 ≈ 0.3m → detected=True  (CORRECTO)
        """
        z_ground = [-0.2, 0.0, 0.1, 0.2, 0.3, 0.1]
        z_trees = [50.0, 65.0, 78.0, 90.0, 100.0]
        z_all = np.array(z_ground + z_trees, dtype=np.float64)
        classifications = np.array([2, 2, 2, 2, 2, 2, 5, 5, 5, 5, 5], dtype=np.uint8)

        params = {
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        }

        detected, metrics = detect_already_normalized(
            z_values=z_all,
            classifications=classifications,
            ground_class=2,
            params=params,
        )

        assert detected is True, (
            f"Debe detectar como normalizado usando solo clase 2, "
            f"pero got detected={detected}, abs_p95={metrics.get('abs_p95')}"
        )
        assert metrics["abs_p95"] <= 1.5
        assert metrics["z_std"] <= 2.0
        assert metrics["n_ground"] == 6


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

    def test_autodetect_n_ground_present_when_autodetect_runs(self, tmp_path, monkeypatch):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(
            input_path,
            classifications=[2, 2, 2, 2],
            z_values=[0.0, 0.1, -0.1, 0.2],
        )
        monkeypatch.setattr(_mod, "_run_pdal_hag", lambda *a, **kw: None)
        result = normalize_tile(input_path, output_path, dict(_DEFAULT_PARAMS))
        assert "autodetect_n_ground" in result
        assert result["autodetect_n_ground"] == 4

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


class TestDetectAlreadyNormalizedEdgeCases:
    def test_empty_array_returns_not_detected(self):
        z = np.array([], dtype=np.float64)
        classifications = np.array([], dtype=np.uint8)
        params = {"autodetect_abs_hag_p95_max": 1.5, "autodetect_z_std_max": 2.0}
        detected, metrics = detect_already_normalized(
            z_values=z,
            classifications=classifications,
            ground_class=2,
            params=params,
        )
        assert detected is False
        assert metrics["abs_p95"] is None
        assert metrics["z_std"] is None

    def test_mismatched_shapes_raises_value_error(self):
        z = np.array([0.0, 0.1, 0.2], dtype=np.float64)
        classifications = np.array([2, 2], dtype=np.uint8)  # length mismatch
        params = {"autodetect_abs_hag_p95_max": 1.5, "autodetect_z_std_max": 2.0}
        with pytest.raises(ValueError, match="matching first-dimension lengths"):
            detect_already_normalized(
                z_values=z,
                classifications=classifications,
                ground_class=2,
                params=params,
            )


class TestNormalizeTileAdditional:
    def test_empty_tile_returns_error(self, tmp_path):
        input_path = tmp_path / "in" / "empty.laz"
        output_path = tmp_path / "out" / "empty.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(input_path, [])

        result = normalize_tile(input_path, output_path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert "empty_tile" in result["flags"]
        assert not output_path.exists()

    def test_passthrough_when_normalize_height_false(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(input_path, [2, 0, 0], z_values=[10.0, 15.0, 12.0])

        params = dict(_DEFAULT_PARAMS, normalize_height=False)
        result = normalize_tile(input_path, output_path, params)

        assert result["status"] == STATUS_OK
        assert "normalization_disabled" in result["flags"]
        assert output_path.exists()

    def test_pdal_error_returns_error_status(self, tmp_path, monkeypatch):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(input_path, [2, 0, 0], z_values=[10.0, 15.0, 12.0])

        def _fail_pdal(*args, **kwargs):
            raise RuntimeError("PDAL failed")

        monkeypatch.setattr(_mod, "_run_pdal_hag", _fail_pdal)
        params = dict(_DEFAULT_PARAMS, auto_detect_normalized_baseline=False)

        result = normalize_tile(input_path, output_path, params)

        assert result["status"] == STATUS_ERROR
        assert "pdal_failed" in result["flags"]
        assert not output_path.exists()

    def test_pdal_called_when_autodetect_disabled(self, tmp_path, monkeypatch):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(input_path, [2, 0, 0], z_values=[10.0, 15.0, 12.0])

        called = {"pdal": False}

        def _fake_pdal(inp, out, neighbors):
            called["pdal"] = True
            import shutil
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(inp, out)

        monkeypatch.setattr(_mod, "_run_pdal_hag", _fake_pdal)

        # No mock for laspy.open — output file is a copy without HeightAboveGround,
        # which triggers the missing_hag_dimension branch (also covers those lines)
        params = dict(_DEFAULT_PARAMS, auto_detect_normalized_baseline=False)
        result = normalize_tile(input_path, output_path, params)

        assert called["pdal"] is True
        # Output is copy of input (no HeightAboveGround) → missing_hag_dimension branch
        assert "missing_hag_dimension" in result["flags"]
        assert result["status"] == STATUS_ERROR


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

    def test_main_success_path_writes_report(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "normalized_tiles"
        report_path = tmp_path / "normalization_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(
            input_dir / "tile_001.laz",
            [2, 0, 0],
            z_values=[0.2, 0.5, 0.8],
        )

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        params = dict(_DEFAULT_PARAMS, auto_detect_normalized_baseline=True)
        monkeypatch.setattr(_mod, "load_params", lambda *_: params)

        main()

        assert report_path.exists()
        import json
        report = json.loads(report_path.read_text())
        assert report["status"]["overall"] in (STATUS_OK, STATUS_WARNING)
        assert report["status"]["tiles"]["total"] == 1

    def test_main_forces_pdal_for_all_when_baseline_has_needs_normalization(self, tmp_path, monkeypatch):
        """When baseline report has tiles_needs_normalization > 0, all tiles must use PDAL (no autodetect)."""
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "normalized_tiles"
        report_path = tmp_path / "normalization_report.json"
        baseline_path = tmp_path / "ground_baseline_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(input_dir / "tile_001.laz", [2, 0, 0], z_values=[0.1, 0.2, 0.3])

        import json
        baseline_path.write_text(json.dumps({
            "summary": {"tiles_needs_normalization": 1, "tiles_already_normalized": 0}
        }))

        captured_params = {}

        def _fake_normalize_tile(input_path, output_path, params):
            captured_params.update(params)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(input_path, output_path)
            return {"file": input_path.name, "status": STATUS_OK, "flags": [], "n_points": 3, "hag_min": 0.0, "hag_max": 0.3, "autodetect_abs_p95": None, "autodetect_z_std": None}

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "BASELINE_REPORT_PATH", baseline_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS, auto_detect_normalized_baseline=True))
        monkeypatch.setattr(_mod, "normalize_tile", _fake_normalize_tile)

        main()

        assert captured_params["auto_detect_normalized_baseline"] is False

    def test_main_keeps_autodetect_when_all_baseline_already_normalized(self, tmp_path, monkeypatch):
        """When baseline shows all already_normalized, autodetect is preserved."""
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "normalized_tiles"
        report_path = tmp_path / "normalization_report.json"
        baseline_path = tmp_path / "ground_baseline_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(input_dir / "tile_001.laz", [2, 0, 0], z_values=[0.1, 0.2, 0.3])

        import json
        baseline_path.write_text(json.dumps({
            "summary": {"tiles_needs_normalization": 0, "tiles_already_normalized": 1}
        }))

        captured_params = {}

        def _fake_normalize_tile(input_path, output_path, params):
            captured_params.update(params)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(input_path, output_path)
            return {"file": input_path.name, "status": STATUS_OK, "flags": [], "n_points": 3, "hag_min": None, "hag_max": None, "autodetect_abs_p95": None, "autodetect_z_std": None}

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "BASELINE_REPORT_PATH", baseline_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS, auto_detect_normalized_baseline=True))
        monkeypatch.setattr(_mod, "normalize_tile", _fake_normalize_tile)

        main()

        assert captured_params["auto_detect_normalized_baseline"] is True

    def test_autodetect_log_includes_ground_class_and_metrics(self, tmp_path, monkeypatch, caplog):
        """DT-01: log debe mencionar ground_class y métricas para trazabilidad."""
        import logging
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile.laz"
        input_path.parent.mkdir(parents=True)
        _write_laz(
            input_path,
            classifications=[2, 2, 2, 2, 2, 2],
            z_values=[0.0, 0.1, -0.1, 0.2, 0.0, 0.1],
        )
        monkeypatch.setattr(_mod, "_run_pdal_hag", lambda *a, **kw: None)
        with caplog.at_level(logging.INFO):
            result = normalize_tile(input_path, output_path, dict(_DEFAULT_PARAMS))
        assert result["status"] == STATUS_OK
        assert "already_normalized_autodetected" in result["flags"]
        assert any("ground_class" in record.message for record in caplog.records), (
            "Log must mention ground_class for DT-01 traceability"
        )


class TestShouldForceNormalization:
    def test_returns_true_when_any_tile_needs_normalization(self, tmp_path):
        import json
        report_path = tmp_path / "baseline.json"
        report_path.write_text(json.dumps({
            "summary": {"tiles_needs_normalization": 3, "tiles_already_normalized": 51}
        }))

        assert should_force_normalization(report_path) is True

    def test_returns_false_when_all_already_normalized(self, tmp_path):
        import json
        report_path = tmp_path / "baseline.json"
        report_path.write_text(json.dumps({
            "summary": {"tiles_needs_normalization": 0, "tiles_already_normalized": 54}
        }))

        assert should_force_normalization(report_path) is False

    def test_returns_false_when_report_missing(self, tmp_path):
        missing = tmp_path / "no_such_file.json"
        assert should_force_normalization(missing) is False

    def test_exits_with_clear_message_when_report_has_invalid_json(self, tmp_path):
        report_path = tmp_path / "baseline.json"
        report_path.write_text("{invalid json")

        with pytest.raises(SystemExit, match="Invalid baseline report"):
            should_force_normalization(report_path)

    def test_exits_with_clear_message_when_tiles_needs_normalization_is_not_numeric(self, tmp_path):
        import json

        report_path = tmp_path / "baseline.json"
        report_path.write_text(json.dumps({
            "summary": {"tiles_needs_normalization": None}
        }))

        with pytest.raises(SystemExit, match="Invalid baseline report"):
            should_force_normalization(report_path)


class TestClassifiedTilesSelfHeal:
    """main() regenerates classified_tiles via classify when the dir is empty.

    Trampa: cleanup_classified borra los tiles, classify_ground_veg se salta
    en DVC (reports deterministas) y normalize re-ejecuta → sin este heal
    falla con "No input tiles found".
    """

    def test_main_runs_classify_when_input_dir_is_empty(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        report_path = tmp_path / "normalization_report.json"
        input_dir.mkdir(parents=True)

        called = {"n": 0}

        def _fake_heal():
            called["n"] += 1
            _write_laz(
                input_dir / "tile_001.laz",
                [2, 0, 0],
                z_values=[0.2, 0.5, 0.8],
            )

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", tmp_path / "normalized_tiles")
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))
        monkeypatch.setattr(_mod, "_ensure_classified_tiles", _fake_heal)

        main()

        assert called["n"] == 1
        assert report_path.exists()

    def test_main_still_fails_clearly_when_heal_produces_no_tiles(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"  # nunca se crea
        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", tmp_path / "normalized_tiles")
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", tmp_path / "normalization_report.json")
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))
        monkeypatch.setattr(_mod, "_ensure_classified_tiles", lambda: None)

        with pytest.raises(SystemExit, match="No input tiles found"):
            main()

    def test_ensure_classified_tiles_runs_classify_script(self, monkeypatch):
        seen = {}

        class _Completed:
            returncode = 0

        def _fake_run(cmd, **kwargs):
            seen["cmd"] = cmd
            return _Completed()

        monkeypatch.setattr(_mod.subprocess, "run", _fake_run)

        _mod._ensure_classified_tiles()

        assert seen["cmd"][0] == sys.executable
        assert str(_mod.CLASSIFY_SCRIPT) in seen["cmd"][1]

    def test_ensure_classified_tiles_raises_when_classify_fails(self, monkeypatch):
        class _Completed:
            returncode = 1

        monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **kw: _Completed())

        with pytest.raises(RuntimeError, match="classify_ground_vegetation.py failed"):
            _mod._ensure_classified_tiles()
