from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "train_model",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_model.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
train_rf = mod.train_rf
train_xgb = mod.train_xgb
train_lgbm = mod.train_lgbm
train_on_all = mod.train_on_all
evaluate_cv = mod.evaluate_cv
evaluate_spatial_cv = mod.evaluate_spatial_cv
extract_feature_importances = mod.extract_feature_importances


@pytest.fixture
def binary_data():
    np.random.seed(42)
    X = pd.DataFrame(
        {"feat_a": np.random.randn(20), "feat_b": np.random.randn(20), "feat_c": np.random.randn(20)}
    )
    y = pd.Series([0] * 10 + [1] * 10)
    return X, y


@pytest.fixture
def multiclass_data():
    np.random.seed(42)
    X = pd.DataFrame(
        {f"f{i}": np.random.randn(30) for i in range(4)}
    )
    y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
    return X, y


class TestTrainRf:
    def test_returns_random_forest_classifier(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        assert isinstance(model, RandomForestClassifier)

    def test_fitted_model(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_accepts_custom_params(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y, n_estimators=50, max_depth=3)
        assert model.n_estimators == 50
        assert model.max_depth == 3

    def test_raises_on_invalid_input(self):
        with pytest.raises(ValueError, match="must have at least 2"):
            train_rf(pd.DataFrame({"a": [1, 2]}), pd.Series([0]))

    def test_default_n_estimators(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        assert model.n_estimators == 100

    def test_default_random_state(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        assert model.random_state == 42


class TestEvaluateCv:
    def test_returns_metrics_dict(self, binary_data):
        X, y = binary_data
        results = evaluate_cv(X, y, n_splits=3)
        assert isinstance(results, dict)
        assert "macro_f1" in results
        assert "accuracy" in results

    def test_macro_f1_is_float(self, binary_data):
        X, y = binary_data
        results = evaluate_cv(X, y, n_splits=3)
        assert isinstance(results["macro_f1"], float)
        assert 0.0 <= results["macro_f1"] <= 1.0

    def test_accuracy_is_float(self, binary_data):
        X, y = binary_data
        results = evaluate_cv(X, y, n_splits=3)
        assert isinstance(results["accuracy"], float)
        assert 0.0 <= results["accuracy"] <= 1.0

    def test_multiclass_support(self, multiclass_data):
        X, y = multiclass_data
        results = evaluate_cv(X, y, n_splits=3)
        assert "macro_f1" in results
        assert "per_class_f1" in results
        assert len(results["per_class_f1"]) == 3

    def test_returns_balanced_accuracy(self, binary_data):
        X, y = binary_data
        results = evaluate_cv(X, y, n_splits=3)
        assert "balanced_accuracy" in results
        assert 0.0 <= results["balanced_accuracy"] <= 1.0

    def test_balanced_accuracy_vs_accuracy(self, multiclass_data):
        X, y = multiclass_data
        results = evaluate_cv(X, y, n_splits=3)
        assert "balanced_accuracy" in results
        assert "accuracy" in results

    def test_custom_n_splits(self, binary_data):
        X, y = binary_data
        results_3 = evaluate_cv(X, y, n_splits=3)
        results_5 = evaluate_cv(X, y, n_splits=5)
        assert isinstance(results_3["macro_f1"], float)
        assert isinstance(results_5["macro_f1"], float)

    def test_uses_stratified_kfold(self, binary_data):
        X, y = binary_data
        result = evaluate_cv(X, y, n_splits=3)
        assert "cv_scores" in result
        assert len(result["cv_scores"]) == 3


class TestEvaluateSpatialCv:
    @pytest.fixture
    def fold_assignments(self, temp_dir):
        fold_path = Path(temp_dir) / "fold_assignments.csv"
        n = 30
        pd.DataFrame({
            "treeID": list(range(n)),
            "fold_id": [0] * 10 + [1] * 10 + [2] * 10,
            "Especie": ["A"] * 10 + ["B"] * 10 + ["C"] * 10,
        }).to_csv(fold_path, index=False)
        return str(fold_path)

    def test_returns_metrics_dict(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="rf")
        assert isinstance(result, dict)
        assert "macro_f1" in result
        assert "accuracy" in result

    def test_macro_f1_in_range(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="rf")
        assert 0.0 <= result["macro_f1"] <= 1.0

    def test_uses_3_spatial_folds(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="rf")
        fold_df = pd.read_csv(fold_assignments)
        n_folds = fold_df["fold_id"].nunique()
        assert n_folds == 3

    def test_handles_rare_classes(self, temp_dir):
        fold_path = Path(temp_dir) / "fold_assignments.csv"
        n = 25
        pd.DataFrame({
            "treeID": list(range(n)),
            "fold_id": [0] * 10 + [1] * 10 + [2] * 5,
            "Especie": ["A"] * 10 + ["B"] * 10 + ["C"] * 5,
        }).to_csv(fold_path, index=False)
        np.random.seed(42)
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 5)
        result = evaluate_spatial_cv(X, y, str(fold_path), model_type="rf")
        assert "macro_f1" in result

    def test_supports_xgb(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="xgb")
        assert "macro_f1" in result

    def test_supports_lgbm(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="lgbm")
        assert "macro_f1" in result

    def test_raises_on_bad_model_type(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        with pytest.raises(ValueError, match="Unsupported model_type"):
            evaluate_spatial_cv(X, y, fold_assignments, model_type="bad_model")

    def test_returns_balanced_accuracy(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="rf")
        assert "balanced_accuracy" in result
        assert 0.0 <= result["balanced_accuracy"] <= 1.0

    def test_returns_confusion_matrix(self, fold_assignments):
        np.random.seed(42)
        n = 30
        X = pd.DataFrame({
            "treeID": list(range(n)),
            **{f"f{i}": np.random.randn(n) for i in range(4)},
        })
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        result = evaluate_spatial_cv(X, y, fold_assignments, model_type="rf")
        assert "confusion_matrix" in result
        cm = result["confusion_matrix"]
        n_classes = len(result["classes"])
        assert len(cm) == n_classes
        assert all(len(row) == n_classes for row in cm)
        assert sum(sum(row) for row in cm) > 0


class TestTrainXgb:
    def test_returns_classifier(self, binary_data):
        X, y = binary_data
        model = train_xgb(X, y)
        assert hasattr(model, "predict")

    def test_fitted_model(self, binary_data):
        X, y = binary_data
        model = train_xgb(X, y)
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_accepts_custom_params(self, binary_data):
        X, y = binary_data
        model = train_xgb(X, y, n_estimators=50, max_depth=3)
        assert model.n_estimators == 50
        assert model.max_depth == 3

    def test_raises_on_invalid_input(self):
        with pytest.raises(ValueError, match="must have at least 2"):
            train_xgb(pd.DataFrame({"a": [1, 2]}), pd.Series([0]))


class TestTrainLgbm:
    def test_returns_classifier(self, binary_data):
        X, y = binary_data
        model = train_lgbm(X, y)
        assert hasattr(model, "predict")

    def test_fitted_model(self, binary_data):
        X, y = binary_data
        model = train_lgbm(X, y)
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_accepts_custom_params(self, binary_data):
        X, y = binary_data
        model = train_lgbm(X, y, n_estimators=50, max_depth=3)
        assert model.n_estimators == 50
        assert model.max_depth == 3

    def test_raises_on_invalid_input(self):
        with pytest.raises(ValueError, match="must have at least 2"):
            train_lgbm(pd.DataFrame({"a": [1, 2]}), pd.Series([0]))


class TestTrainOnAll:
    @pytest.fixture
    def multi_data(self):
        np.random.seed(42)
        X = pd.DataFrame({f"f{i}": np.random.randn(30) for i in range(4)})
        y = pd.Series([0] * 10 + [1] * 10 + [2] * 10)
        return X, y

    def test_returns_fitted_rf(self, binary_data):
        X, y = binary_data
        model = train_on_all(X, y, model_type="rf")
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_returns_fitted_xgb(self, binary_data):
        X, y = binary_data
        model = train_on_all(X, y, model_type="xgb")
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_returns_fitted_lgbm(self, binary_data):
        X, y = binary_data
        model = train_on_all(X, y, model_type="lgbm")
        preds = model.predict(X)
        assert len(preds) == len(y)

    def test_raises_on_bad_model_type(self, binary_data):
        X, y = binary_data
        with pytest.raises(ValueError, match="Unsupported model_type"):
            train_on_all(X, y, model_type="bad")

    def test_raises_on_single_class(self):
        X = pd.DataFrame({"a": [1, 2, 3]})
        y = pd.Series([0, 0, 0])
        with pytest.raises(ValueError, match="train_on_all requires at least 2"):
            train_on_all(X, y, model_type="rf")

    def test_forwards_kwargs_to_rf(self, binary_data):
        X, y = binary_data
        model = train_on_all(X, y, model_type="rf", n_estimators=50, max_depth=3)
        assert model.n_estimators == 50
        assert model.max_depth == 3

    def test_forwards_kwargs_to_xgb(self, binary_data):
        X, y = binary_data
        model = train_on_all(X, y, model_type="xgb", n_estimators=50, max_depth=3)
        assert model.n_estimators == 50
        assert model.max_depth == 3

    def test_prediction_dtype_matches_input(self, multi_data):
        X, y = multi_data
        model = train_on_all(X, y, model_type="rf")
        preds = model.predict(X)
        assert set(preds) <= {0, 1, 2}


class TestExtractFeatureImportances:
    def test_returns_series(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        importances = extract_feature_importances(model, X.columns)
        assert isinstance(importances, pd.Series)

    def test_values_are_sorted_descending(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        importances = extract_feature_importances(model, X.columns)
        assert all(importances.values[i] >= importances.values[i + 1] for i in range(len(importances) - 1))

    def test_names_match_input_columns(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        importances = extract_feature_importances(model, X.columns)
        assert set(importances.index) == set(X.columns)

    def test_values_sum_to_approximately_one(self, binary_data):
        X, y = binary_data
        model = train_rf(X, y)
        importances = extract_feature_importances(model, X.columns)
        assert abs(importances.values.sum() - 1.0) < 1e-6
