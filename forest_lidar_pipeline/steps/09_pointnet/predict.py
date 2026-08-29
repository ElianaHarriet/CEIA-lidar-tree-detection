from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader

from dataset import TreePointCloudDataset
from model import PointNetPlusPlus

logger = logging.getLogger(__name__)

_N_POINTS = 2048


def _has_real_results(model_dir: Path) -> bool:
    metrics_path = model_dir / "metrics.json"
    if not metrics_path.exists():
        return False
    with open(metrics_path) as f:
        metrics = json.load(f)
    return len(metrics.get("fold_results", [])) > 0


def _find_best_fold(model_dir: Path) -> int:
    metrics_path = model_dir / "metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError(f"metrics.json not found in {model_dir}")
    with open(metrics_path) as f:
        metrics = json.load(f)
    folds = metrics.get("fold_results", [])
    if not folds:
        raise ValueError("No fold_results in metrics.json — cannot select best model")
    return max(folds, key=lambda fr: fr.get("best_val_f1", 0))["fold_id"]


def _load_config(model_dir: Path) -> dict[str, Any]:
    metrics_path = model_dir / "metrics.json"
    with open(metrics_path) as f:
        return json.load(f).get("config", {})


def predict_pointnet(
    cloud_dir: str | Path,
    fold_path: str | Path,
    model_dir: str | Path,
    output_dir: str | Path,
    device: str = "cpu",
    taxonomy_level: str = "grupo",
) -> dict[str, Any]:
    cloud_dir = Path(cloud_dir)
    model_dir = Path(model_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not _has_real_results(model_dir):
        placeholder = {
            "model_type": "pointnet",
            "n_trees": 0,
            "note": "Skipped — no trained model (GPU not available)",
        }
        with open(output_dir / "prediction_report.json", "w") as f:
            json.dump(placeholder, f, indent=2)
        logger.info("No trained PointNet model — created placeholder prediction in %s", output_dir)
        return placeholder

    cfg = _load_config(model_dir)
    use_rgb = cfg.get("use_rgb", False)
    hidden_channels = cfg.get("hidden_channels", [64, 128, 256, 512])
    n_points = cfg.get("n_points", _N_POINTS)
    # taxonomy_level from model config or param
    taxonomy_level = cfg.get("taxonomy_level", taxonomy_level)
    ds = TreePointCloudDataset(
        cloud_dir=str(cloud_dir),
        fold_path=str(fold_path),
        n_points=n_points,
        use_rgb=use_rgb,
        taxonomy_level=taxonomy_level,
    )
    in_channels = 6 if use_rgb else 3
    num_classes = ds.num_classes
    idx_to_species = {v: k for k, v in ds.species_mapping.items()}

    best_fold = _find_best_fold(model_dir)
    ckpt_path = model_dir / f"fold_{best_fold}_best.pt"
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {ckpt_path}")

    model = PointNetPlusPlus(
        num_classes=num_classes,
        in_channels=in_channels,
        hidden_channels=hidden_channels,
        dropout=0.0,
    )
    state = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    model.load_state_dict(state)
    model.to(device)
    model.eval()

    loader = DataLoader(ds, batch_size=32, shuffle=False)
    all_tree_ids: list[int] = []
    all_preds: list[str] = []
    all_probas: list[np.ndarray] = []

    with torch.no_grad():
        for batch in loader:
            points = batch[0].to(device)
            tree_ids = batch[3].tolist()
            out = model(points)
            probas = torch.softmax(out, dim=1).cpu().numpy()
            pred_indices = out.argmax(dim=1).cpu().tolist()

            all_tree_ids.extend(tree_ids)
            all_preds.extend(idx_to_species[i] for i in pred_indices)
            all_probas.extend(probas)

    classes = sorted(idx_to_species.values())
    result = pd.DataFrame({
        "treeID": all_tree_ids,
        "predicted_species": all_preds,
    })
    proba_arr = np.array(all_probas)
    for i, cls in enumerate(classes):
        result[f"prob_{cls}"] = proba_arr[:, i]

    csv_path = output_dir / "predictions.csv"
    result.to_csv(csv_path, index=False)
    pq_path = output_dir / "predictions.parquet"
    result.to_parquet(pq_path, index=False)
    logger.info("Saved PointNet predictions to %s and %s", csv_path, pq_path)

    prob_cols = [c for c in result.columns if c.startswith("prob_")]
    mean_conf = float(result[prob_cols].max(axis=1).mean()) if prob_cols else None
    report = {
        "model_type": "pointnet",
        "n_trees": len(result),
        "class_distribution": result["predicted_species"].value_counts().to_dict(),
        "mean_confidence": mean_conf,
    }
    report_path = output_dir / "prediction_report.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    return report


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
        description="Run PointNet++ inference on all labeled trees",
    )
    parser.add_argument("--cloud-dir", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--taxonomy-level", default=None, choices=["grupo", "familia", "especie"], help="Taxonomy level")
    args = parser.parse_args(argv)

    _add_file_handler(Path(args.output_dir) / "training.log")

    report = predict_pointnet(
        cloud_dir=args.cloud_dir,
        fold_path=args.fold_path,
        model_dir=args.model_dir,
        output_dir=args.output_dir,
        device=args.device,
        taxonomy_level=args.taxonomy_level or "grupo",
    )
    logger.info("Predicted species for %d trees using PointNet++", report["n_trees"])


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    main()
