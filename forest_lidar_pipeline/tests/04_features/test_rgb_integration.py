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
