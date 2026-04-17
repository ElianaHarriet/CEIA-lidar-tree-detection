"""
Tests for classify_ground_vegetation.py — HU2 ground/vegetation classification.

Coverage:
  - load_params: defaults and yaml-driven
  - classify_tile: normal, noise removal, low ground fraction, unexpected classes, empty
  - build_report: aggregation, overall status propagation
"""

import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.02_classification.classify_ground_vegetation")
load_params = _mod.load_params
classify_tile = _mod.classify_tile
build_report = _mod.build_report
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_laz(path: Path, classifications: list[int], z_values: list[float] | None = None):
    """Write a minimal LAZ file with the given classification array."""
    n = len(classifications)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rng = np.random.default_rng(0)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x = rng.uniform(500000, 500100, n)
    rec.y = rng.uniform(4500000, 4500100, n)
    rec.z = np.array(z_values, dtype=np.float64) if z_values is not None else rng.uniform(0, 20, n)
    rec.classification = np.array(classifications, dtype=np.uint8)

    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


_DEFAULT_PARAMS = {
    "ground_class": 2,
    "noise_class": 7,
    "min_ground_fraction": 0.05,
    "expected_classes": [0, 2, 7],
}


# ---------------------------------------------------------------------------
# load_params
# ---------------------------------------------------------------------------

class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "nonexistent.yaml")
        assert params["ground_class"] == 2
        assert params["noise_class"] == 7
        assert params["min_ground_fraction"] == 0.05
        assert set(params["expected_classes"]) == {0, 2, 7}

    def test_reads_values_from_yaml(self, tmp_path):
        cfg = {
            "classification": {
                "ground_class": 2,
                "noise_class": 7,
                "min_ground_fraction": 0.10,
                "expected_classes": [0, 2, 7],
            }
        }
        p = tmp_path / "params.yaml"
        p.write_text(yaml.dump(cfg))

        params = load_params(p)
        assert params["min_ground_fraction"] == 0.10

    def test_falls_back_to_defaults_for_missing_keys(self, tmp_path):
        cfg = {"classification": {}}  # empty section
        p = tmp_path / "params.yaml"
        p.write_text(yaml.dump(cfg))

        params = load_params(p)
        assert params["ground_class"] == 2
        assert params["noise_class"] == 7

    def test_falls_back_to_defaults_for_empty_file(self, tmp_path):
        p = tmp_path / "params.yaml"
        p.write_text("")

        params = load_params(p)

        assert params["ground_class"] == 2
        assert params["noise_class"] == 7
        assert params["min_ground_fraction"] == 0.05


# ---------------------------------------------------------------------------
# classify_tile
# ---------------------------------------------------------------------------

