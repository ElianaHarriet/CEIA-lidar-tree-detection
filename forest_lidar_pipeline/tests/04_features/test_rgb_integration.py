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


class TestMergeRgbFeatures:
    """Unit tests for _merge_rgb_features()."""

    def test_merge_basic(self):
        base = pd.DataFrame({
            "treeID": [1, 2, 3],
            "height_m": [10.0, 15.0, 20.0],
        })
        rgb_dict = {
            1: {"mean_r": 100.0, "mean_g": 50.0},
            2: {"mean_r": 120.0, "mean_g": 60.0},
        }
        result = ri._merge_rgb_features(base, rgb_dict)
        assert "mean_r" in result.columns
        assert "mean_g" in result.columns
        assert len(result) == 3
        assert np.isclose(result.loc[0, "mean_r"], 100.0)
        assert np.isnan(result.loc[2, "mean_r"])  # treeID 3 has no RGB
