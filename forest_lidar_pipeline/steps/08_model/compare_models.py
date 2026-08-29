from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any]:
    with open(path) as f:
        return json.load(f)


def _resolve_baseline_dir(rd: Path) -> Path:
    cand = rd / "baseline_results_grupo"
    if cand.exists():
        return cand
    fallback = rd / "baseline_results"
    if fallback.exists():
        return fallback
    return cand


def build_comparison(results_dir: str | Path) -> dict[str, Any]:
    rd = Path(results_dir)

    ablation = _read_json(rd / "ablation_report.json")
    baseline_dir = _resolve_baseline_dir(rd)
    summary = _read_json(baseline_dir / "summary.json")

    rf_m = _read_json(baseline_dir / "rf_metrics.json")
    xgb_m = _read_json(baseline_dir / "xgb_metrics.json")
    lgbm_m = _read_json(baseline_dir / "lgbm_metrics.json")
    pointnet_m = _read_json(rd / "pointnet_results" / "metrics.json")

    models: dict[str, Any] = {
        "ablation_struct_rf": {
            "type": "rf",
            "macro_f1": ablation["struct_only_macro_f1"],
            "macro_f1_std": ablation.get("struct_only_macro_f1_std", 0),
            "accuracy": ablation["struct_only_accuracy"],
            "balanced_accuracy": ablation.get("struct_only_balanced_accuracy", 0),
            "n_features": 27,
            "note": "Random Forest, structural features only (27), 5-fold stratified CV",
        },
        "ablation_combined_rf": {
            "type": "rf",
            "macro_f1": ablation["combined_macro_f1"],
            "macro_f1_std": ablation.get("combined_macro_f1_std", 0),
            "accuracy": ablation["combined_accuracy"],
            "balanced_accuracy": ablation.get("combined_balanced_accuracy", 0),
            "n_features": 111,
            "note": "Random Forest, structural + RGB features (111), 5-fold stratified CV",
        },
        "baseline_rf": {
            "type": "rf",
            "macro_f1": rf_m["mean_macro_f1"],
            "macro_f1_std": rf_m.get("std_macro_f1", 0),
            "accuracy": rf_m["accuracy"],
            "accuracy_std": rf_m.get("accuracy_std", 0),
            "balanced_accuracy": rf_m.get("balanced_accuracy", 0),
            "balanced_accuracy_std": rf_m.get("balanced_accuracy_std", 0),
            "note": "Random Forest, spatial 3-fold CV",
        },
        "baseline_xgb": {
            "type": "xgb",
            "macro_f1": xgb_m["mean_macro_f1"],
            "macro_f1_std": xgb_m.get("std_macro_f1", 0),
            "accuracy": xgb_m["accuracy"],
            "accuracy_std": xgb_m.get("accuracy_std", 0),
            "balanced_accuracy": xgb_m.get("balanced_accuracy", 0),
            "balanced_accuracy_std": xgb_m.get("balanced_accuracy_std", 0),
            "note": "XGBoost, spatial 3-fold CV",
        },
        "baseline_lgbm": {
            "type": "lgbm",
            "macro_f1": lgbm_m["mean_macro_f1"],
            "macro_f1_std": lgbm_m.get("std_macro_f1", 0),
            "accuracy": lgbm_m["accuracy"],
            "accuracy_std": lgbm_m.get("accuracy_std", 0),
            "balanced_accuracy": lgbm_m.get("balanced_accuracy", 0),
            "balanced_accuracy_std": lgbm_m.get("balanced_accuracy_std", 0),
            "note": "LightGBM, spatial 3-fold CV",
        },
        "pointnet": {
            "type": "pointnet",
            "macro_f1": pointnet_m["mean_macro_f1"],
            "macro_f1_std": pointnet_m.get("std_macro_f1"),
            "balanced_accuracy": pointnet_m.get("balanced_accuracy", 0),
            "balanced_accuracy_std": pointnet_m.get("balanced_accuracy_std", 0),
            "n_folds": pointnet_m.get("config", {}).get("n_folds", 3),
            "note": "PointNet++, spatial 3-fold CV",
        },
    }

    best_id = max(models, key=lambda k: models[k]["macro_f1"])

    return {
        "models": models,
        "best": {
            "model_id": best_id,
            "macro_f1": models[best_id]["macro_f1"],
        },
        "created": str(date.today()),
    }
