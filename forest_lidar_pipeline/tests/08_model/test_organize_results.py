from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "08_model" / "organize_results.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH}")
    spec = importlib.util.spec_from_file_location("organize_results", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in organize_results.py")
    return getattr(mod, name)


@pytest.fixture
def results_data(temp_dir):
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

    bd = d / "baseline_results"
    bd.mkdir()
    summary = {"models": {"rf": 0.5, "xgb": 0.55, "lgbm": 0.2}, "best": "xgb", "best_macro_f1": 0.55}
    with open(bd / "summary.json", "w") as f:
        json.dump(summary, f)

    np.random.seed(42)
    X_train = pd.DataFrame({f"f{i}": np.random.randn(30) for i in range(4)})
    y_train = pd.Series(["SCLO"] * 10 + ["CAPA"] * 10 + ["ASQU"] * 10)
    from sklearn.ensemble import RandomForestClassifier
    import joblib as _jl

    for mt, mf1, acc in [("rf", 0.5, 0.67), ("xgb", 0.55, 0.70), ("lgbm", 0.2, 0.40)]:
        metrics = {"mean_macro_f1": mf1, "accuracy": acc, "std_macro_f1": 0.1, "accuracy_std": 0.05}
        with open(bd / f"{mt}_metrics.json", "w") as f:
            json.dump(metrics, f)
        model = RandomForestClassifier(n_estimators=10, random_state=42)
        model.fit(X_train, y_train)
        _jl.dump(model, bd / f"{mt}_model.joblib")

    pnd = d / "pointnet_results"
    pnd.mkdir()
    pointnet = {"mean_macro_f1": 0.10, "std_macro_f1": 0.08, "config": {"n_folds": 3, "device": "cpu"}}
    with open(pnd / "metrics.json", "w") as f:
        json.dump(pointnet, f)

    ft = d / "features"
    ft.mkdir()
    np.random.seed(42)
    n = 30
    feature_data = {f"f{i}": np.random.randn(n) for i in range(4)}
    feature_data["treeID"] = list(range(n))
    feature_df = pd.DataFrame(feature_data)
    feature_df.to_parquet(ft / "features.parquet", index=False)

    return str(d), str(ft / "features.parquet")


class TestOrganizeResults:
    def test_creates_model_folders(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data
        out = str(Path(temp_dir) / "model_results")

        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        out_path = Path(out)
        assert (out_path / "rf").is_dir()
        assert (out_path / "xgb").is_dir()
        assert (out_path / "lgbm").is_dir()

    def test_each_folder_has_expected_files(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data
        out = str(Path(temp_dir) / "model_results")

        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        for model in ("rf", "xgb", "lgbm"):
            folder = Path(out) / model
            assert (folder / "metrics.json").exists(), f"{model} missing metrics.json"
            assert (folder / "predictions.csv").exists(), f"{model} missing predictions.csv"

    def test_comparison_has_all_models(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data
        out = str(Path(temp_dir) / "model_results")

        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        with open(Path(out) / "comparison.json") as f:
            comparison = json.load(f)
        assert "models" in comparison
        assert "ablation_struct_rf" in comparison["models"]
        assert "ablation_combined_rf" in comparison["models"]
        assert "baseline_rf" in comparison["models"]
        assert "baseline_xgb" in comparison["models"]
        assert "baseline_lgbm" in comparison["models"]
        assert "pointnet" in comparison["models"]
        assert "best" in comparison

    def test_predictions_have_correct_shape(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data
        out = str(Path(temp_dir) / "model_results")

        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        for model in ("rf", "xgb", "lgbm"):
            df = pd.read_csv(Path(out) / model / "predictions.csv")
            assert len(df) == 30
            assert "treeID" in df.columns
            assert "predicted_species" in df.columns

    def test_pointnet_metrics_in_comparison(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data
        out = str(Path(temp_dir) / "model_results")

        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        with open(Path(out) / "comparison.json") as f:
            comparison = json.load(f)
        pn = comparison["models"]["pointnet"]
        assert abs(pn["macro_f1"] - 0.10) < 1e-6

    def test_pointnet_folder_has_predictions(self, results_data, temp_dir):
        fn = _import_func("organize_results")
        results_dir, feature_path = results_data

        pn_pred_dir = Path(results_dir) / "pointnet_predictions"
        pn_pred_dir.mkdir(exist_ok=True)
        pred_df = pd.DataFrame({
            "treeID": list(range(30)),
            "predicted_species": ["SCLO"] * 30,
        })
        pred_df.to_csv(pn_pred_dir / "predictions.csv", index=False)

        out = str(Path(temp_dir) / "model_results")
        fn(results_dir=results_dir, feature_path=feature_path, output_dir=out)

        pn_folder = Path(out) / "pointnet"
        assert (pn_folder / "predictions.csv").exists()
        df = pd.read_csv(pn_folder / "predictions.csv")
        assert len(df) == 30
