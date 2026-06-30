"""Unit tests for feature computation functions (HU5)."""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import importlib.util

spec = importlib.util.spec_from_file_location(
    "feature_computations",
    Path(__file__).parent.parent.parent / "steps" / "07_features" / "feature_computations.py",
)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _cylinder_points(radius, height, density=10, noise=0.0):
    n = int(density * math.pi * radius ** 2 * height)
    theta = np.random.uniform(0, 2 * math.pi, n)
    r = np.sqrt(np.random.uniform(0, radius ** 2, n))
    x = r * np.cos(theta)
    y = r * np.sin(theta)
    hag = np.random.uniform(0, height, n)
    if noise > 0:
        x += np.random.normal(0, noise, n)
        y += np.random.normal(0, noise, n)
    return x, y, hag


def _cone_points(radius, height, density=10):
    n = int(density * (1 / 3) * math.pi * radius ** 2 * height)
    theta = np.random.uniform(0, 2 * math.pi, n)
    hag = np.random.uniform(0, height, n)
    max_r = radius * (1 - hag / height)
    r = np.sqrt(np.random.uniform(0, max_r ** 2))
    x = r * np.cos(theta)
    y = r * np.sin(theta)
    return x, y, hag


# ── Volume tests ──────────────────────────────────────────────────────────────

class TestCrownVolumeVoxel:
    def test_cylinder_approximate(self):
        r, h = 2.0, 10.0
        expected = math.pi * r ** 2 * h
        x, y, hag = _cylinder_points(r, h, density=20)
        vol = fc.compute_crown_volume_voxel(x, y, hag, voxel_size=0.5)
        assert abs(vol - expected) / expected < 0.15

    def test_cone_approximate(self):
        r, h = 3.0, 15.0
        expected = (1 / 3) * math.pi * r ** 2 * h
        x, y, hag = _cone_points(r, h, density=20)
        vol = fc.compute_crown_volume_voxel(x, y, hag, voxel_size=0.5)
        assert abs(vol - expected) / expected < 0.20

    def test_tiny_tree_single_voxel(self):
        x = np.array([0.1, 0.2, 0.15])
        y = np.array([0.1, 0.2, 0.15])
        hag = np.array([1.0, 1.1, 1.05])
        vol = fc.compute_crown_volume_voxel(x, y, hag, voxel_size=0.5)
        assert vol > 0

    def test_empty(self):
        vol = fc.compute_crown_volume_voxel(np.array([]), np.array([]), np.array([]))
        assert vol == 0.0


# ── Height percentiles tests ─────────────────────────────────────────────────

class TestHeightPercentiles:
    def test_known_values(self):
        hag = np.arange(0, 100, dtype=np.float64)
        pcts = fc.compute_height_percentiles(hag, [25, 50, 75])
        assert pcts["h_p25"] == pytest.approx(24.75, abs=0.5)
        assert pcts["h_p50"] == pytest.approx(49.5, abs=0.5)
        assert pcts["h_p75"] == pytest.approx(74.25, abs=0.5)

    def test_default_percentiles(self):
        hag = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=np.float64)
        pcts = fc.compute_height_percentiles(hag)
        assert set(pcts.keys()) == {"h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95"}

    def test_empty(self):
        pcts = fc.compute_height_percentiles(np.array([]))
        assert all(math.isnan(v) for v in pcts.values())


# ── Vertical stats tests ─────────────────────────────────────────────────────

class TestVerticalStats:
    def test_normal_distribution(self):
        np.random.seed(42)
        hag = np.random.normal(loc=10, scale=2, size=1000)
        stats = fc.compute_vertical_stats(hag)
        assert stats["h_mean"] == pytest.approx(10.0, abs=0.2)
        assert stats["h_std"] == pytest.approx(2.0, abs=0.1)

    def test_empty(self):
        stats = fc.compute_vertical_stats(np.array([]))
        assert all(math.isnan(v) for v in stats.values())

    def test_constant(self):
        hag = np.full(100, 5.0)
        stats = fc.compute_vertical_stats(hag)
        assert stats["h_std"] == 0.0
        assert stats["h_cv"] == 0.0
        assert math.isnan(stats["h_skew"])
        assert math.isnan(stats["h_kurt"])


