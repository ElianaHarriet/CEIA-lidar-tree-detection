from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from compare_models import build_comparison
from predict_species import predict_species

logger = logging.getLogger(__name__)


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(src), str(dst))


def organize_results(
    results_dir: str | Path,
    feature_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    rd = Path(results_dir)
    out = Path(output_dir)

    ablation_src = rd / "ablation_report.json"
    if not ablation_src.exists():
        raise FileNotFoundError(f"Ablation report not found: {ablation_src}")
    # Prefer grupo (HU7) with fallback to legacy baseline_results for backward compat
    baseline_src = rd / "baseline_results_grupo"
    if not baseline_src.exists():
        baseline_src = rd / "baseline_results"
    if not baseline_src.exists():
        raise FileNotFoundError(f"Baseline results not found: {rd / 'baseline_results_grupo'} (fallback {rd / 'baseline_results'})")
    pointnet_src = rd / "pointnet_results"
    if not pointnet_src.exists():
        raise FileNotFoundError(f"PointNet results not found: {pointnet_src}")

    for model in ("rf", "xgb", "lgbm"):
        model_dir = out / model
        model_dir.mkdir(parents=True, exist_ok=True)

        metrics_src = baseline_src / f"{model}_metrics.json"
        if metrics_src.exists():
            _copy(metrics_src, model_dir / "metrics.json")

        model_src = baseline_src / f"{model}_model.joblib"
        if model_src.exists():
            _copy(model_src, model_dir / "model.joblib")

        pred_out = model_dir / "predictions"
        predict_species(
            feature_path=feature_path,
            model_dir=str(baseline_src),
            output_dir=str(pred_out),
            model_type=model,
        )
        pred_csv = pred_out / "predictions.csv"
        if pred_csv.exists():
            shutil.move(str(pred_csv), str(model_dir / "predictions.csv"))
            shutil.rmtree(str(pred_out), ignore_errors=True)

    pn_pred_dir = rd / "pointnet_predictions"
    pn_out = out / "pointnet"
    pn_out.mkdir(parents=True, exist_ok=True)

    pn_metrics_src = rd / "pointnet_results" / "metrics.json"
    if pn_metrics_src.exists():
        _copy(pn_metrics_src, pn_out / "metrics.json")

    pn_pred_src = pn_pred_dir / "predictions.csv"
    if pn_pred_src.exists():
        _copy(pn_pred_src, pn_out / "predictions.csv")
    pn_pred_pq = pn_pred_dir / "predictions.parquet"
    if pn_pred_pq.exists():
        _copy(pn_pred_pq, pn_out / "predictions.parquet")

    comparison = build_comparison(str(rd))
    with open(out / "comparison.json", "w") as f:
        json.dump(comparison, f, indent=2)
    logger.info("Saved comparison to %s", out / "comparison.json")

    return comparison


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Organize model results into per-model folders with unified comparison",
    )
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)

    logger.info("Organizing results from %s -> %s", args.results_dir, args.output_dir)
    organize_results(
        results_dir=args.results_dir,
        feature_path=args.feature_path,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    main()
