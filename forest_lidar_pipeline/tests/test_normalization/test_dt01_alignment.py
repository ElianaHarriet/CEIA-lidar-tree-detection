"""
Integration tests for DT-01: check_ground_baseline and normalize_heights
must agree on baseline detection when both use ground-only (class 2) data.
"""
import importlib
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_baseline_mod = importlib.import_module("steps.03_normalization.check_ground_baseline")
_normalize_mod = importlib.import_module("steps.03_normalization.normalize_heights")

analyze_tile_baseline = _baseline_mod.analyze_tile_baseline
detect_already_normalized = _normalize_mod._detect_already_normalized

_PARAMS = {
    "ground_class": 2,
    "autodetect_abs_hag_p95_max": 1.5,
    "autodetect_z_std_max": 2.0,
}


def _write_laz(path: Path, classifications: list[int], z_values: list[float]):
    n = len(classifications)
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]
    rng = np.random.default_rng(99)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x = rng.uniform(500000, 500100, n)
    rec.y = rng.uniform(4500000, 4500100, n)
    rec.z = np.array(z_values, dtype=np.float64)
    rec.classification = np.array(classifications, dtype=np.uint8)
    with laspy.open(path, mode="w", header=header) as w:
        w.write_points(rec)


class TestDT01Alignment:
    def test_both_agree_normalized_tile(self, tmp_path):
        laz = tmp_path / "tile.laz"
        _write_laz(laz, [2, 2, 2, 2], [0.0, 0.1, -0.1, 0.2])

        baseline = analyze_tile_baseline(laz, _PARAMS)
        las = laspy.read(laz)
        detected, _ = detect_already_normalized(
            z_values=np.asarray(las.z, dtype=np.float64),
            classifications=np.asarray(las.classification),
            ground_class=2,
            params=_PARAMS,
        )

        assert baseline["decision"] == "already_normalized"
        assert detected is True

    def test_both_agree_needs_normalization(self, tmp_path):
        laz = tmp_path / "tile.laz"
        _write_laz(laz, [2, 2, 2, 2], [2.5, 3.0, 2.8, 3.2])

        baseline = analyze_tile_baseline(laz, _PARAMS)
        las = laspy.read(laz)
        detected, _ = detect_already_normalized(
            z_values=np.asarray(las.z, dtype=np.float64),
            classifications=np.asarray(las.classification),
            ground_class=2,
            params=_PARAMS,
        )

        assert baseline["decision"] == "needs_normalization"
        assert detected is False

    def test_tall_trees_do_not_affect_decision(self, tmp_path):
        """REGRESSION DT-01: árboles altos no deben cambiar la decisión de normalización."""
        laz = tmp_path / "tile.laz"
        classifications = [2, 2, 2, 5, 5, 5]
        z_values = [0.0, 0.1, -0.05, 50.0, 80.0, 100.0]
        _write_laz(laz, classifications, z_values)

        baseline = analyze_tile_baseline(laz, _PARAMS)
        las = laspy.read(laz)
        detected, _ = detect_already_normalized(
            z_values=np.asarray(las.z, dtype=np.float64),
            classifications=np.asarray(las.classification),
            ground_class=2,
            params=_PARAMS,
        )

        assert baseline["decision"] == "already_normalized"
        assert detected is True