# ── HW ratio tests ───────────────────────────────────────────────────────────

class TestHWRatio:
    def test_slender_tree(self):
        assert fc.compute_hw_ratio(20.0, 16.0) == pytest.approx(5.0)

    def test_stocky_tree(self):
        assert fc.compute_hw_ratio(10.0, 100.0) == pytest.approx(1.0)

    def test_invalid(self):
        assert math.isnan(fc.compute_hw_ratio(0, 10))
        assert math.isnan(fc.compute_hw_ratio(10, 0))


# ── Elongation tests ─────────────────────────────────────────────────────────

class TestElongation:
    def test_circle(self):
        theta = np.linspace(0, 2 * math.pi, 100)
        e = fc.compute_elongation(np.cos(theta), np.sin(theta))
        assert e == pytest.approx(1.0, abs=0.05)

    def test_ellipse(self):
        theta = np.linspace(0, 2 * math.pi, 100)
        e = fc.compute_elongation(2 * np.cos(theta), np.sin(theta))
        assert e == pytest.approx(2.0, abs=0.1)

    def test_few_points(self):
        assert math.isnan(fc.compute_elongation(np.array([0, 1]), np.array([0, 1])))


# ── Solidity tests ───────────────────────────────────────────────────────────

class TestSolidity:
    def test_square(self):
        x = np.array([0, 1, 1, 0, 0.5], dtype=np.float64)
        y = np.array([0, 0, 1, 1, 0.5], dtype=np.float64)
        s = fc.compute_solidity(x, y, crown_area_m2=1.0)
        assert s == pytest.approx(1.0, abs=0.01)

    def test_few_points(self):
        assert math.isnan(fc.compute_solidity(np.array([0, 1]), np.array([0, 1]), 1.0))


# ── Crown asymmetry tests ─────────────────────────────────────────────────────

class TestCrownAsymmetry:
    def test_symmetric_cloud(self):
        np.random.seed(0)
        theta = np.random.uniform(0, 2 * math.pi, 500)
        r = np.sqrt(np.random.uniform(0, 1, 500))
        x = r * np.cos(theta)
        y = r * np.sin(theta)
        asym = fc.compute_crown_asymmetry(x, y)
        assert asym == pytest.approx(0.0, abs=0.15)

    def test_asymmetric_cloud(self):
        x = np.array([1, 1, 1, 2, 1, 10, 10, 10], dtype=np.float64)
        y = np.array([1, 2, 3, 2, 1, 1, 2, 3], dtype=np.float64)
        asym = fc.compute_crown_asymmetry(x, y)
        assert asym > 0.1

    def test_few_points(self):
        assert math.isnan(
            fc.compute_crown_asymmetry(np.array([0, 1]), np.array([0, 1]))
        )

    def test_empty(self):
        assert math.isnan(
            fc.compute_crown_asymmetry(np.array([]), np.array([]))
        )

    def test_square_grid_symmetric(self):
        xs, ys = np.meshgrid(np.linspace(-2, 2, 10), np.linspace(-2, 2, 10))
        asym = fc.compute_crown_asymmetry(xs.ravel(), ys.ravel())
        assert asym == pytest.approx(0.0, abs=0.05)


# ── Crown eccentricity tests ─────────────────────────────────────────────────

class TestCrownEccentricity:
    def test_centroid_equals_apex(self):
        x = np.array([-1, 1, 0, 0, 0], dtype=np.float64)
        y = np.array([0, 0, -1, 1, 0], dtype=np.float64)
        hag = np.array([5, 5, 5, 5, 10], dtype=np.float64)
        ecc = fc.compute_crown_eccentricity(x, y, hag, crown_area_m2=math.pi)
        assert ecc == pytest.approx(0.0, abs=0.05)

    def test_offset_apex(self):
        x = np.array([0, 2, 1, 1], dtype=np.float64)
        y = np.array([0, 0, 1, -1], dtype=np.float64)
        hag = np.array([5, 10, 5, 5], dtype=np.float64)
        ecc = fc.compute_crown_eccentricity(x, y, hag, crown_area_m2=math.pi)
        assert ecc == pytest.approx(1.0, abs=0.15)

    def test_few_points(self):
        assert math.isnan(
            fc.compute_crown_eccentricity(
                np.array([0, 1]), np.array([0, 1]), np.array([1, 2]), 1.0
            )
        )

    def test_empty(self):
        assert math.isnan(
            fc.compute_crown_eccentricity(
                np.array([]), np.array([]), np.array([]), 1.0
            )
        )


