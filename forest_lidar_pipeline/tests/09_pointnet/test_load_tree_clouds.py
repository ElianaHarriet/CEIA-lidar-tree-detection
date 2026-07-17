from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_has_tile_data = Path(
    "data/04_features/segmented_tiles_dedup/IA_LIDAR_Data_001_tile_004_003.laz"
).exists()

_spec = importlib.util.spec_from_file_location(
    "load_tree_clouds",
    Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "load_tree_clouds.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
extract_tree_points = mod.extract_tree_points
extract_labeled_tree_clouds = mod.extract_labeled_tree_clouds


class TestExtractTreePoints:
    @pytest.mark.skipif(not _has_tile_data, reason="requires pipeline artifacts")
    def test_extract_single_tree_points(self):
        tile_path = (
            "data/04_features/segmented_tiles_dedup"
            "/IA_LIDAR_Data_001_tile_004_003.laz"
        )
        points = extract_tree_points(tile_path, 1646)
        assert len(points) > 0
        for col in ["X", "Y", "Z", "treeID", "HeightAboveGround"]:
            assert col in points.dtype.names

    @pytest.mark.skipif(not _has_tile_data, reason="requires pipeline artifacts")
    def test_tree_not_in_tile_returns_empty(self):
        tile_path = (
            "data/04_features/segmented_tiles_dedup"
            "/IA_LIDAR_Data_001_tile_004_003.laz"
        )
        points = extract_tree_points(tile_path, -999)
        assert len(points) == 0

    @pytest.mark.skipif(not _has_tile_data, reason="requires pipeline artifacts")
    def test_extracted_points_have_correct_treeid(self):
        tile_path = (
            "data/04_features/segmented_tiles_dedup"
            "/IA_LIDAR_Data_001_tile_004_003.laz"
        )
        points = extract_tree_points(tile_path, 1646)
        assert np.all(points["treeID"] == 1646)
