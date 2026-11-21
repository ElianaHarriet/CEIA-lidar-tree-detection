from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any, Callable

import numpy as np
import torch
import yaml
from torch import nn
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, str(Path(__file__).parent))
import utils  # noqa: E402
from dataset import TreePointCloudDataset  # noqa: E402
from model import PointNetPlusPlus  # noqa: E402

EarlyStopping = utils.EarlyStopping
compute_metrics = utils.compute_metrics

logger = logging.getLogger(__name__)

_N_POINTS = 2048


def train_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    criterion: nn.Module,
    device: torch.device = torch.device("cpu"),
) -> float:
    model.train()
    total_loss = 0.0
    n_batches = 0
    for batch in loader:
        points, species_idx = batch[0].to(device), batch[1].to(device)
        optimizer.zero_grad()
        out = model(points)
        loss = criterion(out, species_idx)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
        n_batches += 1
    return total_loss / n_batches if n_batches > 0 else 0.0


def validate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    num_classes: int,
    device: torch.device = torch.device("cpu"),
) -> dict[str, Any]:
    model.eval()
    all_preds: list[torch.Tensor] = []
    all_targets: list[torch.Tensor] = []
    total_loss = 0.0
    n_batches = 0
    with torch.no_grad():
        for batch in loader:
            points, species_idx = batch[0].to(device), batch[1].to(device)
            out = model(points)
            loss = criterion(out, species_idx)
            preds = out.argmax(dim=1)
            all_preds.append(preds.cpu())
            all_targets.append(species_idx.cpu())
            total_loss += loss.item()
            n_batches += 1
    y_pred = torch.cat(all_preds)
    y_true = torch.cat(all_targets)
    metrics = compute_metrics(y_pred, y_true, num_classes=num_classes)
    metrics["loss"] = total_loss / n_batches if n_batches > 0 else 0.0
    return metrics


def train_with_spatial_cv(
    model_fn: Callable[[], nn.Module],
    dataset: Dataset,
    n_folds: int = 3,
    epochs: int = 50,
    batch_size: int = 8,
    lr: float = 0.001,
    weight_decay: float = 1e-4,
    patience: int = 10,
    device: torch.device = torch.device("cpu"),
    output_dir: str | Path | None = None,
    seed: int | None = None,
    hidden_channels: list[int] | None = None,
    use_rgb: bool = False,
    n_points: int = _N_POINTS,
) -> dict[str, Any]:
    output_dir = Path(output_dir) if output_dir else None
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    fold_results: list[dict[str, Any]] = []

    for fold_id in range(n_folds):
        logger.info("=== Fold %d/%d ===", fold_id + 1, n_folds)

        train_subset, val_subset = dataset.get_fold(fold_id)
        train_loader = DataLoader(
            train_subset, batch_size=batch_size, shuffle=True
        )
        val_loader = DataLoader(
            val_subset, batch_size=batch_size, shuffle=False
        )

        model = model_fn().to(device)
        optimizer = torch.optim.Adam(
            model.parameters(), lr=lr, weight_decay=weight_decay
        )
        criterion = nn.CrossEntropyLoss(weight=dataset.class_weights.to(device))
        early_stopping = EarlyStopping(patience=patience)

        best_val_f1 = 0.0
        best_model_state: dict[str, torch.Tensor] | None = None
        for epoch in range(epochs):
            train_loss = train_epoch(model, train_loader, optimizer, criterion, device)
            val_metrics = validate(model, val_loader, criterion, dataset.num_classes, device)
            val_f1 = val_metrics["macro_f1"]

            if val_f1 > best_val_f1:
                best_val_f1 = val_f1
                best_model_state = {
                    k: v.cpu().clone() for k, v in model.state_dict().items()
                }

            if not early_stopping.step(val_f1):
                logger.info(
                    "Early stopping at epoch %d (val macro-F1: %.4f)",
                    epoch + 1, val_f1,
                )
                break

            if (epoch + 1) % 10 == 0:
                logger.info(
                    "Epoch %d/%d — train loss: %.4f — val macro-F1: %.4f",
                    epoch + 1, epochs, train_loss, val_f1,
                )

        if best_model_state is not None:
            model.load_state_dict(best_model_state)
        best_metrics = validate(model, val_loader, criterion, dataset.num_classes, device)
        fold_result = {
            "fold_id": fold_id,
            "val_metrics": {
                "macro_f1": best_metrics["macro_f1"],
                "balanced_accuracy": best_metrics["balanced_accuracy"],
                "accuracy": best_metrics["accuracy"],
                "loss": best_metrics["loss"],
                "per_class_f1": best_metrics["per_class_f1"],
                "confusion_matrix": best_metrics["confusion_matrix"].tolist(),
            },
            "best_val_f1": best_val_f1,
            "n_train": len(train_subset),
            "n_val": len(val_subset),
        }
        fold_results.append(fold_result)
        logger.info(
            "Fold %d — best val macro-F1: %.4f — train: %d, val: %d",
            fold_id, best_val_f1, len(train_subset), len(val_subset),
        )

        if output_dir:
            if best_model_state is not None:
                state = best_model_state
            else:
                state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            ckpt_path = output_dir / f"fold_{fold_id}_best.pt"
            torch.save(state, ckpt_path)
            logger.info("Saved best model to %s", ckpt_path)

    f1_scores = [fr["best_val_f1"] for fr in fold_results]
    ba_scores = [fr["val_metrics"]["balanced_accuracy"] for fr in fold_results]
    results: dict[str, Any] = {
        "fold_results": fold_results,
        "mean_macro_f1": float(np.mean(f1_scores)),
        "std_macro_f1": float(np.std(f1_scores)),
        "balanced_accuracy": float(np.mean(ba_scores)),
        "balanced_accuracy_std": float(np.std(ba_scores)),
        "config": {
            "n_folds": n_folds,
            "epochs": epochs,
            "batch_size": batch_size,
            "lr": lr,
            "weight_decay": weight_decay,
            "patience": patience,
            "device": str(device),
            "seed": seed,
            "hidden_channels": hidden_channels or [64, 128, 256, 512],
            "use_rgb": use_rgb,
            "n_points": n_points,
        },
    }

    if output_dir:
        metrics_path = output_dir / "metrics.json"
        with open(metrics_path, "w") as f:
            json.dump(results, f, indent=2)
        logger.info("Saved metrics to %s", metrics_path)

        cm_path = output_dir / "confusion_matrices.csv"
        with open(cm_path, "w") as f:
            f.write("fold,actual_class,predicted_class,count\n")
            for fr in fold_results:
                cm = fr["val_metrics"]["confusion_matrix"]
                for i in range(len(cm)):
                    for j in range(len(cm[i])):
                        f.write(f"{fr['fold_id']},{i},{j},{cm[i][j]}\n")
        logger.info("Saved confusion matrices to %s", cm_path)

    return results


