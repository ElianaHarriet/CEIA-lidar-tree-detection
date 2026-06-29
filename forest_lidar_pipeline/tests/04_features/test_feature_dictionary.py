from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


_spec = importlib.util.spec_from_file_location(
    "feature_dictionary",
    Path(__file__).resolve().parents[2]
    / "steps" / "07_features" / "feature_dictionary.py",
)
fd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fd)


class TestRgbFeatureDefinitions:
    """RGB features must exist in FEATURE_DEFINITIONS with correct metadata."""

    RGB_KEYS = [
        "mean_r", "mean_g", "mean_b",
        "std_r", "std_g", "std_b",
        "median_r", "median_g", "median_b",
        "p10_r", "p10_g", "p10_b",
        "p25_r", "p25_g", "p25_b",
        "p50_r", "p50_g", "p50_b",
        "p75_r", "p75_g", "p75_b",
        "p90_r", "p90_g", "p90_b",
        "p95_r", "p95_g", "p95_b",
        "ratio_rg", "ratio_rb", "ratio_gb",
    ]

    def test_rgb_keys_present(self):
        for key in self.RGB_KEYS:
            assert key in fd.FEATURE_DEFINITIONS, f"Missing: {key}"

    def test_rgb_keys_have_unit(self):
        for key in self.RGB_KEYS:
            entry = fd.FEATURE_DEFINITIONS[key]
            assert "unit" in entry, f"Missing unit for {key}"
            assert entry["unit"] in ("8-bit (0-255)", "dimensionless"), \
                f"Unexpected unit for {key}: {entry['unit']}"

    def test_rgb_keys_have_range(self):
        for key in self.RGB_KEYS:
            entry = fd.FEATURE_DEFINITIONS[key]
            assert "range" in entry, f"Missing range for {key}"
