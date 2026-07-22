from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from train_model import evaluate_spatial_cv  # noqa: E402

logger = logging.getLogger(__name__)

SUPPORTED_MODELS = ["rf", "xgb", "lgbm"]


def train_baselines(
    feature_path: str | Path,
    fold_path: str | Path,
    output_dir: str | Path,
    models: list[str] | None = None,
    n_estimators: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    if models is None:
        models = SUPPORTED_MODELS
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    features = pd.read_parquet(feature_path)
    fold_df = pd.read_csv(fold_path)
    merged = features.merge(fold_df[["treeID", "fold_id", "Especie"]], on="treeID", how="inner")
    merged = merged.dropna(subset=["Especie"])
    merged = merged[merged["Especie"].astype(str).str.strip() != ""].reset_index(drop=True)

    feature_cols = [c for c in features.columns if c != "treeID"]
    X = merged[["treeID", "fold_id"] + feature_cols]
    y = merged["Especie"].astype(str)

    for col in feature_cols:
        if X[col].dtype == object:
            X[col] = pd.to_numeric(X[col], errors="coerce")
    X[feature_cols] = X[feature_cols].fillna(0)

    results: dict[str, Any] = {}
    all_metrics: dict[str, float] = {}

    for model_type in models:
        logger.info("Training %s with spatial CV...", model_type)
        metrics = evaluate_spatial_cv(
            X, y, str(fold_path),
            model_type=model_type,
            n_estimators=n_estimators,
            random_state=seed,
        )
        model_result = {
            "model_type": model_type,
            "mean_macro_f1": metrics["macro_f1"],
            "std_macro_f1": metrics["macro_f1_std"],
            "accuracy": metrics["accuracy"],
            "accuracy_std": metrics["accuracy_std"],
            "per_class_f1": metrics["per_class_f1"],
            "classes": metrics["classes"],
            "config": {
                "n_estimators": n_estimators,
                "seed": seed,
            },
        }
        model_path = output_dir / f"{model_type}_metrics.json"
        with open(model_path, "w") as f:
            json.dump(model_result, f, indent=2)
        logger.info("Saved %s metrics to %s", model_type, model_path)

        results[model_type] = model_result
        all_metrics[model_type] = metrics["macro_f1"]

    best_model = max(all_metrics, key=all_metrics.get)
    summary = {
        "models": all_metrics,
        "best": best_model,
        "best_macro_f1": all_metrics[best_model],
        "config": {
            "n_estimators": n_estimators,
            "seed": seed,
        },
    }
    summary_path = output_dir / "summary.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("Saved summary to %s", summary_path)

    return results


def load_params(params_path: str = "params.yaml") -> dict[str, Any]:
    with open(params_path) as f:
        cfg = yaml.safe_load(f)
    return cfg.get("train", {}).get("baselines", {})


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Train RF/XGBoost/LightGBM baselines with spatial CV for species classification"
    )
    parser.add_argument("--feature-path", required=True, help="Path to tree_features_with_rgb.parquet")
    parser.add_argument("--fold-path", required=True, help="Path to fold_assignments.csv")
    parser.add_argument("--output-dir", required=True, help="Directory for results")
    parser.add_argument("--models", nargs="+", default=SUPPORTED_MODELS, choices=SUPPORTED_MODELS,
                        help="Models to train")
    parser.add_argument("--n-estimators", type=int, default=100, help="Number of estimators")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--params", default="params.yaml", help="Path to params.yaml")
    args = parser.parse_args(argv)

    params = load_params(args.params)
    n_estimators = args.n_estimators or params.get("n_estimators", 100)
    seed = args.seed or params.get("random_state", 42)

    train_baselines(
        feature_path=args.feature_path,
        fold_path=args.fold_path,
        output_dir=args.output_dir,
        models=args.models,
        n_estimators=n_estimators,
        seed=seed,
    )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    main()