# ── Intensity stats tests ────────────────────────────────────────────────────

class TestIntensityStats:
    def test_basic(self):
        intensity = np.array([10, 20, 30, 40, 50], dtype=np.float64)
        stats = fc.compute_intensity_stats(intensity)
        assert stats["intensity_mean"] == 30.0
        assert stats["intensity_std"] == pytest.approx(math.sqrt(200), rel=0.01)
        assert stats["intensity_cv"] == pytest.approx(math.sqrt(200) / 30.0, rel=0.01)

    def test_empty(self):
        stats = fc.compute_intensity_stats(np.array([]))
        assert all(math.isnan(v) for v in stats.values())


# ── Return stats tests ───────────────────────────────────────────────────────

class TestReturnStats:
    def test_all_last_returns(self):
        stats = fc.compute_return_stats(
            np.array([1, 1, 1]), np.array([1, 1, 1])
        )
        assert stats["return_penetration_ratio"] == pytest.approx(1.0)

    def test_empty(self):
        stats = fc.compute_return_stats(np.array([]), np.array([]))
        assert all(math.isnan(v) for v in stats.values())


# ── Vegetation indices tests ─────────────────────────────────────────────────

class TestVegetationIndices:
    """
    Tests for compute_vegetation_indices() — per-tree visible vegetation indices.
    Returns dict with 8 indices (mean per tree): gli, vari, exg, exgr, ndi, tgi, rgbvi, veg.
    """

    def test_all_green_vegetation(self):
        r = np.array([100, 110, 90], dtype=np.uint16)
        g = np.array([200, 210, 190], dtype=np.uint16)
        b = np.array([80, 90, 70], dtype=np.uint16)
        result = fc.compute_vegetation_indices(r, g, b)
        assert "gli" in result
        assert "vari" in result
        assert "exg" in result
        assert "exgr" in result
        assert "ndi" in result
        assert "tgi" in result
        assert "rgbvi" in result
        assert "veg" in result
        assert result["gli"] > 0.2
        assert result["ndi"] > 0.2
        assert result["exg"] > 0

    def test_all_brown_soil(self):
        r = np.array([180, 190, 170], dtype=np.uint16)
        g = np.array([120, 130, 110], dtype=np.uint16)
        b = np.array([80, 90, 70], dtype=np.uint16)
        result = fc.compute_vegetation_indices(r, g, b)
        assert result["gli"] < 0

    def test_empty(self):
        result = fc.compute_vegetation_indices(np.array([]), np.array([]), np.array([]))
        for k in ("gli", "vari", "exg", "exgr", "ndi", "tgi", "rgbvi", "veg"):
            assert np.isnan(result[k])

    def test_single_point(self):
        r = np.array([25600], dtype=np.uint16)
        g = np.array([51200], dtype=np.uint16)
        b = np.array([12800], dtype=np.uint16)
        result = fc.compute_vegetation_indices(r, g, b)
        assert not np.isnan(result["gli"])
        assert result["exg"] > 0


class TestNormalizedRgb:
    """
    Tests for compute_normalized_rgb() — brightness-invariant normalized RGB.
    Returns dict: r_norm, g_norm, b_norm, brightness, saturation_mean, saturation_std.
    """

    def test_known_values(self):
        r = np.array([25600, 12800], dtype=np.uint16)
        g = np.array([12800, 25600], dtype=np.uint16)
        b = np.array([6400, 12800], dtype=np.uint16)
        result = fc.compute_normalized_rgb(r, g, b)
        assert "r_norm" in result
        assert "g_norm" in result
        assert "b_norm" in result
        assert "brightness" in result
        assert "saturation_mean" in result
        assert "saturation_std" in result
        tot1 = result["r_norm"] + result["g_norm"] + result["b_norm"]
        assert tot1 == pytest.approx(1.0, abs=0.01)

    def test_empty(self):
        result = fc.compute_normalized_rgb(np.array([]), np.array([]), np.array([]))
        for k in ("r_norm", "g_norm", "b_norm", "brightness", "saturation_mean", "saturation_std"):
            assert np.isnan(result[k])

    def test_single_point(self):
        r = np.array([25600], dtype=np.uint16)
        g = np.array([25600], dtype=np.uint16)
        b = np.array([25600], dtype=np.uint16)
        result = fc.compute_normalized_rgb(r, g, b)
        assert result["r_norm"] == pytest.approx(1/3, abs=0.01)
        assert result["saturation_mean"] == 0.0


