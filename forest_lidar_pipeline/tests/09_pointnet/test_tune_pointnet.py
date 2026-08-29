from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import optuna
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "tune_pointnet",
    Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "tune_pointnet.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

suggest_config = mod.suggest_config


@pytest.fixture
def study():
    return optuna.create_study()


class TestSuggestConfig:
    def test_returns_all_keys(self, study):
        cfg = suggest_config(study.ask())
        expected = {"lr", "weight_decay", "dropout", "batch_size", "n_points",
                    "hidden_channels", "use_rgb"}
        assert expected <= set(cfg)

    def test_lr_is_log_range(self, study):
        cfg = suggest_config(study.ask())
        assert 1e-4 <= cfg["lr"] <= 1e-2

    def test_use_rgb_is_bool(self, study):
        cfg = suggest_config(study.ask())
        assert isinstance(cfg["use_rgb"], bool)

    def test_hidden_channels_is_valid_string(self, study):
        cfg = suggest_config(study.ask())
        parts = [int(x) for x in cfg["hidden_channels"].split()]
        assert len(parts) >= 3

    def test_deterministic_with_seed(self):
        def sample(seed: int) -> dict:
            s = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=seed))
            return suggest_config(s.ask())

        first = sample(42)
        second = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=42))
        assert first == suggest_config(second.ask())