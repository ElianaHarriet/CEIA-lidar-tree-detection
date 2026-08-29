from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from train_model import evaluate_spatial_cv, extract_feature_importances, train_on_all  # noqa: E402

logger = logging.getLogger(__name__)

SUPPORTED_MODELS = ["rf", "xgb", "lgbm"]


def _resolve_target_col(fold_df: pd.DataFrame, level: str) -> str:
    level = (level or "grupo").lower()
    if level in ("grupo", "group", "habito"):
        if "Grupo" in fold_df.columns and fold_df["Grupo"].notna().any():
            return "Grupo"
        logger.warning("Grupo column missing — falling back to Familia/Especie")
    if level in ("familia", "family"):
        if "Familia" in fold_df.columns and fold_df["Familia"].notna().any():
            return "Familia"
        logger.warning("Familia column missing — falling back to Especie")
    return "Especie"


def train_baselines(
    feature_path: str | Path,
    fold_path: str | Path,
    output_dir: str | Path,
    models: list[str] | None = None,
    n_estimators: int = 100,
    seed: int = 42,
    save_dir: str | Path | None = None,
    class_weight: str | dict | None = "balanced",
    max_depth: int | None = None,
    min_samples_leaf: int = 1,
    learning_rate: float = 0.1,
    taxonomy_level: str | None = None,
) -> dict[str, Any]:
    if models is None:
        models = SUPPORTED_MODELS
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    save_dir = Path(save_dir) if save_dir is not None else output_dir
    save_dir.mkdir(parents=True, exist_ok=True)

    features = pd.read_parquet(feature_path)
    fold_df = pd.read_csv(fold_path)
    # Resolve HU7 (grupo) vs HU8 (especie) target
    if taxonomy_level is None:
        try:
            import yaml as _yaml
            with open("params.yaml") as _f:
                _cfg = _yaml.safe_load(_f) or {}
            taxonomy_level = _cfg.get("train", {}).get("taxonomy", {}).get("level", "grupo")
        except Exception:
            taxonomy_level = "grupo"
    target_col = _resolve_target_col(fold_df, taxonomy_level)
    logger.info("HU7/HU8 taxonomy_level=%s -> target_col=%s", taxonomy_level, target_col)
    cols_to_merge = ["treeID", "fold_id", target_col]
    # keep all taxonomy cols for traceability if present
    for c in ["Especie", "Familia", "Grupo"]:
        if c not in cols_to_merge and c in fold_df.columns:
            cols_to_merge.append(c)
    merged = features.merge(fold_df[cols_to_merge], on="treeID", how="inner")
    merged = merged.dropna(subset=[target_col])
    merged = merged[merged[target_col].astype(str).str.strip() != ""].reset_index(drop=True)

    exclude_cols = {"treeID"}
    feature_cols = [c for c in features.select_dtypes(include=["number"]).columns if c not in exclude_cols]
    object_cols = [c for c in features.columns if c not in exclude_cols and c not in feature_cols]
    if object_cols:
        logger.warning("Excluding non-numeric columns from features: %s", object_cols)
    X = merged[["treeID", "fold_id"] + feature_cols].copy()
    y = merged[target_col].astype(str)

    X[feature_cols] = X[feature_cols].fillna(0)

    X_all = X[feature_cols].copy()
    y_all = y

    results: dict[str, Any] = {}
    all_metrics: dict[str, float] = {}

    for model_type in models:
        logger.info("Training %s with spatial CV...", model_type)
        metrics = evaluate_spatial_cv(
            X, y, str(fold_path),
            model_type=model_type,
            n_estimators=n_estimators,
            random_state=seed,
            class_weight=class_weight,
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            learning_rate=learning_rate,
        )

        logger.info("Training %s on all labeled data for persistence...", model_type)
        cw = class_weight
        if model_type in ("xgb", "lgbm") and cw == "balanced_subsample":
            cw = "balanced"
        train_kwargs: dict[str, Any] = {
            "n_estimators": n_estimators,
            "random_state": seed,
            "class_weight": cw,
            "max_depth": max_depth,
        }
        if model_type != "rf":
            train_kwargs["learning_rate"] = learning_rate
        if model_type == "rf":
            train_kwargs["min_samples_leaf"] = min_samples_leaf
        trained = train_on_all(
            X_all, y_all, model_type=model_type,
            **train_kwargs,
        )

        importances = extract_feature_importances(trained, X_all.columns)
        importances_dict = importances.to_dict()

        model_save_path = save_dir / f"{model_type}_model.joblib"
        joblib.dump(trained, model_save_path)
        logger.info("Saved %s model to %s", model_type, model_save_path)

        model_result = {
            "model_type": model_type,
            "mean_macro_f1": metrics["macro_f1"],
            "std_macro_f1": metrics["macro_f1_std"],
            "accuracy": metrics["accuracy"],
            "accuracy_std": metrics["accuracy_std"],
            "balanced_accuracy": metrics["balanced_accuracy"],
            "balanced_accuracy_std": metrics["balanced_accuracy_std"],
            "per_class_f1": metrics["per_class_f1"],
            "confusion_matrix": metrics.get("confusion_matrix", []),
            "fold_results": metrics.get("fold_results", []),
            "feature_importances": importances_dict,
            "classes": metrics["classes"],
            "config": {
                "n_estimators": n_estimators,
                "seed": seed,
            },
            "model_path": str(model_save_path),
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
            "class_weight": class_weight,
            "max_depth": max_depth,
            "min_samples_leaf": min_samples_leaf,
            "learning_rate": learning_rate,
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
    train_cfg = cfg.get("train", {})
    baselines = train_cfg.get("baselines", {})
    # expose taxonomy level for CLI defaults
    baselines["_taxonomy_level"] = train_cfg.get("taxonomy", {}).get("level", "grupo")
    return baselines


def _add_file_handler(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    for h in logger.handlers:
        if isinstance(h, logging.FileHandler) and Path(h.baseFilename) == log_path:
            return
    fh = logging.FileHandler(str(log_path))
    fh.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(fh)


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Train RF/XGBoost/LightGBM baselines with spatial CV for species classification"
    )
    parser.add_argument("--feature-path", required=True, help="Path to tree_features_with_rgb.parquet")
    parser.add_argument("--fold-path", required=True, help="Path to fold_assignments.csv")
    parser.add_argument("--output-dir", required=True, help="Directory for results")
    parser.add_argument("--save-dir", default=None, help="Directory to save trained models (defaults to output-dir)")
    parser.add_argument("--models", nargs="+", default=SUPPORTED_MODELS, choices=SUPPORTED_MODELS,
                        help="Models to train")
    parser.add_argument("--n-estimators", type=int, default=100, help="Number of estimators")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--class-weight", type=str, default=None, help="Class weight strategy")
    parser.add_argument("--max-depth", type=int, default=None, help="Max tree depth")
    parser.add_argument("--min-samples-leaf", type=int, default=None, help="Min samples per leaf")
    parser.add_argument("--learning-rate", type=float, default=None, help="Learning rate for XGB/LGBM")
    parser.add_argument("--taxonomy-level", default=None, choices=["grupo", "familia", "especie"], help="Taxonomy level: grupo (HU7), familia, especie (HU8 draft)")
    parser.add_argument("--params", default="params.yaml", help="Path to params.yaml")
    args = parser.parse_args(argv)

    params = load_params(args.params)
    n_estimators = args.n_estimators or params.get("n_estimators", 100)
    seed = args.seed or params.get("random_state", 42)
    class_weight = args.class_weight or params.get("class_weight", "balanced")
    max_depth = args.max_depth if args.max_depth is not None else params.get("max_depth")
    min_samples_leaf = args.min_samples_leaf or params.get("min_samples_leaf", 1)
    learning_rate = args.learning_rate if args.learning_rate is not None else params.get("learning_rate", 0.1)
    taxonomy_level = args.taxonomy_level or params.get("_taxonomy_level", "grupo")

    _add_file_handler(Path(args.output_dir) / "training.log")

    train_baselines(
        feature_path=args.feature_path,
        fold_path=args.fold_path,
        output_dir=args.output_dir,
        save_dir=args.save_dir,
        models=args.models,
        n_estimators=n_estimators,
        seed=seed,
        class_weight=class_weight,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        learning_rate=learning_rate,
        taxonomy_level=taxonomy_level,
    )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    main()
