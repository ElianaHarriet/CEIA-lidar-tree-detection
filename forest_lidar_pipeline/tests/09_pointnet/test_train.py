from __future__ import annotations

import json
from pathlib import Path
import sys

import laspy
import numpy as np
import pandas as pd
import pytest
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "steps" / "09_pointnet"))

import train as _train_mod
train_epoch = _train_mod.train_epoch
validate = _train_mod.validate
train_with_spatial_cv = _train_mod.train_with_spatial_cv
main = _train_mod.main
_bool_arg = _train_mod._bool_arg


class _SimplePointModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(3, 8),
            nn.ReLU(),
            nn.Linear(8, 2),
        )

    def forward(self, x):
        return self.mlp(x).max(dim=1)[0]


@pytest.fixture
def simple_model():
    return _SimplePointModel()


@pytest.fixture
def synthetic_loader():
    X = torch.randn(20, 64, 3)
    y = torch.cat([torch.zeros(10), torch.ones(10)]).long()
    ds = TensorDataset(X, y)
    return DataLoader(ds, batch_size=4)


class TestTrainEpoch:
    def test_returns_loss(self, simple_model, synthetic_loader):
        optimizer = torch.optim.SGD(simple_model.parameters(), lr=0.01)
        criterion = nn.CrossEntropyLoss()
        loss = train_epoch(simple_model, synthetic_loader, optimizer, criterion)
        assert isinstance(loss, float)
        assert loss > 0

    def test_model_updates_weights(self, simple_model, synthetic_loader):
        w_before = simple_model.mlp[0].weight.clone()
        optimizer = torch.optim.SGD(simple_model.parameters(), lr=0.1)
        criterion = nn.CrossEntropyLoss()
        train_epoch(simple_model, synthetic_loader, optimizer, criterion)
        w_after = simple_model.mlp[0].weight
        assert not torch.allclose(w_before, w_after)


class TestValidate:
    def test_returns_metrics_dict(self, simple_model, synthetic_loader):
        criterion = nn.CrossEntropyLoss()
        metrics = validate(simple_model, synthetic_loader, criterion, num_classes=2)
        assert "macro_f1" in metrics
        assert "accuracy" in metrics
        assert "confusion_matrix" in metrics
        assert "loss" in metrics
        assert isinstance(metrics["loss"], float)

    def test_metrics_are_valid(self, simple_model, synthetic_loader):
        criterion = nn.CrossEntropyLoss()
        metrics = validate(simple_model, synthetic_loader, criterion, num_classes=2)
        assert 0.0 <= metrics["macro_f1"] <= 1.0
        assert 0.0 <= metrics["accuracy"] <= 1.0


class MockDataset:
    def __init__(self, size=12):
        self.size = size
        self._fold_ids = [i % 3 for i in range(size)]

    def __len__(self):
        return self.size

    def __getitem__(self, idx):
        return torch.randn(64, 3), idx % 2, self._fold_ids[idx], idx

    def get_fold(self, fold_id):
        train_idx = [i for i in range(self.size) if self._fold_ids[i] != fold_id]
        val_idx = [i for i in range(self.size) if self._fold_ids[i] == fold_id]
        return _Subset(self, train_idx), _Subset(self, val_idx)

    @property
    def class_weights(self):
        return torch.ones(2)

    @property
    def num_classes(self):
        return 2


class _Subset:
    def __init__(self, dataset, indices):
        self.dataset = dataset
        self.indices = indices

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, idx):
        return self.dataset[self.indices[idx]]


class _MockPointModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(3, 4),
            nn.ReLU(),
            nn.Linear(4, 2),
        )

    def forward(self, x):
        return self.mlp(x).max(dim=1)[0]


class TestTrainWithSpatialCv:
    def test_returns_results_per_fold(self):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        results = train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=3,
            epochs=2,
            batch_size=4,
            lr=0.01,
        )
        assert "fold_results" in results
        assert len(results["fold_results"]) == 3

    def test_fold_results_have_metrics(self):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        results = train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=3,
            epochs=2,
            batch_size=4,
            lr=0.01,
        )
        for fr in results["fold_results"]:
            assert "fold_id" in fr
            assert "val_metrics" in fr
            assert "macro_f1" in fr["val_metrics"]
            assert "accuracy" in fr["val_metrics"]

    def test_aggregated_metrics(self):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        results = train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=3,
            epochs=2,
            batch_size=4,
            lr=0.01,
        )
        assert "mean_macro_f1" in results
        assert "std_macro_f1" in results
        assert isinstance(results["mean_macro_f1"], float)


