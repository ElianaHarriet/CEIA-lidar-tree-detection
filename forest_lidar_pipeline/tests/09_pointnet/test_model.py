from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile

import pytest
import torch

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "model",
    Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "model.py",
)

mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
PointNetPlusPlus = mod.PointNetPlusPlus


@pytest.fixture
def batch_xyz():
    return torch.randn(4, 1024, 3)


@pytest.fixture
def batch_xyzrgb():
    return torch.randn(4, 1024, 6)


class TestPointNetPlusPlus:
    def test_forward_returns_correct_shape(self, batch_xyz):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        out = model(batch_xyz)
        assert out.shape == (4, 3)

    def test_forward_with_rgb(self, batch_xyzrgb):
        model = PointNetPlusPlus(num_classes=3, in_channels=6)
        out = model(batch_xyzrgb)
        assert out.shape == (4, 3)

    def test_logits_not_all_equal(self, batch_xyz):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        model.eval()
        with torch.no_grad():
            out = model(batch_xyz)
        # After init, logits should differ across batch
        assert not torch.allclose(out[0], out[1])

    def test_gradients_flow(self, batch_xyz):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        out = model(batch_xyz)
        loss = out.sum()
        loss.backward()
        has_grad = False
        for param in model.parameters():
            if param.grad is not None and param.grad.abs().sum() > 0:
                has_grad = True
                break
        assert has_grad, "No gradients flowing through the model"

    def test_save_and_load(self, batch_xyz):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        model.eval()
        with torch.no_grad():
            out_before = model(batch_xyz)

        with tempfile.NamedTemporaryFile(suffix=".pt") as f:
            torch.save(model.state_dict(), f.name)
            model2 = PointNetPlusPlus(num_classes=3, in_channels=3)
            model2.load_state_dict(torch.load(f.name, weights_only=True))
            model2.eval()
            with torch.no_grad():
                out_after = model2(batch_xyz)

        assert torch.allclose(out_before, out_after)

    def test_variable_num_points(self):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        x = torch.randn(2, 512, 3)
        out = model(x)
        assert out.shape == (2, 3)

    def test_batch_size_one(self):
        model = PointNetPlusPlus(num_classes=3, in_channels=3)
        x = torch.randn(1, 2048, 3)
        out = model(x)
        assert out.shape == (1, 3)

    def test_hidden_channels_small(self):
        model = PointNetPlusPlus(
            num_classes=5, in_channels=6,
            hidden_channels=[16, 32, 64],
            dropout=0.7,
        )
        x = torch.randn(2, 512, 6)
        out = model(x)
        assert out.shape == (2, 5)

    def test_hidden_channels_single_layer(self):
        model = PointNetPlusPlus(
            num_classes=3, in_channels=3,
            hidden_channels=[128],
        )
        x = torch.randn(4, 1024, 3)
        out = model(x)
        assert out.shape == (4, 3)
        params = sum(p.numel() for p in model.parameters())
        assert params < 20000, f"Single-layer model should be small, got {params}"
