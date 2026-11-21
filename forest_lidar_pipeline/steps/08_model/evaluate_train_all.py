from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score

import sys
sys.path.insert(0, str(Path(__file__).parent))
from model_config import config_de_modelo, leer_params  # noqa: E402
from train_model import train_lgbm, train_rf, train_xgb

logger = logging.getLogger(__name__)


def evaluate_train_all(
    feature_path: str | Path,
    fold_path: str | Path,
    output_path: str | Path,
    taxonomy_level: str = "grupo",
    model_type: str = "rf",
    n_estimators: int | None = None,
    max_depth: int | None = None,
    min_samples_leaf: int | None = None,
    learning_rate: float | None = None,
    class_weight: str | None = None,
) -> dict:
    feature_path = Path(feature_path)
    fold_path = Path(fold_path)
    output_path = Path(output_path)

    features = pd.read_parquet(feature_path)
    folds = pd.read_csv(fold_path)

    # Resolve target col like in evaluate_holdout
    from train_baselines import _resolve_target_col
    target_col = _resolve_target_col(folds, taxonomy_level)
    merged = features.merge(folds[["treeID", target_col]], on="treeID", how="inner")
    merged = merged.dropna(subset=[target_col])
    merged = merged[merged[target_col].astype(str).str.strip() != ""].reset_index(drop=True)

    exclude_cols = {"treeID"}
    feature_cols = [c for c in features.select_dtypes(include=["number"]).columns if c not in exclude_cols]

    X = merged[feature_cols].fillna(0)
    y = merged[target_col].astype(str)

    logger.info("Train-all %s %s: n %d / %d feats / classes %s", taxonomy_level, model_type, len(y), len(feature_cols), sorted(y.unique()))

    cw = class_weight or ("balanced_subsample" if model_type == "rf" else "balanced")
    if model_type == "rf":
        model = train_rf(X, y, n_estimators=n_estimators or 100, max_depth=max_depth, min_samples_leaf=min_samples_leaf or 2, class_weight=cw, random_state=42)
    elif model_type == "xgb":
        model = train_xgb(X, y, n_estimators=n_estimators or 100, max_depth=max_depth, learning_rate=learning_rate or 0.1, class_weight=cw, random_state=42)
    elif model_type == "lgbm":
        model = train_lgbm(X, y, n_estimators=n_estimators or 100, max_depth=max_depth or -1, learning_rate=learning_rate or 0.1, class_weight=cw, random_state=42)
    else:
        raise ValueError(f"Unknown model_type {model_type}")

    y_pred = model.predict(X)

    labels = sorted(y.unique())
    metrics = {
        "taxonomy_level": taxonomy_level,
        "model_type": model_type,
        "n_train": int(len(y)),
        "n_test": int(len(y)),
        "n_features": len(feature_cols),
        "classes": labels,
        "accuracy": float(accuracy_score(y, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, y_pred)),
        "macro_f1": float(f1_score(y, y_pred, average="macro", zero_division=0)),
        "per_class_f1": f1_score(y, y_pred, labels=labels, average=None, zero_division=0).tolist(),
        "confusion_matrix": confusion_matrix(y, y_pred, labels=labels).tolist(),
        "y_true": y.tolist(),
        "y_pred": y_pred.tolist(),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("Train-all %s %s: macro-F1 %.4f on n %d", taxonomy_level, model_type, metrics["macro_f1"], len(y))
    return metrics


def main(argv=None):
    import argparse
    import yaml
    parser = argparse.ArgumentParser(description="Train on all 38 and evaluate on same 38")
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--taxonomy-level", default="grupo", choices=["grupo", "familia", "especie"])
    parser.add_argument("--model-type", default="rf", choices=["rf", "xgb", "lgbm"])
    parser.add_argument("--n-estimators", type=int, default=None)
    parser.add_argument("--max-depth", type=int, default=None)
    parser.add_argument("--min-samples-leaf", type=int, default=None)
    parser.add_argument("--learning-rate", type=float, default=None)
    parser.add_argument("--class-weight", default=None)
    parser.add_argument("--params", default="params.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    # La configuracion sale de la tabla train.baselines de params.yaml; la
    # linea de comandos solo la pisa para experimentar.
    params = leer_params(args.params)
    cfg = config_de_modelo(
        params, args.taxonomy_level, args.model_type,
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
        min_samples_leaf=args.min_samples_leaf,
        learning_rate=args.learning_rate,
        class_weight=args.class_weight,
    )
    evaluate_train_all(
        feature_path=args.feature_path,
        fold_path=args.fold_path,
        output_path=args.output_path,
        taxonomy_level=args.taxonomy_level,
        model_type=args.model_type,
        n_estimators=cfg["n_estimators"],
        max_depth=cfg.get("max_depth"),
        min_samples_leaf=cfg.get("min_samples_leaf"),
        learning_rate=cfg.get("learning_rate", 0.1),
        class_weight=cfg.get("class_weight"),
    )


if __name__ == "__main__":
    main()