def _write_tree_laz(path: Path, tid: int, n_pts: int, rng: np.random.RandomState):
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


def _make_tree_clouds(temp_dir, n_trees=4, seed=42):
    rng = np.random.RandomState(seed)
    cloud_dir = temp_dir / "tree_clouds_labeled"
    cloud_dir.mkdir()
    species_list = ["SCLO", "CAPA", "ASQU", "HAIM"]
    records = []
    for i in range(n_trees):
        sp = species_list[i % len(species_list)]
        tid = 100 * (i + 1)
        _write_tree_laz(cloud_dir / f"{tid}.laz", tid, 50 + i * 10, rng)
        records.append({
            "treeID": tid, "fold_id": i % 3, "tile_i": 0, "tile_j": 0, "Especie": sp
        })
    fold_path = temp_dir / "fold_assignments.csv"
    pd.DataFrame(records).to_csv(fold_path, index=False)
    return str(cloud_dir), str(fold_path)


class TestMain:
    def test_main_output_persistence(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "42",
            "--gpu-available", "true",
        ]
        results = main(argv)
        assert out_dir.exists()
        assert (out_dir / "metrics.json").exists()
        assert (out_dir / "confusion_matrices.csv").exists()
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert "mean_macro_f1" in data
        assert len(data["fold_results"]) == 2
        assert data["config"]["seed"] == 42

    def test_output_persistence_with_model_checkpoints(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir, n_trees=6, seed=42)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "10",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "42",
            "--gpu-available", "true",
        ]
        main(argv)
        ckpts = list(out_dir.glob("fold_*_best.pt"))
        assert len(ckpts) > 0


class TestCudaFallback:
    def test_fallback_to_cpu_when_cuda_not_available(self, temp_dir, monkeypatch):
        monkeypatch.setattr("torch.cuda.is_available", lambda: False)
        cloud_dir, fold_path = _make_tree_clouds(temp_dir, n_trees=4)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cuda",
            "--gpu-available", "true",
        ]
        # Should fall back to CPU without raising
        results = main(argv)
        assert results["config"]["device"] == "cpu" or "cpu" in results["config"]["device"]

    def test_auto_detect_cpu_fallback(self, temp_dir, monkeypatch):
        monkeypatch.setattr("torch.cuda.is_available", lambda: False)
        cloud_dir, fold_path = _make_tree_clouds(temp_dir, n_trees=4)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--gpu-available", "true",
        ]
        results = main(argv)
        assert "cpu" in results["config"]["device"]


class TestOutputDirPersistence:
    def test_writes_metrics_json(self, temp_dir):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        out_dir = temp_dir / "cv_output"
        results = train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=2,
            epochs=2,
            batch_size=4,
            lr=0.01,
            output_dir=str(out_dir),
        )
        assert (out_dir / "metrics.json").exists()
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert data["mean_macro_f1"] == results["mean_macro_f1"]

    def test_writes_confusion_matrices_csv(self, temp_dir):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        out_dir = temp_dir / "cv_output"
        train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=2,
            epochs=2,
            batch_size=4,
            lr=0.01,
            output_dir=str(out_dir),
        )
        csv_path = out_dir / "confusion_matrices.csv"
        assert csv_path.exists()
        content = csv_path.read_text()
        assert content.startswith("fold,actual_class,predicted_class,count")

    def test_writes_model_checkpoint(self, temp_dir):
        model_fn = _MockPointModel
        ds = MockDataset(size=12)
        out_dir = temp_dir / "cv_output"
        train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=2,
            epochs=3,
            batch_size=4,
            lr=0.01,
            output_dir=str(out_dir),
        )
        ckpts = list(out_dir.glob("fold_*_best.pt"))
        assert len(ckpts) == 2


