from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "08_model" / "compare_models.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH} — implement compare_models.py first")
    spec = importlib.util.spec_from_file_location("compare_models", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in compare_models.py")
    return getattr(mod, name)


@pytest.fixture
def results_dir(temp_dir):
    d = Path(temp_dir)

    ablation = {
        "struct_only_macro_f1": 0.58,
        "struct_only_macro_f1_std": 0.08,
        "combined_macro_f1": 0.71,
        "combined_macro_f1_std": 0.12,
        "struct_only_accuracy": 0.76,
        "combined_accuracy": 0.82,
        "rgb_accepted": True,
    }
    with open(d / "ablation_report.json", "w") as f:
        json.dump(ablation, f)

    baseline_dir = d / "baseline_results"
    baseline_dir.mkdir()
    baselines = {
        "models": {"rf": 0.5, "xgb": 0.55, "lgbm": 0.2},
        "best": "xgb",
        "best_macro_f1": 0.55,
    }
    with open(baseline_dir / "summary.json", "w") as f:
        json.dump(baselines, f)

    rf_metrics = {"mean_macro_f1": 0.5, "accuracy": 0.67, "std_macro_f1": 0.12, "accuracy_std": 0.09}
    xgb_metrics = {"mean_macro_f1": 0.55, "accuracy": 0.70, "std_macro_f1": 0.20, "accuracy_std": 0.16}
    lgbm_metrics = {"mean_macro_f1": 0.2, "accuracy": 0.40, "std_macro_f1": 0.05, "accuracy_std": 0.04}
    with open(baseline_dir / "rf_metrics.json", "w") as f:
        json.dump(rf_metrics, f)
    with open(baseline_dir / "xgb_metrics.json", "w") as f:
        json.dump(xgb_metrics, f)
    with open(baseline_dir / "lgbm_metrics.json", "w") as f:
        json.dump(lgbm_metrics, f)

    pointnet_dir = d / "pointnet_results"
    pointnet_dir.mkdir()
    pointnet = {
        "mean_macro_f1": 0.10,
        "std_macro_f1": 0.08,
        "config": {"n_folds": 3, "device": "cpu"},
    }
    with open(pointnet_dir / "metrics.json", "w") as f:
        json.dump(pointnet, f)

    return str(d)


class TestBuildComparison:
    def test_returns_dict(self, results_dir):
        fn = _import_func("build_comparison")
        result = fn(results_dir)
        assert isinstance(result, dict)

    def test_includes_all_model_groups(self, results_dir):
        fn = _import_func("build_comparison")
        result = fn(results_dir)
        assert "models" in result
        models = result["models"]
        assert "ablation_struct_rf" in models
        assert "ablation_combined_rf" in models
        assert "baseline_rf" in models
        assert "baseline_xgb" in models
        assert "baseline_lgbm" in models
        assert "pointnet" in models

    def test_each_model_has_expected_keys(self, results_dir):
        fn = _import_func("build_comparison")
        result = fn(results_dir)
        for key, model in result["models"].items():
            assert "type" in model, f"{key} missing 'type'"
            assert "macro_f1" in model, f"{key} missing 'macro_f1'"
            assert isinstance(model["macro_f1"], float), f"{key} macro_f1 not float"

    def test_best_model_by_f1(self, results_dir):
        fn = _import_func("build_comparison")
        result = fn(results_dir)
        assert "best" in result
        best = result["best"]
        assert "model_id" in best
        assert "macro_f1" in best
        assert best["model_id"] == "ablation_combined_rf"
        assert abs(best["macro_f1"] - 0.71) < 1e-6

    def test_all_models_have_non_null_f1(self, results_dir):
        fn = _import_func("build_comparison")
        result = fn(results_dir)
        for key, model in result["models"].items():
            assert model["macro_f1"] is not None, f"{key} has None macro_f1"