class TestSpectralTexture:
    """
    Tests for compute_spectral_texture() — intra-crown spectral distribution.
    Returns dict: skew_r/g/b, kurt_r/g/b, range_r/g/b, corr_rg/rb/gb.
    """

    def test_known_distribution(self):
        np.random.seed(42)
        r = np.random.normal(100, 20, 500).astype(np.uint16)
        g = np.random.normal(120, 25, 500).astype(np.uint16)
        b = np.random.normal(80, 15, 500).astype(np.uint16)
        result = fc.compute_spectral_texture(r, g, b)
        assert "skew_r" in result
        assert "kurt_r" in result
        assert "range_r" in result
        assert "corr_rg" in result
        assert "corr_rb" in result
        assert "corr_gb" in result
        assert not np.isnan(result["skew_r"])
        assert result["range_r"] > 0

    def test_constant_color(self):
        r = np.full(100, 12800, dtype=np.uint16)
        g = np.full(100, 12800, dtype=np.uint16)
        b = np.full(100, 12800, dtype=np.uint16)
        result = fc.compute_spectral_texture(r, g, b)
        assert result["range_r"] == 0.0
        assert result["range_g"] == 0.0
        assert result["range_b"] == 0.0

    def test_empty(self):
        result = fc.compute_spectral_texture(np.array([]), np.array([]), np.array([]))
        for k in ("skew_r", "skew_g", "skew_b", "kurt_r", "kurt_g", "kurt_b",
                  "range_r", "range_g", "range_b",
                  "corr_rg", "corr_rb", "corr_gb"):
            assert np.isnan(result[k])

    def test_few_points(self):
        r = np.array([100, 200], dtype=np.uint16)
        g = np.array([100, 200], dtype=np.uint16)
        b = np.array([100, 200], dtype=np.uint16)
        result = fc.compute_spectral_texture(r, g, b)
        assert result["range_r"] == pytest.approx(100/256, abs=0.01)


class TestApexRgb:
    """
    Tests for compute_apex_rgb() — RGB values at the tree apex (highest point).
    """

    def test_known_apex(self):
        r = np.array([100, 200, 300, 400], dtype=np.uint16)
        g = np.array([100, 200, 300, 400], dtype=np.uint16)
        b = np.array([100, 200, 300, 400], dtype=np.uint16)
        hag = np.array([5.0, 10.0, 15.0, 20.0], dtype=np.float64)
        result = fc.compute_apex_rgb(r, g, b, hag)
        assert np.isclose(result["apex_r"], 400.0 / 256.0)
        assert np.isclose(result["apex_g"], 400.0 / 256.0)
        assert np.isclose(result["apex_b"], 400.0 / 256.0)

    def test_empty(self):
        result = fc.compute_apex_rgb(np.array([]), np.array([]), np.array([]), np.array([]))
        assert np.isnan(result["apex_r"])
        assert np.isnan(result["apex_g"])
        assert np.isnan(result["apex_b"])

    def test_single_point(self):
        r = np.array([25600], dtype=np.uint16)
        g = np.array([12800], dtype=np.uint16)
        b = np.array([6400], dtype=np.uint16)
        hag = np.array([10.0], dtype=np.float64)
        result = fc.compute_apex_rgb(r, g, b, hag)
        assert np.isclose(result["apex_r"], 100.0)
        assert np.isclose(result["apex_g"], 50.0)
        assert np.isclose(result["apex_b"], 25.0)


