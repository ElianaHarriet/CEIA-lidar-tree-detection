from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "train_model",
    Path(__file__).parent / "train_model.py",
)
_tm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tm)
evaluate_cv = _tm.evaluate_cv
extract_feature_importances = _tm.extract_feature_importances
train_rf = _tm.train_rf


def run_ablation(
    X_struct: pd.DataFrame,
    X_spectral: pd.DataFrame,
    y: pd.Series,
    n_splits: int = 5,
    n_estimators: int = 100,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced_subsample",
    max_depth: int | None = None,
    min_samples_leaf: int = 1,
) -> tuple[dict[str, Any], dict[str, Any]]:
    X_combined = pd.concat([X_struct, X_spectral], axis=1)

    cv_s = evaluate_cv(X_struct, y, n_splits=n_splits, n_estimators=n_estimators, random_state=random_state,
                       class_weight=class_weight, max_depth=max_depth,
                       min_samples_leaf=min_samples_leaf)
    model_s = train_rf(X_struct, y, n_estimators=n_estimators, random_state=random_state,
                       class_weight=class_weight, max_depth=max_depth,
                       min_samples_leaf=min_samples_leaf)
    fi_s = extract_feature_importances(model_s, X_struct.columns)

    result_struct = {
        "macro_f1": cv_s["macro_f1"],
        "macro_f1_std": cv_s["macro_f1_std"],
        "accuracy": cv_s["accuracy"],
        "accuracy_std": cv_s["accuracy_std"],
        "balanced_accuracy": cv_s["balanced_accuracy"],
        "balanced_accuracy_std": cv_s["balanced_accuracy_std"],
        "feature_importances": fi_s,
        "n_features": X_struct.shape[1],
        "per_class_f1": cv_s["per_class_f1"],
    }

    cv_c = evaluate_cv(X_combined, y, n_splits=n_splits, n_estimators=n_estimators, random_state=random_state,
                       class_weight=class_weight, max_depth=max_depth,
                       min_samples_leaf=min_samples_leaf)
    model_c = train_rf(X_combined, y, n_estimators=n_estimators, random_state=random_state,
                       class_weight=class_weight, max_depth=max_depth,
                       min_samples_leaf=min_samples_leaf)
    fi_c = extract_feature_importances(model_c, X_combined.columns)

    result_combined = {
        "macro_f1": cv_c["macro_f1"],
        "macro_f1_std": cv_c["macro_f1_std"],
        "accuracy": cv_c["accuracy"],
        "accuracy_std": cv_c["accuracy_std"],
        "balanced_accuracy": cv_c["balanced_accuracy"],
        "balanced_accuracy_std": cv_c["balanced_accuracy_std"],
        "feature_importances": fi_c,
        "n_features": X_combined.shape[1],
        "per_class_f1": cv_c["per_class_f1"],
    }

    return result_struct, result_combined


def build_ablation_report(
    result_struct: dict[str, Any],
    result_combined: dict[str, Any],
    threshold_pp: float = 2.0,
) -> dict[str, Any]:
    delta = result_combined["macro_f1"] - result_struct["macro_f1"]
    delta_pp = delta * 100
    rgb_improvement_pp = round(delta_pp, 2)
    struct_imp = result_struct["feature_importances"]
    combined_imp = result_combined["feature_importances"]

    return {
        "struct_only_macro_f1": round(result_struct["macro_f1"], 4),
        "struct_only_macro_f1_std": round(result_struct["macro_f1_std"], 4),
        "combined_macro_f1": round(result_combined["macro_f1"], 4),
        "combined_macro_f1_std": round(result_combined["macro_f1_std"], 4),
        "macro_f1_delta": round(delta, 4),
        "rgb_improvement_pp": rgb_improvement_pp,
        "acceptance_threshold_pp": threshold_pp,
        "rgb_accepted": delta_pp >= threshold_pp,
        "struct_only_accuracy": round(result_struct["accuracy"], 4),
        "combined_accuracy": round(result_combined["accuracy"], 4),
        "struct_only_balanced_accuracy": round(result_struct["balanced_accuracy"], 4),
        "combined_balanced_accuracy": round(result_combined["balanced_accuracy"], 4),
        "struct_n_features": result_struct["n_features"],
        "combined_n_features": result_combined["n_features"],
        "struct_per_class_f1": result_struct.get("per_class_f1", []),
        "combined_per_class_f1": result_combined.get("per_class_f1", []),
        "top_10_struct_features": [
            {"name": k, "importance": round(v, 4)}
            for k, v in struct_imp.head(10).items()
        ],
        "top_10_combined_features": [
            {"name": k, "importance": round(v, 4)}
            for k, v in combined_imp.head(10).items()
        ],
    }
