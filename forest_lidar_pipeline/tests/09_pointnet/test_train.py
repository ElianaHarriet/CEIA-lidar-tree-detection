from __future__ import annotations

from pathlib import Path
import sys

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