class TestVerticalRgb:
    """
    Tests for compute_vertical_rgb() — RGB stratified by upper/lower crown half.
    Returns: upper_r/g/b, lower_r/g/b, gradient_r/g/b.
    """

    def test_brighter_upper_crown(self):
        np.random.seed(0)
        n = 100
        r = np.empty(n, dtype=np.uint16)
        g = np.empty(n, dtype=np.uint16)
        b = np.empty(n, dtype=np.uint16)
        hag = np.empty(n, dtype=np.float64)
        for i in range(n):
            hag[i] = np.random.uniform(0, 20)
            if hag[i] > 10:
                r[i], g[i], b[i] = 40000, 40000, 40000
            else:
                r[i], g[i], b[i] = 10000, 10000, 10000
        result = fc.compute_vertical_rgb(r, g, b, hag)
        assert result["upper_r"] > result["lower_r"]
        assert result["gradient_r"] > 0

    def test_empty(self):
        result = fc.compute_vertical_rgb(np.array([]), np.array([]), np.array([]), np.array([]))
        for k in ("upper_r", "upper_g", "upper_b", "lower_r", "lower_g", "lower_b",
                  "gradient_r", "gradient_g", "gradient_b"):
            assert np.isnan(result[k])

    def test_single_point(self):
        r = np.array([25600], dtype=np.uint16)
        g = np.array([12800], dtype=np.uint16)
        b = np.array([6400], dtype=np.uint16)
        hag = np.array([10.0], dtype=np.float64)
        result = fc.compute_vertical_rgb(r, g, b, hag)
        assert np.isclose(result["upper_r"], 100.0)
        assert np.isclose(result["lower_r"], 100.0)
        assert result["gradient_r"] == 0.0


class TestSunlitShaded:
    """
    Tests for compute_sunlit_shaded() — sunlit vs shaded point classification.
    Returns: sunlit_fraction, sunlit_r/g/b_mean, shaded_r/g/b_mean.
    """

    def test_all_bright(self):
        r = np.array([50000, 50000, 50000], dtype=np.uint16)
        g = np.array([50000, 50000, 50000], dtype=np.uint16)
        b = np.array([50000, 50000, 50000], dtype=np.uint16)
        result = fc.compute_sunlit_shaded(r, g, b, brightness_threshold=0.5)
        assert result["sunlit_fraction"] == 1.0

    def test_all_dark(self):
        r = np.array([0, 0, 0], dtype=np.uint16)
        g = np.array([0, 0, 0], dtype=np.uint16)
        b = np.array([0, 0, 0], dtype=np.uint16)
        result = fc.compute_sunlit_shaded(r, g, b, brightness_threshold=0.5)
        assert result["sunlit_fraction"] == 0.0

    def test_mixed(self):
        r = np.array([0, 50000], dtype=np.uint16)
        g = np.array([0, 50000], dtype=np.uint16)
        b = np.array([0, 50000], dtype=np.uint16)
        result = fc.compute_sunlit_shaded(r, g, b, brightness_threshold=0.5)
        assert result["sunlit_fraction"] == 0.5
        assert result["sunlit_r_mean"] > result["shaded_r_mean"]

    def test_empty(self):
        result = fc.compute_sunlit_shaded(np.array([]), np.array([]), np.array([]))
        for k in ("sunlit_fraction", "sunlit_r_mean", "shaded_r_mean",
                  "sunlit_g_mean", "shaded_g_mean", "sunlit_b_mean", "shaded_b_mean"):
            assert np.isnan(result[k])


class TestSpectralCorrelations:
    """
    Tests for compute_spectral_correlations() — RGB correlations with HAG and intensity.
    Returns: corr_hag_r/g/b, corr_intensity_r/g/b.
    """

    def test_perfect_correlation(self):
        n = 100
        r = np.arange(n, dtype=np.uint16)
        g = np.arange(n, dtype=np.uint16)
        b = np.arange(n, dtype=np.uint16)
        hag = np.arange(n, dtype=np.float64)
        intensity = np.arange(n, dtype=np.uint16)
        result = fc.compute_spectral_correlations(r, g, b, hag, intensity)
        assert np.isclose(result["corr_hag_r"], 1.0, atol=0.01)
        assert np.isclose(result["corr_intensity_r"], 1.0, atol=0.01)

    def test_no_correlation(self):
        np.random.seed(0)
        r = np.random.randint(0, 65535, 100).astype(np.uint16)
        g = np.random.randint(0, 65535, 100).astype(np.uint16)
        b = np.random.randint(0, 65535, 100).astype(np.uint16)
        hag = np.random.uniform(0, 20, 100).astype(np.float64)
        intensity = np.random.randint(0, 255, 100).astype(np.uint16)
        result = fc.compute_spectral_correlations(r, g, b, hag, intensity)
        assert abs(result["corr_hag_r"]) < 0.3

    def test_empty(self):
        result = fc.compute_spectral_correlations(
            np.array([]), np.array([]), np.array([]), np.array([]), np.array([])
        )
        for k in ("corr_hag_r", "corr_hag_g", "corr_hag_b",
                  "corr_intensity_r", "corr_intensity_g", "corr_intensity_b"):
            assert np.isnan(result[k])

    def test_single_point(self):
        r = np.array([100], dtype=np.uint16)
        g = np.array([100], dtype=np.uint16)
        b = np.array([100], dtype=np.uint16)
        hag = np.array([10.0], dtype=np.float64)
        intensity = np.array([100], dtype=np.uint16)
        result = fc.compute_spectral_correlations(r, g, b, hag, intensity)
        for k in result:
            assert np.isnan(result[k])


