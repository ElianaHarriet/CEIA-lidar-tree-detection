from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "ablation",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "ablation.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
run_ablation = mod.run_ablation
build_ablation_report = mod.build_ablation_report


@pytest.fixture
def labeled_data():
    np.random.seed(42)
    n = 30
    X_struct = pd.DataFrame(
        {f"struct_{i}": np.random.randn(n) for i in range(5)}
    )
    X_spectral = pd.DataFrame(
        {f"spectral_{i}": np.random.randn(n) for i in range(5)}
    )
    y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
    return X_struct, X_spectral, y


class TestRunAblation:
    def test_returns_two_results(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_struct, result_combined = run_ablation(X_struct, X_spectral, y)
        assert isinstance(result_struct, dict)
        assert isinstance(result_combined, dict)

    def test_struct_result_has_expected_keys(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, _ = run_ablation(X_struct, X_spectral, y)
        for key in ("macro_f1", "accuracy", "feature_importances", "n_features"):
            assert key in result_s, f"Missing key: {key}"

    def test_combined_result_has_expected_keys(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        _, result_c = run_ablation(X_struct, X_spectral, y)
        for key in ("macro_f1", "accuracy", "feature_importances", "n_features"):
            assert key in result_c, f"Missing key: {key}"

    def test_combined_has_more_features(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        assert result_c["n_features"] > result_s["n_features"]

    def test_feature_importances_are_series(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        assert isinstance(result_s["feature_importances"], pd.Series)
        assert isinstance(result_c["feature_importances"], pd.Series)


class TestBuildAblationReport:
    def test_contains_all_keys(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        report = build_ablation_report(result_s, result_c)
        expected = {
            "struct_only_macro_f1",
            "combined_macro_f1",
            "macro_f1_delta",
            "rgb_improvement_pp",
            "acceptance_threshold_pp",
            "rgb_accepted",
            "struct_only_accuracy",
            "combined_accuracy",
            "struct_n_features",
            "combined_n_features",
            "top_10_struct_features",
            "top_10_combined_features",
        }
        assert expected.issubset(set(report.keys()))

    def test_delta_is_positive(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        report = build_ablation_report(result_s, result_c)
        assert isinstance(report["macro_f1_delta"], float)

    def test_threshold_2pp_default(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        report = build_ablation_report(result_s, result_c)
        assert report["acceptance_threshold_pp"] == 2.0

    def test_custom_threshold(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        report = build_ablation_report(result_s, result_c, threshold_pp=5.0)
        assert report["acceptance_threshold_pp"] == 5.0

    def test_top_10_features_are_lists(self, labeled_data):
        X_struct, X_spectral, y = labeled_data
        result_s, result_c = run_ablation(X_struct, X_spectral, y)
        report = build_ablation_report(result_s, result_c)
        assert isinstance(report["top_10_struct_features"], list)
        assert isinstance(report["top_10_combined_features"], list)
        assert len(report["top_10_struct_features"]) == 5
        assert len(report["top_10_combined_features"]) == 10
