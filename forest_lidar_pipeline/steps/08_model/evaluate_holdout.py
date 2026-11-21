from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import yaml
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score

import sys

sys.path.insert(0, str(Path(__file__).parent))
from model_config import config_de_modelo, leer_params  # noqa: E402
from taxonomy import ordenar_clases  # noqa: E402
from train_model import train_rf, train_xgb, train_lgbm  # noqa: E402
from tune_baselines import prepare_data  # noqa: E402

logger = logging.getLogger(__name__)


def evaluate_holdout(
    feature_path: str | Path,
    holdout_path: str | Path,
    output_path: str | Path,
    taxonomy_level: str = "grupo",
    model_type: str = "rf",
    n_estimators: int | None = None,
    max_depth: int | None = None,
    min_samples_leaf: int | None = None,
    learning_rate: float | None = None,
    class_weight: str | None = None,
    feature_list: list[str] | None = None,
) -> dict[str, Any]:
    """Train on holdout train (26) and evaluate on holdout test (12) without leakage."""
    feature_path = Path(feature_path)
    holdout_path = Path(holdout_path)
    output_path = Path(output_path)

    # Load holdout assignments (expects split column)
    holdout_df = pd.read_csv(holdout_path)
    if "split" not in holdout_df.columns:
        raise ValueError("holdout_assignments.csv must have 'split' column (train/test)")

    # Prepare full data via prepare_data logic but with holdout
    # Use prepare_data to get feature_cols handling, then filter by split
    # Reuse prepare_data's taxonomy handling
    from train_baselines import _resolve_target_col

    features = pd.read_parquet(feature_path)
    fold_df = holdout_df  # contains treeID, split, Grupo/Especie etc
    target_col = _resolve_target_col(fold_df, taxonomy_level)
    cols_to_merge = ["treeID", "split", target_col]
    for c in ["Especie", "Familia", "Grupo", "fold_id"]:
        if c not in cols_to_merge and c in fold_df.columns:
            cols_to_merge.append(c)
    merged = features.merge(fold_df[cols_to_merge], on="treeID", how="inner")
    merged = merged.dropna(subset=[target_col])
    merged = merged[merged[target_col].astype(str).str.strip() != ""].reset_index(drop=True)

    # Feature columns
    exclude_cols = {"treeID"}
    feature_cols = [c for c in features.select_dtypes(include=["number"]).columns if c not in exclude_cols]
    if feature_list:
        feature_cols = [c for c in feature_list if c in feature_cols]
        if not feature_cols:
            raise ValueError(f"feature_list {feature_list} has no overlap with data")

    # Split
    train_df = merged[merged["split"] == "train"].reset_index(drop=True)
    test_df = merged[merged["split"] == "test"].reset_index(drop=True)
    if len(train_df) == 0 or len(test_df) == 0:
        raise ValueError(f"Holdout split empty: train {len(train_df)}, test {len(test_df)}")

    X_train = train_df[feature_cols].fillna(0)
    y_train = train_df[target_col].astype(str)
    X_test = test_df[feature_cols].fillna(0)
    y_test = test_df[target_col].astype(str)

    logger.info("Holdout %s: train %d (%s) / test %d (%s) / %d feats",
                taxonomy_level, len(y_train), y_train.value_counts().to_dict(),
                len(y_test), y_test.value_counts().to_dict(), len(feature_cols))

    # Train
    cw = class_weight or "balanced"
    if model_type == "rf":
        model = train_rf(X_train, y_train, n_estimators=n_estimators or 100,
                         max_depth=max_depth, min_samples_leaf=min_samples_leaf or 2,
                         class_weight=cw, random_state=42)
    elif model_type == "xgb":
        model = train_xgb(X_train, y_train, n_estimators=n_estimators or 100,
                          max_depth=max_depth, learning_rate=learning_rate or 0.1,
                          class_weight=cw, random_state=42)
    elif model_type == "lgbm":
        model = train_lgbm(X_train, y_train, n_estimators=n_estimators or 100,
                           max_depth=max_depth or -1, learning_rate=learning_rate or 0.1,
                           class_weight=cw, random_state=42)
    else:
        raise ValueError(f"Unknown model_type {model_type}")

    # Evaluate on test (holdout)
    y_pred = model.predict(X_test)
    y_proba = None
    try:
        y_proba = model.predict_proba(X_test)
    except Exception:
        pass

    labels = ordenar_clases(list(y_test.unique()) + list(y_train.unique()))
    # Orden canónico: Dominante primero, para que el índice de clase no cambie
    classes = ordenar_clases(set(y_train.unique()) | set(y_test.unique()))

    # Also compute 3-class metrics for especie (SCLO/CAPA/ASQU) without HAIM/ANCO for stable report
    extra = {}
    if taxonomy_level == "especie" and set(["SCLO", "CAPA", "ASQU"]).issubset(set(classes)):
        main_classes = ["SCLO", "CAPA", "ASQU"]
        # Filter to those where y_test and y_pred are in main_classes and y_train has them
        mask_test_main = y_test.isin(main_classes) & pd.Series(y_pred).isin(main_classes)
        # If test has at least one of each main class, compute
        if y_test[mask_test_main].nunique() >= 2:
            y_test_main = y_test[mask_test_main]
            y_pred_main = pd.Series(y_pred)[mask_test_main]
            extra = {
                "macro_f1_3class": float(f1_score(y_test_main, y_pred_main, labels=main_classes, average="macro", zero_division=0)),
                "per_class_f1_3class": f1_score(y_test_main, y_pred_main, labels=main_classes, average=None, zero_division=0).tolist(),
                "classes_3class": main_classes,
            }

    metrics = {
        "taxonomy_level": taxonomy_level,
        "target_col": target_col,
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
        "n_features": len(feature_cols),
        "feature_list": feature_cols if feature_list else None,
        "model_type": model_type,
        "config": {
            "n_estimators": n_estimators,
            "max_depth": max_depth,
            "min_samples_leaf": min_samples_leaf,
            "learning_rate": learning_rate,
            "class_weight": cw,
        },
        "classes": classes,
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, y_pred)),
        "macro_f1": float(f1_score(y_test, y_pred, average="macro", zero_division=0)),
        "per_class_f1": f1_score(y_test, y_pred, labels=classes, average=None, zero_division=0).tolist(),
        "confusion_matrix": confusion_matrix(y_test, y_pred, labels=classes).tolist(),
        "y_test": y_test.tolist(),
        "y_pred": y_pred.tolist(),
        "train_distribution": y_train.value_counts().to_dict(),
        "test_distribution": y_test.value_counts().to_dict(),
        **extra,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("Holdout %s %s: macro-F1 %.4f on test %d", taxonomy_level, model_type, metrics["macro_f1"], len(y_test))
    return metrics


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Holdout train/test evaluation without leakage")
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--holdout-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--taxonomy-level", default="grupo", choices=["grupo", "familia", "especie"])
    parser.add_argument("--model-type", default="rf", choices=["rf", "xgb", "lgbm"])
    parser.add_argument("--n-estimators", type=int, default=None)
    parser.add_argument("--max-depth", type=int, default=None)
    parser.add_argument("--min-samples-leaf", type=int, default=None)
    parser.add_argument("--learning-rate", type=float, default=None)
    parser.add_argument("--class-weight", default=None)
    parser.add_argument("--feature-list", nargs="+", default=None, help="Subset of features to use")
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

    evaluate_holdout(
        feature_path=args.feature_path,
        holdout_path=args.holdout_path,
        output_path=args.output_path,
        taxonomy_level=args.taxonomy_level,
        model_type=args.model_type,
        n_estimators=cfg["n_estimators"],
        max_depth=cfg.get("max_depth"),
        min_samples_leaf=cfg.get("min_samples_leaf"),
        learning_rate=cfg.get("learning_rate", 0.1),
        class_weight=cfg.get("class_weight"),
        feature_list=args.feature_list,
    )


if __name__ == "__main__":
    main()