class TestCrownBase:
    """
    Tests for compute_crown_base() — crown base height and ground fraction.
    Returns: crown_base_height, ground_fraction_under_crown.
    """

    def test_mixed_vegetation_ground(self):
        classification = np.array([2, 2, 1, 1, 1], dtype=np.uint8)
        hag = np.array([0.0, 0.1, 5.0, 8.0, 12.0], dtype=np.float64)
        result = fc.compute_crown_base(classification, hag)
        assert result["ground_fraction_under_crown"] == 0.4
        assert result["crown_base_height"] == pytest.approx(5.0, abs=0.01)

    def test_all_ground(self):
        classification = np.array([2, 2], dtype=np.uint8)
        hag = np.array([0.0, 0.1], dtype=np.float64)
        result = fc.compute_crown_base(classification, hag)
        assert result["ground_fraction_under_crown"] == 1.0

    def test_all_vegetation(self):
        classification = np.array([1, 1, 1], dtype=np.uint8)
        hag = np.array([5.0, 8.0, 12.0], dtype=np.float64)
        result = fc.compute_crown_base(classification, hag)
        assert result["ground_fraction_under_crown"] == 0.0
        assert result["crown_base_height"] == pytest.approx(5.0, abs=0.01)

    def test_empty(self):
        result = fc.compute_crown_base(np.array([]), np.array([]))
        for k in ("crown_base_height", "ground_fraction_under_crown"):
            assert np.isnan(result[k])


class TestScanFeatures:
    """
    Tests for compute_scan_features() — scan-angle-related spectral features.
    Returns: intensity_corrected_mean.
    """

    def test_known_values(self):
        scan_angle = np.array([0, 0, 0], dtype=np.int8)
        intensity = np.array([100, 110, 90], dtype=np.uint16)
        result = fc.compute_scan_features(scan_angle, intensity)
        assert np.isclose(result["intensity_corrected_mean"], 100.0, atol=0.01)

    def test_empty(self):
        result = fc.compute_scan_features(np.array([]), np.array([]))
        assert np.isnan(result["intensity_corrected_mean"])

    def test_single_point(self):
        scan_angle = np.array([15], dtype=np.int8)
        intensity = np.array([200], dtype=np.uint16)
        result = fc.compute_scan_features(scan_angle, intensity)
        assert not np.isnan(result["intensity_corrected_mean"])


# ── RGB stats tests ──────────────────────────────────────────────────────────

