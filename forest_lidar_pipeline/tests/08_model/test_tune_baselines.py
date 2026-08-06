from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "tune_baselines",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "tune_baselines.py",
)
tune_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tune_mod)

suggest_params = tune_mod.suggest_params
prepare_data = tune_mod.prepare_data


@pytest.fixture
def labeled_features(tmp_path: Path) -> tuple[Path, Path]:
    import numpy as np

    rng = np.random.RandomState(0)
    n = 12
    tree_ids = list(range(100, 100 + n))
    species = ["SCLO"] * 6 + ["CAPA"] * 3 + ["ASQU"] * 3

    features = pd.DataFrame(
        {"treeID": tree_ids, "h_p50": rng.rand(n), "h_p90": rng.rand(n), "mean_r": rng.rand(n)}
    )
    fold = pd.DataFrame(
        {
            "treeID": tree_ids,
            "fold_id": [0] * 4 + [1] * 4 + [2] * 4,
            "Especie": species,
        }
    )
    feat_path = tmp_path / "features.parquet"
    fold_path = tmp_path / "folds.csv"
    features.to_parquet(feat_path, index=False)
    fold.to_csv(fold_path, index=False)
    return feat_path, fold_path


class TestPrepareData:
    def test_merges_folds_and_fills_na(self, labeled_features):
        feat, fold = labeled_features
        X, y = prepare_data(feat, fold)
        assert "treeID" in X.columns
        assert "fold_id" in X.columns
        assert "h_p50" in X.columns
        assert len(X) == len(y) == 12
        assert X[["h_p50", "h_p90", "mean_r"]].isna().sum().sum() == 0

    def test_drops_empty_species(self, tmp_path: Path):
        import numpy as np
        rng = np.random.RandomState(2)
        feat = pd.DataFrame({"treeID": [1, 2, 3, 4], "h_p50": rng.rand(4)})
        fold = pd.DataFrame(
            {"treeID": [1, 2, 3, 4], "fold_id": [0, 0, 1, 1], "Especie": ["SCLO", "", "CAPA", None]}
        )
        fp = tmp_path / "f.parquet"
        fc = tmp_path / "fc.csv"
        feat.to_parquet(fp, index=False)
        fold.to_csv(fc, index=False)
        X, y = prepare_data(fp, fc)
        assert len(X) == 2
        assert "CAPA" in set(y)


class TestSuggestParams:
    def test_rf_keys(self):
        import optuna
        study = optuna.create_study()
        params = suggest_params(study.ask(), "rf")
        assert {"n_estimators", "max_depth", "min_samples_leaf", "class_weight"} <= set(params)

    def test_xgb_has_learning_rate(self):
        import optuna
        study = optuna.create_study()
        params = suggest_params(study.ask(), "xgb")
        assert "learning_rate" in params

    def test_lgbm_has_learning_rate(self):
        import optuna
        study = optuna.create_study()
        params = suggest_params(study.ask(), "lgbm")
        assert "learning_rate" in params

    def test_invalid_model(self):
        import optuna
        study = optuna.create_study()
        with pytest.raises(ValueError):
            suggest_params(study.ask(), "svm")