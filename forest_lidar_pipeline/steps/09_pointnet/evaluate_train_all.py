from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).parent))
from dataset import TreePointCloudDataset
from model import PointNetPlusPlus
from utils import compute_metrics
import laspy

logger = logging.getLogger(__name__)


def evaluate_train_all_pointnet(
    cloud_dir: str | Path,
    fold_path: str | Path,
    output_path: str | Path,
    taxonomy_level: str = "grupo",
    n_points: int = 2048,
    use_rgb: bool = False,
    epochs: int = 30,
    batch_size: int = 8,
    lr: float = 0.001,
    weight_decay: float = 1e-4,
    patience: int = 10,
    hidden_channels: list[int] | None = None,
    device: str = "cpu",
    seed: int | None = None,
) -> dict:
    # La semilla va antes de construir el modelo: sin esto, cada corrida
    # da un numero distinto y el pipeline no es consistente.
    if seed is not None:
        torch.manual_seed(seed)
        np.random.seed(seed)

    cloud_dir = Path(cloud_dir)
    fold_path = Path(fold_path)
    output_path = Path(output_path)

    folds = pd.read_csv(fold_path)
    target_col = None
    lvl = taxonomy_level.lower()
    if lvl in ("grupo", "group") and "Grupo" in folds.columns and folds["Grupo"].notna().any():
        target_col = "Grupo"
    elif lvl in ("familia", "family") and "Familia" in folds.columns:
        target_col = "Familia"
    else:
        target_col = "Especie"
    labeled = folds[folds[target_col].notna()].copy()
    labeled = labeled[labeled[target_col].astype(str).str.strip() != ""].copy()
    species_list = sorted(labeled[target_col].unique())
    species_to_idx = {s: i for i, s in enumerate(species_list)}
    logger.info("Train-all PointNet %s: n %d / %d classes %s", taxonomy_level, len(labeled), len(species_list), species_list)

    # Build entries for all
    entries = []
    for _, row in labeled.iterrows():
        tid = int(row["treeID"])
        laz_path = cloud_dir / f"{tid}.laz"
        if not laz_path.exists():
            continue
        entries.append({"treeID": tid, "species_idx": species_to_idx[row[target_col]], "laz_path": str(laz_path)})

    class TrainAllDS:
        def __init__(self, ents):
            self.ents = ents
            self.n_points = n_points
            self.use_rgb = use_rgb
        def __len__(self):
            return len(self.ents)
        def __getitem__(self, idx):
            entry = self.ents[idx]
            with laspy.open(entry["laz_path"]) as f:
                points = f.read()
            coords = np.column_stack([np.asarray(points.X, dtype=np.float32), np.asarray(points.Y, dtype=np.float32), np.asarray(points.Z, dtype=np.float32)])
            if use_rgb:
                rgb = np.column_stack([np.asarray(points.red, dtype=np.float32)/65535.0, np.asarray(points.green, dtype=np.float32)/65535.0, np.asarray(points.blue, dtype=np.float32)/65535.0])
                coords = np.column_stack([coords, rgb])
            n_pts = coords.shape[0]
            if use_rgb:
                xyz = coords[:, :3]
                rgb = coords[:, 3:]
                xyz = xyz - xyz.mean(axis=0, keepdims=True)
                dist = np.max(np.linalg.norm(xyz, axis=1))
                if dist > 0:
                    xyz = xyz / dist
                coords = np.column_stack([xyz, rgb])
            else:
                coords = coords - coords.mean(axis=0, keepdims=True)
                dist = np.max(np.linalg.norm(coords[:, :3], axis=1))
                if dist > 0:
                    coords = coords / dist
            if n_pts >= n_points:
                rng = np.random.RandomState(seed=entry["treeID"])
                chosen = rng.choice(n_pts, n_points, replace=False)
            else:
                rng = np.random.RandomState(seed=entry["treeID"])
                chosen = rng.choice(n_pts, n_points, replace=True)
            coords = coords[chosen]
            return torch.from_numpy(coords), entry["species_idx"], entry["treeID"]

    ds = TrainAllDS(entries)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=True)
    loader_eval = DataLoader(ds, batch_size=batch_size, shuffle=False)

    device_t = torch.device(device)
    in_channels = 6 if use_rgb else 3
    if hidden_channels is None:
        hidden_channels = [64, 128, 256, 512]

    counts = pd.Series([e["species_idx"] for e in entries]).value_counts()
    weights = 1.0 / counts
    weights = weights / weights.sum()
    class_weights = torch.zeros(len(species_list), dtype=torch.float32)
    for idx, w in weights.items():
        class_weights[idx] = w

    model = PointNetPlusPlus(num_classes=len(species_list), in_channels=in_channels, hidden_channels=hidden_channels, dropout=0.5).to(device_t)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    criterion = torch.nn.CrossEntropyLoss(weight=class_weights.to(device_t))

    best_f1 = 0.0
    best_state = None
    patience_counter = 0
    for epoch in range(epochs):
        model.train()
        total_loss = 0.0
        for points, target, _ in loader:
            points, target = points.to(device_t), target.to(device_t)
            optimizer.zero_grad()
            out = model(points)
            loss = criterion(out, target)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        # Eval on same train set (overfit)
        model.eval()
        all_preds = []
        all_targets = []
        with torch.no_grad():
            for points, target, _ in loader_eval:
                points, target = points.to(device_t), target.to(device_t)
                out = model(points)
                preds = out.argmax(dim=1)
                all_preds.append(preds.cpu())
                all_targets.append(target.cpu())
        y_pred = torch.cat(all_preds)
        y_true = torch.cat(all_targets)
        metrics = compute_metrics(y_pred, y_true, num_classes=len(species_list))
        f1 = metrics["macro_f1"]
        if f1 > best_f1:
            best_f1 = f1
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1
        if patience_counter >= patience:
            logger.info("Early stopping at epoch %d", epoch+1)
            break
        if (epoch+1) % 10 == 0:
            logger.info("Epoch %d/%d - loss %.4f - macro-F1 %.4f", epoch+1, epochs, total_loss/len(loader), f1)

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    all_preds = []
    all_targets = []
    with torch.no_grad():
        for points, target, _ in loader_eval:
            points, target = points.to(device_t), target.to(device_t)
            out = model(points)
            preds = out.argmax(dim=1)
            all_preds.append(preds.cpu())
            all_targets.append(target.cpu())
    y_pred = torch.cat(all_preds)
    y_true = torch.cat(all_targets)
    metrics = compute_metrics(y_pred, y_true, num_classes=len(species_list))
    result = {
        "taxonomy_level": taxonomy_level,
        "n_train": len(entries),
        "n_test": len(entries),
        "n_points": n_points,
        "classes": species_list,
        "accuracy": float(metrics["accuracy"]),
        "balanced_accuracy": float(metrics["balanced_accuracy"]),
        "macro_f1": float(metrics["macro_f1"]),
        "per_class_f1": metrics["per_class_f1"].tolist() if hasattr(metrics["per_class_f1"], "tolist") else list(metrics["per_class_f1"]),
        "confusion_matrix": metrics["confusion_matrix"].tolist(),
        "y_true": y_true.tolist(),
        "y_pred": y_pred.tolist(),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)
    logger.info("Train-all PointNet %s: macro-F1 %.4f on n %d", taxonomy_level, result["macro_f1"], len(entries))
    return result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="PointNet train on all 38 and evaluate on same")
    parser.add_argument("--cloud-dir", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--taxonomy-level", default="grupo", choices=["grupo", "familia", "especie"])
    parser.add_argument("--n-points", type=int, default=2048)
    parser.add_argument("--use-rgb", type=lambda x: x.lower() in ("true", "1"), default=False)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--hidden-channels", type=int, nargs="+", default=None)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=None,
                        help="Semilla del entrenamiento (reproducibilidad)")
    parser.add_argument("--params", default="params.yaml")
    args = parser.parse_args(argv)
    if args.seed is None:
        try:
            import yaml
            with open(args.params) as fh:
                cfg = yaml.safe_load(fh) or {}
            args.seed = (cfg.get("project", {}) or {}).get("seed")
        except Exception:
            args.seed = None
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    evaluate_train_all_pointnet(
        cloud_dir=args.cloud_dir,
        fold_path=args.fold_path,
        output_path=args.output_path,
        taxonomy_level=args.taxonomy_level,
        n_points=args.n_points,
        use_rgb=args.use_rgb,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        weight_decay=args.weight_decay,
        patience=args.patience,
        hidden_channels=args.hidden_channels,
        device=args.device,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
