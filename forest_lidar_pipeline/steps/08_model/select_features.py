from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from tune_baselines import prepare_data  # noqa: E402
from train_model import evaluate_spatial_cv, train_rf, extract_feature_importances  # noqa: E402

logger = logging.getLogger(__name__)


def select_top_features(
    X: pd.DataFrame,
    y: pd.Series,
    fold_path: str | Path,
    corr_threshold: float = 0.9,
    top_k: int = 25,
    random_state: int = 42,
) -> pd.DataFrame:
    """Rank features by RF importance after pruning highly-correlated ones.

    With many features and few samples, redundant features add noise. This
    returns an importance-ranked table with a correlated-neighbor flag so the
    caller can pick a compact, decorrelated subset.
    """
    feature_cols = [c for c in X.columns if c not in ("treeID", "fold_id")]
    X_f = X[feature_cols].copy()

    full_imp = _importance_ranking(X_f, y, fold_path, random_state)

    corr = X_f.corr().abs()
    keep: list[str] = []
    for col in full_imp["name"]:
        if not keep:
            keep.append(col)
            continue
        max_corr = max(corr.loc[col, k] for k in keep)
        if max_corr < corr_threshold:
            keep.append(col)
        if len(keep) >= top_k:
            break

    ranked = full_imp.copy()
    ranked["selected"] = ranked["name"].isin(keep)
    return ranked


def _importance_ranking(
    X_f: pd.DataFrame, y: pd.Series, fold_path: str | Path, random_state: int
) -> pd.DataFrame:
    model = train_rf(X_f, y, n_estimators=400, random_state=random_state,
                     class_weight="balanced_subsample", max_depth=10, min_samples_leaf=1)
    imp = extract_feature_importances(model, X_f.columns)
    return pd.DataFrame({
        "name": imp.index,
        "importance": imp.values,
        "rank": range(1, len(imp) + 1),
    })


def evaluate_subset(
    X: pd.DataFrame,
    y: pd.Series,
    fold_path: str | Path,
    feature_names: list[str],
    random_state: int = 42,
) -> dict[str, Any]:
    X_sub = X[["treeID", "fold_id"] + feature_names].copy()
    return evaluate_spatial_cv(
        X_sub, y, str(fold_path),
        model_type="rf",
        n_estimators=375,
        random_state=random_state,
        class_weight="balanced_subsample",
        max_depth=9,
        min_samples_leaf=1,
    )


def compare_subsets(
    feature_path: str | Path,
    fold_path: str | Path,
    output_dir: str | Path,
    corr_threshold: float = 0.9,
    max_k: int = 25,
    random_state: int = 42,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    X, y = prepare_data(feature_path, fold_path)
    feature_cols = [c for c in X.columns if c not in ("treeID", "fold_id")]
    logger.info("Loaded %d labeled samples, %d features", len(y), len(feature_cols))

    full_metrics = evaluate_spatial_cv(
        X, y, str(fold_path), model_type="rf",
        n_estimators=375, random_state=random_state,
        class_weight="balanced_subsample", max_depth=9, min_samples_leaf=1,
    )
    logger.info("Full %d features — macro-F1: %.4f", len(feature_cols), full_metrics["macro_f1"])

    ranked = select_top_features(X, y, fold_path, corr_threshold, max_k, random_state)
    ranked.to_csv(output_dir / "feature_importance_ranked.csv", index=False)

    results_df = pd.DataFrame({"n_features": [len(feature_cols)], "macro_f1": [full_metrics["macro_f1"]]})
    subset_results: list[dict] = []

    for k in np.linspace(5, min(max_k, len(feature_cols)), 5, dtype=int):
        selected = ranked[ranked["selected"]].head(k)["name"].tolist()
        if not selected:
            continue
        metrics = evaluate_subset(X, y, fold_path, selected, random_state)
        subset_results.append(
            {"k": len(selected), "macro_f1": metrics["macro_f1"],
             "balanced_accuracy": metrics["balanced_accuracy"], "names": selected}
        )
        logger.info("Top %2d — macro-F1: %.4f", len(selected), metrics["macro_f1"])

    best_subset = max(subset_results, key=lambda r: r["macro_f1"])
    report = {
        "n_features_full": len(feature_cols),
        "macro_f1_full": full_metrics["macro_f1"],
        "corr_threshold": corr_threshold,
        "best_subset": {
            "k": best_subset["k"],
            "macro_f1": best_subset["macro_f1"],
            "balanced_accuracy": best_subset["balanced_accuracy"],
            "features": best_subset["names"],
        },
        "subset_curve": [
            {"k": r["k"], "macro_f1": r["macro_f1"], "balanced_accuracy": r["balanced_accuracy"]}
            for r in subset_results
        ],
    }

    with open(output_dir / "feature_selection_report.json", "w") as f:
        json.dump(report, f, indent=2)
    logger.info("Feature-selection report written to %s", output_dir / "feature_selection_report.json")
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    import argparse
    parser = argparse.ArgumentParser(
        description="Analyze feature selection for species classification via spatial CV"
    )
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--corr-threshold", type=float, default=0.9)
    parser.add_argument("--max-k", type=int, default=25)
    parser.add_argument("--random-state", type=int, default=42)
    args = parser.parse_args()
    report = compare_subsets(
        args.feature_path, args.fold_path, args.output_dir,
        corr_threshold=args.corr_threshold, max_k=args.max_k,
        random_state=args.random_state,
    )
    print(json.dumps(report, indent=2))