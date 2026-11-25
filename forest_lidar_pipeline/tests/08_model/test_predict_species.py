from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "08_model" / "predict_species.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH} — implement predict_species.py first")
    spec = importlib.util.spec_from_file_location("predict_species", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in predict_species.py")
    return getattr(mod, name)


@pytest.fixture
def model_dir(temp_dir):
    md = Path(temp_dir)
    summary = {
        "models": {"rf": 0.5, "xgb": 0.55, "lgbm": 0.2},
        "best": "xgb",
        "best_macro_f1": 0.55,
        "config": {"n_estimators": 100, "seed": 42},
    }
    with open(md / "summary.json", "w") as f:
        json.dump(summary, f)
    return str(md)


@pytest.fixture
def labeled_forest(temp_dir):
    np.random.seed(42)
    n = 30
    tree_ids = list(range(n))
    species_names = ["SCLO"] * 10 + ["CAPA"] * 10 + ["ASQU"] * 10

    feature_data = {f"f{i}": np.random.randn(n) for i in range(4)}
    feature_data["treeID"] = tree_ids
    ft_path = Path(temp_dir) / "features.parquet"
    pd.DataFrame(feature_data).to_parquet(ft_path, index=False)

    X = pd.DataFrame({f"f{i}": np.random.randn(n) for i in range(4)})
    y = pd.Series(species_names)
    from sklearn.ensemble import RandomForestClassifier
    model = RandomForestClassifier(n_estimators=10, random_state=42)
    model.fit(X, y)
    model_path = Path(temp_dir) / "rf_model.joblib"
    import joblib
    joblib.dump(model, model_path)

    summary = {
        "models": {"rf": 0.5, "xgb": 0.55, "lgbm": 0.2},
        "best": "rf",
        "best_macro_f1": 0.55,
        "config": {"n_estimators": 100, "seed": 42},
    }
    with open(Path(temp_dir) / "summary.json", "w") as f:
        json.dump(summary, f)

    return str(ft_path), str(temp_dir)


class TestFindBestModel:
    def test_finds_best_model(self, model_dir):
        fn = _import_func("find_best_model")
        best = fn(model_dir)
        assert best == "xgb"

    def test_raises_on_missing_summary(self, temp_dir):
        fn = _import_func("find_best_model")
        with pytest.raises(FileNotFoundError, match="summary.json"):
            fn(temp_dir)

    def test_returns_string(self, model_dir):
        fn = _import_func("find_best_model")
        best = fn(model_dir)
        assert isinstance(best, str)


class TestPredictSpecies:
    def test_predicts_all_trees(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        report = ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        pred_path = output_dir / "predictions.csv"
        assert pred_path.exists()
        df = pd.read_csv(pred_path)
        assert len(df) == 30

    def test_output_columns(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        df = pd.read_csv(output_dir / "predictions.csv")
        expected_prefixes = ["treeID", "predicted_species"]
        assert list(df.columns[:2]) == expected_prefixes
        prob_cols = [c for c in df.columns if c.startswith("prob_")]
        assert sorted(prob_cols) == prob_cols
        assert len(df.columns) == 2 + 3

    def test_probabilities_sum_to_one(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        df = pd.read_csv(output_dir / "predictions.csv")
        prob_cols = [c for c in df.columns if c.startswith("prob_")]
        sums = df[prob_cols].sum(axis=1)
        assert np.allclose(sums, 1.0, atol=1e-6)

    def test_returns_report_dict(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        report = ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        assert isinstance(report, dict)
        assert "model_type" in report
        assert "n_trees" in report
        assert report["n_trees"] == 30

    def test_uses_default_params(self, temp_dir):
        md = Path(temp_dir)
        summary = {
            "models": {"rf": 0.5, "xgb": 0.55, "lgbm": 0.2},
            "best": "xgb",
            "best_macro_f1": 0.55,
        }
        with open(md / "summary.json", "w") as f:
            json.dump(summary, f)
        fn = _import_func("find_best_model")
        best = fn(str(md))
        assert best == "xgb"

    def test_parquet_file_exists(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        parquet_path = output_dir / "predictions.parquet"
        assert parquet_path.exists()

    def test_parquet_has_same_columns_as_csv(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        csv_df = pd.read_csv(output_dir / "predictions.csv")
        pq_df = pd.read_parquet(output_dir / "predictions.parquet")
        assert list(csv_df.columns) == list(pq_df.columns)
        assert len(csv_df) == len(pq_df)

    def test_parquet_preserves_probability_sum(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        pq_df = pd.read_parquet(output_dir / "predictions.parquet")
        prob_cols = [c for c in pq_df.columns if c.startswith("prob_")]
        if prob_cols:
            sums = pq_df[prob_cols].sum(axis=1)
            assert np.allclose(sums, 1.0, atol=1e-6)

    def test_parquet_csv_content_matches(self, labeled_forest):
        ps = _import_func("predict_species")
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "predictions"
        ps(
            feature_path=feature_path,
            model_dir=model_dir,
            output_dir=str(output_dir),
            model_type="rf",
        )
        csv_df = pd.read_csv(output_dir / "predictions.csv")
        pq_df = pd.read_parquet(output_dir / "predictions.parquet")
        pd.testing.assert_frame_equal(csv_df, pq_df)


class TestPredictSpeciesXGB:
    def test_xgb_includes_proba_columns(self, temp_dir):
        np.random.seed(42)
        n = 30
        tree_ids = list(range(n))
        species_names = ["SCLO"] * 10 + ["CAPA"] * 10 + ["ASQU"] * 10
        feature_data = {f"f{i}": np.random.randn(n) for i in range(4)}
        feature_data["treeID"] = tree_ids
        ft_path = Path(temp_dir) / "features.parquet"
        pd.DataFrame(feature_data).to_parquet(ft_path, index=False)

        X = pd.DataFrame({f"f{i}": np.random.randn(n) for i in range(4)})
        y = pd.Series(species_names)
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).parent.parent.parent / "steps" / "08_model"))
        from train_model import train_xgb
        model = train_xgb(X, y, n_estimators=10)
        model_path = Path(temp_dir) / "xgb_model.joblib"
        import joblib
        joblib.dump(model, model_path)

        summary = {"models": {"xgb": 0.5}, "best": "xgb"}
        with open(Path(temp_dir) / "summary.json", "w") as f:
            json.dump(summary, f)

        ps = _import_func("predict_species")
        ps(
            feature_path=str(ft_path),
            model_dir=str(temp_dir),
            output_dir=str(Path(temp_dir) / "out"),
            model_type="xgb",
        )
        df = pd.read_csv(Path(temp_dir) / "out" / "predictions.csv")
        prob_cols = [c for c in df.columns if c.startswith("prob_")]
        assert len(prob_cols) == 3


class TestPredictSpeciesCLI:
    def test_cli_predicts_rf(self, labeled_forest):
        import subprocess
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "cli_output"
        cli = _MODULE_PATH
        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--model-dir", model_dir,
                "--output-dir", str(output_dir),
                "--model-type", "rf",
            ],
            capture_output=True, text=True,
            timeout=60,
            # Si el subprocess aborta al cerrar (SIGABRT de una librería C++),
            # PYTHONFAULTHANDLER imprime el stack completo en stderr.
            env={**os.environ, "PYTHONFAULTHANDLER": "1"},
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert (output_dir / "predictions.csv").exists()
        df = pd.read_csv(output_dir / "predictions.csv")
        assert len(df) == 30

    def test_cli_best_model_auto_detect(self, labeled_forest):
        import subprocess
        feature_path, model_dir = labeled_forest
        output_dir = Path(model_dir) / "cli_best"
        cli = _MODULE_PATH
        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--model-dir", model_dir,
                "--output-dir", str(output_dir),
            ],
            capture_output=True, text=True,
            timeout=60,
            env={**os.environ, "PYTHONFAULTHANDLER": "1"},
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert (output_dir / "predictions.csv").exists()
        assert (output_dir / "prediction_report.json").exists()
