"""Tests for steps/05_segmentation/report_utils.py"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.report_utils")
_compute_stats = _mod._compute_stats
_compute_height_classes = _mod._compute_height_classes
_compute_point_count_classes = _mod._compute_point_count_classes
_relative_or_str = _mod._relative_or_str


class TestComputeStats:
    def test_returns_zeros_for_empty_array(self):
        result = _compute_stats(np.array([]))
        assert result["count"] == 0
        assert result["min"] == 0.0
        assert result["max"] == 0.0
        assert result["mean"] == 0.0
        assert result["sum"] == 0.0

    def test_single_value(self):
        result = _compute_stats(np.array([5.0]))
        assert result["count"] == 1
        assert result["min"] == 5.0
        assert result["max"] == 5.0
        assert result["mean"] == 5.0
        assert result["std"] == 0.0

    def test_multiple_values(self):
        result = _compute_stats(np.array([1.0, 2.0, 3.0, 4.0, 5.0]))
        assert result["count"] == 5
        assert result["min"] == 1.0
        assert result["max"] == 5.0
        assert result["mean"] == 3.0
        assert result["sum"] == 15.0

    def test_values_rounded_to_3_decimals(self):
        result = _compute_stats(np.array([1.0, 2.0]))
        assert result["mean"] == 1.5
        assert isinstance(result["mean"], float)

    def test_percentiles_present(self):
        result = _compute_stats(np.arange(100.0))
        assert "p05" in result
        assert "p25" in result
        assert "p75" in result
        assert "p95" in result
        assert result["p05"] < result["p25"] < result["p75"] < result["p95"]


class TestComputeHeightClasses:
    def test_empty_array_returns_all_zeros(self):
        result = _compute_height_classes(np.array([]))
        assert result == {"lt_5m": 0, "5_to_10m": 0, "10_to_15m": 0, "15_to_20m": 0, "gte_20m": 0}

    def test_single_bucket_each(self):
        heights = np.array([2.0, 7.0, 12.0, 17.0, 25.0])
        result = _compute_height_classes(heights)
        assert result["lt_5m"] == 1
        assert result["5_to_10m"] == 1
        assert result["10_to_15m"] == 1
        assert result["15_to_20m"] == 1
        assert result["gte_20m"] == 1

    def test_boundary_values_in_correct_bucket(self):
        heights = np.array([5.0, 10.0, 15.0, 20.0])
        result = _compute_height_classes(heights)
        assert result["lt_5m"] == 0
        assert result["5_to_10m"] == 1
        assert result["10_to_15m"] == 1
        assert result["15_to_20m"] == 1
        assert result["gte_20m"] == 1

    def test_all_below_5m(self):
        heights = np.array([1.0, 2.0, 3.0])
        result = _compute_height_classes(heights)
        assert result["lt_5m"] == 3
        assert sum(v for k, v in result.items() if k != "lt_5m") == 0


class TestComputePointCountClasses:
    def test_empty_array_returns_all_zeros(self):
        result = _compute_point_count_classes(np.array([]))
        assert result == {"1_to_5": 0, "6_to_20": 0, "21_to_50": 0, "gt_50": 0}

    def test_single_bucket_each(self):
        counts = np.array([3, 10, 30, 100])
        result = _compute_point_count_classes(counts)
        assert result["1_to_5"] == 1
        assert result["6_to_20"] == 1
        assert result["21_to_50"] == 1
        assert result["gt_50"] == 1

    def test_boundary_values(self):
        counts = np.array([1, 5, 6, 20, 21, 50, 51])
        result = _compute_point_count_classes(counts)
        assert result["1_to_5"] == 2
        assert result["6_to_20"] == 2
        assert result["21_to_50"] == 2
        assert result["gt_50"] == 1


class TestRelativeOrStr:
    def test_returns_relative_when_inside_base(self, tmp_path):
        base = tmp_path
        path = tmp_path / "a" / "b.txt"
        result = _relative_or_str(path, base)
        assert result == "a/b.txt"

    def test_returns_absolute_when_outside_base(self, tmp_path):
        base = tmp_path / "subdir"
        path = tmp_path / "other" / "file.txt"
        result = _relative_or_str(path, base)
        assert result == str(path)
