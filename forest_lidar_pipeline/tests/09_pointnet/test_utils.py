from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "utils",
    Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "utils.py",
)

mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
compute_metrics = mod.compute_metrics
EarlyStopping = mod.EarlyStopping
farthest_point_sample = mod.farthest_point_sample


class TestComputeMetrics:
    def test_perfect_prediction(self):
        y_true = torch.tensor([0, 1, 2])
        y_pred = torch.tensor([0, 1, 2])
        metrics = compute_metrics(y_pred, y_true, num_classes=3)
        assert metrics["macro_f1"] == 1.0
        assert metrics["accuracy"] == 1.0

    def test_all_wrong(self):
        y_true = torch.tensor([0, 0, 0])
        y_pred = torch.tensor([1, 1, 1])
        metrics = compute_metrics(y_pred, y_true, num_classes=3)
        assert metrics["accuracy"] == 0.0
        assert isinstance(metrics["macro_f1"], float)

    def test_confusion_matrix_shape(self):
        y_true = torch.tensor([0, 1, 2, 0, 1, 2])
        y_pred = torch.tensor([0, 1, 2, 0, 1, 2])
        metrics = compute_metrics(y_pred, y_true, num_classes=3)
        assert metrics["confusion_matrix"].shape == (3, 3)

    def test_per_class_f1_length(self):
        y_true = torch.tensor([0, 1, 2, 0, 1, 2])
        y_pred = torch.tensor([0, 0, 0, 0, 0, 0])
        metrics = compute_metrics(y_pred, y_true, num_classes=3)
        assert len(metrics["per_class_f1"]) == 3

    def test_single_class(self):
        y_true = torch.tensor([0, 0, 0])
        y_pred = torch.tensor([0, 0, 0])
        metrics = compute_metrics(y_pred, y_true, num_classes=1)
        assert metrics["macro_f1"] == 1.0
        assert metrics["accuracy"] == 1.0


class TestEarlyStopping:
    def test_improvement_updates_best(self):
        es = EarlyStopping(patience=3)
        assert es.step(1.0)
        assert es.best_score == 1.0
        assert es.counter == 0

    def test_no_improvement_increments_counter(self):
        es = EarlyStopping(patience=3)
        es.step(1.0)
        assert es.step(0.5)
        assert es.counter == 1

    def test_patience_exceeded_stops(self):
        es = EarlyStopping(patience=2)
        es.step(1.0)
        es.step(0.5)
        es.step(0.4)
        assert not es.step(0.3)

    def test_improvement_resets_counter(self):
        es = EarlyStopping(patience=2)
        es.step(1.0)
        es.step(0.5)
        es.step(2.0)
        assert es.counter == 0

    def test_default_patience(self):
        es = EarlyStopping()
        assert es.patience == 10


class TestFarthestPointSample:
    def test_returns_correct_number_of_points(self):
        xyz = torch.randn(1, 1000, 3)
        idx = farthest_point_sample(xyz, 128)
        assert idx.shape == (1, 128)

    def test_indices_are_unique_within_batch(self):
        xyz = torch.randn(2, 500, 3)
        idx = farthest_point_sample(xyz, 100)
        for b in range(2):
            assert len(torch.unique(idx[b])) == 100

    def test_single_batch(self):
        xyz = torch.randn(1, 100, 3)
        idx = farthest_point_sample(xyz, 10)
        assert idx.shape == (1, 10)

    def test_sample_all_points(self):
        xyz = torch.randn(1, 50, 3)
        idx = farthest_point_sample(xyz, 50)
        assert len(torch.unique(idx[0])) == 50

    def test_multi_batch(self):
        xyz = torch.randn(3, 200, 3)
        idx = farthest_point_sample(xyz, 50)
        assert idx.shape == (3, 50)
