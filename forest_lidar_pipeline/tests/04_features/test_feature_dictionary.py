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

    EXTENDED_KEYS = [
        # Vegetation indices
        "gli", "vari", "exg", "exgr", "ndi", "tgi", "rgbvi", "veg",
        # Normalized RGB
        "r_norm", "g_norm", "b_norm", "brightness",
        "saturation_mean", "saturation_std",
        # Spectral texture
        "skew_r", "skew_g", "skew_b",
        "kurt_r", "kurt_g", "kurt_b",
        "range_r", "range_g", "range_b",
        "corr_rg", "corr_rb", "corr_gb",
        # Apex RGB
        "apex_r", "apex_g", "apex_b",
        # Vertical RGB
        "upper_r", "upper_g", "upper_b",
        "lower_r", "lower_g", "lower_b",
        "gradient_r", "gradient_g", "gradient_b",
        # Sunlit/shaded
        "sunlit_fraction",
        "sunlit_r_mean", "sunlit_g_mean", "sunlit_b_mean",
        "shaded_r_mean", "shaded_g_mean", "shaded_b_mean",
        # Spectral-structural correlations
        "corr_hag_r", "corr_hag_g", "corr_hag_b",
        "corr_intensity_r", "corr_intensity_g", "corr_intensity_b",
        # Crown base
        "crown_base_height", "ground_fraction_under_crown",
        # Scan
        "intensity_corrected_mean",
    ]

    ALL_RGB_KEYS = RGB_KEYS + EXTENDED_KEYS

    def test_rgb_keys_present(self):
        for key in self.ALL_RGB_KEYS:
            assert key in fd.FEATURE_DEFINITIONS, f"Missing: {key}"

    def test_rgb_keys_have_unit(self):
        for key in self.ALL_RGB_KEYS:
            entry = fd.FEATURE_DEFINITIONS[key]
            assert "unit" in entry, f"Missing unit for {key}"

    def test_rgb_keys_have_range(self):
        for key in self.ALL_RGB_KEYS:
            entry = fd.FEATURE_DEFINITIONS[key]
            assert "range" in entry, f"Missing range for {key}"