def load_params(params_path: str = "params.yaml") -> dict[str, Any]:
    with open(params_path) as f:
        cfg = yaml.safe_load(f)
    train_cfg = cfg.get("train", {})
    project_seed = cfg.get("project", {}).get("seed")
    if project_seed is not None and "seed" not in train_cfg:
        train_cfg["seed"] = project_seed
    return train_cfg


def _bool_arg(v: str) -> bool:
    import argparse
    if v.lower() in ("true", "1", "yes"):
        return True
    if v.lower() in ("false", "0", "no"):
        return False
    raise argparse.ArgumentTypeError(f"Expected true/false, got '{v}'")


def _add_file_handler(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    for h in logger.handlers:
        if isinstance(h, logging.FileHandler) and Path(h.baseFilename) == log_path:
            return
    fh = logging.FileHandler(str(log_path))
    fh.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(fh)


def main(argv: list[str] | None = None) -> dict[str, Any]:
    import argparse
    parser = argparse.ArgumentParser(
        description="Train PointNet++ with spatial CV for tree species classification"
    )
    parser.add_argument("--cloud-dir", required=True, help="Path to tree_clouds_labeled/")
    parser.add_argument("--fold-path", required=True, help="Path to fold_assignments.csv")
    parser.add_argument("--output-dir", required=True, help="Directory for results")
    parser.add_argument("--n-points", type=int, default=2048, help="Points per tree")
    parser.add_argument("--use-rgb", type=_bool_arg, default=None, help="Include RGB channels (true/false)")
    parser.add_argument("--hidden-channels", type=int, nargs="+", default=None, help="MLP channel sizes (e.g. 32 64 128 256)")
    parser.add_argument("--epochs", type=int, default=None, help="Training epochs")
    parser.add_argument("--batch-size", type=int, default=None, help="Batch size")
    parser.add_argument("--lr", type=float, default=None, help="Learning rate")
    parser.add_argument("--dropout", type=float, default=None, help="Dropout rate")
    parser.add_argument("--weight-decay", type=float, default=None, help="Weight decay")
    parser.add_argument("--patience", type=int, default=None, help="Early stopping patience")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    parser.add_argument("--gpu-available", type=_bool_arg, default=None, help="If false, create placeholder output and skip training (true/false)")
    parser.add_argument("--n-folds", type=int, default=3, help="Spatial CV folds")
    parser.add_argument("--device", default=None, help="Device (cuda/cpu, default: auto)")
    parser.add_argument("--taxonomy-level", default=None, choices=["grupo", "familia", "especie"], help="Taxonomy level (HU7=grupo, HU8=especie)")
    parser.add_argument("--checkpoint", default=None, help="Path to pretrained checkpoint for fine-tune")
    parser.add_argument("--freeze-blocks", type=int, default=0, help="Number of mlp_blocks to freeze for fine-tune")
    parser.add_argument("--params", default="params.yaml", help="Path to params.yaml")
    args = parser.parse_args(argv)

    _add_file_handler(Path(args.output_dir) / "training.log")

    params = load_params(args.params)

    device_str = args.device
    if device_str is None:
        device_str = params.get("device")
    if device_str is None:
        device_str = "cuda" if torch.cuda.is_available() else "cpu"
    elif device_str.startswith("cuda") and not torch.cuda.is_available():
        logger.warning("CUDA requested but not available; falling back to CPU")
        device_str = "cpu"
    device = torch.device(device_str)
    logger.info("Using device: %s", device)

    epochs = args.epochs or params.get("epochs", 100)
    batch_size = args.batch_size or params.get("batch_size", 32)
    lr = args.lr or params.get("learning_rate", 0.001)
    weight_decay = args.weight_decay if args.weight_decay is not None else params.get("weight_decay", 1e-4)
    patience = args.patience if args.patience is not None else params.get("patience", 10)
    dropout = args.dropout if args.dropout is not None else params.get("dropout", 0.5)
    hidden_channels = args.hidden_channels
    if hidden_channels is None:
        hc_raw = params.get("hidden_channels")
        if isinstance(hc_raw, str):
            hidden_channels = [int(x) for x in hc_raw.split()]
        elif isinstance(hc_raw, list):
            hidden_channels = hc_raw
    use_rgb = args.use_rgb if args.use_rgb is not None else params.get("use_rgb", False)
    seed = args.seed or params.get("seed")

    if seed is not None:
        torch.manual_seed(seed)
        np.random.seed(seed)

    gpu_available = args.gpu_available
    if gpu_available is None:
        gpu_available = params.get("gpu_available", True)
    if not gpu_available:
        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        metrics_path = out_dir / "metrics.json"
        if metrics_path.exists():
            # Ya hay un resultado. Si es real (viene de la corrida con GPU) se
            # conserva: una corrida local sin GPU no puede reproducirlo, y
            # sobreescribirlo dejaria el pipeline con un placeholder donde
            # antes habia un numero bueno. Para reentrenar, usar GPU
            # (unc/deploy_pointnet.sh) o borrar el directorio a mano.
            try:
                previo = json.loads(metrics_path.read_text())
            except Exception:
                previo = {}
            if previo.get("mean_macro_f1"):
                logger.info(
                    "GPU not available — keeping the existing result in %s "
                    "(mean_macro_f1=%.4f). Use unc/deploy_pointnet.sh to retrain.",
                    out_dir, previo["mean_macro_f1"])
                return previo
        placeholder = {
            "mean_macro_f1": 0.0,
            "std_macro_f1": 0.0,
            "balanced_accuracy": 0.0,
            "balanced_accuracy_std": 0.0,
            "fold_results": [],
            "note": "Skipped — no GPU available",
        }
        with open(out_dir / "metrics.json", "w") as f:
            json.dump(placeholder, f, indent=2)
        logger.info("GPU not available — created placeholder output in %s", out_dir)
        return placeholder
    logger.info(
        "Config: epochs=%d, batch_size=%d, lr=%.5f, dropout=%.2f, "
        "weight_decay=%.6f, patience=%d, n_folds=%d, n_points=%d, "
        "use_rgb=%s, hidden_channels=%s, seed=%s",
        epochs, batch_size, lr, dropout, weight_decay, patience,
        args.n_folds, args.n_points, use_rgb, hidden_channels, seed,
    )

    taxonomy_level = args.taxonomy_level
    if taxonomy_level is None:
        taxonomy_level = params.get("taxonomy", {}).get("level", "grupo") if isinstance(params.get("taxonomy"), dict) else "grupo"
    logger.info("HU7/HU8 taxonomy_level=%s", taxonomy_level)
    ds = TreePointCloudDataset(
        cloud_dir=args.cloud_dir,
        fold_path=args.fold_path,
        n_points=args.n_points,
        use_rgb=use_rgb,
        taxonomy_level=taxonomy_level,
    )
    logger.info(
        "Dataset: %d entries, %d classes, %s",
        len(ds), ds.num_classes, ds.species_mapping,
    )

    in_channels = 6 if use_rgb else 3

    def model_fn() -> nn.Module:
        m = PointNetPlusPlus(
            num_classes=ds.num_classes,
            in_channels=in_channels,
            hidden_channels=hidden_channels,
            dropout=dropout,
        )
        if args.checkpoint and Path(args.checkpoint).exists():
            try:
                state = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
                m.load_state_dict(state, strict=False)
                logger.info("Loaded pretrained checkpoint %s for fine-tune", args.checkpoint)
            except Exception as e:
                logger.warning("Failed to load checkpoint %s: %s", args.checkpoint, e)
        if args.freeze_blocks > 0:
            for i, block in enumerate(m.mlp_blocks):
                if i < args.freeze_blocks:
                    for p in block.parameters():
                        p.requires_grad = False
            logger.info("Froze first %d mlp_blocks for fine-tune", args.freeze_blocks)
        return m

    results = train_with_spatial_cv(
        model_fn=model_fn,
        dataset=ds,
        n_folds=args.n_folds,
        epochs=epochs,
        batch_size=batch_size,
        lr=lr,
        weight_decay=weight_decay,
        patience=patience,
        device=device,
        output_dir=args.output_dir,
        seed=seed,
        hidden_channels=hidden_channels,
        use_rgb=use_rgb,
        n_points=args.n_points,
    )

    logger.info(
        "Training complete — mean macro-F1: %.4f ± %.4f",
        results["mean_macro_f1"], results["std_macro_f1"],
    )
    return results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    main()
