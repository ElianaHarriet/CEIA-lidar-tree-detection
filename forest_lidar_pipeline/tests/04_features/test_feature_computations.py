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