class TestRgbStats:
    """
    Tests for compute_rgb_stats() — per-tree RGB spectral features.
    Returns dict with mean/std/median/pX per channel + channel ratios.
    """

    def test_rgb_stats_basic(self):
        r = np.array([25600, 12800, 6400], dtype=np.uint16)
        g = np.array([12800, 25600, 6400], dtype=np.uint16)
        b = np.array([6400, 12800, 25600], dtype=np.uint16)

        result = fc.compute_rgb_stats(r, g, b, percentiles=[10, 50, 90])

        assert "mean_r" in result
        assert np.isclose(result["mean_r"], 58.33, rtol=0.01)
        assert np.isclose(result["mean_g"], 58.33, rtol=0.01)
        assert np.isclose(result["mean_b"], 58.33, rtol=0.01)

        assert "p50_r" in result
        assert np.isclose(result["p50_r"], 50.0, rtol=0.01)

        assert "ratio_rg" in result
        assert "ratio_rb" in result
        assert "ratio_gb" in result

    def test_rgb_stats_empty(self):
        result = fc.compute_rgb_stats(np.array([]), np.array([]), np.array([]))
        for ch in ("r", "g", "b"):
            assert np.isnan(result[f"mean_{ch}"])
            assert np.isnan(result[f"p50_{ch}"])
        for ratio in ("ratio_rg", "ratio_rb", "ratio_gb"):
            assert np.isnan(result[ratio])

    def test_rgb_stats_single_point(self):
        r = np.array([25600], dtype=np.uint16)
        g = np.array([12800], dtype=np.uint16)
        b = np.array([6400], dtype=np.uint16)
        result = fc.compute_rgb_stats(r, g, b, percentiles=[50])
        assert np.isclose(result["mean_r"], 100.0)
        assert np.isclose(result["mean_g"], 50.0)
        assert np.isclose(result["mean_b"], 25.0)
        assert np.isclose(result["ratio_rg"], 2.0)
        assert np.isclose(result["ratio_rb"], 4.0)
        assert np.isclose(result["ratio_gb"], 2.0)

    def test_rgb_stats_all_zero(self):
        r = np.array([0, 0, 0], dtype=np.uint16)
        g = np.array([0, 0, 0], dtype=np.uint16)
        b = np.array([0, 0, 0], dtype=np.uint16)
        result = fc.compute_rgb_stats(r, g, b)
        assert np.isclose(result["mean_r"], 0.0)
        assert np.isclose(result["mean_g"], 0.0)
        assert np.isclose(result["mean_b"], 0.0)
        assert np.isnan(result["ratio_rg"])  # 0/0 = nan


# ── Benchmark test ───────────────────────────────────────────────────────────

@pytest.mark.slow
class TestBenchmarkExtraction:
    @staticmethod
    def _make_synthetic_tree(
        n_points: int = 1000,
        radius: float = 3.0,
        height: float = 20.0,
    ) -> dict[str, np.ndarray]:
        theta = np.random.uniform(0, 2 * math.pi, n_points)
        r = np.sqrt(np.random.uniform(0, radius ** 2, n_points))
        x = r * np.cos(theta)
        y = r * np.sin(theta)
        hag = np.random.uniform(0, height, n_points)
        return {"x": x, "y": y, "hag": hag}

    def test_synthetic_tree_under_threshold(self):
        np.random.seed(42)
        n = 1000
        theta = np.random.uniform(0, 2 * math.pi, n)
        r = np.sqrt(np.random.uniform(0, 9, n))
        x = r * np.cos(theta)
        y = r * np.sin(theta)
        hag = np.random.uniform(0, 20, n)
        intensity = np.random.uniform(0, 255, n)
        rn = np.random.randint(1, 5, n).astype(np.float64)
        nr = np.random.randint(1, 5, n).astype(np.float64)

        import time
        t0 = time.perf_counter()

        fc.compute_crown_volume_voxel(x, y, hag)
        fc.compute_height_percentiles(hag)
        fc.compute_vertical_stats(hag)
        fc.compute_hw_ratio(20.0, math.pi * 9)
        fc.compute_elongation(x, y)
        fc.compute_crown_asymmetry(x, y)
        fc.compute_crown_eccentricity(x, y, hag, math.pi * 9)
        fc.compute_intensity_stats(intensity)
        fc.compute_return_stats(rn, nr)

        elapsed = time.perf_counter() - t0
        assert elapsed < 1.0, f"9 feature computations took {elapsed:.3f}s (threshold 1.0s)"

    def test_empty_points_is_fast(self):
        import time
        t0 = time.perf_counter()

        fc.compute_crown_volume_voxel(np.array([]), np.array([]), np.array([]))
        fc.compute_height_percentiles(np.array([]))
        fc.compute_vertical_stats(np.array([]))
        fc.compute_hw_ratio(0, 0)
        fc.compute_intensity_stats(np.array([]))
        fc.compute_return_stats(np.array([]), np.array([]))

        elapsed = time.perf_counter() - t0
        assert elapsed < 0.1
