from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import optuna
import torch
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from dataset import TreePointCloudDataset  # noqa: E402
from model import PointNetPlusPlus  # noqa: E402
from train import train_with_spatial_cv  # noqa: E402

logger = logging.getLogger(__name__)
optuna.logging.set_verbosity(optuna.logging.WARNING)


def suggest_config(trial: optuna.Trial) -> dict[str, Any]:
    """Sample a PointNet++ configuration."""
    return {
        "lr": trial.suggest_float("lr", 1e-4, 1e-2, log=True),
        "weight_decay": trial.suggest_float("weight_decay", 1e-6, 1e-2, log=True),
        "dropout": trial.suggest_float("dropout", 0.2, 0.8),
        "batch_size": trial.suggest_categorical("batch_size", [4, 8, 16]),
        "n_points": trial.suggest_categorical("n_points", [1024, 2048, 4096]),
        "hidden_channels": trial.suggest_categorical(
            "hidden_channels",
            ["32 64 128 256", "64 128 256 512", "32 64 128"],
        ),
        "use_rgb": trial.suggest_categorical("use_rgb", [True, False]),
    }


def objective_factory(
    cloud_dir: str | Path,
    fold_path: str | Path,
    n_classes: int,
    in_channels_no_rgb: int,
    n_folds: int,
    epochs: int,
    patience: int,
    device: torch.device,
    seed: int,
    output_dir: str | Path,
    taxonomy_level: str = "grupo",
) -> Any:
    def objective(trial: optuna.Trial) -> float:
        cfg = suggest_config(trial)

        hidden = [int(x) for x in cfg["hidden_channels"].split()]
        in_channels = in_channels_no_rgb + (3 if cfg["use_rgb"] else 0)

        ds = TreePointCloudDataset(cloud_dir=cloud_dir, fold_path=fold_path,
                                   n_points=cfg["n_points"], use_rgb=cfg["use_rgb"],
                                   taxonomy_level=taxonomy_level)
        trial_out = Path(output_dir) / f"trial_{trial.number}"
        trial_out.mkdir(parents=True, exist_ok=True)

        def model_fn() -> torch.nn.Module:
            return PointNetPlusPlus(
                num_classes=n_classes,
                in_channels=in_channels,
                hidden_channels=hidden,
                dropout=cfg["dropout"],
            )

        results = train_with_spatial_cv(
            model_fn=model_fn,
            dataset=ds,
            n_folds=n_folds,
            epochs=epochs,
            batch_size=cfg["batch_size"],
            lr=cfg["lr"],
            weight_decay=cfg["weight_decay"],
            patience=patience,
            device=device,
            output_dir=trial_out,
            seed=seed,
            hidden_channels=hidden,
        )
        return results["mean_macro_f1"]

    return objective


def tune_pointnet(
    cloud_dir: str,
    fold_path: str,
    output_dir: str | Path,
    n_trials: int = 8,
    epochs: int = 40,
    patience: int = 8,
    seed: int = 42,
    n_points_default: int = 2048,
    use_rgb_default: bool = True,
    n_folds: int = 3,
    device: torch.device = torch.device("cpu"),
    n_jobs: int = 1,
    taxonomy_level: str = "grupo",
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ds = TreePointCloudDataset(
        cloud_dir=cloud_dir, fold_path=fold_path,
        n_points=n_points_default, use_rgb=use_rgb_default,
        taxonomy_level=taxonomy_level,
    )
    n_classes = ds.num_classes
    logger.info("Tuning PointNet++ on %s (%d classes, level=%s)", device, n_classes, taxonomy_level)

    sampler = optuna.samplers.TPESampler(seed=seed)
    study = optuna.create_study(direction="maximize", sampler=sampler)

    objective = objective_factory(
        cloud_dir=cloud_dir,
        fold_path=fold_path,
        n_classes=n_classes,
        in_channels_no_rgb=3,
        n_folds=n_folds,
        epochs=epochs,
        patience=patience,
        device=device,
        seed=seed,
        output_dir=output_dir,
        taxonomy_level=taxonomy_level,
    )
    study.optimize(objective, n_trials=n_trials, n_jobs=n_jobs)

    best = study.best_trial
    summary = {
        "best_macro_f1": float(best.value),
        "best_params": best.params,
        "n_trials": n_trials,
        "epochs": epochs,
        "patience": patience,
        "seed": seed,
        "device": str(device),
        "n_folds": n_folds,
    }
    with open(output_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2)

    studies_keep = ["trial_%d" % t.number for t in study.trials]
    trials_df = study.trials_dataframe()
    trials_df.to_csv(output_dir / "trials.csv", index=False)
    logger.info("PointNet++ tuning — best macro-F1: %.4f", best.value)
    return summary


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    import argparse
    parser = argparse.ArgumentParser(description="Optuna hyperparameter search for PointNet++")
    parser.add_argument("--cloud-dir", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--n-trials", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-folds", type=int, default=3)
    parser.add_argument("--n-jobs", type=int, default=1)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--taxonomy-level", default=None, choices=["grupo", "familia", "especie"], help="Taxonomy level")
    parser.add_argument("--params", default="params.yaml")
    args = parser.parse_args()

    with open(args.params) as f:
        cfg = yaml.safe_load(f)
    params = cfg.get("train", {}).get("tune_pointnet", {})
    train_cfg = cfg.get("train", {}).get("taxonomy", {})

    device_str = args.device or params.get("device", "cuda" if torch.cuda.is_available() else "cpu")
    device = torch.device(device_str)
    taxonomy_level = args.taxonomy_level or train_cfg.get("level", "grupo") if isinstance(train_cfg, dict) else "grupo"

    tune_pointnet(
        cloud_dir=args.cloud_dir,
        fold_path=args.fold_path,
        output_dir=args.output_dir,
        n_trials=args.n_trials or params.get("n_trials", 8),
        epochs=args.epochs or params.get("epochs", 40),
        patience=args.patience or params.get("patience", 8),
        seed=args.seed or params.get("random_state", 42),
        n_folds=args.n_folds or params.get("n_folds", 3),
        device=device,
        n_jobs=args.n_jobs or params.get("n_jobs", 1),
        taxonomy_level=taxonomy_level,
    )


if __name__ == "__main__":
    main()