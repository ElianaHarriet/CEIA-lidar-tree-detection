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
from train_model import _XGBWrapper  # noqa: F401, F402
from taxonomy import ordenar_clases

logger = logging.getLogger(__name__)


def find_best_model(model_dir: str | Path) -> str:
    model_dir = Path(model_dir)
    summary_path = model_dir / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"summary.json not found in {model_dir}")
    with open(summary_path) as f:
        summary = json.load(f)
    return summary["best"]


def predict_species(
    feature_path: str | Path,
    model_dir: str | Path,
    output_dir: str | Path,
    model_type: str | None = None,
    params_path: str | Path = "params.yaml",
) -> dict[str, Any]:
    model_dir = Path(model_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if model_type is None:
        model_type = find_best_model(model_dir)

    features = pd.read_parquet(feature_path)
    exclude_cols = {"treeID"}
    feature_cols = [
        c for c in features.select_dtypes(include=["number"]).columns if c not in exclude_cols
    ]

    X = features[["treeID"] + feature_cols].copy()
    X[feature_cols] = X[feature_cols].fillna(0)

    model_path = model_dir / f"{model_type}_model.joblib"
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")
    model = joblib.load(model_path)

    tree_ids = X["treeID"]
    X_pred = X[feature_cols]
    preds = model.predict(X_pred)

    model_classes = list(model.classes_) if hasattr(model, "classes_") else ordenar_clases(set(preds))
    # El orden de las columnas prob_* sigue el orden canónico y no el alfabético
    classes = ordenar_clases(model_classes)

    try:
        probas = model.predict_proba(X_pred)
    except (AttributeError, NotImplementedError):
        probas = None

    result = pd.DataFrame({"treeID": tree_ids, "predicted_species": preds})
    if probas is not None:
        for cls in classes:
            result[f"prob_{cls}"] = probas[:, model_classes.index(cls)]

    pred_path = output_dir / "predictions.csv"
    result.to_csv(pred_path, index=False)
    pred_parquet = pred_path.with_suffix(".parquet")
    result.to_parquet(pred_parquet, index=False)
    logger.info("Saved predictions to %s and %s", pred_path, pred_parquet)

    prob_cols = [c for c in result.columns if c.startswith("prob_")]
    class_dist = result["predicted_species"].value_counts().to_dict()
    mean_confidence = (
        float(result[prob_cols].mean(axis=1).mean()) if probas is not None else None
    )

    report = {
        "model_type": model_type,
        "n_trees": len(result),
        "class_distribution": class_dist,
        "mean_confidence": mean_confidence,
    }
    report_path = output_dir / "prediction_report.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    return report


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Predict species for all trees using trained baseline model",
    )
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--model-type", default=None, choices=["rf", "xgb", "lgbm"])
    parser.add_argument("--params", default="params.yaml")
    args = parser.parse_args(argv)

    report = predict_species(
        feature_path=args.feature_path,
        model_dir=args.model_dir,
        output_dir=args.output_dir,
        model_type=args.model_type,
        params_path=args.params,
    )
    logger.info(
        "Predicted species for %d trees using %s (mean confidence: %.3f)",
        report["n_trees"],
        report["model_type"],
        report["mean_confidence"] or 0,
    )


if __name__ == "__main__":
    main()
