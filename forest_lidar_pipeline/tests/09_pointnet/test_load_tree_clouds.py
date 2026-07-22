from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import laspy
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
_OUTPUT_DTYPE = mod._OUTPUT_DTYPE
_get_field = mod._get_field
_write_laz = mod._write_laz
extract_tree_points = mod.extract_tree_points
extract_labeled_tree_clouds = mod.extract_labeled_tree_clouds
main = mod.main


class TestGetField:
    def test_returns_field_when_exists(self, sample_las_file):
        with laspy.open(sample_las_file) as reader:
            chunk = next(reader.chunk_iterator(1000))
        result = _get_field(chunk, "X")
        assert result is not None
        assert len(result) > 0

    def test_returns_default_when_missing(self, sample_las_file):
        with laspy.open(sample_las_file) as reader:
            chunk = next(reader.chunk_iterator(1000))
        result = _get_field(chunk, "NonexistentDim", default=42.0)
        assert result == 42.0

    def test_returns_none_when_missing_and_no_default(self, sample_las_file):
        with laspy.open(sample_las_file) as reader:
            chunk = next(reader.chunk_iterator(1000))
        result = _get_field(chunk, "NonexistentDim")
        assert result is None


class TestWriteLaz:
    def test_writes_valid_laz_file(self, temp_dir):
        points = np.zeros(5, dtype=_OUTPUT_DTYPE)
        points["X"] = [1.0, 2.0, 3.0, 4.0, 5.0]
        points["Y"] = [10.0, 20.0, 30.0, 40.0, 50.0]
        points["Z"] = [100.0, 200.0, 300.0, 400.0, 500.0]
        points["treeID"] = [1, 2, 3, 4, 5]
        points["HeightAboveGround"] = [5.0, 10.0, 15.0, 20.0, 25.0]
        out_path = temp_dir / "test.laz"
        _write_laz(out_path, points)
        assert out_path.exists()
        assert out_path.stat().st_size > 0

    def test_written_file_has_extra_dims(self, temp_dir):
        points = np.zeros(3, dtype=_OUTPUT_DTYPE)
        points["treeID"] = [1, 2, 3]
        out_path = temp_dir / "test_extra.laz"
        _write_laz(out_path, points)
        with laspy.open(out_path) as reader:
            header = reader.header
            dims = {d.name for d in header.point_format.dimensions}
            assert "HeightAboveGround" in dims
            assert "treeID" in dims

    def test_readback_roundtrip(self, temp_dir):
        points = np.zeros(3, dtype=_OUTPUT_DTYPE)
        points["X"] = [1.0, 2.0, 3.0]
        points["Y"] = [10.0, 20.0, 30.0]
        points["Z"] = [100.0, 200.0, 300.0]
        points["treeID"] = [101, 102, 103]
        points["HeightAboveGround"] = [5.0, 10.0, 15.0]
        points["red"] = [100, 200, 300]
        out_path = temp_dir / "test_rb.laz"
        _write_laz(out_path, points)
        with laspy.open(out_path) as reader:
            read_pts = reader.read()
        assert np.all(read_pts.X == points["X"])
        assert np.all(read_pts.treeID == points["treeID"])
        assert np.all(read_pts.HeightAboveGround == points["HeightAboveGround"])
        assert np.all(read_pts.red == points["red"])


class TestMain:
    def test_exits_on_missing_args(self):
        with pytest.raises(SystemExit):
            main([])

    def test_exits_when_required_arg_missing(self):
        with pytest.raises(SystemExit):
            main(["--tile-dir", "dummy"])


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
