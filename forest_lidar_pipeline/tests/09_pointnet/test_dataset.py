from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import laspy
import numpy as np
import pandas as pd
import pytest
import torch

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "dataset",
    Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "dataset.py",
)

# Import will fail initially — that's the RED phase
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
TreePointCloudDataset = mod.TreePointCloudDataset


@pytest.fixture
def tree_clouds_data(temp_dir):
    cloud_dir = temp_dir / "tree_clouds_labeled"
    cloud_dir.mkdir()

    rng = np.random.RandomState(42)

    species_map = {"SCLO": 0, "CAPA": 1, "ASQU": 2}
    records = []
    tree_ids = [100, 200, 300]

    for tid in tree_ids:
        n_pts = 100 + int(rng.randint(50, 200))
        out = np.empty(n_pts, dtype=[
            ("X", "f8"), ("Y", "f8"), ("Z", "f8"),
            ("treeID", "i8"), ("HeightAboveGround", "f8"),
            ("red", "u2"), ("green", "u2"), ("blue", "u2"),
        ])
        out["X"] = rng.uniform(4444200, 4444300, n_pts)
        out["Y"] = rng.uniform(7514300, 7514400, n_pts)
        out["Z"] = rng.uniform(300, 350, n_pts)
        out["treeID"] = tid
        out["HeightAboveGround"] = rng.uniform(5, 25, n_pts)
        out["red"] = rng.randint(0, 65535, n_pts)
        out["green"] = rng.randint(0, 65535, n_pts)
        out["blue"] = rng.randint(0, 65535, n_pts)

        header = laspy.LasHeader(point_format=7, version="1.4")
        header.scales = [0.001, 0.001, 0.001]
        header.offsets = [0.0, 0.0, 0.0]
        header.add_extra_dim(
            laspy.ExtraBytesParams(name="HeightAboveGround", type=np.dtype("f8"))
        )
        header.add_extra_dim(
            laspy.ExtraBytesParams(name="treeID", type=np.dtype("i8"))
        )
        record = laspy.ScaleAwarePointRecord.zeros(n_pts, header=header)
        for field in out.dtype.names:
            setattr(record, field, out[field])
        path = cloud_dir / f"{tid}.laz"
        with laspy.open(path, mode="w", header=header) as writer:
            writer.write_points(record)

        fold_id = [0, 1, 2][tid // 100 - 1]
        species = ["SCLO", "ASQU", "CAPA"][tid // 100 - 1]
        records.append({"treeID": tid, "fold_id": fold_id, "tile_i": 0, "tile_j": 0, "Especie": species})

    # treeID 200 gets multi-label (like the real treeID 1932)
    records.append({"treeID": 200, "fold_id": 1, "tile_i": 0, "tile_j": 0, "Especie": "CAPA"})

    fold_path = temp_dir / "fold_assignments.csv"
    pd.DataFrame(records).to_csv(fold_path, index=False)

    return {"cloud_dir": str(cloud_dir), "fold_path": str(fold_path), "species_map": species_map}


class TestTreePointCloudDataset:
    def test_loads_all_labeled_trees(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        # 3 unique treeIDs + 1 multi-label = 4 entries
        assert len(ds) == 4

    def test_getitem_returns_correct_structure(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        points, species_idx, fold_id, tree_id = ds[0]
        assert isinstance(points, torch.Tensor)
        assert points.shape == (64, 3)
        assert isinstance(species_idx, int)
        assert isinstance(fold_id, int)
        assert isinstance(tree_id, int)

    def test_getitem_with_rgb(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
            use_rgb=True,
        )
        points, species_idx, fold_id, tree_id = ds[0]
        assert points.shape == (64, 6), "RGB should give 6 channels"

    def test_n_points_sampling(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=128,
        )
        points, _, _, _ = ds[0]
        assert points.shape[0] == 128

    def test_multi_label_returns_two_entries(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        tree_ids = []
        species_list = []
        for i in range(len(ds)):
            _, sp, _, tid = ds[i]
            tree_ids.append(tid)
            species_list.append(sp)
        # treeID 200 should have 2 entries with different species
        idx_200 = [i for i, tid in enumerate(tree_ids) if tid == 200]
        assert len(idx_200) == 2
        assert species_list[idx_200[0]] != species_list[idx_200[1]]

    def test_get_fold_returns_train_val_split(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        train_ds, val_ds = ds.get_fold(fold_id=0)
        assert len(train_ds) > 0
        assert len(val_ds) > 0
        assert len(train_ds) + len(val_ds) == len(ds)

    def test_class_weights_sum_to_one(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        weights = ds.class_weights
        assert isinstance(weights, torch.Tensor)
        assert abs(weights.sum().item() - 1.0) < 1e-6

    def test_num_classes(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        assert ds.num_classes == 3

    def test_species_mapping(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        mapping = ds.species_mapping
        assert isinstance(mapping, dict)
        assert "SCLO" in mapping
        assert "CAPA" in mapping
        assert "ASQU" in mapping

    def test_different_point_counts_per_tree(self, tree_clouds_data):
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        # All should be uniformly sampled to n_points
        for i in range(len(ds)):
            pts, _, _, _ = ds[i]
            assert pts.shape[0] == 64


class TestEdgeCases:
    def test_raises_error_when_cloud_dir_empty(self, temp_dir):
        tree_clouds_data = _tree_clouds_setup(temp_dir, create_laz=False)
        with pytest.raises(FileNotFoundError, match="No labeled tree clouds"):
            TreePointCloudDataset(
                cloud_dir=tree_clouds_data["cloud_dir"],
                fold_path=tree_clouds_data["fold_path"],
                n_points=64,
            )

    def test_raises_error_when_laz_has_zero_points(self, temp_dir):
        tree_clouds_data = _tree_clouds_setup(temp_dir, n_pts=0)
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        with pytest.raises(ValueError, match="has 0 points"):
            ds[0]

    def test_raises_error_on_empty_fold(self, temp_dir):
        records = [
            {"treeID": 100, "fold_id": 0, "tile_i": 0, "tile_j": 0, "Especie": "SCLO"},
            {"treeID": 200, "fold_id": 1, "tile_i": 0, "tile_j": 0, "Especie": "CAPA"},
        ]
        tree_clouds_data = _tree_clouds_setup_from_records(temp_dir, records)
        ds = TreePointCloudDataset(
            cloud_dir=tree_clouds_data["cloud_dir"],
            fold_path=tree_clouds_data["fold_path"],
            n_points=64,
        )
        # fold_id=2 has no trees assigned -> empty val set
        with pytest.raises(ValueError, match="empty train or val"):
            ds.get_fold(2)


def _write_single_laz(path: Path, tid: int, n_pts: int, rng=None):
    if rng is None:
        rng = np.random.RandomState(42)
    n_pts = max(n_pts, 0)
    if n_pts == 0:
        # Write a valid LAZ with 0 points
        header = laspy.LasHeader(point_format=7, version="1.4")
        header.scales = [0.001, 0.001, 0.001]
        header.offsets = [0.0, 0.0, 0.0]
        with laspy.open(path, mode="w", header=header) as writer:
            writer.write_points(laspy.ScaleAwarePointRecord.zeros(0, header=header))
        return
    out = np.empty(n_pts, dtype=[
        ("X", "f8"), ("Y", "f8"), ("Z", "f8"),
        ("treeID", "i8"), ("HeightAboveGround", "f8"),
        ("red", "u2"), ("green", "u2"), ("blue", "u2"),
    ])
    out["X"] = rng.uniform(4444200, 4444300, n_pts)
    out["Y"] = rng.uniform(7514300, 7514400, n_pts)
    out["Z"] = rng.uniform(300, 350, n_pts)
    out["treeID"] = tid
    out["HeightAboveGround"] = rng.uniform(5, 25, n_pts)
    out["red"] = rng.randint(0, 65535, n_pts)
    out["green"] = rng.randint(0, 65535, n_pts)
    out["blue"] = rng.randint(0, 65535, n_pts)
    header = laspy.LasHeader(point_format=7, version="1.4")
    header.scales = [0.001, 0.001, 0.001]
    header.offsets = [0.0, 0.0, 0.0]
    header.add_extra_dim(
        laspy.ExtraBytesParams(name="HeightAboveGround", type=np.dtype("f8"))
    )
    header.add_extra_dim(
        laspy.ExtraBytesParams(name="treeID", type=np.dtype("i8"))
    )
    record = laspy.ScaleAwarePointRecord.zeros(n_pts, header=header)
    for field in out.dtype.names:
        setattr(record, field, out[field])
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(record)


def _tree_clouds_setup(temp_dir, create_laz=True, n_pts=100):
    cloud_dir = temp_dir / "tree_clouds_labeled"
    cloud_dir.mkdir()
    rng = np.random.RandomState(42)
    species_map = {"SCLO": 0, "CAPA": 1, "ASQU": 2}
    records = []
    tree_ids = [100, 200, 300]
    for tid in tree_ids:
        if create_laz:
            _write_single_laz(cloud_dir / f"{tid}.laz", tid, n_pts, rng)
        fold_id = [0, 1, 2][tid // 100 - 1]
        species = ["SCLO", "ASQU", "CAPA"][tid // 100 - 1]
        records.append({"treeID": tid, "fold_id": fold_id, "tile_i": 0, "tile_j": 0, "Especie": species})
    fold_path = temp_dir / "fold_assignments.csv"
    pd.DataFrame(records).to_csv(fold_path, index=False)
    return {"cloud_dir": str(cloud_dir), "fold_path": str(fold_path), "species_map": species_map}


def _tree_clouds_setup_from_records(temp_dir, records):
    cloud_dir = temp_dir / "tree_clouds_labeled"
    cloud_dir.mkdir()
    rng = np.random.RandomState(42)
    for rec in records:
        tid = rec["treeID"]
        _write_single_laz(cloud_dir / f"{tid}.laz", tid, 100, rng)
    fold_path = temp_dir / "fold_assignments.csv"
    pd.DataFrame(records).to_csv(fold_path, index=False)
    return {"cloud_dir": str(cloud_dir), "fold_path": str(fold_path), "species_map": {}}
