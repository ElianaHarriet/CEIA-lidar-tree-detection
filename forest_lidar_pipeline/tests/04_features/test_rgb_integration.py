from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


_spec = importlib.util.spec_from_file_location(
    "rgb_integration",
    Path(__file__).resolve().parents[2]
    / "steps" / "07_features" / "rgb_integration.py",
)
ri = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ri)


class TestCollectTreeRgbSingleTile:
    """Unit tests for _collect_tree_rgb_single_tile()."""

    def test_imports(self):
        """Verify the module can be imported."""
        assert ri is not None
        assert hasattr(ri, "_collect_tree_rgb_single_tile")

    def test_reads_rgb_from_laz(self, tmp_path):
        """Create a synthetic LAZ with RGB + treeID, verify correct extraction."""
        import laspy

        n_points = 6
        header = laspy.LasHeader(point_format=7, version="1.4")
        header.scales = [0.01, 0.01, 0.01]
        header.offsets = [500000, 4500000, 0]

        laz_path = tmp_path / "test_rgb.laz"
        with laspy.open(laz_path, mode="w", header=header) as writer:
            rec = laspy.ScaleAwarePointRecord.zeros(n_points, header=header)
            rec.x = np.array([500000, 500001, 500002, 500003, 500004, 500005])
            rec.y = np.array([4500000, 4500001, 4500002, 4500003, 4500004, 4500005])
            rec.z = np.array([10, 20, 15, 25, 30, 12], dtype=np.float64)
            rec.red = np.array([25600, 12800, 6400, 3200, 1600, 800], dtype=np.uint16)
            rec.green = np.array([12800, 6400, 3200, 1600, 800, 400], dtype=np.uint16)
            rec.blue = np.array([6400, 3200, 1600, 800, 400, 200], dtype=np.uint16)
            writer.write_points(rec)

        with laspy.open(laz_path) as f:
            las = f.read()
        las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
        las.treeID = np.array([1, 1, 1, 2, 2, -1], dtype=np.int64)
        las.write(laz_path)

        result = ri._collect_tree_rgb_single_tile(laz_path)

        assert 1 in result
        assert 2 in result
        assert -1 not in result

        assert len(result[1]["r"]) == 3
        assert len(result[2]["r"]) == 2

        np.testing.assert_array_equal(
            result[1]["r"], np.array([25600.0, 12800.0, 6400.0])
        )
        np.testing.assert_array_equal(
            result[2]["r"], np.array([3200.0, 1600.0])
        )


class TestRunQc:
    """Unit tests for _run_qc()."""

    def test_all_valid_no_missing(self):
        df = pd.DataFrame({
            "mean_r": [100.0, 120.0, 80.0],
            "mean_g": [110.0, 130.0, 90.0],
            "mean_b": [90.0, 100.0, 70.0],
            "ratio_rg": [0.91, 0.92, 0.89],
            "ratio_rb": [1.11, 1.20, 1.14],
            "ratio_gb": [1.22, 1.30, 1.29],
            "std_r": [10.0, 12.0, 8.0],
            "std_g": [11.0, 13.0, 9.0],
            "std_b": [9.0, 10.0, 7.0],
            "median_r": [100.0, 120.0, 80.0],
            "median_g": [110.0, 130.0, 90.0],
            "median_b": [90.0, 100.0, 70.0],
            "p10_r": [80.0, 90.0, 60.0],
            "p25_r": [90.0, 100.0, 70.0],
            "p50_r": [100.0, 120.0, 80.0],
            "p75_r": [110.0, 130.0, 90.0],
            "p90_r": [115.0, 140.0, 95.0],
            "p95_r": [118.0, 145.0, 98.0],
            "p10_g": [90.0, 100.0, 70.0],
            "p25_g": [100.0, 115.0, 80.0],
            "p50_g": [110.0, 130.0, 90.0],
            "p75_g": [120.0, 140.0, 100.0],
            "p90_g": [125.0, 150.0, 105.0],
            "p95_g": [128.0, 155.0, 108.0],
            "p10_b": [70.0, 80.0, 50.0],
            "p25_b": [80.0, 90.0, 60.0],
            "p50_b": [90.0, 100.0, 70.0],
            "p75_b": [100.0, 110.0, 80.0],
            "p90_b": [105.0, 120.0, 85.0],
            "p95_b": [108.0, 125.0, 88.0],
        })
        params = {"enable": True, "scale_8bit": True}
        qc = ri._run_qc(df, params)
        assert qc["status"] == "OK"
        assert qc["n_trees_total"] == 3
        assert qc["n_with_rgb"] == 3
        assert qc["missing_rate_pct_overall"] == 0.0
        assert qc["channel_stats"]["R"]["mean"] == 100.0
        assert qc["channel_stats"]["G"]["pct_zero"] == 0.0
        assert qc["ratio_stats"]["ratio_rg"]["mean"] == pytest.approx(0.9067, 0.01)

    def test_all_missing_returns_warning(self):
        df = pd.DataFrame({
            "treeID": [1, 2],
            "mean_r": [np.nan, np.nan],
            "mean_g": [np.nan, np.nan],
            "mean_b": [np.nan, np.nan],
        })
        qc = ri._run_qc(df, {"enable": True})
        assert qc["status"] == "WARNING"
        assert qc["missing_rate_pct_overall"] == 100.0
        assert qc["n_with_rgb"] == 0

    def test_partial_missing(self):
        df = pd.DataFrame({
            "mean_r": [100.0, np.nan, np.nan],
            "mean_g": [110.0, np.nan, np.nan],
            "mean_b": [90.0, np.nan, np.nan],
            "std_r": [10.0, np.nan, np.nan],
            "std_g": [11.0, np.nan, np.nan],
            "std_b": [9.0, np.nan, np.nan],
        })
        qc = ri._run_qc(df, {"enable": True})
        assert qc["status"] == "WARNING"
        assert qc["missing_rate_pct_overall"] == pytest.approx(66.67, 0.01)

    def test_empty_dataframe(self):
        df = pd.DataFrame({"mean_r": [], "mean_g": [], "mean_b": []}).astype(float)
        qc = ri._run_qc(df, {"enable": True})
        assert qc["status"] == "OK"
        assert qc["n_trees_total"] == 0
        assert qc["n_with_rgb"] == 0