class TestClassifyTile:
    def test_ok_tile_no_flags(self, tmp_path):
        """Tile with only class 0 and class 2 → OK status, no flags."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        # 80 non-ground (0), 20 ground (2)
        _write_laz(inp, [0] * 80 + [2] * 20)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_OK
        assert result["flags"] == []
        assert result["n_ground"] == 20
        assert result["n_non_ground"] == 80
        assert result["n_noise"] == 0
        assert result["n_points_out"] == 100

    def test_noise_points_removed_from_output(self, tmp_path):
        """Class-7 points must not appear in the output tile."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        _write_laz(inp, [0] * 70 + [2] * 20 + [7] * 10)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["n_noise"] == 10
        assert result["n_points_out"] == 90  # 70 + 20

        with laspy.open(out) as f:
            las_out = f.read()
        out_classes = set(np.unique(las_out.classification))
        assert 7 not in out_classes

    def test_low_ground_fraction_raises_warning(self, tmp_path):
        """Fewer than min_ground_fraction ground points → WARNING + flag."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        # 1% ground (below 5% threshold)
        _write_laz(inp, [0] * 99 + [2] * 1)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_WARNING
        assert "low_ground_fraction" in result["flags"]

    def test_unexpected_class_raises_warning(self, tmp_path):
        """A class not in expected_classes should produce a warning flag."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        # Class 5 (high veg) is unexpected in our dataset
        _write_laz(inp, [0] * 60 + [2] * 20 + [5] * 20)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_WARNING
        assert any("unexpected_classes" in f for f in result["flags"])

    def test_empty_tile_returns_error(self, tmp_path):
        """Empty tile (0 points) → ERROR status."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        _write_laz(inp, [])

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert "empty_tile" in result["flags"]
        assert result["n_points_in"] == 0

    def test_empty_tile_removes_stale_output(self, tmp_path):
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        out.parent.mkdir()
        _write_laz(inp, [])
        _write_laz(out, [0, 2, 7])

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert not out.exists()

    def test_output_tile_is_written(self, tmp_path):
        """Output file must exist and be a valid LAZ after processing."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        _write_laz(inp, [0] * 70 + [2] * 30)

        classify_tile(inp, out, _DEFAULT_PARAMS)

        assert out.exists()
        with laspy.open(out) as f:
            las_out = f.read()
        assert len(las_out.points) == 100

    def test_class_counts_in_result(self, tmp_path):
        """class_counts dict must reflect true distribution of the input tile."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        _write_laz(inp, [0] * 50 + [2] * 30 + [7] * 20)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["class_counts"][0] == 50
        assert result["class_counts"][2] == 30
        assert result["class_counts"][7] == 20

    def test_ground_fraction_calculation(self, tmp_path):
        """ground_fraction must be n_ground / n_points_in."""
        inp = tmp_path / "in" / "tile.laz"
        out = tmp_path / "out" / "tile.laz"
        inp.parent.mkdir()
        _write_laz(inp, [0] * 75 + [2] * 25)

        result = classify_tile(inp, out, _DEFAULT_PARAMS)

        assert result["ground_fraction"] == pytest.approx(0.25, abs=1e-3)


# ---------------------------------------------------------------------------
# build_report
# ---------------------------------------------------------------------------

class TestBuildReport:
    def _tile_result(self, status, n_in, n_out, n_ground, n_non_ground, n_noise, frac):
        return {
            "file": "tile.laz",
            "status": status,
            "flags": [],
            "class_counts": {},
            "n_points_in": n_in,
            "n_points_out": n_out,
            "n_ground": n_ground,
            "n_non_ground": n_non_ground,
            "n_noise": n_noise,
            "ground_fraction": frac,
        }

    def test_all_ok_tiles_report_ok(self):
        results = [
            self._tile_result(STATUS_OK, 100, 90, 20, 70, 10, 0.20),
            self._tile_result(STATUS_OK, 200, 180, 40, 140, 20, 0.20),
        ]
        report = build_report(results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_OK
        assert report["status"]["tiles"]["ok"] == 2
        assert report["status"]["tiles"]["warning"] == 0

    def test_one_warning_tile_elevates_overall(self):
        results = [
            self._tile_result(STATUS_OK, 100, 90, 20, 70, 10, 0.20),
            self._tile_result(STATUS_WARNING, 100, 90, 1, 89, 10, 0.01),
        ]
        report = build_report(results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_WARNING

    def test_one_error_tile_elevates_overall_to_error(self):
        results = [
            self._tile_result(STATUS_OK, 100, 90, 20, 70, 10, 0.20),
            self._tile_result(STATUS_WARNING, 100, 90, 1, 89, 10, 0.01),
            self._tile_result(STATUS_ERROR, 0, 0, 0, 0, 0, 0.0),
        ]
        report = build_report(results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR

    def test_summary_totals_are_correct(self):
        results = [
            self._tile_result(STATUS_OK, 100, 90, 20, 70, 10, 0.20),
            self._tile_result(STATUS_OK, 200, 180, 40, 140, 20, 0.20),
        ]
        report = build_report(results, _DEFAULT_PARAMS)
        s = report["summary"]
        assert s["total_points_in"] == 300
        assert s["total_points_out"] == 270
        assert s["total_ground"] == 60
        assert s["total_non_ground"] == 210
        assert s["total_noise_removed"] == 30
        assert s["ground_fraction_overall"] == pytest.approx(0.20, abs=1e-3)

    def test_classification_scheme_keys_present(self):
        report = build_report([], _DEFAULT_PARAMS)
        scheme = report["classification_scheme"]
        assert "ground_class" in scheme
        assert "noise_class" in scheme
        assert "reported_non_ground_definition" in scheme
        assert "source" in scheme
        assert scheme["source"] == "provider_assigned"

    def test_per_tile_list_preserved(self):
        results = [
            self._tile_result(STATUS_OK, 100, 90, 20, 70, 10, 0.20),
            self._tile_result(STATUS_WARNING, 100, 95, 3, 92, 5, 0.03),
        ]
        report = build_report(results, _DEFAULT_PARAMS)
        assert len(report["per_tile"]) == 2


class TestMain:
    def test_main_exits_non_zero_when_report_has_errors(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "cleaned_tiles"
        output_dir = tmp_path / "classified_tiles"
        report_path = tmp_path / "classification_report.json"
        tile_path = input_dir / "tile.laz"
        input_dir.mkdir()
        _write_laz(tile_path, [])

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1
        assert report_path.exists()