class TestMainCliFlags:
    def test_dropout_flag(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--dropout", "0.3",
        ]
        main(argv)
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        # dropout isn't in metrics.json output, but model should not crash

    def test_use_rgb_true_flag(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "42",
            "--use-rgb", "true",
            "--gpu-available", "true",
        ]
        main(argv)
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert data["config"]["hidden_channels"] is not None

    def test_use_rgb_false_flag(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "42",
            "--use-rgb", "false",
            "--gpu-available", "true",
        ]
        main(argv)
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert data["config"]["hidden_channels"] is not None

    def test_use_rgb_defaults_to_false(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "42",
            "--gpu-available", "true",
        ]
        main(argv)
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert data["config"]["hidden_channels"] is not None

    def test_weight_decay_and_patience(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--weight-decay", "0.01",
            "--patience", "5",
            "--seed", "123",
            "--gpu-available", "true",
        ]
        main(argv)
        with open(out_dir / "metrics.json") as f:
            data = json.load(f)
        assert data["config"]["weight_decay"] == 0.01
        assert data["config"]["patience"] == 5


class TestSeedWiring:
    def test_load_params_falls_back_to_project_seed(self, temp_dir):
        params_path = Path(temp_dir) / "params.yaml"
        params = {
            "project": {"seed": 42},
            "train": {"n_points": 2048, "use_rgb": False},
        }
        import yaml
        with open(params_path, "w") as f:
            yaml.dump(params, f)

        from importlib import reload
        train_params = _train_mod.load_params(str(params_path))
        assert train_params.get("seed") == 42, f"Expected seed=42, got {train_params.get('seed')}"

    def test_cli_seed_overrides_config(self, temp_dir):
        params_path = Path(temp_dir) / "params.yaml"
        params = {
            "project": {"seed": 99},
            "train": {"n_points": 2048, "use_rgb": False},
        }
        import yaml
        with open(params_path, "w") as f:
            yaml.dump(params, f)

        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--seed", "123",
            "--params", str(params_path),
        ]
        results = main(argv)
        assert results["config"]["seed"] == 123


class TestBoolArg:
    def test_true_strings(self):
        assert _bool_arg("true") is True
        assert _bool_arg("True") is True
        assert _bool_arg("TRUE") is True
        assert _bool_arg("1") is True
        assert _bool_arg("yes") is True

    def test_false_strings(self):
        assert _bool_arg("false") is False
        assert _bool_arg("False") is False
        assert _bool_arg("FALSE") is False
        assert _bool_arg("0") is False
        assert _bool_arg("no") is False

    def test_invalid_raises(self):
        import argparse
        with pytest.raises(argparse.ArgumentTypeError):
            _bool_arg("maybe")
        with pytest.raises(argparse.ArgumentTypeError):
            _bool_arg("")
        with pytest.raises(argparse.ArgumentTypeError):
            _bool_arg("2")


class TestGpuAvailableFlag:
    def test_skip_creates_placeholder(self, temp_dir):
        argv = [
            "--cloud-dir", "/nonexistent",
            "--fold-path", "/nonexistent/fold_assignments.csv",
            "--output-dir", str(temp_dir / "pointnet_results"),
            "--gpu-available", "false",
        ]
        results = main(argv)
        assert results["mean_macro_f1"] == 0.0
        assert results["note"] == "Skipped — no GPU available"
        metrics_path = temp_dir / "pointnet_results" / "metrics.json"
        assert metrics_path.exists()
        with open(metrics_path) as f:
            data = json.load(f)
        assert data["mean_macro_f1"] == 0.0
        assert data["note"] == "Skipped — no GPU available"

    def test_skip_does_not_access_cloud_dir(self, temp_dir):
        argv = [
            "--cloud-dir", "/nonexistent",
            "--fold-path", "/nonexistent/fold_assignments.csv",
            "--output-dir", str(temp_dir / "pointnet_results"),
            "--gpu-available", "false",
        ]
        main(argv)
        assert (temp_dir / "pointnet_results" / "metrics.json").exists()

    def test_gpu_available_true_proceeds_normally(self, temp_dir):
        cloud_dir, fold_path = _make_tree_clouds(temp_dir)
        out_dir = temp_dir / "output"
        argv = [
            "--cloud-dir", cloud_dir,
            "--fold-path", fold_path,
            "--output-dir", str(out_dir),
            "--n-points", "16",
            "--epochs", "1",
            "--n-folds", "2",
            "--batch-size", "4",
            "--device", "cpu",
            "--gpu-available", "true",
        ]
        results = main(argv)
        assert "note" not in results
        assert len(results["fold_results"]) == 2
